"""What the registry derives for a row, done here because this service writes the rows.

Each function mirrors a named piece of farmer-extension's register_domain, so
check them after an upgrade: derived.py, record_names.py and services/derivations.py.
"""
import json
import re
from datetime import date
from decimal import Decimal
from typing import Any

from ..normalise.text import gregorian_to_ec

GEO_NAME_FIELDS = {"region": "region_name", "zone": "zone_name", "woreda": "woreda_name",
                   "kebele": "kebele_name"}
# Fields of search_text, per register table
SEARCH_FIELDS: dict[str, tuple[str, ...]] = {
    "farmers": ("functional_record_id", "foundational_id", "rid", "first_name", "middle_name", "last_name",
                "first_name_local", "middle_name_local", "last_name_local"),
    "households": ("functional_record_id", "household_head"),
    "household_members": ("first_name", "last_name", "foundational_id", "middle_name"),
    "farmer_phones": ("phone_number", "phone_type"),
    "lands": ("land_ownership_type", "land_size", "unit"),
    "crops": ("commodity", "season", "end_use"),
    "farm_inputs": ("water_source",),
    "livestocks": ("livestock_type", "breed", "head_count"),
    "membership_details": ("primary_cooperative_name", "cooperative_union_name", "farmer_cluster_role"),
}
CODE_PREFIXES = {"commodity": "CROP_", "season": "SEASON_", "livestock_type": "LSTK_", "breed": "BREED_"}
_CODE = re.compile(r"^[A-Z0-9_]+$")
_INPUTS = (("fertilizer_use", "fertilizer"), ("pesticide_use", "pesticide"),
           ("insecticide_use", "insecticide"), ("improved_seed_use", "improved seed"))
# Gregorian date fields with an Ethiopian twin, per register table
ETHIOPIC_DATES = {"farmers": ("birth_date", "birth_date_ec"),
                  "household_members": ("birth_date", "birth_date_ec"),
                  "crops": ("planted_date", "planted_date_ec")}


def joined(row: dict[str, Any], fields: tuple[str, ...]) -> str:
    values = (str(row.get(field)).strip() for field in fields if row.get(field) not in (None, ""))
    return " ".join(dict.fromkeys(value for value in values if value))


def _words(row: dict[str, Any], key: str) -> str:
    """A code as words ("CROP_FABA_BEAN" -> "Faba Bean"); any other text unchanged."""
    value = row.get(key)
    text = " ".join(str(value).split()) if value is not None else ""
    if not _CODE.match(text):
        return text
    prefix = CODE_PREFIXES.get(key, "")
    if prefix and text.startswith(prefix) and len(text) > len(prefix):
        text = text[len(prefix):]
    return " ".join(part.capitalize() for part in text.split("_") if part)


def _size(value: object) -> str:
    return format(Decimal(str(value)).normalize(), "f") if value not in (None, "") else ""


def record_name(table: str, row: dict[str, Any]) -> str:
    """farmer-extension record_names.py; households and members keep core's name."""
    def join(*parts: str, separator: str = " ") -> str:
        return separator.join(part for part in parts if part)

    if table in ("farmers", "household_members"):
        keys = ("first_name", "last_name") if table == "household_members" else (
            "first_name", "middle_name", "last_name")
        return join(*(str(row.get(key) or "") for key in keys))
    if table == "households":
        return join(str(row.get("household_head") or ""), str(row.get("functional_record_id") or ""))
    if table == "lands":
        size = join(_size(row.get("land_size")), _words(row, "unit"))
        return join(size, _words(row, "current_land_use"), separator=", ")
    if table == "crops":
        return join(_words(row, "commodity"), _words(row, "season"), separator=", ")
    if table == "livestocks":
        kind, breed = _words(row, "livestock_type"), _words(row, "breed")
        return f"{kind} ({breed})" if kind and breed else kind or breed
    if table == "farmer_phones":
        return join(_words(row, "phone_type"), str(row.get("phone_number") or ""))
    if table == "membership_details":
        named = str(row.get("primary_cooperative_name") or row.get("cooperative_union_name") or "")
        role = _words(row, "farmer_cluster_role")
        return named or (f"Farmer cluster, {role}" if role else "")
    used = [label for key, label in _INPUTS if row.get(key) is True]
    water = _words(row, "water_source")
    detail = join(*used, f"water: {water}" if water else "", separator=", ")
    return f"Farm inputs ({detail})" if detail else ""


def land_rollup(lands: list[dict[str, Any]]) -> dict[str, Any]:
    owned = rented = shared = total = 0.0
    kinds: set[str] = set()
    for land in lands:
        area, kind = float(land.get("land_size") or 0), land.get("land_ownership_type")
        total += area
        if kind == "OWNER":
            owned += area
        elif kind == "TENANT":
            rented += area
        else:
            shared += area
        if kind:
            kinds.add(kind)
    ownership = None
    if len(kinds) == 1 and next(iter(kinds)) in ("OWNER", "TENANT"):
        ownership = next(iter(kinds))
    elif kinds:
        ownership = "HYBRID"
    return {"total_land_area": round(total, 6), "total_land_owned_area": round(owned, 6),
            "total_land_rent_area": round(rented, 6), "total_land_crop_sharing_area": round(shared, 6),
            "land_ownership": ownership}


def geo_names(hierarchy_json: str | None) -> dict[str, str | None]:
    names: dict[str, str | None] = dict.fromkeys(GEO_NAME_FIELDS.values())
    for level in (json.loads(hierarchy_json) if hierarchy_json else {}).get("hierarchy", []):
        field = GEO_NAME_FIELDS.get(str(level.get("level_mnemonic")).lower())
        if field:
            names[field] = level.get("level_value_mnemonic")
    return names


def reference_woreda(hierarchy_json: str | None) -> str | None:
    """The woreda id a farmer's location is under."""
    for level in (json.loads(hierarchy_json) if hierarchy_json else {}).get("hierarchy", []):
        if str(level.get("level_mnemonic")).lower() == "woreda":
            return str(level.get("level_value_id"))
    return None


def phone_list(phones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(phones, key=lambda phone: not phone.get("is_primary"))
    return [{"type": str(phone.get("phone_type") or "other").lower(),
             "number": f"+251{phone['phone_number']}", "is_primary": index == 0}
            for index, phone in enumerate(ordered)]


def derive(table: str, row: dict[str, Any]) -> dict[str, Any]:
    """Fields every row of this table gets, from the row itself."""
    out = dict(row)
    pair = ETHIOPIC_DATES.get(table)
    if pair and out.get(pair[0]):
        out[pair[1]] = gregorian_to_ec(date.fromisoformat(str(out[pair[0]])[:10]))
    if table == "farmer_phones":
        out["phone_e164"] = f"+251{out['phone_number']}"
    if table == "lands":
        out["area_in_hectare"] = out.get("land_size")
        out["certificate_provided"] = bool(out.get("certificate_storage_id"))
    if table == "farmers":
        out.update(geo_names(out.get("geo_code_hierarchy_json")))
    out["record_name"] = record_name(table, out) or None
    out["search_text"] = " ".join(filter(None, (out.get("functional_record_id"), out["record_name"],
                                                joined(out, SEARCH_FIELDS[table])))) or None
    return out
