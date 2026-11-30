"""Synthetic York transcripts for testing the reader: made-up students, many layouts, realistic noise.

Every transcript comes with the answer key (what the reader must return after York's repeat rule),
so accuracy can be measured on text, CSV, PDF-extracted and OCR'd screenshot versions.
No real student data is used.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

# (faculty, subject, number, credits, title). Titles include the awkward cases: single letters,
# roman numerals, words that look like grades, commas, ampersands.
COURSES = [
    ("SC", "MATH", "1013", 3.0, "Applied Calculus I"), ("SC", "MATH", "1014", 3.0, "Applied Calculus II"),
    ("SC", "MATH", "1019", 3.0, "Discrete Mathematics for Computer Science"), ("SC", "MATH", "1025", 3.0, "Applied Linear Algebra"),
    ("SC", "MATH", "1131", 3.0, "Introduction to Statistics I"), ("SC", "MATH", "1132", 3.0, "Introduction to Statistics II"),
    ("SC", "MATH", "2015", 3.0, "Applied Multivariate and Vector Calculus"), ("SC", "MATH", "2030", 3.0, "Elementary Probability"),
    ("SC", "MATH", "2131", 3.0, "Introductory Statistics II"), ("SC", "MATH", "2565", 3.0, "Introduction to Applied Statistics"),
    ("SC", "MATH", "3330", 3.0, "Regression Analysis"), ("SC", "MATH", "3333", 3.0, "Statistical Learning"),
    ("SC", "MATH", "3170", 6.0, "Operations Research I"), ("SC", "MATH", "4170", 3.0, "Operations Research II"),
    ("SC", "MATH", "4949", 6.0, "Data Science Capstone"), ("SC", "MATH", "4036", 3.0, "Data Mining"),
    ("LE", "EECS", "1015", 3.0, "Introduction to Computer Science and Programming"),
    ("LE", "EECS", "1012", 3.0, "Net-centric Introduction to Computing"), ("LE", "EECS", "2030", 3.0, "Advanced Object Oriented Programming"),
    ("LE", "EECS", "2011", 3.0, "Fundamentals of Data Structures"), ("LE", "EECS", "3101", 3.0, "Design and Analysis of Algorithms"),
    ("LE", "EECS", "3421", 3.0, "Introduction to Database Systems"), ("LE", "EECS", "4412", 3.0, "Data Mining"),
    ("LE", "EECS", "1516", 3.0, "Object Oriented Design and Principles using Python"),
    ("AP", "ITEC", "1620", 3.0, "Object-Based Programming"), ("AP", "ITEC", "2620", 3.0, "Introduction to Data Structures"),
    ("AP", "ITEC", "3221", 3.0, "Data Base Systems: Theory & Practice"), ("AP", "ADMS", "1000", 3.0, "Introduction to Business"),
    ("AP", "ADMS", "2320", 3.0, "Quantitative Methods I"), ("AP", "ADMS", "3330", 3.0, "Quantitative Methods II"),
    ("AP", "ECON", "1000", 3.0, "Introduction to Microeconomics"), ("AP", "ECON", "1010", 3.0, "Introduction to Macroeconomics"),
    ("AP", "HIST", "1010", 6.0, "Making History"), ("AP", "HIST", "3500", 3.0, "A History of Canada"),
    ("AP", "PHIL", "2100", 3.0, "Introduction to Logic"), ("AP", "PHIL", "3500", 3.0, "Ethics of Data Science"),
    ("AP", "WRIT", "2202", 3.0, "Writing for Business, Science and Technology"),
    ("AP", "HUMA", "1105", 9.0, "Greek and Roman Religion"), ("AP", "SOSC", "1140", 6.0, "Indigenous Peoples in Canada"),
    ("AP", "SOSC", "1009", 6.0, "Self and Society: A Critical Introduction"), ("AP", "MODR", "1730", 6.0, "Reasoning About Social Issues"),
    ("AP", "EN", "1001", 3.0, "Literature and Culture A"), ("AP", "FR", "1081", 6.0, "French for Beginners I"),
    ("AP", "POLS", "1000", 6.0, "Introduction to Politics"), ("AP", "SOCI", "1010", 6.0, "Introduction to Sociology"),
    ("HH", "PSYC", "1010", 6.0, "Introduction to Psychology"), ("HH", "PSYC", "2021", 3.0, "Statistical Methods I"),
    ("HH", "KINE", "1000", 6.0, "Sociocultural Perspective in Kinesiology"), ("HH", "HLST", "1010", 3.0, "Foundations of Health Studies I"),
    ("SC", "BIOL", "1000", 3.0, "Biology I - Cells, Molecular Biology and Genetics"), ("SC", "BIOL", "1001", 3.0, "Biology II"),
    ("SC", "CHEM", "1000", 3.0, "Chemical Structure"), ("SC", "CHEM", "1001", 3.0, "Chemical Dynamics"),
    ("SC", "PHYS", "1010", 6.0, "Physics"), ("SC", "PHYS", "1421", 3.0, "Physics with Life Science Applications 1"),
    ("SC", "NATS", "1700", 6.0, "Computers, Information and Society"), ("SC", "NATS", "1780", 6.0, "Weather and Climate"),
    ("SC", "GEOG", "1400", 6.0, "Physical Geography"), ("FA", "MUSI", "1530", 3.0, "Musics of the World"),
    ("FA", "FILM", "1401", 3.0, "Introduction to Film"), ("GL", "MATH", "1670", 3.0, "Mathematics for Social Sciences"),
    ("GL", "PSYC", "2510", 3.0, "Statistics I"), ("ES", "ENVS", "1000", 6.0, "Environmental Studies I"),
    ("SB", "ACTG", "2010", 3.0, "Financial Accounting I"), ("SB", "MKTG", "2030", 3.0, "Marketing Management"),
    ("AP", "ITEC", "4020", 3.0, "Internet Client-Server Systems"), ("AP", "CLST", "1100", 6.0, "Myth"),
    ("SC", "STS", "1411", 3.0, "Science, Technology and Society A"), ("AP", "LING", "1000", 6.0, "Introduction to Linguistics"),
]
GRADES = ["A+", "A", "A", "B+", "B+", "B", "B", "C+", "C", "D+", "D"]


@dataclass
class Row:
    year: int          # FW start year, or the summer year
    sess: str          # FW, F, W, SU
    fac: str
    subj: str
    num: str
    credits: float
    title: str
    grade: str         # letter, IP, W, NCR, F, TR, P


def student(rng: random.Random) -> tuple[list[Row], dict]:
    """A random course history (with retakes, withdrawals, summer, transfer credit, in-progress) + answer key."""
    start = rng.choice([2021, 2022, 2023, 2024])
    pool = rng.sample(COURSES, k=rng.randint(10, 34))
    rows: list[Row] = []
    years = list(range(start, 2027))
    for i, (fac, subj, num, cr, title) in enumerate(pool):
        y = years[min(len(years) - 1, i * len(years) // len(pool))]
        sess = rng.choices(["FW", "F", "W", "SU"], [5, 2, 2, 1])[0]
        if y == 2026:
            g = "IP"
        else:
            g = rng.choices([rng.choice(GRADES), "F", "W", "P"], [90, 3, 5, 2])[0]
        if rng.random() < 0.06 and y > start:          # transfer credit
            rows.append(Row(start, "TR", fac, subj, num, cr, title, "TR"))
            continue
        rows.append(Row(y, sess, fac, subj, num, cr, title, g))
        if g in ("F", "W") and y < 2026 and rng.random() < 0.7:   # retake later
            rows.append(Row(min(2026, y + 1), rng.choice(["FW", "SU"]), fac, subj, num, cr, title,
                            "IP" if y + 1 >= 2026 else rng.choice(GRADES)))
        elif g not in ("F", "W", "IP") and rng.random() < 0.03 and y < 2025:   # grade-improvement retake; old one NCR
            rows[-1].grade = "NCR"
            rows.append(Row(y + 1, "FW", fac, subj, num, cr, title, rng.choice(GRADES)))
    if rng.random() < 0.05:
        rows.append(Row(start, "TR", "AP", "ECON", "1XXX", 3.0, "Transfer credit", "TR"))
    key = answer_key(rows)
    return rows, key


def _order(r: Row) -> float:
    return {"FW": 0.7, "F": 0.7, "W": 0.7, "SU": 0.4}.get(r.sess, 0) + r.year + (1 if r.sess == "SU" else 0) - (0 if r.sess != "SU" else 1) \
        if r.sess != "TR" else 0.0


def answer_key(rows: list[Row]) -> dict:
    """course key -> (credits, grade, status) after York's repeat rule."""
    status = {"IP": "in_progress", "W": "withdrawn", "NCR": "no_credit", "F": "failed", "E": "failed"}
    by: dict[str, list[Row]] = {}
    for r in rows:
        by.setdefault(f"{r.subj} {r.num}", []).append(r)
    key = {}
    for k, rs in by.items():
        real = [r for r in rs if r.grade not in ("W", "NCR")] or rs
        def order(r):
            if r.sess == "TR":
                return 0
            return r.year + (0.4 if r.sess == "SU" else 0.7) + (0.3 if r.sess == "W" else 0)
        pick = max(real, key=order)
        key[k] = (pick.credits, pick.grade, status.get(pick.grade, "passed"))
    return key


