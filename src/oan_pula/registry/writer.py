"""Write a validated farmer to the registry's tables, as import_farmer wrote Odoo's.

A farmer, its household, lands and children, with a history row for each, go in
one transaction. The registry would do this when it ingests an approved form;
this service has no approval and no dependency on the registry's workers, so it
does the same work: derive.py holds the derived fields.

/mavuno/imports/batch updates a registered farmer only when the farm_id matches.
/mavuno/imports/update also finds the farmer by national ID, but the farm_id is the
farmer's Mavuno ID (pula_id) and is never changed: a farmer registered under a
different farm_id is refused, and one with none gets the farm_id sent. Under pula-import_api's rules
an empty value never clears a field, lands match on land_id, and farmers from ODK
are left alone. Each row that really changes gets a history row.

These tables are the registry's internals, so an upgrade can change them. A
column this code doesn't expect stops the write rather than losing data.
"""
import io
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from minio import Minio
from sqlalchemy import Connection, Date, DateTime, Engine, MetaData, Numeric, Table, func, select, text
from sqlalchemy.dialects.postgresql import insert

from ..config import Settings
from ..errors import Code
from ..normalise.text import digits
from .derive import derive, land_rollup, phone_list, reference_woreda

# The sections a farmer's single register row is merged from.
FARMER_SECTIONS = ("farmer_household_lookup", "farmer_identity", "farmer_personal_details", "farmer_photo",
                   "farmer_socio_economic_health", "farmer_location", "farmer_documents")
# Register table suffix -> the register's mnemonic
REGISTERS = {"farmers": "Farmer", "households": "Household", "household_members": "HouseholdMember",
             "farmer_phones": "FarmerPhone", "lands": "Land", "crops": "Crop", "farm_inputs": "FarmInputs",
             "livestocks": "Livestock", "membership_details": "MembershipDetails"}
CHILD_SECTIONS = (("farmer_crops_intake", "crops"), ("farmer_farm_inputs_intake", "farm_inputs"),
                  ("farmer_livestock_intake", "livestocks"))
BUCKET = "documents"
# Stable, so a retry finds the farmer its first attempt wrote.
RECORD_NAMESPACE = uuid.UUID("6f1c2d0e-6a55-4c8e-9a53-7a3f1f7f7e10")


