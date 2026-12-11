"""Pula JSON to OAN sections, as a file a reviewer can read beside the mapping sheet.

After an intended mapping change: UPDATE_GOLDEN=1 pytest tests/unit/test_golden.py
"""
import json
import os
from datetime import date
from pathlib import Path

from tests.fixtures.records import record
from tests.unit.test_mapping import crosswalk  # noqa: F401

from oan_pula.config import Settings
from oan_pula.contract.models import FarmerRecord
from oan_pula.mapping.farmer import map_record

GOLDEN = Path(__file__).parents[1] / "fixtures/golden_household.json"


def test_household_matches_the_reviewed_output(crosswalk):  # noqa: F811
    result = map_record(FarmerRecord.model_validate(record()), crosswalk, Settings(_env_file=None),
                        date(2026, 11, 4))
    actual = [{"pula_id": farmer.pula_id, "role": farmer.role, "payload": farmer.payload}
              for farmer in result.farmers]
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.write_text(json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert actual == json.loads(GOLDEN.read_text(encoding="utf-8"))
