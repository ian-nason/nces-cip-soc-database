#!/usr/bin/env python3
"""Publish data/nces_cip_soc.duckdb to Nason/nces-cip-soc-database (registry id: nces-cip-soc).

Uses datapond-build ``publish_release`` (git main): fail-closed build-provenance
gate (clean committed builder tree, publication stamps the executing tree's
commit), physical-inventory manifest, both-reader (Python + R) checks on the
exact file before upload, data + dictionary + release manifest in one commit,
card pinned to that immutable revision, every uploaded file content-verified at
the final revision. The release-manifest dataset id is exactly ``nces-cip-soc``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/inason/datapond-maintenance/datapond-build/src")
sys.path.insert(0, "/home/inason/datapond-scratch/run-20261226b-fable/cipsoc/datapond-build/src")
import datapond_build.publish as pub  # noqa: E402


def main() -> int:
    here = Path(__file__).resolve().parent
    spec = pub.load_card_spec(here / "card.yaml")
    source_manifest = json.loads((here / "evidence" / "source-manifest.json").read_text())
    build_receipt = json.loads((here / "data" / "build-receipt.json").read_text())
    result = pub.publish_release(
        here / "data" / "nces_cip_soc.duckdb", spec,
        dictionary_path=here / "DICTIONARY.md",
        dataset_id="nces-cip-soc",
        sources=source_manifest,
        coverage=source_manifest["coverage"],
        build=build_receipt,
        changelog_path=here / "CHANGELOG.md",
        manifest_out=here / "data" / "release-manifest.json",
        rscript="/home/inason/miniconda3/envs/datapond-r/bin/Rscript",
        builder_dir=here,
    )
    print(f"verified revision: {result.revision}")
    print(f"data revision:     {result.data_revision}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
