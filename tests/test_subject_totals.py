"""'An overall total of at least 53 credits from EECS courses' is an EECS total, not the degree's total.
FW23/24: about 20 programs (Computer Science, Applied Mathematics, ...) had it counted as credits of anything."""
from ydn.audit import Auditor, total_subjects
from ydn.catalog import BucketLibrary, Catalog
from ydn.codes import parse_code
from ydn.transcript import Attempt
from ydn.tree import Node

CS = "from EECS courses at the 4000 level, for an overall total of at least 53 credits from EECS courses;"
KNOWN = {"EECS", "MATH", "BIOL", "HIST"}


def test_subject_is_read_from_the_rule_wording():
    assert total_subjects(CS, KNOWN) == {"EECS"}
    assert total_subjects("additional credits from biology (SC/BIOL) courses, as required for an overall total "
                          "of at least 42 credits", KNOWN) == {"BIOL"}
    assert total_subjects("As required for an overall total of at least 120 credits.", KNOWN) == set()
    assert total_subjects("Additional elective credits for an overall total of at least 120 credits", KNOWN) == set()


def test_subject_total_counts_only_that_subject():
    cat = Catalog.from_records("FW23/24", [{"id": f"{c} Cr=3.00 EN", "title": "", "description": ""}
                                           for c in ("LE/EECS1012", "LE/EECS2030", "AP/HIST1010", "SC/MATH1013")])
    tree = Node("group", "Major", "M", mode="all", children=[Node("total", "", "M.1", credits=6, text=CS)])
    att = [Attempt(parse_code(c), 3.0, "A", "passed") for c in ("LE/EECS 1012", "AP/HIST 1010", "SC/MATH 1013")]
    res = Auditor(cat, BucketLibrary.from_dict({"buckets": []}), "LE", {"EECS"}).run(tree, att)
    r = res.children[0]
    assert r.status == "missing" and r.need == 3 and "EECS" in r.message      # 9 credits taken, only 3 are EECS
    att.append(Attempt(parse_code("LE/EECS 2030"), 3.0, "B", "passed"))
    assert Auditor(cat, BucketLibrary.from_dict({"buckets": []}), "LE", {"EECS"}).run(tree, att).children[0].status == "met"


def test_page_shows_it_as_a_requirement_and_not_as_the_degree_total():
    import json
    from ydn import webapi
    tree = Node("group", "", "root", mode="all", children=[
        Node("group", "Major", "M", mode="all", credits=53, children=[Node("total", "", "M.1", credits=6, text=CS)]),
        Node("group", "Electives", "E", mode="all", credits=67, children=[])])
    courses = [{"c": f"{c} 3.00", "t": "", "cr": 3.0} for c in ("LE/EECS 1012", "AP/HIST 1010")]
    progs = {"P": {"code": "LE-CS", "title": "Computer Science - Bachelor of Arts - Honours", "faculty": "",
                   "tree": tree.to_dict()}}
    webapi.load_year("FW23/24", json.dumps({"courses": courses, "subjects": {}}), json.dumps(progs),
                     json.dumps({"buckets": []}), "[]")
    out = json.loads(webapi.audit("P", "LE EECS 1012 3.00 A\nAP HIST 1010 3.00 B"))
    v = out["sections"][0]["children"][0]
    assert v["kind"] == "subject_total" and v["title"] == "Total EECS credits" and v["status"] == "missing"
    assert out["credits"]["need"] == 120 and out["credits"]["from"] == "section totals"
