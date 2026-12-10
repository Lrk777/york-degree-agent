"""The checklist view the web page draws, on the REAL FW25/26 Data Science BSc Honours requirements."""
import json
from pathlib import Path

from ydn import webapi
from ydn.reqparse import parse_requirements

from test_real_calendar import SYNTH

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def load(catalog):
    import yaml
    tree = parse_requirements((FIX / "real_ds_bsc_honours_fw25_26.html").read_text())
    courses = [{"c": f"{c.code.full} {c.credits:.2f}", "t": c.title, "cr": c.credits} for c in catalog.courses]
    seen = {c["c"].rsplit(" ", 1)[0] for c in courses}
    for n in tree.walk():
        for c in n.courses:
            if c.full not in seen:
                seen.add(c.full)
                courses.append({"c": f"{c.full} {(c.credits or 3.0):.2f}", "t": "", "cr": c.credits or 3.0})
    programs = {"P": {"code": "SC-DASC", "title": "Data Science - Bachelor of Science - Honours",
                      "faculty": "Faculty of Science (SC)", "tree": tree.to_dict()}}
    rules = yaml.safe_load((ROOT / "rules/buckets.yaml").read_text())
    webapi.load_year("FW25/26", json.dumps({"courses": courses, "subjects": {}}), json.dumps(programs),
                     json.dumps(rules, default=str), "[]")
    return json.loads(webapi.audit("P", SYNTH))


def find(views, pred):
    for v in views:
        if pred(v):
            return v
        hit = find(v.get("children", []), pred)
        if hit:
            return hit


def test_sections_and_titles(catalog):
    out = load(catalog)
    assert [s["title"] for s in out["sections"]] == [
        "General Education", "Major Requirements", "Stream Requirements", "Science Breadth",
        "Upper-Level Requirement", "Additional Elective Credits"]
    ns = find(out["sections"], lambda v: v.get("rule_id") == "General Education:A.1.1")
    assert ns["title"] == "Non-Science Requirement" and ns["status"] == "missing" and ns["need"] == 6
    assert [u["course"] for u in ns["used"]] == ["AP/HIST 1010"]


def test_required_courses_have_per_course_state(catalog):
    out = load(catalog)
    core = find(out["sections"], lambda v: v.get("rule_id") == "Major Requirements:C")
    states = {i["course"]: i["state"] for i in core["items"]}
    assert states["SC/MATH 1013"] == "done" and states["SC/MATH 4949"] == "in_progress"
    phil = find(out["sections"], lambda v: v.get("rule_id") == "Major Requirements:H")
    assert phil["items"][0]["course"] == "AP/PHIL 3500" and phil["items"][0]["state"] == "missing"
    comp = find(out["sections"], lambda v: v.get("title") == "Computation")
    assert comp is not None


def test_stream_choice_is_reported(catalog):
    out = load(catalog)
    stream = find(out["sections"], lambda v: v.get("kind") == "group" and len(v.get("options", [])) == 5)
    assert stream["chosen"] == ["Computation"]


def test_course_map_says_where_each_course_counted(catalog):
    out = load(catalog)
    by = {c["course"]: c for c in out["courses"]}
    assert any("Non-Science" in x for x in by["AP/HIST 1010"]["counted_in"])
    assert any(x.startswith("Major Requirements") for x in by["SC/MATH 2030"]["counted_in"])
    assert any(x.startswith("Science Breadth") for x in by["HH/PSYC 1010"]["counted_in"])
    assert by["SC/MATH 4949"]["status"] == "in_progress"


def test_search_index_is_built_lazily(catalog):
    load(catalog)
    r = webapi.S["retriever"]
    assert r._r is None
    r.search("pass fail", "FW25/26")
    assert r._r is not None


def test_eligible_lists_every_course_by_department(catalog):
    load(catalog)
    out = json.loads(webapi.eligible("General Education:A.1.1"))       # Non-Science
    assert "error" not in out and out["total"] > 0
    subs = {g["subject"] for g in out["groups"]}
    assert "AP/HIST" in subs and not any(s.startswith("SC/") for s in subs)
    hist = [g for g in out["groups"] if g["subject"] == "AP/HIST"][0]
    taken = [c for c in hist["courses"] if c["course"] == "AP/HIST 1010"][0]
    assert taken["state"] == "done" and taken["counted_here"] and hist["taken"] >= 1
    # one department at a time, and text search
    one = json.loads(webapi.eligible("General Education:A.1.1", "AP/HIST"))
    assert [g["subject"] for g in one["groups"]] == ["AP/HIST"]


