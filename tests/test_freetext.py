"""The free-text interpreter, on rule wordings copied from York's 2025-26 calendar."""
import pytest

from ydn.audit import infer_major_subjects
from ydn.catalog import Catalog
from ydn.freetext import interpret
from ydn.offerings import parse_schedule

NAMES = {"anthropology": {"AP/ANTH"}, "history": {"AP/HIST"}, "psychology": {"HH/PSYC", "GL/PSYC"},
         "mathematics": {"SC/MATH", "GL/MATH"}, "linguistics": {"AP/LING"}, "information technology": {"AP/ITEC"},
         "biology": {"SC/BIOL"}}
KNOWN = {"ANTH", "HIST", "PSYC", "MATH", "LING", "EECS", "ITEC", "CMDS", "CORE", "ADMS", "VISA", "ARTH", "BIOL"}


def I(text, section="", group=""):
    return interpret(text, section, group, NAMES, KNOWN)


@pytest.mark.parametrize("text,section,expect", [
    ("GL/CORE credits at the 1000, 2000, or 3000 level", "", ({"GL/CORE"}, {1000, 2000, 3000})),
    ("additional credits at the 3000 or 4000 level in anthropology;", "Major Requirements", ({"AP/ANTH"}, {3000, 4000})),
    ("psychology (PSYC) at the 3000 level.", "", ({"HH/PSYC", "GL/PSYC", "PSYC"}, {3000})),
    ("at the 4000 level in CMDS", "", ({"CMDS"}, {4000})),
])
def test_subject_and_level(text, section, expect):
    r = I(text, section)
    assert r.usable and r.subjects == expect[0] and r.levels == expect[1]


def test_bare_level_inherits_major_from_section():
    r = I("at the 3000 level.", "Major Requirements")
    assert r.usable and r.major and r.levels == {3000}


def test_outside_major_and_electives():
    assert I("outside the major").outside_major
    assert I("additional elective credits.").any
    r = I("free elective credits – excluding major FA/VISA or FA/ARTH")
    assert r.any and r.exclude_subjects == {"FA/VISA", "FA/ARTH"}


def test_non_subject_and_outside_list():
    r = I("non-MATH credits.")
    assert r.usable and r.any and "MATH" in r.exclude_subjects
    r = I("outside EECS, mathematics, statistics and information technology.")
    assert {"EECS", "SC/MATH", "AP/ITEC"} <= r.exclude_subjects


def test_subclause_is_a_note_not_the_rule_level():
    r = I("additional credits in linguistics (LING), including at least 6 credits at the 4000 level.")
    assert r.usable and r.levels is None and "4000" in r.note


def test_parenthetical_hint_does_not_narrow():
    r = I("Any 3 Credit course (Could be extra ADMS courses).")
    assert r.usable and r.any and not r.subjects


def test_lists_we_do_not_have_go_to_advisor():
    for t in ["in a modern language offered by York University, including the Advanced I university-level course",
              "for a half-year exchange, or 18 credits for a full-year exchange"]:
        r = I(t)
        assert not r.usable and r.needs


def test_unknown_wording_is_not_guessed():
    r = I("in history at the 4000 level. 4000-level courses at the Glendon Campus or other universities do not satisfy this requirement.")
    assert not r.usable and r.unparsed
    assert not I("in the minor subject area normally including at least six credits at the 3000 level;").usable


def test_double_major_note_is_covered_not_manual():
    r = I("Students must complete a minimum of 30 credits. This requirement is deemed fulfilled by the other program")
    assert r.covered and not r.usable and not r.needs


def test_rule_checks_courses():
    cat = Catalog.from_records("X", [{"id": "AP/ANTH3100 Cr=3.00 EN"}, {"id": "AP/ANTH2100 Cr=3.00 EN"},
                                     {"id": "SC/MATH3330 Cr=3.00 EN"}, {"id": "HH/PSYC3010 Cr=3.00 EN"}])
    by = {c.code.full: c for c in cat.courses}
    r = I("additional credits at the 3000 or 4000 level in anthropology;", "Major Requirements")
    assert r.check(by["AP/ANTH 3100"], {"ANTH"})[0] and not r.check(by["AP/ANTH 2100"], {"ANTH"})[0]
    assert not I("outside the major").check(by["SC/MATH 3330"], {"MATH"})[0]
    sci = I("in science disciplines outside the major")
    assert sci.check(by["HH/PSYC 3010"], {"MATH"})[0] and not sci.check(by["SC/MATH 3330"], {"MATH"})[0]


def test_infer_major(tree):
    assert infer_major_subjects(tree, "SC-DASC", {"MATH", "EECS"}) == {"MATH"}
    assert infer_major_subjects(tree, "AP-ANTH", {"ANTH"}) == {"ANTH"}


def test_parse_schedule():
    html = ("<td>Term F     Section A</td><td>LECT 01</td> <td>Term W Section M</td>"
            "<td>Term W  Section N</td>")
    assert parse_schedule(html) == {"terms": ["F", "W"], "sections": 3}
    assert parse_schedule("") == {"terms": [], "sections": 0}
    # real York markup (2026-11-27): non-breaking spaces between term and section
    real = ('<td>Term F &nbsp;&nbsp;&nbsp;&nbsp;Section A</td><td>LECT01</td>'
            '<td>Term W&nbsp;&nbsp;Section M</td>')
    assert parse_schedule(real) == {"terms": ["F", "W"], "sections": 2}


# ---------------------------------------------------------------- general education (added 2026-11-29)
def _cat(*ids, desc=None):
    recs = [{"id": i, "description": (desc or {}).get(i, "")} for i in ids]
    return Catalog.from_records("X", recs)


