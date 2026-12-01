"""Build a small pipeline store (SQLite) from the test fixtures: two calendar years, the real FW25/26 Data Science
BSc Honours requirements and the synthetic courses in conftest. Used by the warehouse tests and by CI's
integration and load-test jobs (python tests/fixtures/store_builder.py /tmp/store.db).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from conftest import COURSES  # noqa: E402
from ydn.codes import find_codes  # noqa: E402
from ydn.descparse import parse_description  # noqa: E402
from ydn.reqparse import parse_requirements  # noqa: E402
from ydn.store import connect, upsert  # noqa: E402

# program-wide rules, shaped like reqparse.program_policy() output (synthetic wording)
POLICY = {"graduation": "All graduates must complete at least 120 credits with a minimum overall cumulative grade "
                        "point average of 5.00 (C+).",
          "residency": "A minimum of 30 course credits and at least half (50 per cent) of the course credits "
                       "required in each major must be taken at York University.",
          "substitutes": {"MATH 1300": [["SC/MATH 1505", "SC/MATH 1506"]]}}

YEARS = {"FW24/25": "cat-2425", "FW25/26": "cat-2526"}
ONLY_NEWER = {"AP/HIST 3500"}          # missing from FW24/25: the loader must pull it in from FW25/26


def build(path: str | Path):
    Path(path).unlink(missing_ok=True)
    con = connect(path)
    tree = parse_requirements((ROOT / "tests/fixtures/real_ds_bsc_honours_fw25_26.html").read_text())
    named = {c.full: c for n in tree.walk() for c in n.courses}
    rows = []
    for cid, title, desc_text in COURSES:
        code = find_codes(cid)[0]
        rows.append((code, float(cid.split("Cr=")[1].split()[0]), title, desc_text))
    have = {c.full for c, *_ in rows}
    for full, c in named.items():                    # every course the program names, so the tree resolves
        if full not in have and c.fac:
            rows.append((c, c.credits or 3.0, f"{c.subj} {c.num} (fixture)", ""))
    for year, cat in YEARS.items():
        upsert(con, "catalogs", {"year": year, "catalog_id": cat, "start_date": f"20{year[2:4]}-05-01",
                                 "end_date": f"20{year[5:7]}-04-30"})
        for code, cr, title, text in rows:
            full = f"{code.fac}/{code.key}"
            if year == "FW24/25" and full in ONLY_NEWER:
                continue
            d = parse_description(text)
            upsert(con, "courses", {
                "year": year, "course_full": full, "course_key": code.key, "faculty": code.fac, "subject": code.subj,
                "number": code.num, "level": code.level, "credits": cr, "title": title, "description": d.text,
                "prereq_raw": d.prereq.raw,
                "prereq_json": {"clauses": [[x.full for x in cl] for cl in d.prereq.clauses],
                                "conditions": d.prereq.conditions, "min_grade": d.prereq.min_grade},
                "exclusions_json": [x.full for x in d.exclusions + d.not_open_to],
                "crosslisted_json": [x.full for x in d.crosslisted], "gen_ed_flag": int(d.gen_ed_approved),
                "kuali_pid": f"pid-{code.subj}{code.num}", "kuali_id": None})
        for subj in sorted({f"{c.fac}/{c.subj}" for c, *_ in rows}):
            upsert(con, "subjects", {"year": year, "subject": subj, "description": f"{subj.split('/')[1]} (fixture)"})
        upsert(con, "programs", {"year": year, "pid": "P-DS", "code": "SC-DASC",
                                 "title": "Data Science - Bachelor of Science - Honours", "faculty": "Faculty of Science (SC)",
                                 "credential": "BSc", "requirements_html": "", "rule_tree_json": tree.to_dict(),
                                 "policy_json": POLICY})
        upsert(con, "calendar_text", {"year": year, "source": "fixture", "section": "Grading", "chunk_no": 0,
                                      "text": "Courses taken pass/fail do not count toward the non-science requirement.",
                                      "url": ""})
    con.commit()
    return con


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ydn-store.db")
    print("ok")
