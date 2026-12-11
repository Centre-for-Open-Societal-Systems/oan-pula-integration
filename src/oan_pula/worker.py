"""What the Celery worker does with one row: prepare, then write."""
import base64
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from .config import Settings
from .db import FarmerMap, Media, Submission, session_scope, utcnow
from .errors import Code
from .media.files import MediaError, check_file, embed, fetch, strip_ref
from .queue.jobs import check_later, claim_one, retry_later, transition
from .registry.id_service import IdService, IdServiceError
from .registry.partner import PartnerClient, signed_envelope
from .registry.pipeline import already_registered, progress
from .registry.writer import FileToStore, HeadNotReady, MinioStore, RegistryWriter, Skipped, WriteRefused
from .states import PREPARE_STATES, RUNNABLE_STATES, TRACK_STATES, WRITE_STATES, State

_logger = logging.getLogger("oan_pula.worker")

@dataclass
class Context:
    settings: Settings
    http: httpx.Client
    registry: RegistryWriter
    partner: PartnerClient | None = None


def build_context(settings: Settings) -> Context:
    engine = create_engine(settings.registry_database_url, pool_pre_ping=True)
    http = httpx.Client()
    ids = IdService(settings.id_service_url, http)
    return Context(settings, http, RegistryWriter(engine, MinioStore(settings), ids, settings),
                   PartnerClient(settings.partner_api_url, settings.data_model, http))


def _blob(session: Session, media: Media) -> bytes:
    if media.blob is not None:
        return media.blob
    held = session.scalar(select(Media.blob).where(Media.sha256 == media.sha256, Media.blob.is_not(None))
                          .limit(1))
    if held is None:
        raise MediaError(Code.MEDIA_INVALID, "file bytes are missing")
    return held


ALREADY_HELD = "already_held"


def _keep_held_certificates(submission: Submission, rows: list[Media], context: Context) -> None:
    """A land whose certificate the registry already holds keeps it; the file is not fetched."""
    lands = {f"certificate-{land['land_ref']}": land.get("land_id")
             for land in (submission.mapped_payload or {}).get("sections", {}).get("farmer_lands", [])
             if land.get("land_ref") and land.get("land_id")}
    pending = [media for media in rows if media.ref in lands and media.fetched_at is None
               and media.error is None]
    if not pending:
        return
    held = context.registry.lands_with_certificates(
        submission.pula_id, submission.foundational_id, [str(lands[media.ref]) for media in pending])
    for media in pending:
        if lands[media.ref] in held:
            media.error, media.required, media.source_url = ALREADY_HELD, False, None


def prepare(session: Session, submission: Submission, context: Context) -> None:
    """Hold every file, then freeze the payload: from here the message body never changes."""
    settings = context.settings
    rows = list(session.scalars(select(Media).where(Media.submission_id == submission.id)))
    _keep_held_certificates(submission, rows, context)
    for media in rows:
        if media.fetched_at is not None or media.error is not None or media.source_url is None:
            continue
        try:
            checked = check_file(fetch(media.source_url, context.http, settings), settings)
        except MediaError as error:
            if error.transient and submission.attempts + 1 < settings.max_attempts:
                retry_later(session, submission, settings, code=error.code.value, detail=error.detail,
                            retry_state=State(submission.state))
                return
            media.error = error.code.value
        else:
            held = session.scalar(select(Media.id).where(Media.sha256 == checked.sha256,
                                                         Media.blob.is_not(None)).limit(1))
            media.sha256, media.mime, media.size = checked.sha256, checked.mime, len(checked.content)
            media.blob = None if held else checked.content
            media.fetched_at = utcnow()
        media.source_url = None
    if submission.state != State.MEDIA_READY.value:
        transition(session, submission, State.MEDIA_READY)

    failed = [media for media in rows if media.error and media.required]
    if failed:
        # An owned land's certificate is required: without a usable one the farmer is not sent.
        # Pula re-sends the record, with a freshly signed link if the old one expired.
        transition(session, submission, State.REJECTED, error_code=failed[0].error,
                   error_detail="; ".join(f"{media.ref}: {media.error} (required file)" for media in failed))
        cascade(session, submission)
        return
    payload, warnings = submission.mapped_payload, list(submission.warnings)
    for media in rows:
        if media.error == ALREADY_HELD:
            payload = strip_ref(payload, media.ref)  # the land keeps the certificate it has
        elif media.error:
            # Any other file (the farmer's photo) is dropped; it never fails the farmer.
            payload = strip_ref(payload, media.ref)
            warnings.append({"code": media.error, "field": media.ref, "message": "file dropped"})
    submission.mapped_payload, submission.warnings, submission.frozen_at = payload, warnings, utcnow()
    transition(session, submission, State.READY)


