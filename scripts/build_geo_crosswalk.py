#!/usr/bin/env python3
"""Kebele crosswalk from Pula's kebele list to the ETH-OAN pack.

Usage: build_geo_crosswalk.py <KebeleList.csv> <packs/ETH-OAN> <output.csv> [--local-legacy-ids]

Each kebele in the list has a legacy id; migration/id_map.csv gives its pack id,
and the pack's own tree gives the woreda, zone and region. Use openg2p-data at the
ref pinned in farmer-registry's docker/db-seed/Dockerfile.

--local-legacy-ids writes the legacy ids instead. It exists only because the local
stack still runs the legacy catalogue; never load that file anywhere else.
"""
import argparse
import csv
import json
from pathlib import Path

COLUMNS = ["pula_kebele_code", "kebele_name", "pula_woreda_code", "woreda_name", "pula_zone_code",
           "zone_name", "pula_region_code", "region_name", "mds_kebele_id", "mds_woreda_id", "mds_zone_id",
           "mds_region_id", "accepted_woreda_codes"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kebeles", type=Path)
    parser.add_argument("pack", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--local-legacy-ids", action="store_true")
    args = parser.parse_args()

    with (args.pack / "migration/id_map.csv").open(encoding="utf-8", newline="") as handle:
        id_map = list(csv.DictReader(handle))
    to_pack = {row["source_id"]: row["pack_id"] for row in id_map}
    to_legacy: dict[str, list[str]] = {}
    for row in id_map:
        to_legacy.setdefault(row["pack_id"], []).append(row["source_id"])
    units = {unit["level_value_id"]: unit
             for unit in json.loads((args.pack / "values.json").read_text(encoding="utf-8"))}

    def legacy(pack_id: str, level: str) -> str:
        return next((source for source in to_legacy.get(pack_id, []) if source.startswith(level)), pack_id)

    written, unmatched = {}, 0
    with args.kebeles.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code, region = (row.get("name") or "").strip(), (row.get("region") or "").strip()
            if not code.isdigit() or not region.startswith("ET"):
                continue
            kebele_id = to_pack.get(f"kebele-ET{code.zfill(12)}")
            if kebele_id is None:
                unmatched += 1
                continue
            kebele = units[kebele_id]
            woreda = units[kebele["parent_level_value_id"]]
            zone = units[woreda["parent_level_value_id"]]
            top = units[zone["parent_level_value_id"]]
            old_woredas = [source.removeprefix("woreda-") for source in to_legacy.get(woreda["level_value_id"], [])]
            accepted = dict.fromkeys([row["woreda"].strip(), woreda["level_value_id"], *old_woredas])
            ids = (kebele["level_value_id"], woreda["level_value_id"], zone["level_value_id"],
                   top["level_value_id"])
            if args.local_legacy_ids:
                ids = (f"kebele-ET{code.zfill(12)}", legacy(ids[1], "woreda-"), legacy(ids[2], "zone-"),
                       legacy(ids[3], "region-"))
            written[code] = {
                "pula_kebele_code": code, "kebele_name": kebele["display_name"],
                "pula_woreda_code": row["woreda"].strip(), "woreda_name": woreda["display_name"],
                "pula_zone_code": row["zone"].strip(), "zone_name": zone["display_name"],
                "pula_region_code": region, "region_name": top["display_name"],
                "mds_kebele_id": ids[0], "mds_woreda_id": ids[1], "mds_zone_id": ids[2], "mds_region_id": ids[3],
                "accepted_woreda_codes": "|".join(accepted),
            }
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(written.values(), key=lambda r: r["pula_kebele_code"]))
    print(f"written={len(written)} not_in_id_map={unmatched}")


if __name__ == "__main__":
    main()
