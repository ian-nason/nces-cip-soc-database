#!/usr/bin/env python3
"""Write evidence/source-manifest.json (source identities for the release manifest)."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def main() -> int:
    lock = json.loads((HERE / "locks" / "source-lock.json").read_text())
    manifest = {
        "edition": "NCES CIP 2020 - SOC 2018 crosswalk workbook, published 2020-04-30 "
                   "(Last-Modified 2020-04-30T18:08:23Z); all eight worksheets",
        "dataset_page": "https://nces.ed.gov/ipeds/cipcode/FAQ.aspx?y=56",
        "access_note": "Workbook served HTTP 200 to a plain client on 2026-12-26; size matched "
                       "Content-Length exactly; sha256 and bytes equal the codex-audit-20261226 "
                       "record byte for byte (no superseding edition observed: Last-Modified and "
                       "ETag unchanged since the audited fetch).",
        "lock": {
            "path": "locks/source-lock.json",
            "derived_from": lock["derived_from"],
            "file_count": lock["file_count"],
            "total_bytes": lock["total_bytes"],
        },
        "source_files": lock["files"],
        "documentation": lock["documentation"],
        "coverage": {"data_date_range": "CIP 2020 x SOC 2018 classifications "
                                        "(workbook published 2020-04-30)"},
    }
    out = HERE / "evidence" / "source-manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    main()
