"""What-if, plan ahead and course lookup: the planning features added after the degree check."""
import json
from pathlib import Path

import yaml

from ydn import webapi
from ydn.reqparse import parse_requirements

from test_real_calendar import SYNTH

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def load(catalog):
    """Two programs (the real DS Honours requirements and a smaller DS BSc) and a catalog with prerequisites."""
    ds = parse_requirements((FIX / "real_ds_bsc_honours_fw25_26.html").read_text())
    other = parse_requirements((FIX / "program_ds_bsc.html").read_text())
    rows = [{"c": f"{c.code.full} {c.credits:.2f}", "t": c.title, "cr": c.credits,
             "pq": [[x.full for x in cl] for cl in c.desc.prereq.clauses], "pc": c.desc.prereq.conditions,
             "pg": c.desc.prereq.min_grade, "pr": c.desc.prereq.raw,
             "ex": [x.full for x in c.desc.exclusions]} for c in catalog.courses]
    seen = {r["c"].rsplit(" ", 1)[0] for r in rows}
    for t in (ds, other):
        for n in t.walk():
            for c in n.courses:
                if c.full not in seen:
                    seen.add(c.full)
                    rows.append({"c": f"{c.full} {(c.credits or 3.0):.2f}", "t": "", "cr": c.credits or 3.0})
    programs = {"P": {"code": "SC-DASC", "title": "Data Science - Honours", "faculty": "", "tree": ds.to_dict()},
                "Q": {"code": "SC-DASC", "title": "Data Science - BSc", "faculty": "", "tree": other.to_dict()}}
    rules = yaml.safe_load((ROOT / "rules/buckets.yaml").read_text())
    webapi.load_year("FW25/26", json.dumps({"courses": rows, "subjects": {}}), json.dumps(programs),
                     json.dumps(rules, default=str), "[]")
    return json.loads(webapi.audit("P", SYNTH))


def test_what_if_checks_a_second_program_and_leaves_the_page_check_alone(catalog):
    load(catalog)
    agent, used_by = webapi.S["agent"], webapi.S["used_by"]
    out = json.loads(webapi.what_if("P", "Q", SYNTH))
    assert out["current"]["program"] == "Data Science - Honours"
    assert out["other"]["program"] == "Data Science - BSc"
    for side in ("current", "other"):
        s = out[side]
        assert s["total"] > 0 and s["complete"] <= s["total"] and s["credits"]["done"] > 0
        assert all({"section", "title"} <= set(t) for t in s["still_to_do"])
    assert webapi.S["agent"] is agent and webapi.S["used_by"] is used_by and webapi.S["pid"] == "P"
    assert "error" in json.loads(webapi.what_if("P", "nope", SYNTH))


def test_plan_checks_prerequisites_term_by_term(catalog):
    before = load(catalog)
    agent = webapi.S["agent"]
    plan = [{"term": "Fall 2026", "courses": ["LE/EECS 1012", "AP/ECON 1000", "AP/ECON 1010"]},
            {"term": "Winter 2027", "courses": ["LE/EECS 2011", "SC/PHYS 2020", "SC/MATH 1013", "ZZZZ 9999",
                                                "SC/MATH 4036"]}]
    out = json.loads(webapi.plan("P", SYNTH, json.dumps(plan)))
    rows = {r["input"]: r for t in out["terms"] for r in t["courses"]}
    assert rows["LE/EECS 1012"]["prereq"] == "met"
    assert rows["AP/ECON 1010"]["prereq"] == "same_term"          # its prerequisite is planned in the same term
    assert rows["LE/EECS 2011"]["prereq"] == "met"                # EECS 1012 is planned the term before
    assert rows["SC/PHYS 2020"]["prereq"] == "missing" and "PHYS 1411" in rows["SC/PHYS 2020"]["prereq_note"]
    assert rows["SC/MATH 1013"]["note"] == "already passed"
    assert rows["ZZZZ 9999"]["found"] is False
    assert rows["SC/MATH 4036"]["note"] == "in progress now"
    assert out["terms"][0]["credits"] == 9.0
    assert out["after"]["credits"]["done"] == before["credits"]["done"] + 15.0   # 5 new courses, 3 credits each
    assert out["after"]["complete"] >= out["before"]["complete"]
    assert webapi.S["agent"] is agent                                # the page's own check is untouched


def test_course_lookup_prerequisites_exclusions_and_unlocks(catalog):
    load(catalog)
    lin = json.loads(webapi.course_info("SC/MATH 2022"))
    assert lin["title"] == "Linear Algebra II" and lin["prereq"] == "met"
    assert {"SC/MATH 3241", "SC/MATH 3090"} <= set(lin["unlocks"])
    assert lin["state"] == "done" and "counts" in lin
    ds = json.loads(webapi.course_info("EECS 2011"))                # faculty optional
    assert ds["course"] == "LE/EECS 2011" and ds["prereq"] == "missing"
    gw = json.loads(webapi.course_info("AP/GWST 2510"))
    assert gw["exclusions"] == ["SC/NATS 1700"]
    assert "error" in json.loads(webapi.course_info("ZZZZ 9999"))
    load(catalog)                                   # a new calendar year rebuilds the prerequisite index
    assert webapi.S.get("unlocks") is None


def test_explore_sorts_every_course_by_whether_you_can_take_it(catalog):
    load(catalog)
    out = json.loads(webapi.explore())
    c = out["counts"]
    assert c["taken"] > 0 and c["can_take"] > 0 and c["missing"] > 0
    assert sum(c.values()) == out["total"]
    one = json.loads(webapi.explore("data structures"))
    assert [r["course"] for r in one["rows"]] == ["LE/EECS 2011"] and one["rows"][0]["status"] == "missing"
    assert "EECS 1012" in one["rows"][0]["prereq_note"]
    ok = json.loads(webapi.explore("", "", "can_take", 500))
    assert ok["rows"] and all(r["status"] == "can_take" for r in ok["rows"])
    assert {"SC/MATH 3090", "SC/BIOL 1001"} <= {r["course"] for r in ok["rows"]}   # MATH 2022 B, BIOL 1000 passed
    assert any(s["subject"] == "SC/MATH" for s in out["subjects"])
    assert json.loads(webapi.explore("", "AP/ECON"))["total"] == 2


def test_gpa_on_yorks_9_point_scale_and_what_you_need():
    rows = [{"credits": 3, "grade": "A"}, {"credits": 6, "grade": "B"}, {"credits": 3, "grade": "IP"}]
    out = json.loads(webapi.gpa(json.dumps(rows), 7.0, 6))
    assert out["gpa"] == round((8 * 3 + 6 * 6) / 9, 2) and out["credits"] == 9 and out["letter"] == "B"
    assert out["needed"] == round((7.0 * 15 - 60) / 6, 2) and out["reachable"]
    far = json.loads(webapi.gpa(json.dumps(rows), 9.0, 3))
    assert far["reachable"] is False
    assert json.loads(webapi.gpa("[]", 0, 0))["gpa"] is None
