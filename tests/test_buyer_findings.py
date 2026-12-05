"""Regression tests for the problems found in the 2026-12-01 buyer's evaluation (docs/evaluation-2026-12-01.md).

The program below mirrors the real FW23/24 Psychology BA Honours (Faculty of Health) requirement tree and
program fields, cut down to what each test needs. Students are synthetic."""
import json

from ydn import webapi
from ydn.audit import _upper_level_rule, estimate_gpa, note_kind
from ydn.freetext import interpret
from ydn.reqparse import parse_substitutes
from ydn.transcript import parse_transcript_text

COURSES = [
    ("HH/PSYC 1010", 6, []), ("HH/PSYC 2010", 3, []), ("HH/PSYC 2030", 3, []), ("HH/PSYC 4180", 6, []),
    ("HH/PSYC 2020", 6, ["HH/PSYC 2021", "HH/PSYC 2022"]), ("HH/PSYC 2021", 3, ["HH/PSYC 2020"]),
    ("HH/PSYC 2022", 3, ["HH/PSYC 2020"]), ("HH/PSYC 2110", 3, []), ("HH/PSYC 2120", 3, []),
    ("HH/PSYC 2130", 3, []), ("HH/PSYC 2220", 3, []), ("HH/PSYC 2230", 3, []), ("HH/PSYC 3010", 3, []),
    ("HH/PSYC 3140", 3, []), ("HH/PSYC 4010", 6, []), ("AP/ECON 1000", 3, []), ("AP/ECON 2500", 3, []),
    ("AP/ECON 3500", 3, []), ("AP/WRIT 1003", 3, []), ("AP/ANTH 1120", 6, []), ("AP/SOCI 3010", 6, []),
    ("AP/HIST 4000", 6, []), ("AP/HUMA 1910", 6, []), ("SC/NATS 1840", 6, ["SC/NATS 1515"]), ("SC/NATS 1515", 3, ["SC/NATS 1840"]),
]

TREE = {"kind": "group", "label": "Program", "mode": "all", "children": [
    {"kind": "group", "label": "General Education", "mode": "all", "credits": 6, "children": [
        {"kind": "credits_from", "label": "Natural science", "rule_id": "General Education:C", "credits": 6,
         "courses": ["SC/NATS 1515", "SC/NATS 1840"]}]},
    {"kind": "group", "label": "Major Credits", "mode": "all", "credits": 48, "children": [
        {"kind": "all_of", "label": "", "rule_id": "Major Credits:A.1",
         "courses": ["HH/PSYC 1010 6.00", "HH/PSYC 2030 3.00"]},
        {"kind": "group", "label": "", "mode": "1", "children": [
            {"kind": "all_of", "label": "", "rule_id": "Major Credits:A.2.1", "courses": ["HH/PSYC 2020"]},
            {"kind": "all_of", "label": "", "rule_id": "Major Credits:A.2.2", "courses": ["HH/PSYC 2021", "HH/PSYC 2022"]}]},
        {"kind": "note", "label": "", "rule_id": "Major Credits:D", "text": "Note 1: to be eligible to enrol in "
         "3000-level psychology courses, students must have: at least 54 credits, HH/PSYC 1010 6.00."}]},
    {"kind": "group", "label": "Upper-level Credits", "mode": "all", "children": [
        {"kind": "note", "label": "", "rule_id": "Upper-level Credits:A", "text": "A minimum of 36 credits must be taken "
         "at the 3000 level or 4000 level, including at least 18 credits at the 4000 level."}]},
    {"kind": "group", "label": "Credits Outside the Major", "mode": "all", "credits": 18, "children": [
        {"kind": "bucket", "label": "", "rule_id": "Credits Outside the Major:A", "credits": 18,
         "text": "outside the major. Credits outside the major may be used to fulfil upper-level credits."}]},
]}

POLICY = {
    "graduation": "All graduates must complete a total of at least 120 credits with a minimum overall cumulative "
                  "grade point average of 5.00 (C+).",
    "continuing": "Students who have completed fewer than 84 earned credits and whose cumulative grade point average "
                  "is below 5.00, may continue ... YEAR LEVEL CREDITS EARNED MINIMUM CUMULATIVE GRADE POINT AVERAGE "
                  "1 0 to 23 4.00 2 24 to 53 4.25 3 54 to 83 4.80 4 84 or more 5.00",
    "residency": "A minimum of 30 course credits and at least half (50 per cent) of the course credits required in "
                 "each undergraduate degree program major/minor must be taken at York University.",
    "substitutes": {"PSYC 2020": [["AP/ECON 2500", "AP/ECON 3500"], ["HH/PSYC 2021", "HH/PSYC 2022"]]},
}


