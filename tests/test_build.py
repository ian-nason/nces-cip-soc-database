"""Pre-promotion pytest suite for nces-cip-soc.

Runs against the built artifact (data/nces_cip_soc.duckdb), independently of
the build process: row-count, uniqueness, sentinel and one-sidedness gates,
plus the committed example results against their dated controls
(codex-audit-20261226 joins.json).
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

HERE = Path(__file__).resolve().parents[1]
DB = HERE / "data" / "nces_cip_soc.duckdb"

CIP_SENTINEL = "99.9999"
SOC_SENTINEL = "99-9999"

CONTROL_ROWS = {
    "file_guide": 7, "cip_soc": 6097, "soc_cip": 6093, "new_cip": 1076,
    "new_soc": 415, "added_matches": 1007, "unmatched_cip": 194,
    "unmatched_soc": 180, "pairs": 5723, "programs": 1948, "occupations": 687,
    "sources": 2,
}
FORWARD_ONLY = [
    ("03.0204", "11-9199"), ("03.0204", "19-3011"),
    ("03.0204", "19-4061"), ("03.0204", "25-1063"),
]


@pytest.fixture(scope="module")
def con():
    assert DB.is_file(), f"build the database first: {DB}"
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_row_counts(con):
    for table, n in CONTROL_ROWS.items():
        assert one(con, f'SELECT COUNT(*) FROM "{table}"') == n, table


def test_metadata_counts_match_physical(con):
    rows = con.execute("SELECT table_name, row_count FROM _metadata ORDER BY 1").fetchall()
    assert {t for t, _ in rows} == set(CONTROL_ROWS)
    for t, rc in rows:
        assert rc == one(con, f'SELECT COUNT(*) FROM "{t}"'), t


def test_codes_are_text(con):
    for table, col in (("cip_soc", "cip2020_code"), ("cip_soc", "soc2018_code"),
                       ("pairs", "cip2020_code"), ("pairs", "soc2018_code"),
                       ("programs", "cip6"), ("occupations", "soc")):
        typ = con.execute(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = ? AND column_name = ?", [table, col]).fetchone()[0]
        assert typ == "VARCHAR", (table, col, typ)


def test_pairs_unique_and_sentinel_free(con):
    assert one(con, "SELECT COUNT(*) - COUNT(DISTINCT cip2020_code || '|' || soc2018_code) "
                    "FROM pairs") == 0
    assert one(con, f"SELECT COUNT(*) FROM pairs WHERE cip2020_code = '{CIP_SENTINEL}' "
                    f"OR soc2018_code = '{SOC_SENTINEL}' OR cip2020_title = 'NO MATCH' "
                    f"OR soc2018_title = 'NO MATCH'") == 0
    assert one(con, f"SELECT COUNT(*) FROM programs WHERE cip6 = '{CIP_SENTINEL}'") == 0
    assert one(con, f"SELECT COUNT(*) FROM occupations WHERE soc = '{SOC_SENTINEL}'") == 0


def test_sentinels_only_in_verbatim_tables(con):
    assert one(con, f"SELECT COUNT(*) FROM unmatched_cip WHERE soc2018_code != '{SOC_SENTINEL}'") == 0
    assert one(con, f"SELECT COUNT(*) FROM unmatched_soc WHERE cip2020_code != '{CIP_SENTINEL}'") == 0
    # the forward listing embeds both unmatched sets, verbatim
    assert one(con, f"SELECT COUNT(*) FROM cip_soc WHERE soc2018_code = '{SOC_SENTINEL}'") == 194
    assert one(con, f"SELECT COUNT(*) FROM cip_soc WHERE cip2020_code = '{CIP_SENTINEL}'") == 180


def test_one_sidedness_preserved(con):
    got = con.execute("SELECT cip2020_code, soc2018_code FROM pairs "
                      "WHERE NOT in_reverse ORDER BY 1, 2").fetchall()
    assert got == FORWARD_ONLY
    assert one(con, "SELECT COUNT(*) FROM pairs_mutual") == 5723 - 4
    # the reverse listing introduces no pair of its own
    assert one(con, f"""SELECT COUNT(*) FROM (
        SELECT cip2020_code, soc2018_code FROM soc_cip
        WHERE cip2020_code != '{CIP_SENTINEL}' AND soc2018_code != '{SOC_SENTINEL}'
        EXCEPT SELECT cip2020_code, soc2018_code FROM pairs)""") == 0


def test_cardinality_controls(con):
    assert one(con, "SELECT COUNT(DISTINCT cip2020_code) FROM pairs") == 1948
    assert one(con, "SELECT COUNT(DISTINCT soc2018_code) FROM pairs") == 687
    assert one(con, "SELECT COUNT(DISTINCT substr(cip2020_code,1,5)) FROM pairs") == 415
    assert one(con, "SELECT COUNT(*) FROM (SELECT cip2020_code FROM pairs "
                    "GROUP BY 1 HAVING COUNT(*) > 1)") == 1516
    assert one(con, "SELECT COUNT(*) FROM (SELECT soc2018_code FROM pairs "
                    "GROUP BY 1 HAVING COUNT(*) > 1)") == 476


def test_added_matches_subset_of_pairs(con):
    assert one(con, """SELECT COUNT(*) FROM (
        SELECT cip2020_code, soc2018_code FROM added_matches
        EXCEPT SELECT cip2020_code, soc2018_code FROM pairs)""") == 0
    assert one(con, "SELECT COUNT(*) FROM pairs WHERE in_added_matches") == 1007


def test_sources_identity(con):
    lock = json.loads((HERE / "locks" / "source-lock.json").read_text())
    row = con.execute("SELECT url, sha256, bytes FROM sources "
                      "WHERE file = 'CIP2020_SOC2018_Crosswalk.xlsx'").fetchone()
    e = lock["files"][0]
    assert row == (e["url"], e["sha256"], e["bytes"])


def test_example_results_match_dated_controls():
    r = json.loads((HERE / "examples" / "results.json").read_text())
    assert r["controls_matched"] is True
    lca = r["lca_membership"]["all_pairs"]
    assert (lca["fy2026_lca_rows"], lca["rows_covered"],
            lca["codes_covered"], lca["distinct_soc_codes"]) == (553859, 549513, 780, 880)
    onet = r["onet_membership"]["all_pairs"]
    assert (onet["occupation_rows"], onet["rows_covered"],
            onet["distinct_soc_covered"]) == (1016, 825, 687)
    # coverage accounting closes exactly
    assert lca["fy2026_lca_rows"] - lca["rows_covered"] == r["lca_membership"]["unmatched_row_total"]
    assert lca["distinct_soc_codes"] - lca["codes_covered"] == r["lca_membership"]["unmatched_code_count"]
