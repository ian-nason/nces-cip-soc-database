#!/usr/bin/env python3
"""Tested membership examples for nces-cip-soc (registry id ``nces-cip-soc``).

Two coverage tests against registry-pinned datasets, on all pairs and then on
the conservative mutual pairs, with every exclusion reported:

1. **FY2026 LCA membership** — how many FY2026 H-1B/H-1B1/E-3 Labor Condition
   Application rows carry a SOC code whose six-digit parent is matched by the
   crosswalk. The filing measure is aggregated by ``soc_code`` FIRST, codes are
   format-validated (``[0-9]{2}-[0-9]{4}([.][0-9]{2})?``), then the six-digit
   parent is tested for membership in the matched-SOC set. This is a
   membership/coverage test only: one filing is never repeated per matched
   degree field, and no worker's degree is inferred.

2. **O*NET membership** — how many O*NET 31.1 ``occupation_data`` rows have a
   six-digit SOC parent matched by the crosswalk.

SOC-vintage caveat: the crosswalk's occupations are SOC **2018**. O*NET 31.1
uses the O*NET-SOC 2019 taxonomy (SOC 2018-based; detailed codes extend
``NN-NNNN`` with ``.NN`` suffixes, so the six-digit parent is the correct join
key). OFLC LCA ``soc_code`` values are employer/OFLC-entered and mix vintages
and extensions; audit the unmatched codes (reported below) before interpreting
coverage.

Usage: python examples/run_examples.py [--threads N] [--db PATH] [--out PATH]

All three databases are read from Hugging Face at fixed revisions; only duckdb is
required. The results are compared with results.json, or written to --out.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent

CROSSWALK_PIN = ("https://huggingface.co/datasets/Nason/nces-cip-soc-database/resolve/"
                 "c8c44963ca870cc0b3901ca16583137840b9f68f/nces_cip_soc.duckdb")
DOL_VISAS_PIN = ("https://huggingface.co/datasets/Nason/dol-visas-database/resolve/"
                 "5b96f242765dd923c4f82e9c407956fc6bc5e1ed/dol_visas.duckdb")
ONET_PIN = ("https://huggingface.co/datasets/Nason/onet-database/resolve/"
            "59b76cfb8d16bc75c8089097329fa7cd3c145b1c/onet.duckdb")

# Controls for these pinned revisions.
CONTROL_LCA = {"rows": 553859, "rows_matched": 549513, "codes_matched": 780, "codes": 880}
CONTROL_ONET = {"rows": 1016, "rows_matched": 825, "distinct_soc": 687}

LCA_SQL = ("with src as(select soc_code, count(*) n from base.lca where fiscal_year=2026 "
           "group by 1) select sum(n),sum(n) filter(where soc is not null),count(soc),count(*) "
           "from src left join {occ} on "
           "regexp_full_match(soc_code,'[0-9]{{2}}-[0-9]{{4}}([.][0-9]{{2}})?') "
           "and left(soc_code,7)=soc")

ONET_SQL = ("select count(*),count(soc),count(distinct soc) from base.occupation_data "
            "left join {occ} on left(onet_soc_code,7)=soc")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=CROSSWALK_PIN, help="local copy of the crosswalk database")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--out", help="write results here instead of comparing with results.json")
    args = ap.parse_args()

    con = duckdb.connect(config={"threads": args.threads} if args.threads else {})
    con.execute("INSTALL httpfs; LOAD httpfs")
    con.execute(f"ATTACH '{args.db}' AS crosswalk (READ_ONLY); USE crosswalk")
    con.execute("CREATE TEMP VIEW occupations_mutual AS "
                "SELECT soc, soc2018_title FROM occupations WHERE n_cip_mutual > 0")
    results: dict = {"crosswalk_db": CROSSWALK_PIN,
                     "controls": {"lca": CONTROL_LCA, "onet": CONTROL_ONET}}

    # --- Example 1: FY2026 LCA membership (dol-visas pin 5b96f242) ----------
    con.execute(f"ATTACH '{DOL_VISAS_PIN}' AS base (READ_ONLY)")
    lca: dict = {"attached": DOL_VISAS_PIN}
    for label, occ in (("all_pairs", "occupations"), ("mutual_pairs", "occupations_mutual")):
        sql = LCA_SQL.format(occ=occ)
        rows, rows_matched, codes_matched, codes = con.execute(sql).fetchone()
        lca[label] = {"sql": sql, "fy2026_lca_rows": rows, "rows_covered": rows_matched,
                      "distinct_soc_codes": codes, "codes_covered": codes_matched}
    # exclusions: every distinct FY2026 code left uncovered, with its filing count,
    # split by WHY (format-invalid vs valid-but-unmatched). Aggregated before the
    # join; never per-filing, never per-degree.
    excl = con.execute("""
        with src as (select soc_code, count(*) n from base.lca
                     where fiscal_year=2026 group by 1)
        select soc_code, n,
               regexp_full_match(soc_code,'[0-9]{2}-[0-9]{4}([.][0-9]{2})?') as format_valid
        from src
        where soc_code is null
           or not regexp_full_match(soc_code,'[0-9]{2}-[0-9]{4}([.][0-9]{2})?')
           or left(soc_code,7) not in (select soc from occupations)
        order by n desc, soc_code""").fetchall()
    lca["unmatched_codes"] = [
        {"soc_code": c, "fy2026_rows": n, "format_valid": bool(v) if v is not None else None}
        for c, n, v in excl]
    lca["unmatched_code_count"] = len(excl)
    lca["unmatched_row_total"] = sum(n for _, n, _ in excl)
    con.execute("DETACH base")

    # --- Example 2: O*NET membership (onet pin 59b76cfb) --------------------
    con.execute(f"ATTACH '{ONET_PIN}' AS base (READ_ONLY)")
    onet: dict = {"attached": ONET_PIN}
    for label, occ in (("all_pairs", "occupations"), ("mutual_pairs", "occupations_mutual")):
        sql = ONET_SQL.format(occ=occ)
        rows, rows_matched, distinct_soc = con.execute(sql).fetchone()
        onet[label] = {"sql": sql, "occupation_rows": rows, "rows_covered": rows_matched,
                       "distinct_soc_covered": distinct_soc}
    unmatched_onet = con.execute(
        "select onet_soc_code, title from base.occupation_data "
        "where left(onet_soc_code,7) not in (select soc from occupations) "
        "order by onet_soc_code").fetchall()
    onet["unmatched_rows"] = len(unmatched_onet)
    onet["unmatched_sample"] = [{"onet_soc_code": c, "title": t} for c, t in unmatched_onet[:25]]
    con.execute("DETACH base")
    con.close()

    results["lca_membership"] = lca
    results["onet_membership"] = onet

    ok = (
        lca["all_pairs"]["fy2026_lca_rows"] == CONTROL_LCA["rows"]
        and lca["all_pairs"]["rows_covered"] == CONTROL_LCA["rows_matched"]
        and lca["all_pairs"]["codes_covered"] == CONTROL_LCA["codes_matched"]
        and lca["all_pairs"]["distinct_soc_codes"] == CONTROL_LCA["codes"]
        and onet["all_pairs"]["occupation_rows"] == CONTROL_ONET["rows"]
        and onet["all_pairs"]["rows_covered"] == CONTROL_ONET["rows_matched"]
        and onet["all_pairs"]["distinct_soc_covered"] == CONTROL_ONET["distinct_soc"]
    )
    results["controls_matched"] = ok
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2) + "\n")
    else:
        same = results == json.loads((HERE / "results.json").read_text())
        print(f"results {'match' if same else 'DIFFER FROM'} results.json")
        ok = ok and same
    print(f"controls_matched={results['controls_matched']}")
    for name, ex in (("LCA", lca), ("O*NET", onet)):
        print(f"  {name} all_pairs: {ex['all_pairs']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