def _state(policy=POLICY):
    courses = {"year": "FW23/24", "subjects": {"HH/PSYC": "Psychology", "AP/ECON": "Economics"}, "courses": [
        {"c": f"{full} {cr:.2f}", "t": full, "cr": cr, **({"ex": ex} if ex else {})} for full, cr, ex in COURSES]}
    programs = {"P": {"code": "HH-PSYC", "title": "Psychology - Bachelor of Arts- Honours", "faculty": "Faculty of Health",
                      "credential": "", "tree": TREE, "policy": policy}}
    rules = {"buckets": []}
    st = webapi.build_state("FW23/24", json.dumps(courses), json.dumps(programs), json.dumps(rules), "[]")
    webapi.use_state(st)
    return st


def check(text, policy=POLICY):
    _state(policy)
    return json.loads(webapi.audit("P", text))


def _items(out, rule_id):
    for sec in out["sections"]:
        stack = [sec]
        while stack:
            v = stack.pop()
            if v.get("rule_id") == rule_id:
                return v
            stack.extend(v.get("children", []))
    raise KeyError(rule_id)


def _checks(out):
    return {c["id"].split(":")[0]: c for c in out["degree_checks"]}


# ---------------------------------------------------------------- C1: no false "done"
def test_half_of_a_two_course_substitute_is_not_done():
    out = check("FW24 HH PSYC 2021 3.00 B\nFW24 HH PSYC 1010 6.00 B")
    a = _items(out, "Major Credits:A.2.1")
    b = _items(out, "Major Credits:A.2.2")
    assert a["status"] != "met" and b["status"] != "met"
    assert not any(i["state"] == "done" and i["course"] == "HH/PSYC 2020" for i in a["items"])


def test_both_halves_complete_the_stats_requirement():
    out = check("FW24 HH PSYC 2021 3.00 B\nFW24 HH PSYC 2022 3.00 B")
    assert "met" in {_items(out, "Major Credits:A.2.1")["status"], _items(out, "Major Credits:A.2.2")["status"]}


def test_program_substitutes_table_is_used():
    out = check("FW24 AP ECON 2500 3.00 B\nFW25 AP ECON 3500 3.00 B")
    a = _items(out, "Major Credits:A.2.1")
    assert a["status"] == "met"
    item = a["items"][0]
    assert item["via_kind"] == "substitute" and item["via"] == "AP/ECON 2500 + AP/ECON 3500"


def test_equivalent_is_not_shown_twice():
    out = check("FW23 SC NATS 1840 6.00 B")
    items = _items(out, "General Education:C")["items"]
    assert [i["state"] for i in items] == ["missing", "done"]       # 1515 not "done via 1840" next to 1840 itself


# ---------------------------------------------------------------- H1 and level reading
def test_permission_clause_is_not_a_level_filter():
    r = interpret("outside the major. Credits outside the major may be used to fulfil upper-level credits.",
                  "Credits Outside the Major", "")
    assert r.usable and r.outside_major and not r.levels


def test_3000_level_or_4000_level_reads_both_levels():
    r = interpret("at the 3000 level or 4000 level outside the major", "Credits Outside the Major", "")
    assert r.levels == {3000, 4000}


def test_outside_major_counts_1000_level_courses():
    # 18 credits outside psychology, all at the 1000 level (the old reading asked for 3000/4000)
    out = check("FW23 AP ECON 1000 3.00 B\nFW23 AP WRIT 1003 3.00 B\nFW23 AP ANTH 1120 6.00 B\n"
                "FW23 AP HUMA 1910 6.00 B")
    assert _items(out, "Credits Outside the Major:A")["status"] == "met"


# ---------------------------------------------------------------- C2 and C4: graduation rules aren't skipped
def test_upper_level_note_is_checked():
    assert _upper_level_rule("At least 36 credits are at the 3000 level or above, at least 18 of which must be at the 4000 level.") == (36, 18)
    assert _upper_level_rule("Within the 42 biology (SC/BIOL) credits at least 18 credits must be at the 3000 level or higher") is None
    out = check("FW25 AP SOCI 3010 6.00 B\nFW25 AP HIST 4000 6.00 B")
    up = _checks(out)["upper"]
    assert up["status"] == "missing" and "12 of 36" in up["message"] and "6 of 18" in up["message"]


