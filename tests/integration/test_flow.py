"""Record to registry, against real Postgres and the registry's real table definitions."""
import base64
import contextlib
import threading
from datetime import timedelta

import httpx
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from tests.conftest import ADMIN_KEY
from tests.fixtures.records import INLINE_CERTIFICATE, PDF, URL, record, single

from oan_pula import worker
from oan_pula.db import Event, FarmerMap, Intake, Media, Submission, session_scope, utcnow
from oan_pula.queue.jobs import claim_one, due
from oan_pula.registry.writer import record_id_for
from oan_pula.states import RUNNABLE_STATES

ADMIN = {"X-Admin-Api-Key": ADMIN_KEY}


def post(api, *payloads, batch="b1"):
    response = api.post("/mavuno/imports/batch", json={
        "batch_reference": batch, "records": [{"record_id": f"r{i}", "payload": p}
                                              for i, p in enumerate(payloads)]})
    assert response.status_code == 200, response.text
    return response.json()


def result(body, index=0):
    return body["chunks"][0]["results"][index]


def states():
    with session_scope() as session:
        return {row.pula_id: row.state for row in session.scalars(select(Submission).order_by(Submission.id))
                if row.state != "superseded"}


def get(pula_id):
    with session_scope() as session:
        return session.scalars(select(Submission).where(Submission.pula_id == pula_id)
                               .order_by(Submission.id.desc())).first()


def files(pula_id):
    """The files the worker would hand the writer for this farmer's latest submission."""
    with session_scope() as session:
        return worker.files_of(session, session.get(Submission, get(pula_id).id))


def drain(context, rounds=4):
    """What the Celery worker and the periodic dispatch do, run in this process."""
    for _ in range(rounds):
        with session_scope() as session:
            worker.sweep_waiting(session, context)
            ids = due(session, RUNNABLE_STATES, 100)
        for submission_id in ids:
            worker.process(submission_id, context)


def with_media(registry):
    registry.media["/cert-1.pdf"] = httpx.Response(200, content=PDF)


def test_household_goes_straight_to_the_register(api, context, registry):
    with_media(registry)
    body = post(api, record())
    assert result(body)["status"] == "queued" and body["queued"] == 1
    assert states() == {"ET-0001-1": "validated", "ET-0001-1-w": "waiting_for_head"}

    drain(context)
    assert states() == {"ET-0001-1": "registered", "ET-0001-1-w": "registered"}
    assert get("ET-0001-1").functional_record_id.startswith("FR-")
    with session_scope() as session:
        assert session.get(FarmerMap, "ET-0001-1").is_head is True
    status = api.get(f"/mavuno/imports/{result(body)['intake_id']}").json()
    assert [row["state"] for row in status["submissions"]] == ["registered", "registered"]
    assert api.get("/mavuno/imports/by-farm-id/ET-0001-1").status_code == 200
    assert len(api.get("/mavuno/imports/batches/b1").json()["records"]) == 1


def farmer_of(registry, pula_id):
    return registry.rows("g2p_register_farmers", pula_id=pula_id)[0]


def test_rows_are_linked_the_way_the_registry_links_them(api, context, registry):
    with_media(registry)
    post(api, record())
    drain(context)
    farmer = farmer_of(registry, "ET-0001-1")
    household = registry.rows("g2p_register_households")[0]
    land = registry.rows("g2p_register_lands")[0]
    assert farmer["first_name"] == "Abebe" and farmer["is_household_head"] is True
    assert farmer["link_internal_record_id"] == household["internal_record_id"]
    assert household["functional_record_id"].startswith("HH-") and household["size_of_group"] == 3
    members = registry.rows("g2p_register_household_members")
    assert len(members) == 3
    assert {m["link_internal_record_id"] for m in members} == {household["internal_record_id"]}
    assert land["link_internal_record_id"] == farmer["internal_record_id"]
    for table in ("crops", "livestocks", "farm_inputs"):
        child = registry.rows(f"g2p_register_{table}")[0]
        assert child["link_internal_record_id"] == land["internal_record_id"]
    phones = registry.rows("g2p_register_farmer_phones", link_internal_record_id=farmer["internal_record_id"])
    assert len(phones) == 2


