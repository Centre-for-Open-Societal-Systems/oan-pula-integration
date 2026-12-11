"""The registry's side of the tests.

The tables come from tests/fixtures/registry_schema.sql, dumped from the real
registry models (scripts/dump_registry_schema.py), so a column the writer gets
wrong fails here.
"""
from itertools import count

import httpx
from sqlalchemy import Engine, text

FORM = "a1a4d25a-1cd4-4356-abac-8782382649"
FARMER = "a1a4d25a-1cd4-4356-abac-985a0b3c6bcd"
REGISTERS = {"Farmer": FARMER, "Household": "r-household", "HouseholdMember": "r-member",
             "FarmerPhone": "r-phone", "Land": "r-land", "Crop": "r-crop", "FarmInputs": "r-inputs",
             "Livestock": "r-livestock", "MembershipDetails": "r-membership"}


class FakeStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, mime: str) -> None:
        self.objects[key] = content


class FakeIds:
    def __init__(self) -> None:
        self.next = count(1)
        self.down = False

    def allocate(self, kind: str) -> str:
        from oan_pula.registry.id_service import PREFIXES, IdServiceError
        if self.down:
            raise IdServiceError("unavailable")
        return f"{PREFIXES[kind]}{next(self.next)}"


class RegistryDouble:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.store = FakeStore()
        self.ids = FakeIds()
        self.media: dict[str, httpx.Response] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        return self.media.get(request.url.path, httpx.Response(403))

    def rows(self, table: str, **where: str) -> list[dict]:
        clause = " AND ".join(f"{key} = :{key}" for key in where) or "TRUE"
        with self.engine.connect() as connection:
            result = connection.execute(text(f"SELECT * FROM {table} WHERE {clause}"), where)  # noqa: S608
            return [dict(row._mapping) for row in result]


def seed_metadata(connection) -> None:
    """Only what the writer reads: which form section holds each register."""
    columns = {table: connection.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_name = :t "
        "AND is_nullable = 'NO' AND column_default IS NULL"), {"t": table}).scalars().all()
        for table in ("g2p_register_definitions", "g2p_register_sections", "g2p_intake_form_ui_tabs",
                      "g2p_intake_form_ui_tab_sections")}

    def insert(table: str, values: dict) -> None:
        kinds = dict(connection.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = :t"),
            {"t": table}).all())
        defaults = {"boolean": False, "integer": 0, "double precision": 0, "numeric": 0, "jsonb": "{}",
                    "json": "{}"}
        row = {column: defaults.get(kinds[column], "x") for column in columns[table]}
        row.update(values)
        names = ", ".join(row)
        binds = ", ".join(f":{name}" for name in row)
        connection.execute(text(f"INSERT INTO {table} ({names}) VALUES ({binds})"), row)  # noqa: S608

    insert("g2p_intake_form_ui_tabs", {"tab_id": "tab-1", "form_id": FORM, "tab_order": 1})
    for order, (mnemonic, register_id) in enumerate(REGISTERS.items()):
        insert("g2p_register_definitions", {"register_id": register_id, "register_mnemonic": mnemonic})
        section = f"section-{mnemonic}"
        insert("g2p_register_sections", {"section_id": section, "register_id": FARMER,
                                         "section_register_id": register_id,
                                         "section_mnemonic": mnemonic})
        insert("g2p_intake_form_ui_tab_sections", {"tab_id": "tab-1", "section_id": section,
                                                   "tab_section_id": section, "section_order": order})
