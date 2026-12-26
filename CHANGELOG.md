# Changelog

## 2026-12-26 — first release

- NCES CIP 2020 x SOC 2018 crosswalk workbook (published 2020-04-30,
  SHA-256 `ba3d59a1...`), all eight worksheets verbatim, plus derived
  `pairs` / `programs` / `occupations` tables and the conservative
  `pairs_mutual` view.
- 34 build gates against the codex-audit-20261226 dated controls (all
  sheet row counts, 5,723 distinct real pairs, 1,948 CIP6 / 687 SOC /
  415 CIP4, 1,516 one-CIP-to-many, 476 one-SOC-to-many, exactly the four
  published forward-only pairs preserved), independent openpyxl
  cell-by-cell reconciliation, 10 pytest pre-promotion tests, local R
  (duckdb 1.5.5) read gate.
- Tested membership examples against registry pins: FY2026 LCA coverage
  549,513 / 553,859 rows (780 / 880 distinct codes) on dol-visas
  5b96f242; O*NET 31.1 coverage 825 / 1,016 rows (687 SOCs) on onet
  59b76cfb. Identical under mutual-only pairs; all 100 uncovered LCA
  codes and 191 uncovered O*NET rows enumerated in examples/results.json.