def test_derived_fields_are_filled_as_the_registry_fills_them(api, context, registry):
    with_media(registry)
    post(api, record())
    drain(context)
    farmer = farmer_of(registry, "ET-0001-1")
    assert farmer["birth_date_ec"] == "1982-04-23"
    assert (farmer["region_name"], farmer["woreda_name"], farmer["kebele_name"]) == (
        "South Ethiopian", "Mirab Abaya", "Menena")
    assert float(farmer["total_land_area"]) == 1.25 and farmer["land_ownership"] == "OWNER"
    assert float(farmer["total_land_owned_area"]) == 1.25
    assert farmer["phone_numbers"][0] == {"type": "primary", "number": "+251922000222", "is_primary": True}
    assert farmer["record_name"] == "Abebe Kassa Tesfaye"
    assert farmer["geo_lowest_level_value_id"] == "ET08021918"
    assert farmer["is_farmer"] is True
    assert farmer["functional_record_id"] in farmer["search_text"]
    assert "111122223333" in farmer["search_text"] and "አበበ" in farmer["search_text"]
    land = registry.rows("g2p_register_lands")[0]
    assert float(land["area_in_hectare"]) == 1.25 and land["certificate_provided"] is True
    assert land["record_name"] == "1.25 Hectare"
    assert registry.rows("g2p_register_crops")[0]["record_name"] == "Bread Wheat"
    assert registry.rows("g2p_register_crops")[0]["planted_date_ec"] == "2018-07-10"
    phone = registry.rows("g2p_register_farmer_phones")[0]
    assert phone["phone_e164"].startswith("+2519")


def test_every_row_has_a_history_row(api, context, registry):
    with_media(registry)
    post(api, record())
    drain(context)
    for name in ("farmers", "households", "household_members", "farmer_phones", "lands", "crops",
                 "farm_inputs", "livestocks", "membership_details"):
        live = {row["internal_record_id"] for row in registry.rows(f"g2p_register_{name}")}
        history = registry.rows(f"g2p_register_history_{name}")
        assert live and {row["internal_record_id"] for row in history} == live, name
    row = registry.rows("g2p_register_history_farmers", pula_id="ET-0001-1")[0]
    assert (row["section_id"], row["is_primary_section"]) == ("section-Farmer", True)
    assert row["change_request_source"] == "PARTNER"
    assert registry.rows("g2p_register_history_lands")[0]["is_primary_section"] is False


def test_additional_farmer_joins_the_heads_household(api, context, registry):
    with_media(registry)
    post(api, record())
    drain(context)
    head, wife = farmer_of(registry, "ET-0001-1"), farmer_of(registry, "ET-0001-1-w")
    assert wife["link_internal_record_id"] == head["link_internal_record_id"]
    assert wife["is_household_head"] is False
    assert len(registry.rows("g2p_register_households")) == 1


def test_certificate_is_stored_and_linked(api, context, registry):
    with_media(registry)
    post(api, record())
    drain(context)
    document = registry.rows("g2p_registry_documents")[0]
    assert registry.store.objects[document["document_store_id"]] == PDF
    assert document["bucket"] == "documents"
    land = registry.rows("g2p_register_lands")[0]
    assert land["certificate_storage_id"] == document["document_id"]


def test_a_resend_keeps_the_certificate_held_and_does_not_fetch_it_again(api, context, registry):
    """As pula-import_api: a re-sent record's old link may have expired; the land keeps its file."""
    with_media(registry)
    payload = single()
    payload["farmer"]["production"]["land_information"][0]["land_certificate_image"] = URL
    post(api, payload)
    drain(context)
    held = registry.rows("g2p_register_lands")[0]["certificate_storage_id"]
    assert held
    registry.media.clear()  # the link has expired: any fetch now fails
    again = single()
    land_sent = again["farmer"]["production"]["land_information"][0]
    land_sent.update(land_certificate_image=URL, total_land_area=3.0)
    post(api, again)
    drain(context)
    head = get("ET-0002-1")
    assert head.state == "registered" and head.operation == "updated"
    land = registry.rows("g2p_register_lands")[0]
    assert land["certificate_storage_id"] == held and float(land["land_size"]) == 3.0
    assert not head.warnings


def test_same_file_on_two_farmers_is_one_document(api, context, registry):
    with_media(registry)
    first, second = single("ET-A", "121212121212"), single("ET-B", "343434343434")
    for payload in (first, second):
        payload["farmer"]["production"]["land_information"][0]["land_certificate_image"] = URL
    post(api, first, second)
    drain(context)
    assert len(registry.rows("g2p_registry_documents")) == 1
    assert len({r["certificate_storage_id"] for r in registry.rows("g2p_register_lands")}) == 1


def test_farmer_photo_becomes_the_record_image(api, context, registry):
    registry.media["/photo.jpg"] = httpx.Response(200, content=b"\xff\xd8\xff\xe0 synthetic")
    payload = single()
    payload["survey_images"] = [{"label": "farmer_photo",
                                 "url": "https://pula-media.s3.amazonaws.com/photo.jpg?sig=1"}]
    post(api, payload)
    drain(context)
    assert farmer_of(registry, "ET-0002-1")["record_image_document_id"]


