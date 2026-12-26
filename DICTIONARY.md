# Data Dictionary

Source: [NCES CIP 2020 - SOC 2018 crosswalk workbook](https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx) (method: [NCES CIP FAQ](https://nces.ed.gov/ipeds/cipcode/FAQ.aspx?y=56)). Program and occupation titles are NCES/BLS titles taken verbatim from the workbook.
Codes are TEXT and version-labeled (CIP **2020**, SOC **2018**). The two directional listings are not symmetric; `pairs` carries per-direction evidence and `pairs_mutual` is the conservative both-directions view. Sentinels (CIP `99.9999` / SOC `99-9999`, titled `NO MATCH`) mark unmatched codes and are never real programs or occupations.

## added_matches

Added Matches sheet, verbatim: CIP-SOC matches added relative to the prior (CIP 2010 x SOC 2010) crosswalk. All 1,007 pairs also appear in cip_soc.

Rows: 1,007

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| cip2020_code | VARCHAR | 0.0% | 01.0101 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | Accounting and Business/Management. |  |
| soc2018_code | VARCHAR | 0.0% | 11-1011 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Adult Basic Education, Adult Secondary Education, and English as a Second Lan... |  |

## cip_soc

Forward directional listing (CIP-SOC sheet), verbatim: 2020 CIP code to 2018 SOC code in CIP order. Includes the sentinel rows (CIP 99.9999 = unmatched SOC entries; SOC 99-9999 = unmatched CIP entries). source_row is the workbook row (header = 1).

Rows: 6,097

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| cip2020_code | VARCHAR | 0.0% | 01.0000 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | 3-D Modeling and Design Technology/Technician. |  |
| soc2018_code | VARCHAR | 0.0% | 11-1011 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Accountants and Auditors |  |

## file_guide

The workbook's own File Guide sheet: one row per worksheet with NCES's description, verbatim.

Rows: 7

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 2 |  |
| sheet_name | VARCHAR | 0.0% | Added Matches |  |
| description | VARCHAR | 0.0% | This file contains CIP Codes that do not have a corresponding SOC Code. |  |

## new_cip

New CIP sheet, verbatim: CIP codes new in CIP 2020, crosswalked to SOC 2018 (37 rows carry the 99-9999 NO MATCH sentinel).

Rows: 1,076

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| cip2020_code | VARCHAR | 0.0% | 01.0207 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | 3-D Modeling and Design Technology/Technician. |  |
| soc2018_code | VARCHAR | 0.0% | 11-1011 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Actors |  |

## new_soc

New SOC sheet, verbatim: SOC codes new in SOC 2018, crosswalked to CIP 2020 (8 rows carry the 99.9999 NO MATCH sentinel).

Rows: 415

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| soc2018_code | VARCHAR | 0.0% | 11-2032 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Acupuncturists |  |
| cip2020_code | VARCHAR | 0.0% | 01.0000 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | Accounting and Business/Management. |  |

## occupations

Derived roll-up: one row per matched SOC 2018 occupation (687) with matched-CIP counts (all pairs and mutual-only). Unmatched occupations are NOT here; see unmatched_soc.

Rows: 687

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| soc | VARCHAR | 0.0% | 11-1011 | equals pairs.soc2018_code; named to match the membership examples |
| soc2018_title | VARCHAR | 0.0% | Accountants and Auditors |  |
| n_cip | BIGINT | 0.0% | 1 |  |
| n_cip_mutual | BIGINT | 0.0% | 1 |  |

## pairs

Derived: the 5,723 distinct real (non-sentinel) CIP6 x SOC pairs of the forward listing with per-direction evidence flags (in_forward, in_reverse, in_added_matches, is_mutual). The four in_reverse = FALSE rows are the published one-sidedness, preserved.

Rows: 5,723

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cip2020_code | VARCHAR | 0.0% | 01.0000 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | 3-D Modeling and Design Technology/Technician. |  |
| soc2018_code | VARCHAR | 0.0% | 11-1011 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Accountants and Auditors |  |
| in_forward | BOOLEAN | 0.0% | true |  |
| in_reverse | BOOLEAN | 0.0% | false |  |
| in_added_matches | BOOLEAN | 0.0% | false |  |
| is_mutual | BOOLEAN | 0.0% | false |  |

## programs

Derived roll-up: one row per matched six-digit CIP program (1,948) with its CIP4 prefix and matched-SOC counts (all pairs and mutual-only). Unmatched programs are NOT here; see unmatched_cip.

Rows: 1,948

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| cip6 | VARCHAR | 0.0% | 01.0000 | equals pairs.cip2020_code |
| cip2020_title | VARCHAR | 0.0% | 3-D Modeling and Design Technology/Technician. |  |
| cip4 | VARCHAR | 0.0% | 01.00 | five-character four-digit CIP prefix (NN.NN) — a broader grouping, not a program |
| n_soc | BIGINT | 0.0% | 1 |  |
| n_soc_mutual | BIGINT | 0.0% | 0 |  |

## soc_cip

Reverse directional listing (SOC-CIP sheet), verbatim: 2018 SOC code to 2020 CIP code in SOC order. NOT the mirror of cip_soc: four forward pairs (CIP 03.0204 x SOC 11-9199/19-3011/19-4061/25-1063) are absent here, exactly as published.

Rows: 6,093

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| soc2018_code | VARCHAR | 0.0% | 11-1011 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Accountants and Auditors |  |
| cip2020_code | VARCHAR | 0.0% | 01.0000 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | 3-D Modeling and Design Technology/Technician. |  |

## sources

Exact source identity: the workbook (URL, sha256, bytes, retrieval time, Last-Modified) and the NCES method/FAQ page fetched alongside it.

Rows: 2

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| file | VARCHAR | 0.0% | CIP2020_SOC2018_Crosswalk.xlsx |  |
| role | VARCHAR | 0.0% | crosswalk workbook (all eight worksheets) |  |
| url | VARCHAR | 0.0% | https://nces.ed.gov/ipeds/cipcode/FAQ.aspx?y=56 |  |
| sha256 | VARCHAR | 0.0% | 1958078e92c90f4ac50d71c01c0c9df4fef93ba8590b7b2e2430743166077d48 |  |
| bytes | BIGINT | 0.0% | 428901 |  |
| retrieved_utc | VARCHAR | 0.0% | 2026-12-26T19:44:12+00:00 |  |
| last_modified | VARCHAR | 50.0% | Thu, 30 Apr 2020 18:08:23 GMT |  |

## unmatched_cip

Unmatched CIP Codes sheet, verbatim: 194 CIP 2020 programs with no corresponding SOC occupation; the SOC columns hold the 99-9999 / NO MATCH sentinel. Never treat the sentinel as a real occupation.

Rows: 194

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| cip2020_code | VARCHAR | 0.0% | 01.0508 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | Accent Reduction/Modification. |  |
| soc2018_code | VARCHAR | 0.0% | 99-9999 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | NO MATCH |  |

## unmatched_soc

Unmatched SOC Codes sheet, verbatim: 180 SOC 2018 occupations with no corresponding CIP program; the CIP columns hold the 99.9999 / NO MATCH sentinel. Never treat the sentinel as a real program.

Rows: 180

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| source_row | INTEGER | 0.0% | 10 |  |
| soc2018_code | VARCHAR | 0.0% | 13-1074 | 2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation |
| soc2018_title | VARCHAR | 0.0% | Adhesive Bonding Machine Operators and Tenders |  |
| cip2020_code | VARCHAR | 0.0% | 99.9999 | six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4 |
| cip2020_title | VARCHAR | 0.0% | NO MATCH |  |
