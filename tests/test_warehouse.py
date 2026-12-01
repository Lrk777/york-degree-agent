"""The warehouse round trip: pipeline store -> staging CSVs -> Postgres -> snapshot -> the same degree check.

The SQL tests need a Postgres and psql (DATABASE_URL); they run in CI's integration job and are skipped elsewhere.
"""
import csv
import io
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
import yaml

from ydn import reference, repository, webapi
from ydn.warehouse import build_tree, flatten_tree, stage

ROOT = Path(__file__).resolve().parents[1]
DB = os.environ.get("DATABASE_URL")
needs_pg = pytest.mark.skipif(not (DB and shutil.which("psql")), reason="needs DATABASE_URL and psql")
STUDENT = """FW24 SC MATH 1013 3.00 B
FW24 SC MATH 1014 3.00 B+
FW24 SC MATH 1025 3.00 A
FW24 SC MATH 2030 3.00 B
FW24 LE EECS 1012 3.00 A
FW24 AP HIST 1010 6.00 B
FW24 HH PSYC 1010 6.00 B
FW24 SC MATH 2022 3.00 F NCR
FW25 SC MATH 2022 3.00 C
Transfer credit
AP ECON 1XXX 3.00 TR
FW26 SC MATH 4949 6.00 IP"""


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from fixtures.store_builder import build
    path = tmp_path_factory.mktemp("store") / "store.db"
    build(path)
    return sqlite3.connect(path)


def test_tree_round_trip():
    from ydn.reqparse import parse_requirements
    tree = parse_requirements((ROOT / "tests/fixtures/real_ds_bsc_honours_fw25_26.html").read_text()).to_dict()
    nodes, courses = flatten_tree(tree)
    assert nodes[0]["parent_node_no"] is None and len(nodes) > 30 and courses
    assert build_tree(nodes, courses) == tree


def test_reference_lists_round_trip():
    lists = yaml.safe_load((ROOT / "rules/lists.yaml").read_text())["lists"]
    rows = [(n, lists[n]["kind"], k, v) for n, k, v in reference.to_rows(lists)]
    back = reference.from_rows(rows)
    for name, spec in lists.items():
        if spec["kind"] == "set":
            assert set(back[name]["items"]) == set(spec["items"])
        elif spec["kind"] == "mapping":
            assert back[name]["items"] == {str(k): str(v) for k, v in spec["items"].items()}
        else:
            assert {k: set(v) for k, v in back[name]["items"].items()} == {k: set(v) for k, v in spec["items"].items()}


def test_stage_writes_every_table(store, tmp_path):
    counts = stage(store, tmp_path, ROOT / "rules")
    assert counts["calendar_year"] == 2 and counts["program"] == 2 and counts["rule_list"] >= 8
    assert counts["rejected_courses_without_faculty"] == 0
    head = (tmp_path / "requirement.csv").read_text().splitlines()[0]
    assert head.startswith("year_code,kuali_pid,node_no,parent_node_no")


class PsqlConnection:
    """Just enough DB-API to run repository queries through psql (tests only; the API uses psycopg)."""

    def __init__(self, url):
        self.url = url

    def cursor(self):
        conn = self

        class Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                params = params or {}
                for k, v in params.items():
                    sql = sql.replace(f"%({k})s", "'" + str(v).replace("'", "''") + "'")
                out = subprocess.run(["psql", conn.url, "-X", "--csv", "-P", "null=\\N", "-c", sql], check=True, capture_output=True,
                                     text=True).stdout
                rows = list(csv.reader(io.StringIO(out)))[1:]
                self.rows = [tuple(None if v == "\\N" else _num(v) for v in r) for r in rows]

            def fetchall(self):
                return self.rows
        return Cur()


def _num(v):
    if v == "":
        return v
    for t in (int, float):
        try:
            return t(v)
        except ValueError:
            pass
    return {"t": True, "f": False}.get(v, v)


def migrate_and_load(store, where: Path):
    """Apply migrations and load the fixture store (idempotent: safe to call from several test modules)."""
    subprocess.run(["bash", str(ROOT / "db/migrate.sh")], check=True, env={**os.environ, "DATABASE_URL": DB})
    stage(store, where, ROOT / "rules")
    subprocess.run(["bash", str(ROOT / "db/load.sh"), str(where), "pytest"], check=True)


@needs_pg
def test_load_and_snapshot_give_the_same_degree_check(store, tmp_path):
    migrate_and_load(store, tmp_path / "stg")
    conn = PsqlConnection(DB)
    assert [y["year"] for y in repository.years(conn)] == ["FW24/25", "FW25/26"]
    rules = repository.rules_document(conn)
    docs = repository.year_documents(conn, "FW25/26")
    # The same check straight from the pipeline store (what the static site does)...
    from ydn.export import export_year
    export_year(store, "FW25/26", tmp_path / "static")
    static = {f: (tmp_path / "static" / f"{f}.json").read_text() for f in ("courses", "programs", "chunks")}
    rules_static = json.dumps({**yaml.safe_load((ROOT / "rules/buckets.yaml").read_text()),
                               "lists": yaml.safe_load((ROOT / "rules/lists.yaml").read_text())["lists"]}, default=str)
    webapi.load_year("FW25/26", static["courses"], static["programs"], rules_static, static["chunks"])
    a = json.loads(webapi.audit("P-DS", STUDENT))
    # ...and from the warehouse (what the API does)
    webapi.load_year("FW25/26", json.dumps(docs["courses"]), json.dumps(docs["programs"]), json.dumps(rules, default=str),
                     json.dumps(docs["chunks"]))
    b = json.loads(webapi.audit("P-DS", STUDENT))
    assert a["sections"] == b["sections"] and a["courses"] == b["courses"]
    assert a["degree_checks"] == b["degree_checks"] and any(c["id"] == "residency" for c in b["degree_checks"])
    assert docs["programs"]["P-DS"]["policy"]["substitutes"] == {"MATH 1300": [["SC/MATH 1505", "SC/MATH 1506"]]}
    assert any(c["source"] == "transfer" for c in b["courses"])
    # a course listed only in a newer calendar is pulled into the older year, labelled with its origin
    older = repository.year_documents(conn, "FW24/25")["courses"]["courses"]
    assert any(c.get("y") == "FW25/26" and c["c"].startswith("AP/HIST 3500") for c in older)