def test_gpa_to_graduate_and_to_continue():
    out = check("FW23 HH PSYC 1010 6.00 C\nFW23 AP ANTH 1120 6.00 D\nFW24 AP ECON 1000 3.00 F")
    graduation = [x for x in out["degree_checks"] if x["id"] == "gpa:graduation"][0]
    continuing = [x for x in out["degree_checks"] if x["id"] == "gpa:continuing"][0]
    assert graduation["status"] == "missing" and "2.40" in graduation["message"]   # (4*6 + 2*6 + 0*3) / 15
    assert continuing["status"] == "missing" and "4.00" in continuing["title"]      # 12 credits earned: band 0-23


def test_gpa_unknown_without_letter_grades():
    _state()
    att = parse_transcript_text("FW23 HH PSYC 1010 6.00 P")
    out = webapi.audit_attempts("P", att)
    graduation = [x for x in out["degree_checks"] if x["id"] == "gpa:graduation"][0]
    assert graduation["status"] == "unknown"
    assert estimate_gpa(att) == (None, 0.0)


def test_residency_counts_transfer_credits():
    out = check("Transfer credit AP SOCI 1XXX 6.00 TR\nTransfer credit AP ECON 1XXX 6.00 TR\nFW24 HH PSYC 1010 6.00 B")
    res = _checks(out)["residency"]
    assert res["status"] == "missing" and "6 credits taken at York" in res["message"]


def test_unhandled_binding_notes_are_listed_not_hidden():
    out = check("FW24 HH PSYC 1010 6.00 B")
    notes = [c for c in out["degree_checks"] if c["status"] == "not_checked"]
    assert any("eligible to enrol" in c["message"] for c in notes)
    assert note_kind("Note 1: it is strongly recommended that students complete the general education "
                     "requirements above within their first 54 credits.") == "info"


def test_advisor_summary_lists_unchecked_rules():
    check("FW24 HH PSYC 1010 6.00 B")
    text = webapi.advisor_summary()
    assert "could not check" in text and "eligible to enrol" in text


# ---------------------------------------------------------------- pipeline: substitutes table
SUBS_HTML = """<p><strong>Course Substitutes</strong></p><table><thead><tr><th>PROGRAM COURSE</th>
<th>COURSE SUBSTITUTES</th></tr></thead><tbody><tr><td><p>HH/PSYC 1010 6.00</p></td><td><p>AK/PSYC 2410 6.00,
GL/PSYC 2510 6.00</p></td></tr><tr><td><p>HH/PSYC 2020 6.00</p></td><td><p>AP/ECON 2500 3.00 and AP/ECON 3500 3.00</p>
<p>HH/PSYC 2021 3.00 and HH/PSYC 2022 3.00</p></td></tr><tr><td><p>HH/PSYC 4170 6.00</p></td><td><p>HH/PSYC 4180 6.00
PROGRAM COURSE COURSE SUBSTITUTES </p></td></tr></tbody></table>"""


def test_substitutes_table_parsing():
    subs = parse_substitutes(SUBS_HTML)
    assert subs["PSYC 1010"] == [["AK/PSYC 2410"], ["GL/PSYC 2510"]]
    assert subs["PSYC 2020"] == [["AP/ECON 2500", "AP/ECON 3500"], ["HH/PSYC 2021", "HH/PSYC 2022"]]
    assert subs["PSYC 4170"] == [["HH/PSYC 4180"]]
    assert parse_substitutes("<p>No table here</p>") == {}


# ---------------------------------------------------------------- real calendar wording from other faculties
def test_progression_tables_in_all_three_calendar_styles():
    from ydn.audit import _progression_table
    want = [(0, 23, 4.0), (24, 53, 4.25), (54, 83, 4.8), (84, 10 ** 6, 5.0)]
    assert _progression_table("YEAR CUMULATIVE OVERALL AVERAGE 1 4.00 2 4.25 3 4.80 4 5.00 Students who") == want
    assert _progression_table("CUMULATIVE MAJOR AVERAGE CUMULATIVE OVERALL AVERAGE Fewer than 24 - 4.00 Fewer than 54 - "
                              "4.25 Fewer than 84 4.50 4.80 At least 84 5.00 5.00 Students") == want
    assert _progression_table(POLICY["continuing"]) == want