def files_of(session: Session, submission: Submission) -> list[FileToStore]:
    return [FileToStore(media.ref, media.sha256 or "", _blob(session, media),
                        media.mime or "application/octet-stream",
                        media.filename or f"{media.ref}.{(media.mime or '').rsplit('/', 1)[-1]}")
            for media in session.scalars(select(Media).where(Media.submission_id == submission.id,
                                                             Media.error.is_(None)))]


def pipeline_message(session: Session, submission: Submission) -> dict[str, Any]:
    """The DCI message for the Pula enricher: one record, files embedded, nothing internal left in."""
    files = {item.ref: {"__type": "File", "name": item.filename, "type": item.mime,
                        "data": base64.b64encode(item.content).decode()}
             for item in files_of(session, submission)}
    payload = embed(strip_internal(submission.mapped_payload), files)
    record = {**payload, "sections": {name: rows for name, rows in payload["sections"].items() if rows}}
    return {"search_response": [{"data": {
        "reg_type": "Farmer", "reg_record_type": "Farmer", "reg_records": [record]}}]}


def strip_internal(node: Any) -> Any:
    if isinstance(node, dict):
        return {key: strip_internal(value) for key, value in node.items()
                if not (key.startswith("__") and key not in ("__type", "__media_ref"))}
    if isinstance(node, list):
        return [strip_internal(item) for item in node]
    return node


def signing_key(settings: Settings) -> str:
    """The PEM, which .env may hold on one line with \\n for its line breaks."""
    return settings.signing_private_key_pem.get_secret_value().replace("\\n", "\n")


def send(session: Session, submission: Submission, context: Context) -> list[int]:
    settings = context.settings
    assert context.partner is not None
    envelope = signed_envelope(pipeline_message(session, submission), message_id=submission.message_id,
                               sender_id=settings.sender_id, kid=settings.signing_kid,
                               private_key_pem=signing_key(settings))
    result = context.partner.send(envelope)
    if result.correlation_id:
        submission.operation = "created"
        transition(session, submission, State.SENT, detail={"correlation_id": result.correlation_id})
        check_later(submission, settings.track_interval_seconds)
    elif result.retryable:
        retry_later(session, submission, settings, code=Code.TRANSIENT.value,
                    detail=f"{result.error_code}: {result.error_message}", retry_state=State.WRITE_FAILED)
        if submission.state == State.DEAD.value:
            cascade(session, submission)
    else:
        transition(session, submission, State.REJECTED, error_code=Code.REGISTRY_REJECTED.value,
                   error_detail=f"{result.error_code}: {result.error_message}")
        cascade(session, submission)
    return []


def track(session: Session, submission: Submission, context: Context) -> list[int]:
    settings = context.settings
    seen = progress(context.registry.engine, partner_id=settings.sender_id,
                    message_id=submission.message_id, pula_id=submission.pula_id)
    if seen.submission_id:
        submission.intake_submission_id = seen.submission_id
    if seen.stage == "registered":
        submission.internal_record_id = seen.internal_record_id
        submission.functional_record_id = seen.functional_record_id
        session.merge(FarmerMap(
            pula_id=submission.pula_id, reference_id=submission.reference_id,
            internal_record_id=seen.internal_record_id, functional_record_id=seen.functional_record_id,
            household_internal_record_id=seen.household_internal_record_id,
            is_head=submission.role == "head"))
        transition(session, submission, State.REGISTERED)
        return release(session, submission)
    if seen.stage == "failed":
        transition(session, submission, State.REJECTED, error_code=Code.REGISTRY_REJECTED.value,
                   error_detail=seen.detail)
        cascade(session, submission)
        return []
    if seen.stage == "rejected":
        transition(session, submission, State.REJECTED_BY_REVIEWER, error_code=Code.REVIEWER_REJECTED.value,
                   error_detail=seen.detail)
        cascade(session, submission)
        return []
    wanted = {"draft": State.HELD_AS_DRAFT, "pending_approval": State.PENDING_APPROVAL}.get(seen.stage)
    if wanted is not None and submission.state != wanted.value:
        transition(session, submission, wanted, error_detail=seen.detail)
    elif seen.stage == "draft":
        submission.error_detail = seen.detail
    check_later(submission, settings.track_interval_seconds)
    return []


def goes_by_pipeline(submission: Submission, context: Context) -> bool:
    """New farmers only: an update or land information is written directly until change requests."""
    payload = submission.mapped_payload
    return (context.settings.delivery == "pipeline" and submission.role != "land_update"
            and payload.get("mode") != "update"
            and not already_registered(context.registry.engine, submission.pula_id,
                                       payload["sections"]["farmer_identity"][0]))


