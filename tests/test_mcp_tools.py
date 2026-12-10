"""The MCP tools on the real FW25/26 Data Science BSc Honours requirements, from local files (no network)."""
import json
from pathlib import Path

import pytest
import yaml

from ydn import mcp_tools as t
from ydn.reqparse import parse_requirements

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


@pytest.fixture
def data(tmp_path, catalog, monkeypatch):
    tree = parse_requirements((FIX / "real_ds_bsc_honours_fw25_26.html").read_text())
    courses = [{"c": f"{c.code.full} {c.credits:.2f}", "t": c.title, "cr": c.credits} for c in catalog.courses]
    (tmp_path / "fw25-26").mkdir()
    (tmp_path / "fw25-26/courses.json").write_text(json.dumps({"courses": courses, "subjects": {}}))
    (tmp_path / "fw25-26/programs.json").write_text(json.dumps({"P": {
        "code": "SC-DASC", "title": "Data Science - Bachelor of Science - Honours", "faculty": "Faculty of Science (SC)",
        "tree": tree.to_dict(), "calendar_pid": "Abc123"}}))
    (tmp_path / "rules.json").write_text(json.dumps(yaml.safe_load((ROOT / "rules/buckets.yaml").read_text()), default=str))
    (tmp_path / "index.json").write_text(json.dumps({"generated": "2026-12-09",
                                                    "years": [{"year": "FW25/26", "slug": "fw25-26"}]}))
    monkeypatch.setattr(t, "DATA", str(tmp_path))
    monkeypatch.setattr(t, "_files", {})
    monkeypatch.setattr(t, "_states", {})


def test_search_and_citation(data):
    out = t.search_programs("data science honours")
    assert out["programs"][0]["program_id"] == "P"
    assert out["programs"][0]["citation_url"] == \
        "https://2025-2026.calendars.students.yorku.ca/academic-calendar#/programs/Abc123"
    assert "Unofficial" in out["note"] and out["data_as_of"] == "2026-12-09"
    assert t.calendar_url("FW22/23", "X") == "https://2022-2023.calendars.students.yorku.ca/2022-2023/programs"


def test_audit_is_stateless_and_cites(data):
    from ydn import webapi
    before = webapi.S.get("pid")
    out = t.audit_degree_public("P", ["SC/MATH 1013", {"code": "LE/EECS 1015", "grade": "A"},
                                      {"code": "SC/MATH 2030", "status": "in_progress"},
                                      {"code": "SC/MATH 1014", "grade": "F"}, "not a course"])
    assert out["credits"]["done"] == 6 and out["credits"]["in_progress"] == 3
    assert out["courses_not_read"] == ["not a course"]
    assert any("SC/MATH 1014" in r["missing_courses"] for r in out["still_to_do"])
    assert out["citation_url"].endswith("/Abc123")
    assert webapi.S.get("pid") == before    # the call ran on a private copy of the engine state
    again = t.audit_degree_public("P", [])
    assert again["credits"]["done"] == 0


def test_get_program_and_does_it_count(data):
    prog = t.get_program("P")
    assert any("SC/MATH 1013" in r["courses"] for r in prog["requirements"])
    ans = t.does_course_count("P", "SC/MATH 1013")
    assert ans["answer"] and ans["program"].startswith("Data Science")
    with pytest.raises(ValueError):
        t.get_program("nope")


def test_server_lists_the_tools():
    srv = pytest.importorskip("ydn.mcp_server")
    import asyncio
    names = {x.name for x in asyncio.run(srv.server.list_tools())}
    assert names == {"list_years", "search_programs", "get_program", "audit_degree_public", "does_course_count",
                     "get_course", "check_plan", "compare_programs"}


def test_planning_tools(data):
    from ydn import webapi
    before = webapi.S.get("pid")
    c = t.get_course("SC/MATH 2022", program_id="P", completed=["SC/MATH 1025"])
    assert c["title"] == "Linear Algebra II" and c["prereq"] == "met" and "counts" in c and c["citation_url"]
    with pytest.raises(ValueError):
        t.get_course("ZZZZ 9999")
    plan = t.check_plan("P", [{"term": "Fall 2026", "courses": ["SC/MATH 1300", "SC/MATH 1310"]}],
                        completed=["SC/MATH 1025"])
    assert plan["after"]["credits"]["done"] == plan["before"]["credits"]["done"] + 6
    as_text = t.check_plan("P", [{"term": "Fall 2026", "courses": "SC/MATH 1300, SC/MATH 1310"}])
    assert [r["course"] for r in as_text["terms"][0]["courses"]] == ["SC/MATH 1300", "SC/MATH 1310"]
    for bad in ("Fall 2026: MATH 1300", [{"term": "x", "courses": ["SC/MATH 1300"] * 201}]):
        with pytest.raises(ValueError):
            t.check_plan("P", bad)
    both = t.compare_programs("P", "P", ["SC/MATH 1013"])
    assert both["current"]["complete"] == both["other"]["complete"] and len(both["citation_urls"]) == 2
    assert webapi.S.get("pid") == before
