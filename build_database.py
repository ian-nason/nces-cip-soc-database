#!/usr/bin/env python3
"""Build nces_cip_soc.duckdb — NCES CIP 2020 x SOC 2018 crosswalk (registry id ``nces-cip-soc``).

Product: the National Center for Education Statistics CIP 2020 to SOC 2018
crosswalk workbook, all eight worksheets, preserved verbatim at their native
grain, plus three derived relations (``pairs``, ``programs``, ``occupations``)
and a conservative ``pairs_mutual`` view.

The Classification of Instructional Programs (CIP 2020, NCES) describes
academic programs; the Standard Occupational Classification (SOC 2018,
BLS/OMB) describes jobs. The workbook publishes two directional listings that
are NOT symmetric: the SOC-to-CIP sheet omits exactly four pairs present in
the CIP-to-SOC sheet (CIP 03.0204 with SOC 11-9199, 19-3011, 19-4061,
25-1063). That one-sidedness is preserved — the ``pairs`` table carries
per-direction evidence flags and ``pairs_mutual`` keeps only pairs attested
in both directions. Unmatched programs/occupations use the workbook's
sentinel codes (CIP ``99.9999`` / SOC ``99-9999``, both titled ``NO MATCH``);
a sentinel is never turned into a real program or occupation and never enters
the derived pair/roll-up tables.

Loading rules:
* the raw workbook is verified (sha256 + bytes) against locks/source-lock.json
  before it is read — fail closed;
* primary parser: tools/xlsx_stream.py (stdlib streaming reader; stored text
  verbatim, codes stay TEXT with leading zeros);
* independent second parser (openpyxl, read_only) reconciles every sheet
  cell-by-cell — fail closed on any difference;
* every table carries ``source_row`` (the workbook row number, header = 1).

All acceptance counts below are dated controls from codex-audit-20261226
(joins.json key ``cip``). The workbook is hash-locked to the exact edition the
audit tested (Last-Modified 2020-04-30), so equality is required; a future
edition must update the lock deliberately and re-derive the controls, never
force-match them.

Usage: python3 -P build_database.py [--raw-dir DIR] [--db PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))

# datapond-build from git main; the release of 2026-12-26 built from a clean clone at
# 5ea2387 (0.1.9). Fall back to the shared maintenance checkout when the run-scratch
# clone is gone (sys.path tolerates missing entries).
DATAPOND_BUILD_SRC = "/home/inason/datapond-scratch/run-20261226b-fable/cipsoc/datapond-build/src"
sys.path.insert(0, "/home/inason/datapond-maintenance/datapond-build/src")
sys.path.insert(0, DATAPOND_BUILD_SRC)

from xlsx_stream import iter_sheet, list_sheets  # noqa: E402
from datapond_build import connect, ensure_metadata, build_columns_table, export_dictionary  # noqa: E402
from datapond_build.checks import Checker  # noqa: E402
from datapond_build.publish import detect_build_provenance  # noqa: E402

DEFAULT_RAW = "/home/inason/datapond-scratch/run-20261226b-fable/cipsoc/raw"
WORKBOOK = "CIP2020_SOC2018_Crosswalk.xlsx"
SOURCE_URL = "https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx"
METHOD_URL = "https://nces.ed.gov/ipeds/cipcode/FAQ.aspx?y=56"

CIP_SENTINEL = "99.9999"
SOC_SENTINEL = "99-9999"
SENTINEL_TITLE = "NO MATCH"

# (sheet name, table name, orientation) — orientation 'cip' = CIP-first columns,
# 'soc' = SOC-first columns, 'guide' = the two-column file guide.
SHEETS = [
    ("File Guide", "file_guide", "guide"),
    ("CIP-SOC", "cip_soc", "cip"),
    ("SOC-CIP", "soc_cip", "soc"),
    ("New CIP", "new_cip", "cip"),
    ("New SOC", "new_soc", "soc"),
    ("Added Matches", "added_matches", "cip"),
    ("Unmatched CIP Codes", "unmatched_cip", "cip"),
    ("Unmatched SOC Codes", "unmatched_soc", "soc"),
]

HEADERS = {
    "guide": ["File Name", "Description"],
    "cip": ["CIP2020Code", "CIP2020Title", "SOC2018Code", "SOC2018Title"],
    "soc": ["SOC2018Code", "SOC2018Title", "CIP2020Code", "CIP2020Title"],
}

COLS = {
    "guide": ["sheet_name", "description"],
    "cip": ["cip2020_code", "cip2020_title", "soc2018_code", "soc2018_title"],
    "soc": ["soc2018_code", "soc2018_title", "cip2020_code", "cip2020_title"],
}

# Dated controls — codex-audit-20261226 joins.json, key "cip".
CONTROL_ROWS = {
    "file_guide": 7, "cip_soc": 6097, "soc_cip": 6093, "new_cip": 1076,
    "new_soc": 415, "added_matches": 1007, "unmatched_cip": 194, "unmatched_soc": 180,
}
CONTROL_PAIRS = 5723
CONTROL_CIP6 = 1948
CONTROL_SOC = 687
CONTROL_CIP4 = 415
CONTROL_ONE_CIP_TO_MANY = 1516
CONTROL_ONE_SOC_TO_MANY = 476
CONTROL_FORWARD_ONLY = [
    ("03.0204", "11-9199"), ("03.0204", "19-3011"),
    ("03.0204", "19-4061"), ("03.0204", "25-1063"),
]


def verify_lock(raw_dir: Path, ck: Checker) -> dict:
    lock = json.loads((HERE / "locks" / "source-lock.json").read_text())
    entry = lock["files"][0]
    path = raw_dir / entry["file"]
    ck.check("workbook present", path.is_file(), str(path))
    data = path.read_bytes()
    ck.check("workbook bytes match lock", len(data) == entry["bytes"],
             f"{len(data)} vs lock {entry['bytes']}")
    digest = hashlib.sha256(data).hexdigest()
    ck.check("workbook sha256 matches lock", digest == entry["sha256"], digest)
    if ck.failures:
        ck.report()
        sys.exit("source lock verification failed — refusing to parse")
    return lock


def read_sheets(path: Path, ck: Checker) -> dict[str, list[list[str]]]:
    names = list_sheets(str(path))
    ck.check("workbook has exactly the eight expected worksheets",
             names == [s for s, _, _ in SHEETS], repr(names))
    out: dict[str, list[list[str]]] = {}
    for sheet, table, orient in SHEETS:
        rows = list(iter_sheet(str(path), sheet))
        hdr = rows[0][1]
        ck.check(f"{sheet}: header", hdr == HEADERS[orient], repr(hdr))
        body = []
        for ri, vals in rows[1:]:
            width = len(HEADERS[orient])
            ck.check(f"{sheet}: row {ri} width", len(vals) == width, repr(vals)) \
                if len(vals) != width else None
            ck.check(f"{sheet}: row {ri} fully populated",
                     all(v is not None and v != "" for v in vals), repr(vals)) \
                if not all(v is not None and v != "" for v in vals) else None
            body.append([ri] + list(vals))
        out[table] = body
    return out


def reconcile_openpyxl(path: Path, parsed: dict[str, list[list[str]]], ck: Checker) -> None:
    """Independent second parser: cell-by-cell equality on every sheet."""
    import openpyxl
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    for sheet, table, orient in SHEETS:
        ws = wb[sheet]
        rows = [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]
        body = rows[1:]
        mine = parsed[table]
        ck.check(f"reconcile {sheet}: row count", len(body) == len(mine),
                 f"openpyxl {len(body)} vs xlsx_stream {len(mine)}")
        mismatches = 0
        for a, b in zip(body, mine):
            if [x.strip() for x in a] != [str(x).strip() for x in b[1:]]:
                mismatches += 1
        ck.check(f"reconcile {sheet}: cell-by-cell", mismatches == 0, f"{mismatches} rows differ")
    wb.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=DEFAULT_RAW)
    ap.add_argument("--db", default=str(HERE / "data" / "nces_cip_soc.duckdb"))
    args = ap.parse_args()
    raw_dir = Path(args.raw_dir)

    ck = Checker("nces-cip-soc build gates")
    lock = verify_lock(raw_dir, ck)
    path = raw_dir / WORKBOOK

    parsed = read_sheets(path, ck)
    reconcile_openpyxl(path, parsed, ck)

    (HERE / "data").mkdir(exist_ok=True)
    con = connect(args.db, fresh=True, memory_limit="2GB", threads=2)

    for sheet, table, orient in SHEETS:
        cols = COLS[orient]
        decl = ", ".join(f'"{c}" VARCHAR' for c in cols)
        con.execute(f'CREATE TABLE "{table}" (source_row INTEGER, {decl})')
        con.executemany(
            f'INSERT INTO "{table}" VALUES ({", ".join("?" for _ in range(len(cols) + 1))})',
            parsed[table])
        ck.query(con, f"{table}: rows == {CONTROL_ROWS[table]} (dated control)",
                 f'SELECT COUNT(*) FROM "{table}"', lambda n, t=table: n == CONTROL_ROWS[t])

    # --- sentinel discipline (verbatim tables) -----------------------------
    ck.query(con, "code 99.9999 always titled NO MATCH and vice versa (all sheets)",
             f"""SELECT COUNT(*) FROM (
                   SELECT cip2020_code c, cip2020_title t FROM cip_soc UNION ALL
                   SELECT cip2020_code, cip2020_title FROM soc_cip UNION ALL
                   SELECT cip2020_code, cip2020_title FROM new_cip UNION ALL
                   SELECT cip2020_code, cip2020_title FROM new_soc UNION ALL
                   SELECT cip2020_code, cip2020_title FROM added_matches UNION ALL
                   SELECT cip2020_code, cip2020_title FROM unmatched_cip UNION ALL
                   SELECT cip2020_code, cip2020_title FROM unmatched_soc UNION ALL
                   SELECT soc2018_code, soc2018_title FROM cip_soc UNION ALL
                   SELECT soc2018_code, soc2018_title FROM soc_cip UNION ALL
                   SELECT soc2018_code, soc2018_title FROM new_cip UNION ALL
                   SELECT soc2018_code, soc2018_title FROM new_soc UNION ALL
                   SELECT soc2018_code, soc2018_title FROM added_matches UNION ALL
                   SELECT soc2018_code, soc2018_title FROM unmatched_cip UNION ALL
                   SELECT soc2018_code, soc2018_title FROM unmatched_soc)
                 WHERE (c IN ('{CIP_SENTINEL}', '{SOC_SENTINEL}')) != (t = '{SENTINEL_TITLE}')""",
             lambda n: n == 0)
    ck.query(con, "unmatched_cip: every SOC cell is the sentinel",
             f"SELECT COUNT(*) FROM unmatched_cip WHERE soc2018_code != '{SOC_SENTINEL}'",
             lambda n: n == 0)
    ck.query(con, "unmatched_soc: every CIP cell is the sentinel",
             f"SELECT COUNT(*) FROM unmatched_soc WHERE cip2020_code != '{CIP_SENTINEL}'",
             lambda n: n == 0)
    ck.query(con, "unmatched_cip: 194 distinct real CIP codes, none sentinel",
             f"SELECT COUNT(DISTINCT cip2020_code) FROM unmatched_cip "
             f"WHERE cip2020_code != '{CIP_SENTINEL}'", lambda n: n == 194)
    ck.query(con, "unmatched_soc: 180 distinct real SOC codes, none sentinel",
             f"SELECT COUNT(DISTINCT soc2018_code) FROM unmatched_soc "
             f"WHERE soc2018_code != '{SOC_SENTINEL}'", lambda n: n == 180)

    # --- code formats (strict; sentinels share the shape) -------------------
    ck.query(con, "every CIP code matches NN.NNNN (text, leading zeros kept)",
             r"""SELECT COUNT(*) FROM (
                   SELECT cip2020_code c FROM cip_soc UNION ALL SELECT cip2020_code FROM soc_cip
                   UNION ALL SELECT cip2020_code FROM new_cip UNION ALL SELECT cip2020_code FROM new_soc
                   UNION ALL SELECT cip2020_code FROM added_matches
                   UNION ALL SELECT cip2020_code FROM unmatched_cip
                   UNION ALL SELECT cip2020_code FROM unmatched_soc)
                 WHERE NOT regexp_full_match(c, '[0-9]{2}\.[0-9]{4}')""", lambda n: n == 0)
    ck.query(con, "every SOC code matches NN-NNNN",
             r"""SELECT COUNT(*) FROM (
                   SELECT soc2018_code s FROM cip_soc UNION ALL SELECT soc2018_code FROM soc_cip
                   UNION ALL SELECT soc2018_code FROM new_cip UNION ALL SELECT soc2018_code FROM new_soc
                   UNION ALL SELECT soc2018_code FROM added_matches
                   UNION ALL SELECT soc2018_code FROM unmatched_cip
                   UNION ALL SELECT soc2018_code FROM unmatched_soc)
                 WHERE NOT regexp_full_match(s, '[0-9]{2}-[0-9]{4}')""", lambda n: n == 0)

    # --- uniqueness / duplicate keys ----------------------------------------
    ck.query(con, "cip_soc: no duplicate (cip, soc) rows",
             "SELECT COUNT(*) - COUNT(DISTINCT cip2020_code || '|' || soc2018_code) FROM cip_soc",
             lambda n: n == 0)
    ck.query(con, "soc_cip: no duplicate (soc, cip) rows",
             "SELECT COUNT(*) - COUNT(DISTINCT soc2018_code || '|' || cip2020_code) FROM soc_cip",
             lambda n: n == 0)
    ck.query(con, "one title per CIP code (across all sheets)",
             """SELECT COUNT(*) FROM (
                  SELECT c FROM (
                    SELECT cip2020_code c, cip2020_title t FROM cip_soc UNION
                    SELECT cip2020_code, cip2020_title FROM soc_cip UNION
                    SELECT cip2020_code, cip2020_title FROM new_cip UNION
                    SELECT cip2020_code, cip2020_title FROM new_soc UNION
                    SELECT cip2020_code, cip2020_title FROM added_matches UNION
                    SELECT cip2020_code, cip2020_title FROM unmatched_cip UNION
                    SELECT cip2020_code, cip2020_title FROM unmatched_soc)
                  GROUP BY c HAVING COUNT(DISTINCT t) > 1)""", lambda n: n == 0)
    ck.query(con, "one title per SOC code (across all sheets)",
             """SELECT COUNT(*) FROM (
                  SELECT s FROM (
                    SELECT soc2018_code s, soc2018_title t FROM cip_soc UNION
                    SELECT soc2018_code, soc2018_title FROM soc_cip UNION
                    SELECT soc2018_code, soc2018_title FROM new_cip UNION
                    SELECT soc2018_code, soc2018_title FROM new_soc UNION
                    SELECT soc2018_code, soc2018_title FROM added_matches UNION
                    SELECT soc2018_code, soc2018_title FROM unmatched_cip UNION
                    SELECT soc2018_code, soc2018_title FROM unmatched_soc)
                  GROUP BY s HAVING COUNT(DISTINCT t) > 1)""", lambda n: n == 0)

    # --- derived: distinct real pairs with per-direction evidence -----------
    con.execute(f"""
        CREATE TABLE pairs AS
        WITH fwd AS (
            SELECT cip2020_code, cip2020_title, soc2018_code, soc2018_title
            FROM cip_soc
            WHERE cip2020_code != '{CIP_SENTINEL}' AND soc2018_code != '{SOC_SENTINEL}'),
        rev AS (
            SELECT cip2020_code, soc2018_code FROM soc_cip
            WHERE cip2020_code != '{CIP_SENTINEL}' AND soc2018_code != '{SOC_SENTINEL}'),
        added AS (SELECT cip2020_code, soc2018_code FROM added_matches)
        SELECT f.cip2020_code, f.cip2020_title, f.soc2018_code, f.soc2018_title,
               TRUE AS in_forward,
               (r.cip2020_code IS NOT NULL) AS in_reverse,
               (a.cip2020_code IS NOT NULL) AS in_added_matches,
               (r.cip2020_code IS NOT NULL) AS is_mutual
        FROM fwd f
        LEFT JOIN rev r USING (cip2020_code, soc2018_code)
        LEFT JOIN added a USING (cip2020_code, soc2018_code)
        ORDER BY f.cip2020_code, f.soc2018_code""")

    ck.query(con, "reverse listing adds no real pair beyond the forward listing",
             f"""SELECT COUNT(*) FROM (
                   SELECT cip2020_code, soc2018_code FROM soc_cip
                   WHERE cip2020_code != '{CIP_SENTINEL}' AND soc2018_code != '{SOC_SENTINEL}'
                   EXCEPT SELECT cip2020_code, soc2018_code FROM pairs)""",
             lambda n: n == 0)
    ck.query(con, f"pairs: {CONTROL_PAIRS} distinct real pairs (dated control)",
             "SELECT COUNT(*) FROM pairs", lambda n: n == CONTROL_PAIRS)
    ck.query(con, "pairs: (cip, soc) unique",
             "SELECT COUNT(*) - COUNT(DISTINCT cip2020_code || '|' || soc2018_code) FROM pairs",
             lambda n: n == 0)
    ck.query(con, "pairs: no sentinel leaked",
             f"SELECT COUNT(*) FROM pairs WHERE cip2020_code = '{CIP_SENTINEL}' "
             f"OR soc2018_code = '{SOC_SENTINEL}' OR cip2020_title = '{SENTINEL_TITLE}' "
             f"OR soc2018_title = '{SENTINEL_TITLE}'", lambda n: n == 0)
    ck.query(con, f"pairs: {CONTROL_CIP6} six-digit CIPs (dated control)",
             "SELECT COUNT(DISTINCT cip2020_code) FROM pairs", lambda n: n == CONTROL_CIP6)
    ck.query(con, f"pairs: {CONTROL_SOC} SOCs (dated control)",
             "SELECT COUNT(DISTINCT soc2018_code) FROM pairs", lambda n: n == CONTROL_SOC)
    ck.query(con, f"pairs: {CONTROL_CIP4} four-digit CIP prefixes (dated control)",
             "SELECT COUNT(DISTINCT substr(cip2020_code, 1, 5)) FROM pairs",
             lambda n: n == CONTROL_CIP4)
    ck.query(con, f"pairs: {CONTROL_ONE_CIP_TO_MANY} CIPs map to >1 SOC (dated control)",
             "SELECT COUNT(*) FROM (SELECT cip2020_code FROM pairs GROUP BY 1 HAVING COUNT(*) > 1)",
             lambda n: n == CONTROL_ONE_CIP_TO_MANY)
    ck.query(con, f"pairs: {CONTROL_ONE_SOC_TO_MANY} SOCs map to >1 CIP (dated control)",
             "SELECT COUNT(*) FROM (SELECT soc2018_code FROM pairs GROUP BY 1 HAVING COUNT(*) > 1)",
             lambda n: n == CONTROL_ONE_SOC_TO_MANY)
    fwd_only = con.execute(
        "SELECT cip2020_code, soc2018_code FROM pairs WHERE NOT in_reverse ORDER BY 1, 2"
    ).fetchall()
    ck.check("exactly the four audited forward-only pairs (one-sidedness preserved)",
             fwd_only == CONTROL_FORWARD_ONLY, repr(fwd_only))
    ck.query(con, "pairs_mutual size = 5723 - 4",
             "SELECT COUNT(*) FROM pairs WHERE is_mutual", lambda n: n == CONTROL_PAIRS - 4)

    # --- derived roll-ups (real codes only; sentinels excluded by construction)
    con.execute("""
        CREATE TABLE programs AS
        SELECT cip2020_code AS cip6, ANY_VALUE(cip2020_title) AS cip2020_title,
               substr(cip2020_code, 1, 5) AS cip4,
               COUNT(*) AS n_soc, COUNT(*) FILTER (WHERE is_mutual) AS n_soc_mutual
        FROM pairs GROUP BY cip2020_code, substr(cip2020_code, 1, 5)
        ORDER BY cip2020_code""")
    con.execute("""
        CREATE TABLE occupations AS
        SELECT soc2018_code AS soc, ANY_VALUE(soc2018_title) AS soc2018_title,
               COUNT(*) AS n_cip, COUNT(*) FILTER (WHERE is_mutual) AS n_cip_mutual
        FROM pairs GROUP BY soc2018_code ORDER BY soc2018_code""")
    con.execute("CREATE VIEW pairs_mutual AS SELECT cip2020_code, cip2020_title, "
                "soc2018_code, soc2018_title, in_added_matches FROM pairs WHERE is_mutual")

    ck.query(con, "programs: one row per matched CIP6",
             "SELECT COUNT(*) FROM programs", lambda n: n == CONTROL_CIP6)
    ck.query(con, "occupations: one row per matched SOC",
             "SELECT COUNT(*) FROM occupations", lambda n: n == CONTROL_SOC)
    ck.query(con, "occupations: every SOC still attested in the mutual view",
             "SELECT COUNT(*) FROM occupations WHERE n_cip_mutual = 0", lambda n: n == 0)

    # --- sources table -------------------------------------------------------
    con.execute("CREATE TABLE sources (file VARCHAR, role VARCHAR, url VARCHAR, "
                "sha256 VARCHAR, bytes BIGINT, retrieved_utc VARCHAR, last_modified VARCHAR)")
    e = lock["files"][0]
    con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?)",
                [e["file"], "crosswalk workbook (all eight worksheets)", e["url"],
                 e["sha256"], e["bytes"], e["retrieved_utc"], e["last_modified"]])
    d = lock["documentation"][0]
    con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?)",
                [d["file"], d["role"], d["url"], d["sha256_this_fetch"], d["bytes"],
                 d["retrieved_utc"], None])

    descriptions = {
        "file_guide": "The workbook's own File Guide sheet: one row per worksheet with NCES's description, verbatim.",
        "cip_soc": "Forward directional listing (CIP-SOC sheet), verbatim: 2020 CIP code to 2018 SOC code in CIP order. Includes the sentinel rows (CIP 99.9999 = unmatched SOC entries; SOC 99-9999 = unmatched CIP entries). source_row is the workbook row (header = 1).",
        "soc_cip": "Reverse directional listing (SOC-CIP sheet), verbatim: 2018 SOC code to 2020 CIP code in SOC order. NOT the mirror of cip_soc: four forward pairs (CIP 03.0204 x SOC 11-9199/19-3011/19-4061/25-1063) are absent here, exactly as published.",
        "new_cip": "New CIP sheet, verbatim: CIP codes new in CIP 2020, crosswalked to SOC 2018 (37 rows carry the 99-9999 NO MATCH sentinel).",
        "new_soc": "New SOC sheet, verbatim: SOC codes new in SOC 2018, crosswalked to CIP 2020 (8 rows carry the 99.9999 NO MATCH sentinel).",
        "added_matches": "Added Matches sheet, verbatim: CIP-SOC matches added relative to the prior (CIP 2010 x SOC 2010) crosswalk. All 1,007 pairs also appear in cip_soc.",
        "unmatched_cip": "Unmatched CIP Codes sheet, verbatim: 194 CIP 2020 programs with no corresponding SOC occupation; the SOC columns hold the 99-9999 / NO MATCH sentinel. Never treat the sentinel as a real occupation.",
        "unmatched_soc": "Unmatched SOC Codes sheet, verbatim: 180 SOC 2018 occupations with no corresponding CIP program; the CIP columns hold the 99.9999 / NO MATCH sentinel. Never treat the sentinel as a real program.",
        "pairs": "Derived: the 5,723 distinct real (non-sentinel) CIP6 x SOC pairs of the forward listing with per-direction evidence flags (in_forward, in_reverse, in_added_matches, is_mutual). The four in_reverse = FALSE rows are the published one-sidedness, preserved.",
        "programs": "Derived roll-up: one row per matched six-digit CIP program (1,948) with its CIP4 prefix and matched-SOC counts (all pairs and mutual-only). Unmatched programs are NOT here; see unmatched_cip.",
        "occupations": "Derived roll-up: one row per matched SOC 2018 occupation (687) with matched-CIP counts (all pairs and mutual-only). Unmatched occupations are NOT here; see unmatched_soc.",
        "sources": "Exact source identity: the workbook (URL, sha256, bytes, retrieval time, Last-Modified) and the NCES method/FAQ page fetched alongside it.",
    }
    join_hints = {
        "cip2020_code": "six-digit 2020 CIP as text NN.NNNN; joins IPEDS completions (CIP6) and, via substr(cip2020_code,1,5), College Scorecard CIP4",
        "soc2018_code": "2018 SOC as text NN-NNNN; joins the six-digit parent of O*NET-SOC codes (left(onet_soc_code,7)) and DOL LCA/PERM soc_code after format validation",
        "cip6": "equals pairs.cip2020_code",
        "soc": "equals pairs.soc2018_code; named to match the membership examples",
        "cip4": "five-character four-digit CIP prefix (NN.NN) — a broader grouping, not a program",
    }
    ensure_metadata(con, descriptions=descriptions, source_url=SOURCE_URL,
                    license="Public domain (U.S. government work: NCES/BLS)")
    build_columns_table(con, join_hints=join_hints)
    export_dictionary(con, HERE / "DICTIONARY.md", intro=[
        f"Source: [NCES CIP 2020 - SOC 2018 crosswalk workbook]({SOURCE_URL}) "
        f"(method: [NCES CIP FAQ]({METHOD_URL})). Program and occupation titles are "
        "NCES/BLS titles taken verbatim from the workbook.",
        "Codes are TEXT and version-labeled (CIP **2020**, SOC **2018**). The two directional "
        "listings are not symmetric; `pairs` carries per-direction evidence and `pairs_mutual` "
        "is the conservative both-directions view. Sentinels (CIP `99.9999` / SOC `99-9999`, "
        "titled `NO MATCH`) mark unmatched codes and are never real programs or occupations.",
    ], style="registry")

    rc = ck.report()
    (HERE / "evidence").mkdir(exist_ok=True)
    (HERE / "evidence" / "validation.json").write_text(json.dumps({
        "controls_source": "codex-audit-20261226 joins.json key 'cip' (dated controls; "
                           "workbook hash-locked to the audited edition)",
        "sheet_rows": {t: CONTROL_ROWS[t] for t in CONTROL_ROWS},
        "pairs": CONTROL_PAIRS, "cip6": CONTROL_CIP6, "soc": CONTROL_SOC,
        "cip4": CONTROL_CIP4, "one_cip_to_many": CONTROL_ONE_CIP_TO_MANY,
        "one_soc_to_many": CONTROL_ONE_SOC_TO_MANY,
        "forward_only_pairs": [list(p) for p in CONTROL_FORWARD_ONLY],
        "mutual_pairs": CONTROL_PAIRS - 4,
        "gates": {"failures": ck.failures},
    }, indent=2, sort_keys=True) + "\n")

    # volatile construction receipt -> data/ (gitignored); merged at publish time
    dp_commit = subprocess.run(
        ["git", "-C", str(Path(DATAPOND_BUILD_SRC).parent), "rev-parse", "HEAD"],
        capture_output=True, text=True).stdout.strip()
    receipt = detect_build_provenance(
        "python3 -P build_database.py (sources: locked nces.ed.gov workbook, "
        "locks/source-lock.json)")
    receipt.pop("git_commit", None)  # publication stamps the executing tree's commit (0.1.9)
    receipt["datapond_build_commit"] = dp_commit
    (HERE / "data" / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")

    con.close()
    ck.exit_if_failed()
    print("BUILD OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