def test_retry_after_a_lost_commit_writes_nothing_twice(api, context, registry):
    post(api, single())
    drain(context)
    row = get("ET-0002-1")
    again = context.registry.write(message_id=row.message_id, payload=row.mapped_payload, files=[])
    assert again.internal_record_id == row.internal_record_id
    assert again.functional_record_id == row.functional_record_id
    assert len(registry.rows("g2p_register_farmers")) == 1


def test_a_failed_write_leaves_nothing_behind(api, context, registry):
    post(api, single())
    row = get("ET-0002-1")
    bad = dict(row.mapped_payload)
    bad["sections"] = {**bad["sections"], "farmer_crops_intake": [{"link_land_ref": "land-9"}]}
    with contextlib.suppress(KeyError):
        context.registry.write(message_id="x", payload=bad, files=[])
    assert registry.rows("g2p_register_farmers") == []
    assert registry.rows("g2p_register_history_farmers") == []


def test_unknown_column_is_caught_not_dropped(api, context, registry):
    from oan_pula.registry.writer import SchemaMismatch
    post(api, single())
    row = get("ET-0002-1")
    bad = dict(row.mapped_payload)
    bad["sections"] = {**bad["sections"], "farmer_personal_details": [{"nonsense": 1, "first_name": "A"}]}
    try:
        context.registry.write(message_id="x", payload=bad, files=[])
    except SchemaMismatch as error:
        assert "nonsense" in str(error)
    else:
        raise AssertionError("expected SchemaMismatch")


def register_farmer(registry, record_id, **values):
    columns = {"internal_record_id": record_id, "functional_record_id": f"FR-{record_id}", "created_by": "x",
               "last_approved_by": "x", "record_status": "ACTIVE", "authentication_expiry_notified": False,
               **values}
    names = ", ".join(columns)
    binds = ", ".join(f":{key}" for key in columns)
    with registry.engine.begin() as connection:
        statement = f"INSERT INTO g2p_register_farmers ({names}, created_at, last_approved_at) "  # noqa: S608
        connection.execute(text(f"{statement}VALUES ({binds}, now(), now())"), columns)


def test_odk_farmer_is_left_alone(api, context, registry):
    register_farmer(registry, "odk-1", foundational_id="4444 5555 6666", import_source="ODK",
                    first_name="Keep")
    post(api, single())
    drain(context)
    row = get("ET-0002-1")
    assert row.state == "skipped" and "ODK" in row.error_detail
    assert registry.rows("g2p_register_farmers")[0]["first_name"] == "Keep"
    assert registry.rows("g2p_register_history_farmers") == []


def test_batch_refuses_a_national_id_under_a_different_farm_id(api, context, registry):
    register_farmer(registry, "p-1", foundational_id="444455556666", pula_id="ET-OTHER", import_source="PULA")
    post(api, single())
    drain(context)
    row = get("ET-0002-1")
    assert row.state == "rejected" and row.error_code == "id_duplicate"
    assert "/mavuno/imports/update" not in row.error_detail


def test_batch_refuses_a_national_id_match_with_no_farm_id_stored(api, context, registry):
    register_farmer(registry, "staff-1", foundational_id="444455556666", first_name="Old")
    post(api, single())
    drain(context)
    assert get("ET-0002-1").error_code == "id_duplicate"
    assert "/mavuno/imports/update" in get("ET-0002-1").error_detail
    row = registry.rows("g2p_register_farmers")[0]
    assert row["pula_id"] is None and row["first_name"] == "Old"


def test_farm_id_and_national_id_on_different_farmers_is_refused(api, context, registry):
    register_farmer(registry, "a", pula_id="ET-0002-1", import_source="PULA")
    register_farmer(registry, "b", foundational_id="444455556666", pula_id="ET-Z", import_source="PULA")
    post(api, single())
    drain(context)
    assert get("ET-0002-1").error_code == "farmer_mismatch"


def post_update(api, payload):
    response = api.post("/mavuno/imports/update", json={"records": [{"payload": payload}]})
    assert response.status_code == 200, response.text
    return response.json()


def test_update_endpoint_never_changes_a_farm_id(api, context, registry):
    post(api, single("ET-OLD", "444455556666"))
    drain(context)
    first = farmer_of(registry, "ET-OLD")
    payload = single("ET-NEW", "444455556666")
    payload["farmer"]["names"]["english"]["given"] = "Bekele"
    assert result(post_update(api, payload))["status"] == "queued"
    drain(context)
    assert get("ET-NEW").state == "rejected" and get("ET-NEW").error_code == "farmer_mismatch"
    farmer = farmer_of(registry, "ET-OLD")
    assert farmer["internal_record_id"] == first["internal_record_id"]
    assert farmer["first_name"] == first["first_name"]
    with session_scope() as session:
        assert session.get(FarmerMap, "ET-OLD") is not None
        assert session.get(FarmerMap, "ET-NEW") is None