# ---------------------------------------------------------------- layouts
def _term_label(r: Row, style: int) -> str:
    if r.sess == "TR":
        return "TRANSFER"
    if r.sess == "SU":
        return [f"SU {r.year}", f"Summer {r.year}", f"{r.year} SU", f"SUMMER {r.year}"][style % 4]
    if r.sess == "F":
        return [f"FW {r.year}", f"Fall {r.year}", f"{r.year} FW", f"FALL {r.year}"][style % 4]
    if r.sess == "W":
        return [f"FW {r.year}", f"Winter {r.year + 1}", f"{r.year} FW", f"WINTER {r.year + 1}"][style % 4]
    return [f"FW {r.year}", f"Fall/Winter {r.year}-{r.year + 1}", f"{r.year} FW", f"FALL/WINTER {r.year}-{r.year + 1}"][style % 4]


def _grade_out(g: str, rng: random.Random, style: int) -> str:
    if g == "IP":
        return rng.choice(["IP", "In Progress", "", "--", "IP"]) if style != 2 else "IP"
    if g == "TR":
        return rng.choice(["TR", "TRF", "TR"])
    return g


def _sessions(rows: list[Row]):
    out: dict[str, list[Row]] = {}
    for r in rows:
        out.setdefault((r.year, r.sess if r.sess in ("SU", "TR") else "FW"), []).append(r)
    return sorted(out.items(), key=lambda kv: (kv[0][1] == "TR" and -1 or 0, kv[0][0] + (0.4 if kv[0][1] == "SU" else 0.7)))


