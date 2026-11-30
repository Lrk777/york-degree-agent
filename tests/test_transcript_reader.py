"""The transcript reader: York's real grade-report layout, OCR slips, CSV, and every synthetic layout."""
import json
import random

import pytest

from transcript_gen import COURSES, LAYOUTS, noisy, render, student
from ydn.catalog import Catalog
from ydn.transcript import parse_transcript_text

KNOWN = {c[1] for c in COURSES}
CREDITS = {f"{c[1]} {c[2]}": c[3] for c in COURSES}
TITLES = {f"{c[1]} {c[2]}": c[4] for c in COURSES}


def read(text):
    return {a.code.key: a for a in parse_transcript_text(text, KNOWN | {"ENG"}, lambda c: CREDITS.get(c.key),
                                                         lambda c: TITLES.get(c.key))}


# York's grade report as OCR returns it (made-up student): Session | Course + credits + SECTION letter | Title | Grade
YORK_REPORT = """Session Course Title Grade
FW26 AP HIST 3500 3.00 A A History of Canada in progress
FW26 SC MATH 4170 3.00 M Operations Research II
FW26 SC MATH 3170 6.00 A Operations Research I in progress
FW25 AP ITEC 2620 3.008 Introduction to Data Structures A
FW25 SC MATH 2565 3.00A Introduction to Applied Statistics Bt
FW24 SC MATH 2565 3.00A Introduction to Applied Statistics F NCR
FW24 LE EECS 3421 3.00 A Introduction to Database Systems C+
$u24 LE EECS 3421 3.00 A Introduction to Database Systems F NCR
$U24 SC NATS 1780 6.00A Weather and Climate A
FW23 LE EECS 1012 3.00D Net-centric Introduction to Computing B |
FW23 SC MATH 1131 3.00 B Introduction to Statistics I Cc
$U23 LEENG 1102 4.00A Ren. Eng. 2: Eng. Design Principles B+
FW22 SC MATH 1014 3.00Q Applied Calculus || F NCR
SU23 SC MATH 1014 3.00 A Applied Calculus II B
FW22 LE ENG 1101 4.00 M Renaissance Engineer 1: C+

Withdrawn Courses
FW24 AP ECON 1000 3.00 A Introduction to Microeconomics
"""


def test_york_grade_report_layout():
    got = read(YORK_REPORT)
    assert got["HIST 3500"].status == "in_progress"
    assert got["MATH 4170"].status == "in_progress" and got["MATH 4170"].grade_missing      # blank grade, M is the section
    assert got["MATH 3170"].credits == 6.0 and got["MATH 3170"].status == "in_progress"
    assert got["ITEC 2620"].grade == "A" and got["ITEC 2620"].credits == 3.0              # '3.008' = 3.00 + section B
    assert got["MATH 2565"].grade == "B+" and got["MATH 2565"].term == "FW 2025"         # retake after F NCR
    assert got["EECS 3421"].grade == "C+"                                                 # FW24 after SU24 F NCR
    assert got["NATS 1780"].grade == "A" and got["NATS 1780"].term == "SU 2024"
    assert got["EECS 1012"].grade == "B" and got["MATH 1131"].grade == "C"
    assert got["ENG 1102"].credits == 4.0 and got["ENG 1102"].grade == "B+"
    assert got["MATH 1014"].grade == "B" and got["MATH 1014"].status == "passed"
    assert got["ENG 1101"].grade == "C+"
    assert got["ECON 1000"].status == "withdrawn"


@pytest.mark.parametrize("line,key,grade", [
    ("FW23 APIHIST 3500 3.00 A A History of Canada A", "HIST 3500", "A"),
    ("2024 FW SC MATH 1O13 3,0 At", "MATH 1013", "A+"),
    ("FW24 SC/MATH 2030 3.00 Elementary Probability WwW", "MATH 2030", "W"),
    ("FW24 GLUPSYC 2510 3.00 Statistics I A+", "PSYC 2510", "A+"),
    ("SU 2024  SC PHYS. 1010 6.00 C+", "PHYS 1010", "C+"),
    ("2025 FW AP SOC! 1010 6.00 B+", "SOCI 1010", "B+"),
    ("2024 FW AP FR 10816.00 B", "FR 1081", "B"),
    ("FW25 LE/EECS 1015 3.00 Introduction to Computer Science and ProgrammingB", "EECS 1015", "B"),
])
def test_ocr_slips(line, key, grade):
    got = read(line)
    assert key in got and got[key].grade == grade