class WriteRefused(Exception):
    """The registry already holds this farmer or national ID. Retrying cannot help."""

    def __init__(self, code: Code, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


class Skipped(Exception):
    """Nothing to do by rule: the farmer came from ODK, or updates are off."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class HeadNotReady(Exception):
    """The household head is not in the register yet."""


class SchemaMismatch(Exception):
    """The registry's tables are not what this code was written against."""


class DocumentStore(Protocol):
    def put(self, key: str, content: bytes, mime: str) -> None: ...


class IdAllocator(Protocol):
    def allocate(self, kind: str) -> str: ...


class MinioStore:
    def __init__(self, settings: Settings) -> None:
        self.client = Minio(settings.minio_endpoint, access_key=settings.minio_access_key,
                            secret_key=settings.minio_secret_key.get_secret_value(),
                            secure=settings.minio_secure)

    def put(self, key: str, content: bytes, mime: str) -> None:
        if not self.client.bucket_exists(BUCKET):
            self.client.make_bucket(BUCKET)
        self.client.put_object(BUCKET, key, io.BytesIO(content), len(content), content_type=mime)


@dataclass(frozen=True)
class FileToStore:
    ref: str
    sha256: str
    content: bytes
    mime: str
    filename: str


@dataclass(frozen=True)
class Written:
    internal_record_id: str
    functional_record_id: str
    household_internal_record_id: str | None
    operation: str = "created"


def record_id_for(message_id: str) -> str:
    return str(uuid.uuid5(RECORD_NAMESPACE, message_id))


def _now() -> datetime:
    return datetime.now()  # the registry's columns are naive local time


class RegistryWriter:
    def __init__(self, engine: Engine, store: DocumentStore, ids: IdAllocator, settings: Settings) -> None:
        self.engine, self.store, self.ids, self.settings = engine, store, ids, settings
        self._tables: dict[str, Table] | None = None
        self._sections: dict[str, tuple[str, bool]] | None = None

    @property
    def tables(self) -> dict[str, Table]:
        if self._tables is None:
            names = [f"g2p_register_{name}" for name in REGISTERS]
            names += [f"g2p_register_history_{name}" for name in REGISTERS]
            metadata = MetaData()
            metadata.reflect(self.engine, only=[*names, "g2p_registry_documents"])
            self._tables = dict(metadata.tables)
        return self._tables

    def _section_of(self, connection: Connection, name: str) -> tuple[str, bool]:
        """The form section a history row names, chosen as the registry's ingest chooses it."""
        if self._sections is None:
            rows = connection.execute(text("""
                SELECT d.register_mnemonic, s.section_id, s.section_register_id
                FROM g2p_register_sections s
                JOIN g2p_intake_form_ui_tab_sections ts ON ts.section_id = s.section_id
                JOIN g2p_intake_form_ui_tabs t ON t.tab_id = ts.tab_id
                JOIN g2p_register_definitions d ON d.register_id = s.section_register_id
                WHERE t.form_id = :form
                ORDER BY t.tab_order, ts.section_order, s.section_id"""),
                {"form": self.settings.farmer_intake_form_id}).all()
            sections: dict[str, tuple[str, bool]] = {}
            for mnemonic, section_id, register_id in rows:
                sections.setdefault(mnemonic, (section_id, register_id == self.settings.farmer_register_id))
            self._sections = sections
        if REGISTERS[name] not in self._sections:
            raise SchemaMismatch(f"no section of the intake form holds {REGISTERS[name]}")
        return self._sections[REGISTERS[name]]

    def _insert(self, connection: Connection, name: str, row: dict[str, Any]) -> None:
        table = self.tables[name]
        unknown = sorted(set(row) - set(table.columns.keys()))
        if unknown:
            raise SchemaMismatch(f"{name} has no column {unknown}")
        values = {}
        for key, value in row.items():
            column_type = table.columns[key].type
            if isinstance(value, str) and isinstance(column_type, Date | DateTime):
                value = date.fromisoformat(value[:10])
            values[key] = value
        missing = [column.name for column in table.columns if not column.nullable and
                   column.server_default is None and column.name not in values]
        if missing:
            raise SchemaMismatch(f"{name} needs {missing}")
        connection.execute(table.insert().values(values))

    def _store_files(self, connection: Connection, files: list[FileToStore], actor: str) -> dict[str, str]:
        """One document per distinct file: the content hash is the storage key."""
        table = self.tables["g2p_registry_documents"]
        ids: dict[str, str] = {}
        for file in files:
            self.store.put(file.sha256, file.content, file.mime)
            connection.execute(insert(table).values(
                document_id=str(uuid.uuid4()), document_store_id=file.sha256, bucket=BUCKET,
                source_filename=file.filename, created_by=actor, created_at=_now(),
            ).on_conflict_do_nothing(index_elements=["document_store_id"]))
            ids[file.ref] = str(connection.scalar(select(table.c.document_id).where(
                table.c.document_store_id == file.sha256)))
        return ids

    def _find_farmer(self, connection: Connection, pula_id: str, fin: str | None,
                     rid: str | None) -> dict[str, Any] | None:
        """By pula_id, then national ID. Two different farmers are never guessed between."""
        farmers = self.tables["g2p_register_farmers"]
        live = farmers.c.record_status != "ARCHIVED"
        queries = [farmers.c.pula_id == pula_id]
        if fin:
            queries.append(func.replace(farmers.c.foundational_id, " ", "") == fin)
        if rid:
            queries.append(farmers.c.rid == rid)
        found: dict[str, dict[str, Any]] = {}
        for query in queries:
            row = connection.execute(select(farmers).where(query, live).limit(1)).mappings().first()
            if row is not None:
                found[row["internal_record_id"]] = dict(row)
        if len(found) > 1:
            raise WriteRefused(Code.FARMER_MISMATCH, "farm_id and national_id matched different farmers")
        return next(iter(found.values()), None)

    def _check_can_update(self, row: dict[str, Any], pula_id: str, *, by_national_id: bool = False) -> None:
        if str(row.get("import_source") or "").upper() == "ODK":
            raise Skipped("Existing farmer came from ODK; Pula update skipped.")
        if not self.settings.allow_updates:
            raise Skipped("Existing farmer matched; updates are disabled.")
        # The farm_id is the farmer's Mavuno ID (pula_id). Once stored it never changes here:
        # /update may only fill it in for a farmer who has none.
        stored = row.get("pula_id")
        if stored == pula_id or (by_national_id and not stored):
            return
        record = row.get("functional_record_id")
        if by_national_id:
            raise WriteRefused(Code.FARMER_MISMATCH,
                               f"national ID belongs to {record}, registered under farm_id {stored}; "
                               "a farm_id is never changed through an update")
        hint = "; to link it, use /mavuno/imports/update" if not stored else ""
        raise WriteRefused(Code.ID_DUPLICATE,
                           f"national ID is already registered to {record} under a different farm_id{hint}")

    def _household_of(self, connection: Connection, head_pula_id: str) -> str:
        farmers = self.tables["g2p_register_farmers"]
        rows = connection.execute(select(farmers.c.link_internal_record_id).where(
            farmers.c.pula_id == head_pula_id, farmers.c.record_status == "ACTIVE",
            farmers.c.is_household_head.is_(True))).all()
        if len(rows) != 1 or not rows[0][0]:
            raise HeadNotReady(head_pula_id)
        return str(rows[0][0])

    def _lock(self, connection: Connection, pula_id: str, fin: str | None) -> None:
        # Two workers must not both pass the checks that follow for the same person.
        for key in filter(None, (f"pula:{pula_id}", f"fin:{fin}" if fin else None)):
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})

    def write(self, *, message_id: str, payload: dict[str, Any], files: list[FileToStore]) -> Written:
        """One transaction: every row of the farmer is written, or none is."""
        farmer_id = record_id_for(message_id)
        pula_id = payload["pula_id"]
        sections: dict[str, list[dict[str, Any]]] = payload["sections"]
        identity = sections["farmer_identity"][0]
        fin = digits(identity.get("foundational_id")) or None
        actor = str(payload.get("actor") or self.settings.registry_actor)
        with self.engine.begin() as connection:
            self._lock(connection, pula_id, fin)
            farmers = self.tables["g2p_register_farmers"]
            done = connection.execute(select(farmers.c.functional_record_id,
                                             farmers.c.link_internal_record_id)
                                      .where(farmers.c.internal_record_id == farmer_id)).first()
            if done is not None:  # a retry after a lost commit
                return Written(farmer_id, done[0], done[1])
            existing = self._find_farmer(connection, pula_id, fin, identity.get("rid"))
            update_only = payload.get("mode") == "update"
            if existing is not None:
                self._check_can_update(existing, pula_id, by_national_id=update_only)
                rows = _Rows(self, connection, self._store_files(connection, files, actor), actor)
                return self._update(connection, rows, existing, payload)
            if update_only:
                raise WriteRefused(Code.FARMER_NOT_FOUND,
                                   "No matching farmer found by farm_id or national_id.")
            household_id = None
            if payload.get("head_pula_id"):
                household_id = self._household_of(connection, str(payload["head_pula_id"]))
            rows = _Rows(self, connection, self._store_files(connection, files, actor), actor)
            return self._create(rows, farmer_id, household_id, sections)

    def _create(self, rows: "_Rows", farmer_id: str, household_id: str | None,
                sections: dict[str, list[dict[str, Any]]]) -> Written:
        if sections.get("household_information"):
            household = {**sections["household_information"][0],
                         "functional_record_id": self.ids.allocate("household")}
            household_id = rows.add("households", household, None)
            for member in sections.get("hh_members", []):
                rows.add("household_members", member, household_id)
        lands = sections.get("farmer_lands", [])
        phones = sections.get("farmer_phones", [])
        farmer = merged_farmer(sections)
        functional_id = self.ids.allocate("farmer")
        farmer.update(land_rollup(lands), functional_record_id=functional_id, is_farmer=True,
                      authentication_expiry_notified=False)
        if phones:
            farmer.update(phone_numbers=phone_list(phones), has_personal_phone=True)
        rows.add("farmers", farmer, household_id, farmer_id)
        for phone in phones:
            rows.add("farmer_phones", phone, farmer_id)
        for membership in sections.get("farmer_membership", []):
            if membership:
                rows.add("membership_details", membership, farmer_id)
        land_ids = {}
        for land in lands:
            row = dict(land)
            land_ref = row.pop("land_ref")
            row.pop("__woreda_id", None)
            land_ids[land_ref] = rows.add("lands", row, farmer_id)
        for section, name in CHILD_SECTIONS:
            for child in sections.get(section, []):
                row = dict(child)
                land_id = land_ids[row.pop("link_land_ref")]
                rows.add(name, row, land_id)
        return Written(farmer_id, functional_id, household_id)

    def _update(self, connection: Connection, rows: "_Rows", existing: dict[str, Any],
                payload: dict[str, Any]) -> Written:
        sections: dict[str, list[dict[str, Any]]] = payload["sections"]
        farmer_id = str(existing["internal_record_id"])
        household_id = existing.get("link_internal_record_id")
        land_ids = self._upsert_lands(rows, farmer_id, sections.get("farmer_lands", []))
        for phone in sections.get("farmer_phones", []):
            if phone.get("is_primary"):
                for other in rows.children("farmer_phones", farmer_id):
                    if other["phone_number"] != phone["phone_number"] and other.get("is_primary"):
                        rows.update("farmer_phones", other, {"is_primary": False}, allow_false=True)
            match = next((row for row in rows.children("farmer_phones", farmer_id)
                          if row["phone_number"] == phone["phone_number"]), None)
            if match:
                rows.update("farmer_phones", match, phone, allow_false=True)
            else:
                rows.add("farmer_phones", phone, farmer_id)
        for membership in sections.get("farmer_membership", []):
            if membership:
                current = rows.children("membership_details", farmer_id)
                if current:
                    rows.update("membership_details", current[0], membership)
                else:
                    rows.add("membership_details", membership, farmer_id)
        for section, name in CHILD_SECTIONS:
            for child in sections.get(section, []):
                row = dict(child)
                land_id = land_ids[row.pop("link_land_ref")]
                key = {"crops": "commodity", "livestocks": "livestock_type"}.get(name)
                current = rows.children(name, land_id)
                match = next((item for item in current if key is None or item.get(key) == row.get(key)), None)
                if match:
                    rows.update(name, match, row)
                else:
                    rows.add(name, row, land_id)
        if household_id and sections.get("household_information"):
            self._update_household(rows, str(household_id), sections)
        changes = merged_farmer(sections)
        # What identifies the farmer's place in the register stays as it was.
        for key in ("import_source", "is_household_head"):
            changes.pop(key, None)
        self._refresh_farmer(rows, existing, changes)
        return Written(farmer_id, existing["functional_record_id"], household_id, "updated")

    def _refresh_farmer(self, rows: "_Rows", existing: dict[str, Any], changes: dict[str, Any]) -> None:
        farmer_id = str(existing["internal_record_id"])
        lands = rows.children("lands", farmer_id)
        phones = rows.children("farmer_phones", farmer_id)
        totals = land_rollup(lands)
        if phones:
            totals.update(phone_numbers=phone_list(phones), has_personal_phone=True)
        rows.update("farmers", existing, {**changes, **totals}, allow_false=True)

    def _upsert_lands(self, rows: "_Rows", farmer_id: str, lands: list[dict[str, Any]]) -> dict[str, str]:
        """land_ref -> land id. An existing land_id updates that land; it never duplicates it."""
        land_ids = {}
        for land in lands:
            row = dict(land)
            land_ref = row.pop("land_ref")
            row.pop("__woreda_id", None)
            current = rows.children("lands", farmer_id)
            match = next((item for item in current if row.get("land_id") and
                          item.get("land_id") == row["land_id"]), None)
            if match is None and not row.get("land_id"):
                # Without an id, the same land sent again is recognised by what it says.
                match = next((item for item in current if not item.get("land_id") and
                              item.get("land_ownership_type") == row.get("land_ownership_type") and
                              float(item.get("land_size") or 0) == float(row.get("land_size") or 0)), None)
            if match:
                rows.update("lands", match, row)
                land_ids[land_ref] = str(match["internal_record_id"])
            else:
                land_ids[land_ref] = rows.add("lands", row, farmer_id)
        return land_ids

    def _update_household(self, rows: "_Rows", household_id: str,
                          sections: dict[str, list[dict[str, Any]]]) -> None:
        """New members join the roster, known ones are updated, and the counts follow the roster."""
        def key(member: dict[str, Any]) -> tuple[str, str, str]:
            return tuple(str(member.get(field) or "").casefold()  # type: ignore[return-value]
                         for field in ("first_name", "middle_name", "last_name"))

        for member in sections.get("hh_members", []):
            match = next((row for row in rows.children("household_members", household_id)
                          if key(row) == key(member)), None)
            if match:
                rows.update("household_members", match, member)
            else:
                rows.add("household_members", member, household_id)
        roster = rows.children("household_members", household_id)
        table = self.tables["g2p_register_households"]
        current = rows.connection.execute(select(table).where(
            table.c.internal_record_id == household_id)).mappings().first()
        if current is not None:
            rows.update("households", dict(current), {
                **sections["household_information"][0], "size_of_group": len(roster),
                "number_of_male_members": sum(row.get("gender") == "MALE" for row in roster),
                "number_of_female_members": sum(row.get("gender") == "FEMALE" for row in roster)},
                allow_false=True)

    def write_lands(self, *, payload: dict[str, Any], files: list[FileToStore]) -> Written:
        """Lands of a registered farmer. Never creates one."""
        pula_id = payload["pula_id"]
        identity = payload.get("national_id") or {}
        fin = digits(identity.get("foundational_id")) or None
        actor = self.settings.registry_actor
        with self.engine.begin() as connection:
            self._lock(connection, pula_id, fin)
            existing = self._find_farmer(connection, pula_id, fin, identity.get("rid"))
            if existing is None:
                raise WriteRefused(Code.FARMER_NOT_FOUND,
                                   "No matching farmer found by farm_id or national_id.")
            self._check_can_update(existing, pula_id)
            lands = payload["sections"]["farmer_lands"]
            woreda = reference_woreda(existing.get("geo_code_hierarchy_json"))
            for land in lands:
                if woreda and land.get("__woreda_id") and land["__woreda_id"] != woreda:
                    raise WriteRefused(Code.LOCATION_UNMAPPED,
                                       f"land {land.get('land_id')}: the kebele does not belong to the "
                                       "farmer's registered woreda")
            rows = _Rows(self, connection, self._store_files(connection, files, actor), actor)
            self._upsert_lands(rows, str(existing["internal_record_id"]), lands)
            self._refresh_farmer(rows, existing, {})
            return Written(str(existing["internal_record_id"]), existing["functional_record_id"],
                           existing.get("link_internal_record_id"), "updated")

    def lands_with_certificates(self, pula_id: str, fin: str | None, land_ids: list[str]) -> set[str]:
        """Which of these land ids the registered farmer already holds a certificate for.

        As pula-import_api did, such a certificate is not downloaded again: a re-sent record
        often carries a link that has expired since, and the certificate is already held.
        """
        if not land_ids:
            return set()
        lands = self.tables["g2p_register_lands"]
        with self.engine.connect() as connection:
            try:
                farmer = self._find_farmer(connection, pula_id, fin, None)
            except WriteRefused:
                return set()  # the write itself refuses it, with the reason
            if farmer is None:
                return set()
            return set(connection.execute(select(lands.c.land_id).where(
                lands.c.link_internal_record_id == farmer["internal_record_id"],
                lands.c.land_id.in_(land_ids), lands.c.certificate_storage_id.is_not(None))).scalars())

    def head_is_registered(self, head_pula_id: str) -> bool:
        with self.engine.connect() as connection:
            try:
                self._household_of(connection, head_pula_id)
            except HeadNotReady:
                return False
        return True


