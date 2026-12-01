"""The API's service layer against a real Postgres (CI integration job; skipped without DATABASE_URL + psql)."""
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from test_warehouse import DB, PsqlConnection, migrate_and_load, needs_pg, store  # noqa: E402,F401

pytestmark = needs_pg
YEAR = "FW25/26"
COURSES = [{"course": "SC/MATH 1013"}, {"course": "MATH 1014"}, {"course": "AP/ECON 1XXX", "credits": 3, "source": "transfer"},
           {"course": "SC/MATH 4949", "credits": 6, "status": "in_progress"}, {"course": "SC/MATH 2022", "status": "failed"}]


@pytest.fixture(scope="module")
def cache(store, tmp_path_factory):
    from app import service
    migrate_and_load(store, tmp_path_factory.mktemp("stg"))

    @contextmanager
    def connect():
        yield PsqlConnection(DB)
    return service.YearCache(connect, 900)


def test_reference_endpoints(cache):
    from app import service
    assert [p["pid"] for p in service.programs(cache, YEAR)] == ["P-DS"]
    streams = [g for g in service.options(cache, YEAR, "P-DS") if len(g["options"]) == 5]
    assert streams and streams[0]["options"][3]["label"] == "Optimization"
    with pytest.raises(service.NotFound):
        service.programs(cache, "FW99/00")
    with pytest.raises(service.NotFound):
        service.options(cache, YEAR, "nope")


def test_check_uses_status_and_transfer(cache):
    from app import service
    out = service.check(cache, YEAR, "P-DS", COURSES, ["Optimization"])
    by = {c["course"]: c for c in out["courses"]}
    assert by["AP/ECON 1XXX"]["source"] == "transfer" and by["AP/ECON 1XXX"]["status"] == "passed"
    assert by["SC/MATH 2022"]["status"] == "failed" and not by["SC/MATH 2022"]["counted_in"]
    assert "advisor_summary" in out and "result" not in out
    with pytest.raises(ValueError):
        service.check(cache, YEAR, "P-DS", [{"course": "not a course"}], [])


def test_concurrent_requests_do_not_mix_students(cache):
    from app import service
    got = {}

    def run(i):
        got[i] = service.check(cache, YEAR, "P-DS", COURSES[: i + 1], [])["courses_read"]
    threads = [threading.Thread(target=run, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got == {i: i + 1 for i in range(5)}


def test_parsed_transcript_is_not_echoed(cache):
    from app import service
    out = service.parse_transcript(cache, YEAR, "Name: Jane Student\nFW23 SC MATH 1013 3.00 A")
    assert "redacted" not in out and all("line" not in c for c in out["courses"])