def test_update_endpoint_updates_by_farm_id(api, context, registry):
    post(api, single("ET-OLD", "444455556666"))
    drain(context)
    payload = single("ET-OLD", "444455556666")
    payload["farmer"]["names"]["english"]["given"] = "Bekele"
    post_update(api, payload)
    drain(context)
    assert get("ET-OLD").operation == "updated"
    assert farmer_of(registry, "ET-OLD")["first_name"] == "Bekele"


def test_update_endpoint_links_a_farmer_with_no_farm_id(api, context, registry):
    register_farmer(registry, "legacy-1", foundational_id="4444 5555 6666", import_source="PULA")
    post_update(api, single("ET-NEW", "444455556666"))
    drain(context)
    assert get("ET-NEW").operation == "updated" and get("ET-NEW").state == "registered"
    assert farmer_of(registry, "ET-NEW")["internal_record_id"] == "legacy-1"
    assert len(registry.rows("g2p_register_farmers")) == 1


def test_update_endpoint_never_creates(api, context, registry):
    post_update(api, single())
    drain(context)
    assert get("ET-0002-1").error_code == "farmer_not_found"
    assert registry.rows("g2p_register_farmers") == []


def test_update_endpoint_refuses_two_different_farmers(api, context, registry):
    post(api, single("ET-A", "121212121212"), single("ET-B", "343434343434"))
    drain(context)
    post_update(api, single("ET-A", "343434343434"))
    drain(context)
    assert get("ET-A").error_code == "farmer_mismatch"


def test_update_endpoint_leaves_odk_farmers_alone(api, context, registry):
    register_farmer(registry, "odk-1", foundational_id="444455556666", import_source="ODK")
    post_update(api, single())
    drain(context)
    assert get("ET-0002-1").state == "skipped"


def test_update_endpoint_requires_the_farm_id_in_the_payload(api):
    payload = single()
    payload["source_metadata"] = {}
    assert result(post_update(api, payload))["status"] == "rejected"


def changed(**land):
    payload = single()
    payload["farmer"]["production"]["land_information"][0].update(land)
    return payload


def test_resend_updates_the_farmer_without_duplicating(api, context, registry):
    post(api, single())
    drain(context)
    first = farmer_of(registry, "ET-0002-1")
    payload = changed(total_land_area=2.5)
    payload["farmer"]["names"]["english"]["given"] = "Bekele"
    payload["farmer"]["contact"]["phones"].append({"number": "251944000444", "type": "secondary"})
    payload["farmer"]["production"]["crop_information"].append({"crop_code": "maize"})
    payload["farmer"]["production"]["livestock_information"] = [{"livestock_code": "goat", "count": 9}]
    assert result(post(api, payload))["status"] == "queued"
    drain(context)
    assert get("ET-0002-1").operation == "updated" and get("ET-0002-1").state == "registered"
    farmer = farmer_of(registry, "ET-0002-1")
    assert farmer["internal_record_id"] == first["internal_record_id"]
    assert farmer["functional_record_id"] == first["functional_record_id"]
    assert farmer["first_name"] == "Bekele" and farmer["record_name"] == "Bekele Kassa Tesfaye"
    assert "Bekele" in farmer["search_text"]
    assert float(farmer["total_land_area"]) == 2.5
    assert len(farmer["phone_numbers"]) == 3
    assert len(registry.rows("g2p_register_farmers")) == 1
    assert len(registry.rows("g2p_register_lands")) == 1
    assert float(registry.rows("g2p_register_lands")[0]["land_size"]) == 2.5
    assert len(registry.rows("g2p_register_crops")) == 2
    livestock = registry.rows("g2p_register_livestocks")
    assert len(livestock) == 1 and livestock[0]["head_count"] == 9
    assert len(registry.rows("g2p_register_history_farmers")) == 2
    assert len(registry.rows("g2p_register_history_lands")) == 2


def test_update_never_clears_a_field(api, context, registry):
    with_email = single()
    with_email["farmer"]["contact"]["email"] = "keep@example.org"
    post(api, with_email)
    drain(context)
    post(api, changed(total_land_area=3.0))
    drain(context)
    assert farmer_of(registry, "ET-0002-1")["email"] == "keep@example.org"


def test_update_adds_history_only_for_rows_that_changed(api, context, registry):
    post(api, single())
    drain(context)
    post(api, changed(total_land_area=3.0))
    drain(context)
    assert len(registry.rows("g2p_register_history_crops")) == 1
    assert len(registry.rows("g2p_register_history_farmer_phones")) == 2