def test_title_letter_is_not_a_grade():
    got = read("FW26 AP/EN 1001   3.00   Literature and Culture A   \nFW25 AP/EN 1001   3.00   Literature and Culture A   F")
    assert got["EN 1001"].status == "in_progress"
    got = read("FW25 AP/EN 1001   3.00   Literature and Culture A   B+")
    assert got["EN 1001"].grade == "B+"


def test_csv_with_split_columns_and_status():
    got = read("Session;Faculty;Subject;Number;Credit;Grade;Status\nFW 2023;SC;MATH;1013;3;A;Completed\n"
               "FW 2026;SC;MATH;4949;6;;Enrolled\n")
    assert got["MATH 1013"].grade == "A" and got["MATH 4949"].status == "in_progress" and got["MATH 4949"].credits == 6


def test_generic_transfer_credit():
    got = read("Transfer Credits\nAP ECON 1XXX 3.00 TR\nSC MATH 1013 3.00 TR")
    assert got["ECON 1XXX"].status == "passed" and got["ECON 1XXX"].code.level == 1000
    assert got["MATH 1013"].grade == "TR"


def test_privacy_lines_never_become_courses():
    got = read("Name: Jane Student\nStudent Number: 219876543\nPage 1 of 2\nFW 2023 SC MATH 1013 3.00 A")
    assert list(got) == ["MATH 1013"]


@pytest.mark.parametrize("layout", range(LAYOUTS))
def test_every_synthetic_layout(layout):
    expected = found = good = 0
    for i in range(8):
        for noise in (0.0, 0.25):
            rng = random.Random(4242 + layout * 100 + i + int(noise * 10))
            rows, key = student(rng)
            text = render(rows, layout, rng)
            if noise:
                text = noisy(text, rng, noise)
            got = read(text)
            for k, (cr, g, st) in key.items():
                expected += 1
                a = got.get(k)
                if a:
                    found += 1
                    good += a.status == st and abs(a.credits - cr) < 1e-6
            assert not [k for k in got if k not in key]
    assert found == expected
    assert good / found >= 0.99


def test_equivalent_courses_count():
    from ydn.audit import Auditor
    from ydn.catalog import BucketLibrary
    from ydn.tree import Node
    from ydn.codes import CourseCode
    cat = Catalog.from_records("X", [
        {"id": "SC/MATH1019 Cr=3.00 EN", "description": "Course credit exclusions: LE/EECS 1028 3.00, SC/MATH 1028 3.00."},
        {"id": "LE/EECS1028 Cr=3.00 EN", "description": ""},
        {"id": "AP/ITEC1620 Cr=3.00 EN", "description": "This course is cross-listed to: LE/EECS 1520 3.00"},
        {"id": "LE/EECS1520 Cr=3.00 EN", "description": ""}])
    assert cat.equivalents(CourseCode("MATH", "1019"))["EECS 1028"] == "exclusion"
    assert cat.equivalents(CourseCode("EECS", "1028"))["MATH 1019"] == "exclusion"
    tree = Node.from_dict({"kind": "group", "label": "P", "mode": "all", "children": [
        {"kind": "all_of", "label": "Core", "rule_id": "Core:A", "courses": ["SC/MATH 1019 3.00", "AP/ITEC 1620 3.00"]}]})
    att = parse_transcript_text("LE EECS 1028 3.00 B\nLE EECS 1520 3.00 A")
    res = Auditor(cat, BucketLibrary([]), "SC", {"MATH"}).run(tree, att)
    core = res.children[0]
    assert core.status == "met", core.message