def test_eligible_on_a_course_list_and_on_unknown(catalog):
    load(catalog)
    out = json.loads(webapi.eligible("Major Requirements:C"))
    assert out["total"] >= 10 and any(c["state"] == "done" for g in out["groups"] for c in g["courses"])
    assert "error" in json.loads(webapi.eligible("nope"))


def test_categories_overview(catalog):
    load(catalog)
    cats = json.loads(webapi.categories())
    names = {c["section"] for c in cats}
    assert "General Education" in names and "Additional Elective Credits" in names
    ns = [c for c in cats if c["rule_id"] == "General Education:A.1.1"][0]
    assert ns["counts"].startswith("Non-Science") and ns["used"] == ["AP/HIST 1010"]


def test_stream_options_are_asked_first_and_respected(catalog):
    out = load(catalog)
    opts = json.loads(webapi.options("P"))
    streams = [g for g in opts if len(g["options"]) == 5]
    assert streams and [o["label"] for o in streams[0]["options"]][:4] == ["Business", "Health", "Computation", "Optimization"]
    sug = json.loads(webapi.suggest_options("P", SYNTH))
    assert any(s["suggested"] == "Computation" for s in sug)          # the sample student's courses point to Computation
    chosen = json.loads(webapi.audit("P", SYNTH, "", "Optimization"))
    stream = find(chosen["sections"], lambda v: v.get("kind") == "group" and len(v.get("options", [])) == 5)
    assert stream["chosen"] == ["Optimization"]


def test_headline_credits_without_a_total_rule(catalog):
    # ~75% of programs have no "overall total" rule; the page used to show "0 of 120 credits done" for them
    import re
    import yaml
    out = load(catalog)
    total = find(out["sections"], lambda v: v.get("kind") == "total")
    done, need = (float(x) for x in re.match(r"([\d.]+) of ([\d.]+)", total["message"]).groups())
    assert out["credits"]["done"] == done and out["credits"]["from"] == "total rule"

    tree = parse_requirements((FIX / "real_ds_bsc_honours_fw25_26.html").read_text())
    for sec in tree.children:
        sec.children = [c for c in sec.children if c.kind != "total"]
    tree.children = [sec for sec in tree.children if not any(n.kind == "total" for n in sec.walk())]
    courses = [{"c": f"{c.code.full} {c.credits:.2f}", "t": c.title, "cr": c.credits} for c in catalog.courses]
    programs = {"Q": {"code": "SC-DASC", "title": "No total rule", "faculty": "", "tree": tree.to_dict()}}
    rules = yaml.safe_load((ROOT / "rules/buckets.yaml").read_text())
    webapi.load_year("FW25/26", json.dumps({"courses": courses, "subjects": {}}), json.dumps(programs),
                     json.dumps(rules, default=str), "[]")
    out2 = json.loads(webapi.audit("Q", SYNTH))
    assert out2["credits"]["done"] == done > 0
    assert out2["credits"]["need"] == sum(s.credits for s in tree.children) and out2["credits"]["from"] == "section totals"


def test_honours_degree_target_is_at_least_120(catalog):
    # FW23/24: Computer Science BA Honours has no total rule and its sections add up to 53, so the page said
    # "78 of 53 credits". An Honours bachelor's degree is 120 credits; minors and the 60-credit BEd keep their sums.
    import yaml
    tree = parse_requirements((FIX / "real_ds_bsc_honours_fw25_26.html").read_text())
    for sec in tree.children:
        sec.children = [c for c in sec.children if c.kind != "total"]
    tree.children = [sec for sec in tree.children if not any(n.kind == "total" for n in sec.walk())][:2]
    small = sum(s.credits for s in tree.children)
    assert 0 < small < 120
    courses = [{"c": f"{c.code.full} {c.credits:.2f}", "t": c.title, "cr": c.credits} for c in catalog.courses]
    titles = {"H": "Computer Science - Bachelor of Arts - Honours", "M": "Biology - Bachelor of Science - Honours Minor",
              "E": "Primary/Junior - Bachelor of Education - Concurrent",
              "J": "Economics - Bachelor of Arts - Honours Major/Minor"}
    programs = {k: {"code": "AP-X", "title": v, "faculty": "", "tree": tree.to_dict()} for k, v in titles.items()}
    rules = yaml.safe_load((ROOT / "rules/buckets.yaml").read_text())
    webapi.load_year("FW25/26", json.dumps({"courses": courses, "subjects": {}}), json.dumps(programs),
                     json.dumps(rules, default=str), "[]")
    need = {k: json.loads(webapi.audit(k, SYNTH))["credits"] for k in titles}
    assert need["H"]["need"] == 120 and need["H"]["from"] == "Honours degree (120 credits)"
    assert need["J"]["need"] == 120
    assert need["M"]["need"] == small and need["E"]["need"] == small and need["M"]["from"] == "section totals"