def test_sending_a_then_b_then_a_is_a_real_change(api, context, registry):
    post(api, single())
    drain(context)
    post(api, changed(total_land_area=3.0))
    drain(context)
    outcome = result(post(api, single()))
    assert outcome["duplicate"] is False
    drain(context)
    assert float(farmer_of(registry, "ET-0002-1")["total_land_area"]) == 1.25


def test_primary_phone_moves_rather_than_doubling(api, context, registry):
    post(api, single())
    drain(context)
    payload = single()
    payload["farmer"]["contact"]["phones"] = [{"number": "251944000444", "type": "primary"}]
    post(api, payload)
    drain(context)
    primaries = [p for p in registry.rows("g2p_register_farmer_phones") if p["is_primary"]]
    assert [p["phone_number"] for p in primaries] == ["944000444"]


def test_new_additional_farmer_joins_on_update(api, context, registry):
    payload = single()
    post(api, payload)
    drain(context)
    bigger = record()
    bigger["source_metadata"]["farm_id"] = "ET-0002-1"
    bigger["farmer"]["national_id"]["value"] = "444455556666"
    bigger["farmer"]["production"]["land_information"][0]["land_certificate_image"] = dict(INLINE_CERTIFICATE)
    post(api, bigger)
    drain(context)
    assert states()["ET-0001-1-w"] == "registered"
    wife, head = farmer_of(registry, "ET-0001-1-w"), farmer_of(registry, "ET-0002-1")
    assert wife["link_internal_record_id"] == head["link_internal_record_id"]
    household = registry.rows("g2p_register_households")
    assert len(household) == 1 and household[0]["size_of_group"] == 3
    assert len(registry.rows("g2p_register_household_members")) == 3


def test_updates_can_be_switched_off(api, context, registry):
    post(api, single())
    drain(context)
    context.registry.settings = context.settings.model_copy(update={"allow_updates": False})
    post(api, changed(total_land_area=3.0))
    drain(context)
    assert get("ET-0002-1").state == "skipped"
    assert float(farmer_of(registry, "ET-0002-1")["total_land_area"]) == 1.25


def land_request(farm_id="ET-0002-1", fin="444455556666", **land):
    item = {"land_id": "LAND-2", "ownership_type": "tenant", "total_land_area": 0.75,
            "kebele_code": "70203888013", **land}
    return {"batch_reference": "land-1", "records": [
        {"record_id": f"mavuno-{farm_id}", "farm_id": farm_id,
         "national_id": {"type": "uid", "value": fin}, "land_information": [item]}]}


