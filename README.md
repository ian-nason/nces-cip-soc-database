# nces-cip-soc-database

Reproducible builder for **`nces-cip-soc`** — the NCES **CIP 2020 to SOC 2018
program-to-occupation crosswalk** as one DuckDB file.

- Published artifact: https://huggingface.co/datasets/Nason/nces-cip-soc-database
- Source: NCES IPEDS CIP 2020 resources —
  [crosswalk workbook](https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx)
  (published 2020-04-30) and [method FAQ](https://nces.ed.gov/ipeds/cipcode/FAQ.aspx?y=56).
  US government work (public domain); CIP titles are NCES titles, SOC titles are
  BLS/OMB titles, both verbatim from the workbook. Not endorsed by NCES or BLS.

## What it builds

All eight worksheets verbatim (`file_guide`, `cip_soc`, `soc_cip`, `new_cip`,
`new_soc`, `added_matches`, `unmatched_cip`, `unmatched_soc`; codes as TEXT,
version labels in column names, `source_row` kept), plus derived relations:

| Relation | Rows | Content |
|---|---:|---|
| `pairs` | 5,723 | distinct real CIP6 x SOC pairs, per-direction evidence flags |
| `pairs_mutual` (view) | 5,719 | conservative both-directions subset |
| `programs` | 1,948 | matched six-digit CIP roll-up (with CIP4 prefix) |
| `occupations` | 687 | matched SOC roll-up |

Invariants enforced at build time (fail closed) and again in `tests/`:

- workbook verified against `locks/source-lock.json` (SHA-256 + bytes) before parsing;
- independent second parser (openpyxl) reconciles every sheet cell-by-cell
  against the primary stdlib streaming parser (`tools/xlsx_stream.py`);
- sentinel discipline: CIP `99.9999` / SOC `99-9999` (`NO MATCH`) appear only in
  the verbatim sheets, never in `pairs` / `programs` / `occupations`;
- the published one-sidedness is preserved: exactly four forward-only pairs
  (CIP `03.0204` x SOC `11-9199`, `19-3011`, `19-4061`, `25-1063`), zero
  reverse-only pairs — never symmetrized;
- dated controls for this workbook edition: all sheet row counts, 5,723 pairs,
  1,948 CIP6, 687 SOC, 415 CIP4, 1,516 one-CIP-to-many, 476 one-SOC-to-many.

## Build and test

Dependencies are pinned in `pyproject.toml` and `uv.lock`, including the shared
[`datapond-build`](https://github.com/datapond-db/datapond-build) library.

```bash
uv sync --locked
# fetch the workbook into raw/; the build verifies it against locks/source-lock.json
curl -fL --create-dirs -o raw/CIP2020_SOC2018_Crosswalk.xlsx https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx
uv run python build_database.py              # writes data/nces_cip_soc.duckdb + DICTIONARY.md
uv run pytest -q                             # checks on the built database
uv run python examples/run_examples.py       # membership examples (reads Hugging Face)
uv run python tools/make_source_manifest.py
uv run python publish_to_hf.py               # needs HF_TOKEN
```

## Examples (tested, committed in `examples/results.json`)

1. **FY2026 LCA membership** against the pinned `dol-visas` registry attach
   (revision `5b96f242`): aggregate filings by `soc_code` first, validate
   `[0-9]{2}-[0-9]{4}([.][0-9]{2})?`, take the six-digit parent, test
   membership. Coverage **549,513 / 553,859 rows** and **780 / 880 distinct
   codes**; identical on mutual-only pairs; all 100 uncovered codes enumerated
   with filing counts. Coverage is membership only — one filing is never
   repeated per matched degree field and no worker's degree is inferred.
2. **O*NET membership** against the pinned `onet` dataset (revision
   `59b76cfb`): **825 / 1,016 occupation rows**, 687 distinct SOCs via the
   six-digit parent of `onet_soc_code`. O*NET-SOC 2019 extends SOC 2018; DOL
   filing codes mix vintages — audit unmatched codes before interpreting.

O*NET content itself stays in the licensed
[onet dataset](https://huggingface.co/datasets/Nason/onet-database); this
product carries only NCES/BLS material.

## Layout

- `build_database.py` — fail-closed build (34 gates)
- `tools/xlsx_stream.py` — stdlib streaming XLSX reader (primary parser)
- `locks/source-lock.json` — exact source identity (URL, SHA-256, bytes, headers)
- `tests/test_build.py` — pytest suite on the built artifact
- `examples/` — membership examples + committed results
- `evidence/` — source manifest, validation summary, publication receipts
- `card.yaml`, `publish_to_hf.py` — datapond-build exact-identity publication