def test_overall_gpa_only_when_it_is_the_overall_average():
    from ydn.audit import _overall_gpa
    assert _overall_gpa("a minimum cumulative credit-weighted grade point average of 5.0 (C+) over all courses completed.") == 5.0
    assert _overall_gpa("the cumulative grant point average in these courses must be 5.00 (C+) or higher") is None
    assert _overall_gpa("a minimum grade point average of 6.00 (B) in the 24 credits required for the certificate") is None
    assert _overall_gpa("a 5.00 grade point average in the Faculty of co-registration") is None


def test_graduation_text_with_upper_level_and_unreadable_sentences():
    pol = dict(POLICY, graduation="To graduate in an Honours program requires a minimum cumulative credit-weighted grade "
               "point average of 5.00 (C+) over all courses completed. Students must obtain a minimum of 36 credits at "
               "the 3000 or 4000 level, including at least 18 credits at the 4000 level. Of these, 12 credits at the "
               "4000 level must be in the major.")
    out = check("FW25 AP SOCI 3010 6.00 B", pol)
    ids = [c["id"] for c in out["degree_checks"]]
    assert "gpa:graduation" in ids
    assert any(c["id"].startswith("upper:") for c in out["degree_checks"])
    assert any(c["status"] == "not_checked" and "in the major" in c["message"] for c in out["degree_checks"])


def test_an_equivalent_is_not_swallowed_when_the_course_itself_is_done():
    # PSYC 3010 excludes PSYC 2030 here; with 2030 itself passed, 3010 must stay free for the 3000-level rule
    global COURSES
    saved = COURSES
    COURSES = [(f, cr, (["HH/PSYC 2030"] if f == "HH/PSYC 3010" else ex)) for f, cr, ex in saved]
    try:
        out = check("FW24 HH PSYC 2030 3.00 B\nFW25 HH PSYC 3010 3.00 B\nFW23 HH PSYC 1010 6.00 B")
    finally:
        COURSES = saved
    req = _items(out, "Major Credits:A.1")
    assert [u["course"] for u in req["used"]] == ["HH/PSYC 1010", "HH/PSYC 2030"]


# ---------------------------------------------------------------- second review on the live site (all 1,170 programs)
def test_upper_level_readers_ignore_partial_rules():
    from ydn.audit import _upper_level_rule
    # real FW23/24 sentences that are not whole-degree rules
    for s in ["Students are required to complete an additional 12 credits at the 3000-level or above to fulfill the upper-level credits.",
              "complete a total of 24 credits, 18 of which must be at the 3000-level or higher.",
              "Students are required to take a minimum of 6.00 credits from SOSC. However this requirement will be satisfied with "
              "6.00 credits from the 6.00 credits in AP/COMN, SC/STS, or FA/ARTH at the 3000 level or above required for your program.",
              "Completed at least 2 4 credits from the following types of courses: at the 3000 level or above",
              "At least 24 credits in the teaching subject area required. 6 credits must be completed at the 3000 or 4000 level."]:
        assert _upper_level_rule(s) is None, s
    assert _upper_level_rule("At least 30 credits must be at the 3000 or 4000 level, with no fewer than 12 credits at the 4000 level.") == (30, 12)
    assert _upper_level_rule("A minimum of 60 credits must be taken at the 3000 level or above, including at least 27 credits at the 4000 level.") == (60, 27)


def test_two_column_progression_table_uses_the_overall_average():
    from ydn.audit import _progression_table
    fa = ("Progressive GPA Chart YEAR LEVEL CREDITS COMPLETED MAJOR GRADE POINT AVERAGE REQUIREMENT MINIMUM CUMULATIVE OVERALL "
          "GRADE POINT AVERAGE REQUIREMENT 1 Fewer than 24 5.00 4.00 2 24 to 53 5.00 4.25 3 54 to 83 5.00 4.80 4 84 or more 5.00 5.00")
    assert _progression_table(fa) == [(0, 23, 4.0), (24, 53, 4.25), (54, 83, 4.8), (84, 10 ** 6, 5.0)]