def post_land(api, body):
    response = api.post("/mavuno/imports/land-information", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_land_information_adds_a_land_and_refreshes_totals(api, context, registry):
    post(api, single())
    drain(context)
    assert result(post_land(api, land_request()))["status"] == "queued"
    drain(context)
    lands = {row["land_id"]: row for row in registry.rows("g2p_register_lands")}
    assert set(lands) == {"LAND-1", "LAND-2"}
    farmer = farmer_of(registry, "ET-0002-1")
    assert lands["LAND-2"]["link_internal_record_id"] == farmer["internal_record_id"]
    assert float(farmer["total_land_area"]) == 2.0 and farmer["land_ownership"] == "HYBRID"
    assert float(farmer["total_land_rent_area"]) == 0.75
    assert len(registry.rows("g2p_register_history_lands")) == 2


def test_land_information_updates_an_existing_land_id(api, context, registry):
    post(api, single())
    drain(context)
    post_land(api, land_request(land_id="LAND-1", ownership_type="owner", total_land_area=4,
                                land_certificate_image=dict(INLINE_CERTIFICATE)))
    drain(context)
    lands = registry.rows("g2p_register_lands")
    assert len(lands) == 1 and float(lands[0]["land_size"]) == 4
    assert float(farmer_of(registry, "ET-0002-1")["total_land_area"]) == 4


def test_land_information_stores_the_certificate(api, context, registry):
    post(api, single())
    drain(context)
    registry.media["/cert-1.pdf"] = httpx.Response(200, content=PDF)
    post_land(api, land_request(land_certificate_image=URL))
    drain(context)
    land = registry.rows("g2p_register_lands", land_id="LAND-2")[0]
    assert land["certificate_storage_id"] and land["certificate_provided"] is True


def test_land_information_never_creates_a_farmer(api, context, registry):
    post_land(api, land_request(farm_id="ET-NOBODY", fin="999988887777"))
    drain(context)
    row = get("ET-NOBODY")
    assert row.state == "rejected" and row.error_code == "farmer_not_found"
    assert "No matching farmer" in row.error_detail
    assert registry.rows("g2p_register_lands") == []


def test_land_information_finds_the_farmer_by_national_id(api, context, registry):
    post(api, single())
    drain(context)
    post_land(api, land_request(farm_id="ET-OTHER-ID"))
    drain(context)
    assert len(registry.rows("g2p_register_lands")) == 1  # a different pula_id is refused
    assert get("ET-OTHER-ID").error_code == "id_duplicate"


def test_land_information_with_two_different_farmers_is_refused(api, context, registry):
    post(api, single())
    post(api, single("ET-B", "121212121212"))
    drain(context)
    post_land(api, land_request(farm_id="ET-B"))
    drain(context)
    rows = [r for r in registry.rows("g2p_register_lands") if r["land_id"] == "LAND-2"]
    assert rows == []


def test_land_information_leaves_odk_farmers_alone(api, context, registry):
    register_farmer(registry, "odk-1", pula_id="ET-0002-1", import_source="ODK")
    post_land(api, land_request())
    drain(context)
    assert get("ET-0002-1").state == "skipped"
    assert registry.rows("g2p_register_lands") == []


def test_land_kebele_must_be_in_the_farmers_woreda(api, context, registry):
    post(api, single())
    drain(context)
    with registry.engine.begin() as connection:
        connection.execute(text("UPDATE g2p_register_farmers SET geo_code_hierarchy_json = :geo"), {
            "geo": '{"hierarchy":[{"level_mnemonic":"WOREDA","level_value_id":"ET999999"}]}'})
    post_land(api, land_request())
    drain(context)
    assert get("ET-0002-1").error_code == "location_unmapped" or registry.rows(
        "g2p_register_lands", land_id="LAND-2") == []


def test_land_information_waits_for_a_farmer_on_its_way(api, context, registry):
    post(api, single())
    post_land(api, land_request())
    assert get("ET-0002-1").role == "land_update" and get("ET-0002-1").state == "waiting_for_head"
    drain(context)
    assert len(registry.rows("g2p_register_lands")) == 2


def test_owned_land_needs_a_kebele_and_certificate(api):
    payload = single()
    payload["farmer"]["production"]["land_information"][0].pop("kebele_code")
    assert result(post(api, payload))["reason"] == "contract_invalid"
    body = post_land(api, land_request(ownership_type="owner"))
    assert result(body)["status"] == "rejected"


def test_certificate_true_without_the_image_is_not_a_certificate(api):
    payload = single()
    land = payload["farmer"]["production"]["land_information"][0]
    land.pop("land_certificate_image")
    land["certificate"] = True
    body = post(api, payload)
    assert result(body)["status"] == "rejected" and result(body)["reason"] == "contract_invalid"
    assert "land_certificate_image" in str(result(body)["errors"])


def test_exact_resend_is_recognised_even_with_a_renewed_url(api, context, registry):
    first = result(post(api, record()))
    again = record()
    again["farmer"]["production"]["land_information"][0]["land_certificate_image"] = URL.replace(
        "secret", "renewed")
    second = result(post(api, again))
    assert second["duplicate"] is True and second["intake_id"] == first["intake_id"]


def test_changed_payload_before_writing_replaces_the_old_one(api):
    post(api, record())
    changed = record()
    changed["farmer"]["production"]["land_information"][0]["total_land_area"] = 2.0
    assert result(post(api, changed))["status"] == "queued"
    with session_scope() as session:
        rows = session.scalars(select(Submission).order_by(Submission.id)).all()
    assert [row.state for row in rows] == ["superseded", "superseded", "validated", "waiting_for_head"]
    assert rows[3].depends_on_submission_id == rows[2].id


def test_bad_kebele_is_refused_at_once_and_nothing_is_written(api, context, registry):
    payload = single()
    payload["farmer"]["location"]["kebele_code"] = "999"
    body = post(api, payload)
    assert result(body)["reason"] == "location_unmapped" and body["failed"] == 1
    drain(context)
    assert registry.rows("g2p_register_farmers") == [] and states() == {}


def test_one_bad_record_does_not_stop_the_others(api):
    bad = single("ET-0003-1", "777788889999")
    bad["farmer"]["national_id"]["value"] = "1"
    body = post(api, bad, single())
    assert [r["status"] for r in body["chunks"][0]["results"]] == ["rejected", "queued"]


def test_fin_held_by_another_farmer_in_the_ledger(api):
    post(api, single("ET-0002-1", "444455556666"))
    assert result(post(api, single("ET-0009-1", "444455556666")))["reason"] == "id_duplicate"


def test_an_expired_certificate_link_fails_the_household(api, context, registry):
    """An owned land's certificate is required: the farmer is not registered without it."""
    post(api, record())
    drain(context)
    head = get("ET-0001-1")
    assert head.state == "rejected" and head.error_code == "media_expired"
    assert "certificate-land-1" in head.error_detail
    assert get("ET-0001-1-w").state == "rejected"  # the wife waited for this head
    assert registry.rows("g2p_register_farmers") == []


def test_a_bad_inline_certificate_fails_the_farmer(api, context, registry):
    payload = single()
    payload["farmer"]["production"]["land_information"][0]["land_certificate_image"] = {
        "filename": "cert.txt", "data_base64": base64.b64encode(b"not a certificate").decode()}
    post(api, payload)
    drain(context)
    head = get("ET-0002-1")
    assert head.state == "rejected" and head.error_code == "media_invalid"
    assert registry.rows("g2p_register_farmers") == []


def test_a_tenants_land_needs_no_certificate(api, context, registry):
    payload = single()
    payload["farmer"]["production"]["land_information"][0].update(ownership_type="tenant")
    payload["farmer"]["production"]["land_information"][0].pop("land_certificate_image")
    post(api, payload)
    drain(context)
    assert get("ET-0002-1").state == "registered"


def test_presigned_urls_are_not_kept(api, context, registry):
    with_media(registry)
    post(api, record())
    with session_scope() as session:
        assert "secret" not in str(session.scalars(select(Intake)).one().raw_payload)
    drain(context)
    with session_scope() as session:
        media = session.scalars(select(Media)).one()
        assert media.source_url is None and "secret" not in (media.source_url_redacted or "")
        assert media.mime == "application/pdf"


def test_inline_base64_certificate(api, context, registry):
    payload = single()
    payload["farmer"]["production"]["land_information"][0]["land_certificate_image"] = {
        "filename": "cert.pdf", "data_base64": base64.b64encode(PDF).decode()}
    post(api, payload)
    with session_scope() as session:
        assert base64.b64encode(PDF).decode() not in str(session.scalars(select(Intake)).one().raw_payload)
    drain(context)
    assert registry.rows("g2p_registry_documents")[0]["source_filename"] == "cert.pdf"


def test_id_service_outage_retries_and_recovers(api, context, registry):
    post(api, single())
    registry.ids.down = True
    drain(context, 1)
    assert get("ET-0002-1").state == "write_failed"
    assert registry.rows("g2p_register_farmers") == []
    registry.ids.down = False
    drain(context, 1)
    assert get("ET-0002-1").state == "registered"


def test_head_that_gives_up_fails_its_dependents(api, context, registry):
    with_media(registry)
    post(api, record())
    registry.ids.down = True
    drain(context, 5)
    assert states() == {"ET-0001-1": "dead", "ET-0001-1-w": "rejected"}
    assert get("ET-0001-1-w").error_code == "head_not_registered"
    head = get("ET-0001-1")
    registry.ids.down = False
    assert api.post(f"/admin/submissions/{head.id}/requeue", headers=ADMIN).status_code == 200
    drain(context)
    assert get("ET-0001-1").state == "registered"


def test_database_outage_retries_then_gives_up(api, context, monkeypatch):
    post(api, single())

    def down(**kwargs):
        raise OperationalError("insert", {}, Exception("connection refused"))

    monkeypatch.setattr(context.registry, "write", down)
    drain(context, 1)
    assert get("ET-0002-1").state == "write_failed"
    drain(context, 5)
    assert get("ET-0002-1").state == "dead"


def test_a_row_set_to_a_terminal_state_never_runs(api, context, registry):
    """The 2026-10-18 incident: a stale backlog ran rows already marked as failed."""
    post(api, single())
    row = get("ET-0002-1")
    assert api.post(f"/admin/submissions/{row.id}/cancel", headers=ADMIN).status_code == 200
    worker.process(row.id, context)  # a stale message still in Redis
    assert registry.rows("g2p_register_farmers") == []
    assert get("ET-0002-1").state == "cancelled"


def test_a_row_cancelled_after_its_claim_does_not_write(api, context, registry, monkeypatch):
    post(api, single())
    row = get("ET-0002-1")
    real = worker.session_scope

    def cancelled_first(session, submission_id, states, lease):
        session.get_one(Submission, submission_id).state = "cancelled"
        return True

    monkeypatch.setattr(worker, "claim_one", cancelled_first)
    worker.process(row.id, context)
    assert real and registry.rows("g2p_register_farmers") == []


def test_a_finished_row_cannot_be_claimed(api):
    post(api, single())
    row = get("ET-0002-1")
    with session_scope() as session:
        session.get_one(Submission, row.id).state = "cancelled"
    with session_scope() as session:
        assert claim_one(session, row.id, RUNNABLE_STATES, 300) is False


def test_one_row_is_held_by_one_worker(api):
    post(api, single())
    row = get("ET-0002-1")
    with session_scope() as session:
        assert claim_one(session, row.id, RUNNABLE_STATES, 300) is True
    with session_scope() as session:
        assert claim_one(session, row.id, RUNNABLE_STATES, 300) is False


def test_two_deliveries_of_one_row_run_it_once(api):
    post(api, single())
    row = get("ET-0002-1")
    outcomes: list[bool] = []
    barrier = threading.Barrier(4)

    def take():
        barrier.wait()
        with session_scope() as session:
            outcomes.append(claim_one(session, row.id, RUNNABLE_STATES, 300))

    threads = [threading.Thread(target=take) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == [False, False, False, True]


def test_two_workers_writing_the_same_fin_register_one(api, context, registry):
    post(api, single("ET-A", "121212121212"))
    row = get("ET-A")
    payload = dict(row.mapped_payload, pula_id="ET-B")
    outcomes = []
    barrier = threading.Barrier(2)

    def write(message_id, body):
        barrier.wait()
        try:
            outcomes.append(context.registry.write(message_id=message_id, payload=body, files=held))
        except Exception as error:
            outcomes.append(error)

    threads = [threading.Thread(target=write, args=args) for args in
               (("m1", row.mapped_payload), ("m2", payload))]
    held = files("ET-A")
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(registry.rows("g2p_register_farmers")) == 1


def test_crashed_worker_lease_expires(api):
    post(api, single())
    row = get("ET-0002-1")
    with session_scope() as session:
        assert claim_one(session, row.id, RUNNABLE_STATES, 300)
    with session_scope() as session:
        assert due(session, RUNNABLE_STATES, 10) == []
        session.get_one(Submission, row.id).locked_until = utcnow() - timedelta(seconds=1)
    with session_scope() as session:
        assert due(session, RUNNABLE_STATES, 10) == [row.id]


def test_unexpected_error_is_counted_and_gives_up(api, context, monkeypatch):
    post(api, single())

    def boom(*args):
        raise RuntimeError("bug")

    monkeypatch.setattr(worker, "prepare", boom)
    drain(context, context.settings.max_attempts)
    assert get("ET-0002-1").state == "dead"


def member_of(head_id):
    member = single("ET-MEM-1", "343434343434")
    member["farmer"]["reference_id"] = "REF-MEM"
    member["household"] = {"is_household_head": False,
                           "registration_links": {"member_reference_id": head_id}}
    return member


def test_non_head_waits_for_a_head_in_the_ledger_and_is_released(api, context, registry):
    post(api, single("ET-HEAD-1", "121212121212"))
    post(api, member_of("ET-HEAD-1"))
    assert states() == {"ET-HEAD-1": "validated", "ET-MEM-1": "waiting_for_head"}
    drain(context)
    assert states() == {"ET-HEAD-1": "registered", "ET-MEM-1": "registered"}


def test_non_head_can_name_its_head_by_reference_id(api):
    post(api, single("ET-HEAD-1", "121212121212"))
    post(api, member_of("REF-0001"))
    row = get("ET-MEM-1")
    assert row.head_pula_id == "ET-HEAD-1" and row.mapped_payload["head_pula_id"] == "ET-HEAD-1"
    assert row.depends_on_submission_id == get("ET-HEAD-1").id


def test_non_head_with_a_head_only_in_the_register(api, context, registry):
    post(api, member_of("ET-ODK-HEAD"))
    drain(context)
    assert states() == {"ET-MEM-1": "waiting_for_head"}
    with registry.engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO g2p_register_farmers (internal_record_id, functional_record_id, pula_id, "
            "is_household_head, link_internal_record_id, created_by, created_at, last_approved_at, "
            "last_approved_by, record_status, authentication_expiry_notified) VALUES "
            "('h1', 'FR-H', 'ET-ODK-HEAD', true, 'hh-1', 'x', now(), now(), 'x', 'ACTIVE', false)"))
    drain(context)
    assert states() == {"ET-MEM-1": "registered"}
    assert farmer_of(registry, "ET-MEM-1")["link_internal_record_id"] == "hh-1"


def test_head_that_never_arrives_times_out(api, context):
    post(api, member_of("ET-NOBODY"))
    with session_scope() as session:
        row = session.scalars(select(Submission)).one()
        row.created_at = utcnow() - timedelta(days=31)
    drain(context)
    assert get("ET-MEM-1").state == "rejected"
    assert get("ET-MEM-1").error_code == "head_not_registered"


def test_every_transition_is_audited(api, context, registry):
    post(api, single())
    drain(context)
    with session_scope() as session:
        moves = [row.to_state for row in session.scalars(select(Event).where(
            Event.submission_id.is_not(None)).order_by(Event.id))]
    assert moves == ["validated", "media_ready", "ready", "registered"]


def test_record_id_is_stable():
    assert record_id_for("m") == record_id_for("m") != record_id_for("n")