def write(session: Session, submission: Submission, context: Context) -> list[int]:
    """The ids of the dependents this releases."""
    registry = context.registry
    land = submission.role == "land_update"
    try:
        files = files_of(session, submission)
        if land:
            written = registry.write_lands(payload=submission.mapped_payload, files=files)
        else:
            written = registry.write(message_id=submission.message_id, payload=submission.mapped_payload,
                                     files=files)
    except Skipped as skipped:
        transition(session, submission, State.SKIPPED, error_detail=skipped.reason)
        cascade(session, submission)
    except WriteRefused as refused:
        transition(session, submission, State.REJECTED, error_code=refused.code.value,
                   error_detail=refused.detail)
        cascade(session, submission)
    except HeadNotReady:
        transition(session, submission, State.WAITING_FOR_HEAD)
    except (OperationalError, IdServiceError) as error:
        retry_later(session, submission, context.settings, code=Code.TRANSIENT.value,
                    detail=f"{type(error).__name__}: {str(error)[:200]}", retry_state=State.WRITE_FAILED)
        if submission.state == State.DEAD.value:
            cascade(session, submission)
    else:
        submission.internal_record_id = written.internal_record_id
        submission.functional_record_id = written.functional_record_id
        submission.operation = written.operation
        if not land:
            session.execute(delete(FarmerMap).where(
                FarmerMap.internal_record_id == written.internal_record_id,
                FarmerMap.pula_id != submission.pula_id))
            session.merge(FarmerMap(
                pula_id=submission.pula_id, reference_id=submission.reference_id,
                internal_record_id=written.internal_record_id,
                functional_record_id=written.functional_record_id,
                household_internal_record_id=written.household_internal_record_id,
                is_head=submission.role == "head"))
        transition(session, submission, State.REGISTERED)
        return release(session, submission)
    return []


def release(session: Session, head: Submission) -> list[int]:
    released = []
    for dependent in session.scalars(select(Submission).where(
            Submission.depends_on_submission_id == head.id,
            Submission.state == State.WAITING_FOR_HEAD.value)):
        transition(session, dependent, State.VALIDATED, detail={"released_by": head.id})
        released.append(dependent.id)
    return released


def cascade(session: Session, head: Submission) -> None:
    """Dependents of a head that will not be registered fail with its reason."""
    for dependent in session.scalars(select(Submission).where(
            Submission.depends_on_submission_id == head.id,
            Submission.state == State.WAITING_FOR_HEAD.value)):
        transition(session, dependent, State.REJECTED, error_code=Code.HEAD_NOT_REGISTERED.value,
                   error_detail=f"head {head.pula_id}: {head.state} ({head.error_code})")


def sweep_waiting(session: Session, context: Context) -> None:
    """Heads written outside this ledger are looked up in the register; waits end at the timeout."""
    settings = context.settings
    deadline = utcnow() - timedelta(days=settings.head_wait_timeout_days)
    waiting = session.scalars(select(Submission).where(
        Submission.state == State.WAITING_FOR_HEAD.value, Submission.next_attempt_at <= utcnow())
        .limit(settings.dispatch_batch_size).with_for_update(skip_locked=True))
    for submission in waiting:
        if submission.depends_on_submission_id is None and \
                context.registry.head_is_registered(submission.head_pula_id or ""):
            transition(session, submission, State.VALIDATED)
        elif submission.created_at < deadline:
            transition(session, submission, State.REJECTED, error_code=Code.HEAD_NOT_REGISTERED.value,
                       error_detail=f"head {submission.head_pula_id} not registered in time")
        else:
            check_later(submission, settings.dispatch_interval_seconds)


def process(submission_id: int, context: Context) -> list[int]:
    """Run one row as far as it can go. Returns the rows it released."""
    settings = context.settings
    with session_scope() as session:
        if not claim_one(session, submission_id, RUNNABLE_STATES, settings.lease_seconds):
            return []
    try:
        with session_scope() as session:
            submission = session.get_one(Submission, submission_id)
            if submission.state in PREPARE_STATES:
                prepare(session, submission, context)
            if submission.state in WRITE_STATES and submission.next_attempt_at <= utcnow():
                if goes_by_pipeline(submission, context):
                    return send(session, submission, context)
                return write(session, submission, context)
            if submission.state in TRACK_STATES:
                return track(session, submission, context)
            return []
    except Exception as error:
        _logger.exception("submission %s failed", submission_id)
        with session_scope() as session:
            # Counted like any failure, so a broken row cannot run forever.
            submission = session.get_one(Submission, submission_id)
            if submission.state in RUNNABLE_STATES:
                retry_later(session, submission, settings, code=Code.TRANSIENT.value,
                            detail=type(error).__name__, retry_state=State(submission.state))
                if submission.state == State.DEAD.value:
                    cascade(session, submission)
        return []