def _ok(rule, cat, code):
    c = [x for x in cat.courses if x.code.full == code][0]
    return rule.check(c, set())[0]


def test_gen_ed_categories_from_calendar_wording():
    r = I("from humanities, modes of reasoning, natural science, social science (with no more than nine credits "
          "counting in each subject area towards this requirement).", "General Education")
    assert r.usable and r.gen_ed == {"humanities", "modes of reasoning", "natural science", "social science"}
    assert r.subjects == {"HUMA", "MODR", "NATS", "SOSC"} and "nine" in r.note
    r = I("among the general education categories: humanities (HUMA), modes of reasoning (MODR), and social science (SOSC), "
          "with at least six from HUMA and/or SOSC", "General education requirement (BSc)")
    assert r.usable and r.subjects == {"HUMA", "MODR", "SOSC"}
    r = I("from natural science (NATS) (with no more than nine credits counting towards this requirement)", "General Education")
    assert r.usable and r.subjects == {"NATS"}
    r = I("from the social science category from the Faculty of Science Bachelor of Arts approved list of general education courses",
          "General Education")
    assert r.usable and r.subjects == {"SOSC"}


def test_gen_ed_not_listed_as_satisfying_other_category():
    r = I("any other 1000-level social sciences general education course (at least 6 credits) not listed as satisfying "
          "the Humanities requirement.", "General Education")
    assert r.usable and r.gen_ed == {"social science"} and r.levels == {1000}


def test_gen_ed_checks_rubric_and_laps_approved_courses():
    cat = _cat("AP/HUMA1105 Cr=9.00 EN", "GL/HUMA1600 Cr=6.00 EN", "AP/CLST1100 Cr=6.00 EN", "AP/HIST1010 Cr=6.00 EN",
               "AP/SOSC1009 Cr=6.00 EN", "AP/HUMA2110 Cr=6.00 EN",
               desc={"AP/CLST1100 Cr=6.00 EN": "Note: This is an approved LA&PS General Education course: Humanities"})
    r = I("at the 1000 level in the humanities category", "General Education")
    assert _ok(r, cat, "AP/HUMA 1105") and _ok(r, cat, "GL/HUMA 1600") and _ok(r, cat, "AP/CLST 1100")
    assert not _ok(r, cat, "AP/HIST 1010") and not _ok(r, cat, "AP/SOSC 1009") and not _ok(r, cat, "AP/HUMA 2110")


def test_faculty_of_health_gen_ed():
    r = I("at the 1000 level in approved Faculty of Health general education", "General Education")
    assert r.usable and r.gen_ed == {"humanities", "social science"} and "HH/HLST 1010" in r.courses
    cat = _cat("HH/HLST1010 Cr=3.00 EN", "HH/KINE2011 Cr=3.00 EN", "AP/SOSC1140 Cr=6.00 EN")
    assert _ok(r, cat, "HH/HLST 1010") and _ok(r, cat, "AP/SOSC 1140") and not _ok(r, cat, "HH/KINE 2011")


def test_foundational_science_labs():
    r = I("from courses with laboratories at the 1000-level in any of the following areas: biology, chemistry and physics.",
          "General education requirement (BSc)")
    assert r.usable and {"SC/BIOL 1000", "SC/CHEM 1001", "SC/PHYS 1421"} <= r.courses
    assert "SC/BIOL 1500" not in r.courses
    r = I("from courses with laboratories at the 1000-level in chemistry or physics.")
    assert r.usable and "SC/CHEM 1000" in r.courses and "SC/BIOL 1000" not in r.courses
    cat = _cat("SC/BIOL1000 Cr=3.00 EN", "SC/PHYS1010 Cr=6.00 EN", "SC/PHYS1070 Cr=3.00 EN")
    assert _ok(r, cat, "SC/PHYS 1010") and not _ok(r, cat, "SC/PHYS 1070") and not _ok(r, cat, "SC/BIOL 1000")


def test_math_and_computer_science_at_1000_level():
    r = I("in mathematics at the 1000 level, excluding remedial courses;", "General education requirement (BSc)")
    assert r.usable and "SC/MATH" in r.subjects and r.levels == {1000} and "SC/MATH 1510" in r.exclude_courses
    cat = _cat("SC/MATH1013 Cr=3.00 EN", "SC/MATH1510 Cr=6.00 EN")
    assert _ok(r, cat, "SC/MATH 1013") and not _ok(r, cat, "SC/MATH 1510")
    r = interpret("in computer science at the 1000 level;", "", "", {}, KNOWN)
    assert r.usable and r.subjects == {"LE/EECS"} and r.levels == {1000}


def test_not_including_named_courses():
    r = interpret("chosen from 2000-level FA/DATT courses, not including FA/DATT 2050 3.00 and FA/DATT 2100 3.00;",
                  "The Program Core", "", {}, KNOWN | {"DATT"})
    assert r.usable and r.subjects == {"FA/DATT"} and r.exclude_courses == {"FA/DATT 2050", "FA/DATT 2100"}


def test_seminars_and_offerings_wording():
    assert I("in AP/HUMA 4000-level seminars.", "Major Credits").usable
    assert interpret("from gender and women's studies course offerings", "Major credits", "",
                     {"gender and women's studies": {"AP/GWST", "GL/GWST"}}, KNOWN).usable


def test_science_breadth_with_selection_sentence():
    r = I("in science disciplines outside the major, of which three credits must be at the 2000-level or above. Required "
          "science credits outside the major can be selected from: All courses offered through the Faculty of Science and "
          "the Lassonde School of Engineering; All kinesiology and health science courses and all psychology courses")
    assert r.usable and r.science_outside_major