def render(rows: list[Row], layout: int, rng: random.Random) -> str:
    st = rng.randint(0, 3)
    L = []
    if layout == 0:      # one line per course: '2023 FW SC MATH 1013 3.00 A'
        for r in rows:
            L.append(f"{_term_label(r, 2)} {r.fac} {r.subj} {r.num} {r.credits:.2f} {_grade_out(r.grade, rng, st)}")
    elif layout == 1:    # York grade report: session headings, faculty/subject, title, grade at the end
        L += ["York University", "Grade Report", "Name: Sam Student", "Student Number: 219876543", ""]
        for (y, s), rs in _sessions(rows):
            L.append({"SU": f"SUMMER {y}", "TR": "TRANSFER CREDITS"}.get(s, f"FALL/WINTER {y}-{y + 1}"))
            L.append("Course    Credit    Title    Grade")
            for r in rs:
                L.append(f"{r.fac}/{r.subj} {r.num}   {r.credits:.2f}   {r.title.upper()}   {_grade_out(r.grade, rng, st)}")
            L.append(f"Sessional GPA: {rng.uniform(4, 9):.2f}   Cumulative GPA: {rng.uniform(4, 9):.2f}")
            L.append("Academic Decision: Eligible to proceed in Honours")
            L.append("")
    elif layout == 2:    # pipe table
        L.append("| Session | Faculty | Subject | Number | Credits | Title | Grade |")
        L.append("|---|---|---|---|---|---|---|")
        for r in rows:
            L.append(f"| {_term_label(r, st)} | {r.fac} | {r.subj} | {r.num} | {r.credits:.2f} | {r.title} | {_grade_out(r.grade, rng, 2)} |")
    elif layout == 3:    # copied from a web table (tabs), titles sometimes wrapped
        for (y, s), rs in _sessions(rows):
            L.append({"SU": f"Summer {y}", "TR": "Transfer Credit"}.get(s, f"Fall/Winter {y}-{y + 1}"))
            for r in rs:
                t = r.title
                if len(t) > 26 and rng.random() < 0.5:
                    cut = t.rfind(" ", 0, 24)
                    L.append(f"{r.fac}/{r.subj} {r.num} {r.credits:.2f}\t{t[:cut]}")
                    L.append(f"\t{t[cut + 1:]}\t{_grade_out(r.grade, rng, st)}")
                else:
                    L.append(f"{r.fac}/{r.subj} {r.num} {r.credits:.2f}\t{t}\t{_grade_out(r.grade, rng, st)}")
    elif layout == 4:    # PDF text: grade before credit, page headers, wide gaps
        L += ["UNOFFICIAL TRANSCRIPT                        Page 1 of 2", "Student: [hidden]", ""]
        for (y, s), rs in _sessions(rows):
            L.append({"SU": f"{y} Summer", "TR": "Transfer Credit Awarded"}.get(s, f"{y}-{y + 1} Fall/Winter"))
            L.append("Course              Title                                   Grade    Credit")
            for r in rs:
                L.append(f"{r.fac} {r.subj} {r.num}      {r.title:<40}  {_grade_out(r.grade, rng, st) or '':<5}   {r.credits:.2f}")
            L.append(f"   Session GPA {rng.uniform(4, 9):.2f}      Credits earned {sum(x.credits for x in rs):.2f}")
    elif layout == 5:    # bare codes, no faculty, lower case, credits sometimes missing
        for r in rows:
            g = _grade_out(r.grade, rng, st)
            cr = f" {r.credits:g}" if rng.random() < 0.6 else ""
            code = rng.choice([f"{r.subj}{r.num}", f"{r.subj} {r.num}", f"{r.subj.lower()} {r.num}"])
            L.append(f"{code}{cr} {g}".rstrip() + (f"   ({_term_label(r, st)})" if rng.random() < 0.5 else ""))
    elif layout == 6:    # prose
        for r in rows:
            g = _grade_out(r.grade, rng, 2) or "IP"
            L.append(f"{_term_label(r, st)}: {r.fac}/{r.subj} {r.num} ({r.credits:.2f} credits) - {r.title} - Grade: {g}")
    elif layout == 7:    # CSV, columns in a random order
        cols = ["Term", "Course", "Credits", "Title", "Grade"]
        rng.shuffle(cols)
        L.append(",".join(cols))
        for r in rows:
            vals = {"Term": _term_label(r, st), "Course": f"{r.fac}/{r.subj} {r.num}", "Credits": f"{r.credits:.2f}",
                    "Title": f'"{r.title}"', "Grade": _grade_out(r.grade, rng, 2) if r.grade != "IP" else ""}
            L.append(",".join(vals[c] for c in cols))
    elif layout == 8:    # semicolon CSV with split code columns
        L.append("Session;Faculty;Subject;Number;Credit;Grade")
        for r in rows:
            L.append(f"{_term_label(r, st)};{r.fac};{r.subj};{r.num};{r.credits:g};{_grade_out(r.grade, rng, 2)}")
    elif layout == 9:    # status column, title first
        for r in rows:
            status = {"IP": "Enrolled", "W": "Dropped"}.get(r.grade, "Completed")
            g = "" if r.grade in ("IP", "W") else r.grade
            L.append(f"{r.title}  {r.fac}/{r.subj} {r.num}  {r.credits:.2f}  {_term_label(r, st)}  {status}  {g}".rstrip())
    elif layout == 10:   # newest session first (York's online grade view), course and grade only
        for (y, s), rs in reversed(_sessions(rows)):
            L.append({"SU": f"SU {y}", "TR": "TRANSFER"}.get(s, f"FW {y}"))
            for r in rs:
                L.append(f"{r.fac}/{r.subj} {r.num} {r.credits:.2f} {_grade_out(r.grade, rng, st)}")
    else:                # 11: degree-progress style: 'Completed: SC/MATH 1013 3.00 (A+) FW 2023'
        for r in rows:
            g = _grade_out(r.grade, rng, 2) or "IP"
            L.append(f"- {r.fac}/{r.subj} {r.num} {r.credits:.2f} ({g}) {_term_label(r, st)}")
    return "\n".join(L)


LAYOUTS = 12


def noisy(text: str, rng: random.Random, level: float) -> str:
    """Copy/paste and OCR-style damage: extra spaces, case changes, 0/O and 1/l swaps, '+' read as 't'."""
    out = []
    for line in text.splitlines():
        if rng.random() < level:
            line = line.replace(" ", "  ", rng.randint(0, 3))
        if rng.random() < level * 0.5:
            line = line.replace("0", "O", 1)
        if rng.random() < level * 0.3:
            line = line.replace("1", "l", 1)
        if rng.random() < level * 0.3:
            line = line.replace("A+", "At").replace("B+", "B +")
        if rng.random() < level * 0.3:
            line = line.replace(".00", ".0", 1)
        out.append(line)
    return "\n".join(out)
