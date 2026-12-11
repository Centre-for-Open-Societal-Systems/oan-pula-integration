"""Where a sent farmer is in the registry: pipeline, intake form, approval, register.

Read-only. It reads the registry's own tables, as the approver does, rather than the
Staff API, so it needs no user session.
"""
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, text

from ..normalise.text import digits

TEMPORARY_ID_PREFIX = "TEMP-"


@dataclass(frozen=True)
class Progress:
    stage: str  # waiting | failed | draft | pending_approval | rejected | approved | registered
    detail: str | None = None
    submission_id: str | None = None
    internal_record_id: str | None = None
    functional_record_id: str | None = None
    household_internal_record_id: str | None = None


def progress(engine: Engine, *, partner_id: str, message_id: str, pula_id: str) -> Progress:
    with engine.connect() as connection:
        row = connection.execute(text("""
            SELECT r.classification_status, r.classification_latest_error_code,
                   c.transformation_status, c.transformation_latest_error_code,
                   c.ingestion_status, c.ingestion_latest_error_code, c.intake_form_submission_id
            FROM incoming_raw_data r LEFT JOIN incoming_classified_data c ON c.ingest_id = r.ingest_id
            WHERE r.partner_id = :partner AND r.ingest_message_id = :message
            ORDER BY r.receipt_date_time DESC LIMIT 1"""),
            {"partner": partner_id, "message": message_id}).mappings().first()
        if row is None:
            return Progress("waiting", "not received yet")
        for status, error in (("classification_status", "classification_latest_error_code"),
                              ("transformation_status", "transformation_latest_error_code"),
                              ("ingestion_status", "ingestion_latest_error_code")):
            if row[status] == "FAILED":
                return Progress("failed", row[error] or status)
        submission_id = row["intake_form_submission_id"]
        if not submission_id:
            return Progress("waiting", "in the pipeline")
        submission = connection.execute(text("""
            SELECT draft_status, approval_status, register_ingest_process_status,
                   register_ingest_process_last_error_code, remarks
            FROM g2p_intake_form_submissions WHERE submission_id = :id"""),
            {"id": submission_id}).mappings().first()
        if submission is None:
            return Progress("waiting", "intake not found yet", submission_id)
        if submission["draft_status"] != "FINAL":
            # The registry keeps an intake it can't finalize as a draft, with the reason.
            return Progress("draft", submission["remarks"], submission_id)
        if submission["approval_status"] in ("REJECTED", "CANCELLED"):
            return Progress("rejected", submission["remarks"] or submission["approval_status"], submission_id)
        if submission["approval_status"] != "APPROVED":
            return Progress("pending_approval", None, submission_id)
        farmer = connection.execute(text("""
            SELECT internal_record_id, functional_record_id, link_internal_record_id
            FROM g2p_register_farmers WHERE pula_id = :pula AND record_status = 'ACTIVE' LIMIT 1"""),
            {"pula": pula_id}).mappings().first()
        if farmer is None:
            return Progress("approved", submission["register_ingest_process_last_error_code"], submission_id)
        functional = str(farmer["functional_record_id"] or "")
        if not functional or functional.startswith(TEMPORARY_ID_PREFIX):
            # Approved, and the registry's register worker has not written it yet.
            return Progress("approved", submission["register_ingest_process_last_error_code"], submission_id)
        return Progress("registered", None, submission_id, str(farmer["internal_record_id"]),
                        str(farmer["functional_record_id"]), farmer["link_internal_record_id"])


def already_registered(engine: Engine, pula_id: str, identity: dict[str, Any]) -> bool:
    """Whether the register holds this farmer, by farm id or national ID: those go as updates."""
    fin = digits(identity.get("foundational_id")) or None
    with engine.connect() as connection:
        return connection.execute(text("""
            SELECT 1 FROM g2p_register_farmers WHERE record_status <> 'ARCHIVED' AND (pula_id = :pula
                OR (CAST(:fin AS text) IS NOT NULL AND replace(foundational_id, ' ', '') = :fin)
                OR (CAST(:rid AS text) IS NOT NULL AND rid = :rid)) LIMIT 1"""),
            {"pula": pula_id, "fin": fin, "rid": identity.get("rid")}).first() is not None