def test_certificate_gpa_and_major_average_are_not_read_as_the_overall_average():
    from ydn.audit import _overall_gpa
    assert _overall_gpa("Except where otherwise stated, a minimum cumulative grade point average of 4.00 is required to "
                        "satisfy certificate requirements.") is None
    pol = dict(POLICY, graduation="Students must successfully complete (pass) at least 120 credits which meet the Faculty's "
               "degree and program requirements with a major average of at least 7.00 (B+) and a minimum overall cumulative "
               "grade point average of at least 7.00 (B+).")
    out = check("FW23 HH PSYC 1010 6.00 B", pol)
    ids = {c["id"]: c for c in out["degree_checks"]}
    assert ids["gpa:graduation"]["title"].endswith("(7.00)")
    assert ids["policy:graduation-major-average"]["status"] == "not_checked"


def test_upper_level_note_in_the_major_does_not_hide_the_degree_rule():
    import copy
    global TREE
    saved = TREE
    TREE = copy.deepcopy(saved)
    TREE["children"][1]["children"].append({"kind": "note", "label": "", "rule_id": "Major credits:A.1",
                                            "text": "24 credits at the 3000 or 4000 level with at least 12 credits at the 4000 level."})
    try:
        out = check("FW25 AP SOCI 3010 6.00 B")
    finally:
        TREE = saved
    upper = [c for c in out["degree_checks"] if c["id"].startswith("upper")]
    assert len(upper) == 1 and "of 36" in upper[0]["message"]


def test_subject_rubric_note_is_not_an_upper_level_rule_in_any_case():
    # found by the live sweep: note_kind lower-cased the text, so "from SOSC" slipped past and the audit crashed
    from ydn.audit import note_kind
    s = ("Students are required to take a minimum of 6.00 credits from SOSC at the 3000 level or above "
         "required for your program.")
    assert note_kind(s) != "upper_level"


def test_nested_heading_blocks_are_read():
    # real FW23/24 Computer Science BSc Honours structure: "Program Core" > description > rules. The old parser
    # read only a heading block's direct rules, so the whole core (EECS 1001 ... 3101) was missing.
    from pathlib import Path
    from ydn.reqparse import parse_requirements
    html = (Path(__file__).parent / "fixtures" / "nested_group_header.html").read_text()
    tree = parse_requirements(html)
    codes = {getattr(c, "full", str(c)) for n in tree.walk() for c in (n.courses or [])}
    for want in ("EECS1001", "EECS1012", "EECS1015", "EECS1019", "EECS2030", "EECS3101", "MATH2030", "EECS3000"):
        assert any(want in x.replace(" ", "").replace("/", "") for x in codes), (want, codes)
    labels = {n.label for n in tree.walk()}
    assert "Program Core" in labels


def test_embedded_rule_sets_and_course_count_rules_are_read():
    # FW22/23 LA&PS general education is one rule that embeds the whole shared rule set ("Met the following
    # conditions: General Education - LA&PS"); it used to become one unread note. "Completed at least 1
    # courses from the following" and "Completed all courses from the following" used to be notes too.
    from pathlib import Path
    from ydn.reqparse import parse_requirements
    html = (Path(__file__).parent / "fixtures" / "embedded_rule_set.html").read_text()
    tree = parse_requirements(html)
    assert [g.label for g in tree.children] == ["General Education", "Major Requirements"]   # no empty extra sections
    nodes = list(tree.walk())
    assert not [n for n in nodes if n.kind == "note"]
    cf = [n for n in nodes if n.kind == "credits_from"]
    assert sorted(n.credits for n in cf) == [6, 9]
    assert {c.full for n in cf for c in n.courses} == {"SC/NATS 1500", "SC/NATS 1610", "AP/ADMS 1777",
                                                         "AP/ANTH 1120", "AP/HUMA 1100"}
    assert len({n.rule_id for n in nodes if n.rule_id}) == len([n for n in nodes if n.rule_id])   # ids stay unique
    assert any(n.label == "General Education - LA&PS" for n in nodes)
    pick = [n for n in nodes if n.kind == "group" and n.mode == "1" and n.rule_id.endswith(":A")][0]
    assert [c.courses[0].full for c in pick.children] == ["HH/KINE 1700", "HH/KINE 1710"]
    allc = [n for n in nodes if n.kind == "all_of" and n.rule_id == "Major Requirements:B"][0]
    assert [c.full for c in allc.courses] == ["SC/MATH 1013"]
