#!/usr/bin/env python3
"""data/eth_oan_codes.json: every valid code of the ETH-OAN pack, and its location ids.

Usage: build_code_lists.py <packs/ETH-OAN> <output.json> <openg2p-data ref>

The registry checks coded values on its own save path, which a direct write does
not pass through, so this service checks against the same lists.
"""
import json
import sys
from pathlib import Path


def main() -> None:
    pack, output, ref = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    lists = {}
    for path in sorted([*pack.glob("codelists/*.json"), *pack.glob("domains/*/*.json")]):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "attribute_id" in data:
            lists[data["attribute_id"]] = sorted(value["value_code"] for value in data["values"])
    output.write_text(json.dumps({"openg2p_data_ref": ref, "lists": lists}, indent=0, sort_keys=True) + "\n",
                      encoding="utf-8")
    print(f"lists={len(lists)}")


if __name__ == "__main__":
    main()
