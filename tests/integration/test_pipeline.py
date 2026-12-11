"""delivery = pipeline: new farmers go to the Partner API, and the ledger follows them to the register."""
import json
import uuid

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from tests.fixtures.records import INLINE_CERTIFICATE, record, single
from tests.integration.test_flow import changed, drain, files, get, post, result, states
from tests.unit.test_partner import PRIVATE, verify_like_the_registry

from oan_pula.db import FarmerMap, Submission, session_scope
from oan_pula.registry.partner import PartnerClient
from oan_pula.registry.writer import RegistryWriter
from oan_pula.worker import Context


class FakePartnerApi:
    def __init__(self) -> None:
        self.received: list[dict] = []
        self.answer: dict | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/partner/ingest_data"
        assert request.url.params["data_model"] == "PULA_TO_FARMER_INTAKE"
        body = json.loads(request.content)
        self.received.append(body)
        return httpx.Response(200, json=self.answer or {"message": {
            "ack_status": "ACK", "error": {"code": "", "message": ""},
            "correlation_id": f"corr-{len(self.received)}"}})


@pytest.fixture
def partner() -> FakePartnerApi:
    return FakePartnerApi()


@pytest.fixture
def pipeline(context, registry, partner):
    settings = context.settings.model_copy(update={
        "delivery": "pipeline", "signing_kid": "k1", "track_interval_seconds": 0,
        "signing_private_key_pem": SecretStr(PRIVATE)})

    def route(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/partner/ingest_data":
            return partner.handler(request)
        return registry.handler(request)

    http = httpx.Client(transport=httpx.MockTransport(route))
    yield Context(settings, http, RegistryWriter(registry.engine, registry.store, registry.ids, settings),
                  PartnerClient("http://partner", settings.data_model, http))
    http.close()


def registry_receives(registry, message_id: str, *, draft="FINAL", approval="PENDING", remarks=None,
                      failed: str | None = None) -> str:
    """What the registry's pipeline writes for one message, up to the intake form."""
    ingest, submission = str(uuid.uuid4()), str(uuid.uuid4())
    with registry.engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO incoming_raw_data (ingest_id, partner_id, data_model_id, ingest_message_id,
                ingest_correlation_id, receipt_date_time, classification_status,
                classification_number_of_attempts)
            VALUES (:i, 'pula-partner', 'pula_to_farmer_intake', :m, 'c', now(), 'PROCESSED', 1)"""),
            {"i": ingest, "m": message_id})
        connection.execute(text("""
            INSERT INTO incoming_classified_data (ingest_id, data_model_id, partner_id, register_id,
                pipeline_action, semantic_pattern_id, classified_date_time, transformation_status,
                transformation_number_of_attempts, ingestion_status, ingestion_number_of_attempts,
                ingestion_latest_error_code, intake_form_submission_id)
            VALUES (:i, 'pula_to_farmer_intake', 'pula-partner', 'r', 'INTAKE', 'p', now(), 'PROCESSED', 1,
                    :status, 1, :error, :s)"""),
            {"i": ingest, "s": None if failed else submission, "status": "FAILED" if failed else "PROCESSED",
             "error": failed})
        if not failed:
            connection.execute(text("""
                INSERT INTO g2p_intake_form_submissions (submission_id, application_reference, form_id,
                    register_id, draft_status, approval_status, remarks, first_created_at, created_by,
                    submission_source, register_ingest_process_status, register_ingest_process_attempts,
                    number_of_verifications_required, number_of_verifications_done,
                    deduplication_status_vs_intake_forms, deduplication_intake_forms_attempts,
                    deduplication_status_vs_register, deduplication_register_forms_attempts)
                VALUES (:s, 'APP-1', 'f', 'r', :draft, :approval, :remarks, now(), 'pula', 'PARTNER',
                        'PENDING', 0, 0, 0, 'PENDING', 0, 'PENDING', 0)"""),
                {"s": submission, "draft": draft, "approval": approval, "remarks": remarks})
    return submission


def decide(registry, submission_id: str, approval: str, remarks: str | None = None) -> None:
    with registry.engine.begin() as connection:
        connection.execute(text("UPDATE g2p_intake_form_submissions SET draft_status = 'FINAL', "
                                "approval_status = :a, remarks = :r WHERE submission_id = :s"),
                           {"a": approval, "r": remarks, "s": submission_id})


def record_of(request: dict) -> dict:
    """The one record of a DCI message."""
    (response,) = request["message"]["search_response"]
    assert response["data"]["reg_type"] == response["data"]["reg_record_type"] == "Farmer"
    (record,) = response["data"]["reg_records"]
    return record


def register(context, pula_id: str) -> None:
    """The registry's register worker, stood in for by the direct writer."""
    row = get(pula_id)
    context.registry.write(message_id=row.message_id, payload=row.mapped_payload, files=files(pula_id))


def test_new_farmer_is_signed_sent_and_followed_to_the_register(api, pipeline, registry, partner):
    post(api, single())
    drain(pipeline)
    assert states() == {"ET-0002-1": "sent"}
    request = partner.received[0]
    verify_like_the_registry(request)
    row = get("ET-0002-1")
    assert request["header"]["message_id"] == row.message_id
    payload = record_of(request)
    assert payload["pula_id"] == "ET-0002-1" and payload["sections"]["farmer_identity"]
    assert "__woreda_id" not in json.dumps(payload) and "__media_ref" not in json.dumps(payload)
    assert all(rows for rows in payload["sections"].values())

    intake = registry_receives(registry, row.message_id, draft="DRAFT", remarks="Identity document required")
    drain(pipeline)
    assert states() == {"ET-0002-1": "held_as_draft"}
    assert get("ET-0002-1").error_detail == "Identity document required"

    decide(registry, intake, "PENDING")
    drain(pipeline)
    assert states() == {"ET-0002-1": "pending_approval"}

    decide(registry, intake, "APPROVED")
    drain(pipeline)
    assert states() == {"ET-0002-1": "pending_approval"}  # approved, not yet written

    register(pipeline, "ET-0002-1")
    drain(pipeline)
    row = get("ET-0002-1")
    assert row.state == "registered" and row.functional_record_id.startswith("FR")
    assert row.intake_submission_id == intake and row.operation == "created"
    with session_scope() as session:
        assert session.get(FarmerMap, "ET-0002-1").functional_record_id == row.functional_record_id
    assert len(partner.received) == 1


def test_member_is_sent_once_the_head_is_registered(api, pipeline, registry, partner):
    payload = record()
    land = payload["farmer"]["production"]["land_information"][0]
    land["land_certificate_image"] = dict(INLINE_CERTIFICATE)
    post(api, payload)
    drain(pipeline)
    assert sorted(states().values()) == ["sent", "waiting_for_head"]
    head = record_of(partner.received[0])["pula_id"]
    registry_receives(registry, get(head).message_id, approval="APPROVED")
    register(pipeline, head)
    drain(pipeline)
    assert len(partner.received) == 2
    member = record_of(partner.received[1])
    assert member["head_pula_id"] == head
    assert sorted(states().values()) == ["registered", "sent"]


def test_reviewer_rejection_and_pipeline_failure_are_final(api, pipeline, registry):
    post(api, single())
    post(api, single("ET-0002-2", "444455557777"), batch="b2")
    drain(pipeline)
    decide(registry, registry_receives(registry, get("ET-0002-1").message_id), "REJECTED", "not a farmer")
    registry_receives(registry, get("ET-0002-2").message_id, failed="ING-ERR-004")
    drain(pipeline)
    first, second = get("ET-0002-1"), get("ET-0002-2")
    assert (first.state, first.error_code, first.error_detail) == \
        ("rejected_by_reviewer", "reviewer_rejected", "not a farmer")
    assert (second.state, second.error_code, second.error_detail) == \
        ("rejected", "registry_rejected", "ING-ERR-004")


def test_refused_message_is_rejected_and_a_system_error_retried(api, pipeline, partner):
    partner.answer = {"message": {"error": {"code": "REQ-VAL-000", "message": "different data"},
                                  "correlation_id": ""}}
    post(api, single())
    drain(pipeline, rounds=1)
    assert (get("ET-0002-1").state, get("ET-0002-1").error_code) == ("rejected", "registry_rejected")
    partner.answer = {"message": {"error": {"code": "SYS-ERR-001", "message": "x"}, "correlation_id": ""}}
    post(api, single("ET-0002-2", "444455557777"), batch="b2")
    drain(pipeline, rounds=1)
    assert get("ET-0002-2").state == "write_failed"
    partner.answer = None
    drain(pipeline)
    assert get("ET-0002-2").state == "sent"


def test_resend_while_the_registry_holds_it_is_refused(api, pipeline):
    post(api, single())
    drain(pipeline)
    body = post(api, changed(total_land_area=2.5), batch="b2")
    assert result(body)["status"] == "rejected"
    assert [issue["code"] for issue in result(body)["errors"]] == ["in_registry_review"]
    assert states() == {"ET-0002-1": "sent"}


def test_known_farmer_and_land_still_go_directly(api, pipeline, registry, partner):
    post(api, single())
    drain(pipeline)
    registry_receives(registry, get("ET-0002-1").message_id, approval="APPROVED")
    register(pipeline, "ET-0002-1")
    drain(pipeline)
    post(api, changed(total_land_area=2.5), batch="b2")
    drain(pipeline)
    assert len(partner.received) == 1
    with session_scope() as session:
        rows = session.scalars(select(Submission).where(Submission.pula_id == "ET-0002-1")
                               .order_by(Submission.id)).all()
        assert [(row.state, row.operation) for row in rows] == [
            ("registered", "created"), ("registered", "updated")]