def merged_farmer(sections: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    farmer: dict[str, Any] = {}
    for name in FARMER_SECTIONS:
        for row in sections.get(name, []):
            farmer.update(row)
    return farmer


def _has_value(value: Any) -> bool:
    return value not in (None, "", [], {})


class _Rows:
    """Rows of one transaction: every write also writes history."""

    def __init__(self, writer: RegistryWriter, connection: Connection, documents: dict[str, str],
                 actor: str) -> None:
        self.writer, self.connection, self.documents, self.actor = writer, connection, documents, actor
        self.moment = _now()

    def _resolved(self, row: dict[str, Any]) -> dict[str, Any]:
        return {key: self.documents[value["__media_ref"]]
                if isinstance(value, dict) and "__media_ref" in value else value
                for key, value in row.items()}

    def _history(self, name: str, full: dict[str, Any]) -> None:
        writer = self.writer
        section_id, primary = writer._section_of(self.connection, name)
        # As the registry does: a history row keeps the columns history has.
        columns = writer.tables[f"g2p_register_history_{name}"].columns.keys()
        history = {key: value for key, value in full.items() if key in columns}
        history.update(history_record_id=str(uuid.uuid4()), section_id=section_id,
                       tab_id=writer.settings.farmer_intake_form_id, change_request_source="PARTNER",
                       is_primary_section=primary, approved_by=self.actor, approved_at=self.moment,
                       created_by=self.actor, created_at=self.moment)
        writer._insert(self.connection, f"g2p_register_history_{name}", history)

    def add(self, name: str, row: dict[str, Any], link: str | None, record_id: str | None = None) -> str:
        full = derive(name, self._resolved(row))
        full.update(internal_record_id=record_id or str(uuid.uuid4()), link_internal_record_id=link,
                    created_by=self.actor, created_at=self.moment, last_approved_at=self.moment,
                    last_approved_by=self.actor, record_status="ACTIVE")
        self.writer._insert(self.connection, f"g2p_register_{name}", full)
        self._history(name, full)
        return str(full["internal_record_id"])

    def children(self, name: str, link: str) -> list[dict[str, Any]]:
        table = self.writer.tables[f"g2p_register_{name}"]
        return [dict(row) for row in self.connection.execute(
            select(table).where(table.c.link_internal_record_id == link, table.c.record_status == "ACTIVE")
            .order_by(table.c.created_at, table.c.internal_record_id)).mappings()]

    def update(self, name: str, current: dict[str, Any], incoming: dict[str, Any], *,
               allow_false: bool = False) -> bool:
        """Change only what differs. An empty value never clears a field."""
        table = self.writer.tables[f"g2p_register_{name}"]
        unknown = sorted(set(incoming) - set(table.columns.keys()))
        if unknown:
            raise SchemaMismatch(f"g2p_register_{name} has no column {unknown}")
        wanted = {key: value for key, value in self._resolved(incoming).items()
                  if _has_value(value) or (allow_false and value in (False, 0))}
        merged = derive(name, {**current, **wanted})
        changes = {key: value for key, value in merged.items()
                   if key in table.columns and not self._same(table, key, current.get(key), value)}
        if not changes:
            return False
        changes.update(last_approved_at=self.moment, last_approved_by=self.actor)
        for key, value in changes.items():
            if isinstance(value, str) and isinstance(table.columns[key].type, Date | DateTime):
                changes[key] = date.fromisoformat(value[:10])
        self.connection.execute(table.update().where(
            table.c.internal_record_id == current["internal_record_id"]).values(changes))
        self._history(name, {**merged, **changes})
        current.update(changes)
        return True

    @staticmethod
    def _same(table: Table, key: str, old: Any, new: Any) -> bool:
        kind = table.columns[key].type
        if old is None or new is None:
            return old is new
        if isinstance(kind, Numeric):
            return Decimal(str(old)) == Decimal(str(new))
        if isinstance(kind, Date | DateTime):
            return str(old)[:10] == str(new)[:10]
        return bool(old == new)
