"""Deterministic degree audit.

The language model never decides whether a requirement is met: this module does,
from the rule tree and the transcript, and every result carries the courses it
used and the reason. Allocation follows how advisors work through a checklist:
named courses first, then credits-from lists, then free-text buckets (electives
last), then whole-degree checks (upper-level credits, total credits).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .catalog import BucketLibrary, Catalog, Course
from .codes import CourseCode, find_codes, parse_code
from .descparse import parse_description
from .freetext import Rule, interpret
from .tree import Node
from .transcript import Attempt

PHASE = {"all_of": 0, "credits_from": 1, "bucket": 2, "upper_level": 3, "total": 3, "note": 4}


@dataclass
class Result:
    node: Node
    status: str = "missing"           # met | in_progress | missing | not_chosen | info | manual
    used: list[Attempt] = field(default_factory=list)
    need: float = 0.0                 # credits still needed (after counting in-progress)
    message: str = ""
    children: list["Result"] = field(default_factory=list)
    subs: dict = field(default_factory=dict)          # required course -> attempts that substituted for it
    missing: list = field(default_factory=list)       # all_of: required courses not yet covered

    def to_dict(self) -> dict:
        return {
            "label": self.node.label or self.node.kind, "kind": self.node.kind, "rule_id": self.node.rule_id,
            "status": self.status, "need": round(self.need, 2), "message": self.message,
            "used": [f"{a.code.full} ({a.grade or 'in progress'})" for a in self.used],
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class BucketRule:
    """One free-text requirement, resolved either from rules/buckets.yaml or by the interpreter."""
    name: str
    check_fn: object
    min_areas: Optional[int] = None
    note: str = ""
    source: str = ""            # 'rules file' or 'interpreted'
    short: str = ""             # plain name ("Mathematics, 1000 level")

    def check(self, course, major, pass_fail=False):
        return self.check_fn(course, major, pass_fail)


class Auditor:
    def __init__(self, catalog: Catalog, buckets: BucketLibrary, program_faculty: str = "",
                 major_subjects: set[str] = frozenset(), choices: Optional[dict[str, str]] = None,
                 substitutes: Optional[dict[str, list[list[str]]]] = None):
        self.catalog, self.buckets = catalog, buckets
        self.fac, self.major = program_faculty, set(major_subjects)
        self.choices = choices or {}          # group label -> chosen child label (e.g. stream)
        # the program's own "Course Substitutes" table: course key -> alternatives, each a set of courses that
        # together replace it (PSYC 2020 <- [PSYC 2021 + PSYC 2022], [ECON 2500 + ECON 3500], ...)
        self.substitutes = substitutes or {}

    # ------------------------------------------------------------ buckets
    def resolve_bucket(self, n: Node):
        """Returns (BucketRule, None) or (None, reason-for-advisor)."""
        spec = self.buckets.for_text(n.text, self.fac)
        if spec is not None:
            return BucketRule(spec.name, lambda c, m, pf: spec.check(c, m, pf), spec.spec.get("min_areas"),
                              " ".join(spec.spec.get("notes", [])), "rules file", spec.name), None
        r: Rule = interpret(n.text, n.section, n.label, self.catalog.subject_names, self.catalog.subjects)
        if not r.usable:
            if r.covered:
                return None, "covered"
            if r.needs:
                why = f"needs {r.needs}, which isn't loaded yet"
            elif r.minor:
                why = "depends on your minor subject, which isn't set"
            else:
                why = "wording not understood: " + ", ".join(r.unparsed[:6])
            return None, why

        def fn(course, major, pass_fail, r=r):
            return r.check(course, major)
        return BucketRule(r.describe(), fn, None, r.note or "", "interpreted", r.short()), None

    # ------------------------------------------------------------ helpers
    def course_for(self, a: Attempt) -> Course:
        c = self.catalog.get(a.code)
        if c:
            return c
        return Course(a.code, "", parse_description(""))   # retired/unknown course: subject-level checks only

    def _matches(self, a: Attempt, codes: list[CourseCode]) -> bool:
        """The attempt is one of these courses, or a course the calendar makes equivalent to one of them
        (cross-listed, or a course credit exclusion worth at least as many credits)."""
        return any(self.match_kind(a, c) is not None for c in codes)

    def required_credits(self, c: CourseCode) -> float:
        if c.credits:
            return c.credits
        course = self.catalog.get(c)
        return course.credits if course and course.credits else 3.0

    def match_kind(self, a: Attempt, c: CourseCode) -> Optional[str]:
        """'' (same course), 'same' (cross-listed), 'exclusion' (credit exclusion) or None.

        A course credit exclusion only means "you can't get credit for both"; it is not a substitute. It is
        accepted here (marked "confirm with an advisor") only when it carries at least the required course's
        credits: HH/PSYC 2021 (3.00) never fills HH/PSYC 2020 (6.00), which needs 2021 and 2022 together
        (see the program's substitutes table)."""
        if a.code.same_course(c):
            return ""
        kind = self.catalog.equivalents(c).get(a.code.key)
        if kind == "exclusion" and a.credits + 1e-9 < self.required_credits(c):
            return None
        return kind

    def substitute_for(self, c: CourseCode, pool: list[Attempt], used_ids: set[int]) -> Optional[list[Attempt]]:
        """Attempts that together replace course c under the program's substitutes table, or None.
        Passed alternatives are preferred to ones still in progress."""
        best = None
        for alt in self.substitutes.get(c.key, []):
            got = []
            for full in alt:
                code = parse_code(full)
                if code is None:
                    break
                cands = [a for a in pool if id(a) not in used_ids and a not in got and a.code.key == code.key]
                cands.sort(key=lambda a: a.status != "passed")
                if not cands:
                    break
                got.append(cands[0])
            else:
                if got and (best is None or (all(a.status == "passed" for a in got)
                                             and not all(a.status == "passed" for a in best))):
                    best = got
        return best

    # ------------------------------------------------------------ choice groups
    def _choose(self, node: Node, pool: list[Attempt]) -> list[Node]:
        if node.mode == "all":
            return node.children
        n = int(node.mode)
        chosen = set(self.choices.get("__options__", []))
        named = [c for c in node.children if c.label and c.label in chosen]
        if named:
            return named[:n]
        wanted = self.choices.get(node.label) or self.choices.get(node.children[0].label if node.children else "")
        if wanted:
            picked = [c for c in node.children if c.label == wanted]
            if picked:
                return picked[:n]
        scored = []
        for c in node.children:
            probe = Auditor(self.catalog, self.buckets, self.fac, self.major, self.choices, self.substitutes)
            r = probe.run(c, [Attempt(a.code, a.credits, a.grade, a.status, a.term, a.pass_fail) for a in pool])
            scored.append((_progress(r), c))
        scored.sort(key=lambda t: -t[0])
        return [c for _, c in scored[:n]]

    # ------------------------------------------------------------ main
    def run(self, root: Node, attempts: list[Attempt]) -> Result:
        pool = [a for a in attempts if a.counts]
        used_ids: set[int] = set()
        results: dict[int, Result] = {}

        def build(node: Node, active: bool) -> Result:
            r = Result(node)
            results[id(node)] = r
            if node.kind == "group":
                chosen = self._choose(node, pool) if active else []
                for c in node.children:
                    cr = build(c, active and any(c is x for x in chosen))
                    r.children.append(cr)
                if not active:
                    r.status = "not_chosen"
            elif not active:
                r.status = "not_chosen"
            return r

        top = build(root, True)
        leaves = [n for n in root.walk() if n.kind != "group" and results[id(n)].status != "not_chosen"]
        ordered = sorted(leaves, key=lambda n: (PHASE.get(n.kind, 5),
                                                 1 if (n.kind == "bucket" and _is_elective(n)) else 0))
        for n in ordered:
            self._eval_leaf(n, results[id(n)], pool, used_ids)
        _rollup(top)
        from .suggest import link_parents
        return link_parents(top)

    def _take(self, pool, used_ids, pred, need):
        got, credits = [], 0.0
        for status in ("passed", "in_progress"):
            for a in pool:
                if credits >= need > 0:
                    break
                if id(a) in used_ids or a.status != status or not pred(a):
                    continue
                got.append(a)
                credits += a.credits
        for a in got:
            used_ids.add(id(a))
        return got

    def _eval_leaf(self, n: Node, r: Result, pool, used_ids):
        if n.kind == "note":
            r.status, r.message = "info", n.text
            return
        if n.kind == "all_of":
            # one attempt per listed course: the course itself first, then a cross-listed one, then an exclusion;
            # passed before in progress. (Taking every matching attempt used to swallow, e.g., PSYC 3010 into
            # "Required courses" because it is equivalent to PSYC 2030, which the student had already passed.)
            got, missing = [], []
            for c in n.courses:
                cands = [a for a in pool if id(a) not in used_ids and a.status in ("passed", "in_progress")
                         and self.match_kind(a, c) is not None]
                cands.sort(key=lambda a: ({"": 0, "same": 1}.get(self.match_kind(a, c), 2), a.status != "passed"))
                if cands:
                    used_ids.add(id(cands[0]))
                    got.append(cands[0])
                else:
                    missing.append(c.full)
            r.subs = {}
            for c in [c for c in n.courses if c.full in missing]:
                sub = self.substitute_for(c, pool, used_ids)
                if sub:
                    for a in sub:
                        used_ids.add(id(a))
                    got = got + sub
                    r.subs[c.full] = sub
                    missing.remove(c.full)
            r.used, r.missing = got, list(missing)
            r.need = sum(self.required_credits(c) for c in n.courses if c.full in missing)
            r.status = _status(got, missing_any=bool(missing))
            r.message = "Still to take: " + ", ".join(missing) if missing else "All listed courses done."
            if r.subs:
                r.message += " Substitutes used (from the program's substitutes table): " + "; ".join(
                    f"{k} by {' + '.join(a.code.full for a in v)}" for k, v in r.subs.items()) + "."
            return
        if n.kind == "credits_from":
            got = self._take(pool, used_ids, lambda a: self._matches(a, n.courses), n.credits)
            self._credit_result(r, got, n.credits)
            return
        if n.kind == "bucket":
            spec, why = self.resolve_bucket(n)
            if spec is None and why == "covered":
                r.status = "info"
                r.message = "Covered by the other program you're enrolled in (double major or major/minor); nothing extra to take here."
                return
            if spec is None:
                r.status = "manual"
                r.need = n.credits
                r.message = f"Confirm with an advisor ({why}): “{n.text[:160]}”"
                return
            pred = lambda a: spec.check(self.course_for(a), self.major, a.pass_fail)[0]
            got = self._take(pool, used_ids, pred, n.credits)
            self._credit_result(r, got, n.credits)
            areas = {self.course_for(a).subject_full for a in got if a.status == "passed"}
            if spec.min_areas and r.status == "met" and len(areas) < spec.min_areas:
                r.status = "missing"
                r.message = (f"Credits are there, but they come from {len(areas)} area(s); "
                             f"{spec.name} needs at least {spec.min_areas} different areas.")
            else:
                r.message = f"{r.message} — counts: {spec.name}" + (f". {spec.note}" if spec.note and spec.source == "interpreted" else "")
            return
        if n.kind in ("upper_level", "total"):
            lvl = 3000 if n.kind == "upper_level" else 0
            subj = total_subjects(n.text, self.catalog.subjects) if n.kind == "total" else set()
            ok = [a for a in pool if a.code.level >= lvl and (not subj or a.code.subj in subj)]
            done = sum(a.credits for a in ok if a.status == "passed")
            ip = sum(a.credits for a in ok if a.status == "in_progress")
            r.need = max(0.0, n.credits - done - ip)
            r.status = "met" if done >= n.credits else ("in_progress" if done + ip >= n.credits else "missing")
            what = f"{'/'.join(sorted(subj))} credits" if subj else "credits"
            r.message = f"{done:g} of {n.credits:g} {what} done" + (f", {ip:g} in progress" if ip else "")

    @staticmethod
    def _credit_result(r: Result, got: list[Attempt], need: float):
        done = sum(a.credits for a in got if a.status == "passed")
        ip = sum(a.credits for a in got if a.status == "in_progress")
        r.used, r.need = got, max(0.0, need - done - ip)
        r.status = "met" if done >= need else ("in_progress" if done + ip >= need else "missing")
        r.message = f"{done:g} of {need:g} credits" + (f" (+{ip:g} in progress)" if ip else "")


def total_subjects(text: str, known: set) -> set:
    """Subjects a "total" rule is limited to: "...total of at least 53 credits from EECS courses" -> {"EECS"},
    "credits from biology (SC/BIOL) courses, as required for an overall total..." -> {"BIOL"}. Empty = any course."""
    found = set()
    for phrase in re.findall(r"credits? (?:from|in) ([^;.,]{0,40}?)courses", text or ""):
        found |= {s for s in re.findall(r"(?:[A-Z]{2}/)?([A-Z]{2,4})\b", phrase) if s in known}
    return found


def _is_elective(n: Node) -> bool:
    return "elective" in (n.text + n.label).lower()


def _status(got: list[Attempt], missing_any: bool) -> str:
    if missing_any:
        return "missing"
    return "in_progress" if any(a.status == "in_progress" for a in got) else "met"


def _rollup(r: Result):
    if r.node.kind != "group" or r.status == "not_chosen":
        return
    for c in r.children:
        _rollup(c)
    active = [c for c in r.children if c.status not in ("not_chosen", "info")]
    r.need = sum(c.need for c in active)
    if not active:
        r.status = "info"
    elif all(c.status == "met" for c in active):
        r.status = "met"
    elif all(c.status in ("met", "in_progress") for c in active):
        r.status = "in_progress"
    elif any(c.status == "manual" for c in active) and all(c.status in ("met", "in_progress", "manual") for c in active):
        r.status = "manual"
    else:
        r.status = "missing"


def _progress(r: Result) -> float:
    """Share of an option already done (partial credit), used to guess which stream/option a student is on."""
    leaves = [x for x in _iter(r) if x.node.kind not in ("group", "note")]
    if not leaves:
        return 0.0
    total = 0.0
    for x in leaves:
        n = x.node
        if n.kind == "all_of" and n.courses:
            total += (len(n.courses) - len(x.missing)) / len(n.courses)
        elif n.credits:
            total += min(1.0, sum(a.credits for a in x.used) / n.credits)
        else:
            total += 1.0 if x.status == "met" else 0.0
    return total / len(leaves)


def _iter(r: Result):
    yield r
    for c in r.children:
        yield from _iter(c)


def infer_major_subjects(tree: Node, program_code: str = "", known_subjects: set[str] = frozenset()) -> set[str]:
    """Best guess at the student's major subject(s), shown to the student so they can correct it.

    1. Program code suffix if it is a real subject ('AP-ANTH' -> ANTH).
    2. Otherwise the most common subject among named courses in the major section(s)
       (Data Science BSc: 15 MATH, 3 EECS, 3 ITEC ... -> MATH).
    """
    suffix = program_code.split("-")[-1].upper() if program_code else ""
    if suffix and suffix in known_subjects:
        return {suffix}
    counts: dict[str, int] = {}
    sections = [s for s in tree.children if "major" in s.label.lower()] or tree.children
    for s in sections:
        for n in s.walk():
            for c in n.courses:
                counts[c.subj] = counts.get(c.subj, 0) + 1
    if not counts:
        return set()
    top = max(counts.values())
    return {s for s, v in counts.items() if v >= 0.6 * top}


# ---------------------------------------------------------------- program-wide rules
# The requirement tree covers courses and credits. Graduation also depends on rules that sit in calendar notes
# and program fields: grade point average, residency, upper-level credits, minimum grades. Each one is either
# checked here or listed as "not checked", so nothing binding is silently skipped.
_BINDING = re.compile(r"\b(must|minimum|at least|required|requires|no more than|not more than|maximum|may not|"
                      r"cannot|grade point average|gpa)\b", re.I)
_ADVICE = re.compile(r"\b(strongly )?recommended\b|\bit is advised\b|\bencouraged\b", re.I)


def note_kind(text: str) -> str:
    """'upper_level' / 'min_grade' when degree_checks can check it, 'binding' when it can't, else 'info'."""
    t = (text or "").lower()
    if _upper_level_rule(text or ""):     # original case: the subject-rubric check ("from SOSC") needs capitals
        return "upper_level"
    if re.search(r"minimum grade of [a-e][+]?", t) and find_codes(text):
        return "min_grade"
    if _BINDING.search(t) and not (_ADVICE.search(t) and not re.search(r"\bmust\b", t)):
        return "binding"
    return "info"


def _norm_levels(t: str) -> str:
    return re.sub(r"(\d000)[- ]levels?,? (or|and) (?:at the )?(\d000)[- ]levels?", r"\1 or \3 level", t)


# wording that makes an upper-level sentence about part of the degree (the major, a certificate, a teaching
# subject, credits on top of another rule, a listed requirement row), not the whole degree
_NOT_WHOLE_DEGREE = re.compile(r"\b(major|minor|within the|of the \d+ [a-z]+ credits|additional|certificate|teaching|"
                               r"subject area|of these|total of \d+ credits|from the following types of courses)\b")


def _upper_level_rule(t: str) -> Optional[tuple[float, float]]:
    """(credits at 3000/4000, of which at 4000) for a whole-degree upper-level sentence, else None.
    Subject- or major-specific versions ("within the 42 biology credits ...") are not whole-degree rules."""
    if re.search(r"\bfrom [A-Z]{3,4}\b", t):          # "6.00 credits from SOSC ...": a subject rule
        return None
    t = _norm_levels(t.lower())
    if _NOT_WHOLE_DEGREE.search(t) or find_codes(t.upper()):
        return None
    num = r"(?<![\d.])(\d+)(?:\.\d+)?"
    m = (re.search(num + r" credits?\b[^.;]*?\bat the 3000 or 4000 level", t)
         or re.search(num + r" credits?\b[^.;]*?\bat the 3000[- ]level or (?:above|higher)", t))
    if not m or float(m.group(1)) < 6:
        return None
    m4 = (re.search(r"(?:including|of which) at least (\d+)(?: credits?)?[^.;]{0,30}? at the 4000[- ]level", t)
          or re.search(r"(?:at least|no fewer than|a minimum of) (\d+) (?:credits? )?(?:of which )?(?:must be )?"
                       r"(?:taken )?at the 4000[- ]level", t))
    return float(m.group(1)), float(m4.group(1)) if m4 else 0.0


def _points() -> dict:
    from . import reference as _ref
    try:
        return {k: float(v) for k, v in _ref.as_map("grade_points").items()}
    except KeyError:
        return {}


def estimate_gpa(attempts) -> tuple[Optional[float], float]:
    """Credit-weighted grade point average over letter-graded York courses (failed ones included), with the
    credits it covers. Pass/fail, transfer, withdrawn, NCR and in-progress courses have no grade points."""
    pts = _points()
    num = den = 0.0
    for a in attempts:
        g = (a.grade or "").upper()
        if g in pts and a.status in ("passed", "failed") and a.source == "york" and not a.pass_fail:
            num += pts[g] * a.credits
            den += a.credits
    return (round(num / den, 2) if den else None), den


def _letter(gpa: float) -> str:
    for k, v in sorted(_points().items(), key=lambda kv: -kv[1]):
        if gpa >= v:
            return k
    return ""


def _sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.;])\s+(?=[A-Z])", text or "") if x.strip()]


_SUBSET = re.compile(r"in these courses|certificate|in the \d+ (?:york university )?"
                     r"credits|major grade point|in (?:the|their) major|co-registration|over the \d+", re.I)
_MAJOR_AVG = re.compile(r"major (?:grade point )?average|cumulative major average|average in (?:the|their) major", re.I)


def _overall_gpa(sentence: str) -> Optional[float]:
    """The overall cumulative GPA a sentence asks for (5.0 / 5.00), or None. GPAs over a subset of courses
    (a certificate's courses, the major) are not the overall average and are left to an advisor."""
    if _SUBSET.search(sentence):
        return None
    m = re.search(r"(?:gr\w+ point average|\bgpa\b)[^.;]{0,60}?\b(\d\.\d{1,2})\b", sentence, re.I)
    return float(m.group(1)) if m else None


_YEAR_BANDS = {1: (0, 23), 2: (24, 53), 3: (54, 83), 4: (84, 10 ** 6)}      # York year level by credits earned


def _progression_table(text: str) -> list[tuple[int, int, float]]:
    """(credits from, credits to, minimum overall GPA) rows from the three ways York calendars write it:
    'YEAR LEVEL CREDITS EARNED ... 1 0 to 23 4.00 2 24 to 53 4.25 ... 4 84 or more 5.00' (Health),
    'YEAR CUMULATIVE OVERALL AVERAGE 1 4.00 2 4.25 3 4.80 4 5.00' (Science; York's credit bands per year),
    'Fewer than 24 - 4.00 Fewer than 54 - 4.25 Fewer than 84 4.50 4.80 At least 84 5.00 5.00' (Glendon: major
    and overall columns; the overall one is used)."""
    g = r"(\d\.\d{1,2})(?:\s+(\d\.\d{1,2}))?"         # one GPA column, or major + overall (the last is overall)
    last = lambda a, b: float(b or a)
    rows = [(int(lo), int(hi), last(a, b)) for _, lo, hi, a, b in
            re.findall(r"\b([1-4])\s+(\d+)\s*(?:to|-|–)\s*(\d+)\s+" + g, text)]
    rows += [(int(lo), 10 ** 6, last(a, b)) for _, lo, a, b in
             re.findall(r"\b([1-4])\s+(\d+)\s*(?:or more|\+)\s+" + g, text)]
    rows += [(0, int(n) - 1, last(a, b)) for _, n, a, b in
             re.findall(r"\b([1-4])\s+fewer than\s+(\d+)\s+" + g, text, re.I)]
    if rows:
        return sorted(rows)
    m = re.search(r"\b1\s+(\d\.\d{1,2})\s+2\s+(\d\.\d{1,2})\s+3\s+(\d\.\d{1,2})\s+4\s+(\d\.\d{1,2})", text)
    if m and re.search(r"\byear\b", text, re.I):
        return [(*_YEAR_BANDS[i + 1], float(g)) for i, g in enumerate(m.groups())]
    lo, out = 0, []
    for kind, n, last in re.findall(r"(fewer than|at least)\s+(\d+)\s+(?:-|\d\.\d{1,2})\s+(\d\.\d{1,2})", text, re.I):
        n = int(n)
        if kind.lower() == "fewer than":
            out.append((lo, n - 1, float(last)))
            lo = n
        else:
            out.append((n, 10 ** 6, float(last)))
    return out


def _upper_check(cid, need3, need4, passed, ip, source):
    d3, i3, d4, i4 = passed(3000), ip(3000), passed(4000), ip(4000)
    ok = d3 >= need3 and d4 >= need4
    soon = d3 + i3 >= need3 and d4 + i4 >= need4
    msg = f"{d3:g} of {need3:g} credits at the 3000/4000 level" + (f" (+{i3:g} in progress)" if i3 else "")
    if need4:
        msg += f"; {d4:g} of {need4:g} at the 4000 level" + (f" (+{i4:g} in progress)" if i4 else "")
    return _check(cid, "Upper-level credits", "met" if ok else ("in_progress" if soon else "missing"), msg + ".", source)


def _check(cid, title, status, message, source=""):
    return {"id": cid, "title": title, "status": status, "message": message, "source": source[:400]}


def degree_checks(policy: dict, result: Result, attempts) -> list[dict]:
    """Program-wide rules: upper-level credits (from notes), minimum grades, GPA to graduate, GPA to continue,
    residency, and every other binding note as 'not_checked'. Statuses: met, in_progress, missing, unknown
    (needs information the student didn't give, e.g. letter grades), not_checked (the tool can't read it)."""
    policy = policy or {}
    out = []
    counted = [a for a in attempts if a.counts]
    passed = lambda lvl=0: sum(a.credits for a in counted if a.status == "passed" and a.code.level >= lvl)
    ip = lambda lvl=0: sum(a.credits for a in counted if a.status == "in_progress" and a.code.level >= lvl)
    gpa, gpa_credits = estimate_gpa(attempts)
    has_upper_node = any(r.node.kind == "upper_level" and r.status != "not_chosen" for r in _iter(result))

    notes = [r.node for r in _iter(result) if r.node.kind == "note" and r.status != "not_chosen"]
    for n in notes:
        kind = note_kind(n.text)
        section = n.rule_id.split(":")[0] if ":" in n.rule_id else ""
        if kind == "upper_level" and section and not re.search(r"upper|degree|general|graduat|program|total", section, re.I):
            kind = "binding"           # an upper-level rule inside the major (or another part): not the whole degree
        rule = _upper_level_rule(n.text) if kind == "upper_level" else None
        if rule and not has_upper_node:
            need3, need4 = rule
            out.append(_upper_check(f"upper:{n.rule_id}", need3, need4, passed, ip, n.text))
            has_upper_node = True
        elif kind == "min_grade":
            need = re.search(r"minimum grade of ([a-e][+]?)", n.text.lower()).group(1).upper()
            pts = _points()
            rows, status = [], "met"
            for code in find_codes(n.text):
                taken = [a for a in attempts if a.code.key == code.key and a.status in ("passed", "in_progress", "failed")]
                if not taken:
                    rows.append(f"{code.full}: not taken yet")
                    status = "missing" if status != "unknown" else status
                    continue
                a = taken[-1]
                g = (a.grade or "").upper()
                if a.status == "in_progress":
                    rows.append(f"{code.full}: in progress")
                    status = "in_progress" if status == "met" else status
                elif g in pts and need in pts:
                    if pts[g] < pts[need]:
                        rows.append(f"{code.full}: below {need}")
                        status = "missing"
                    else:
                        rows.append(f"{code.full}: {need} or better")
                else:
                    rows.append(f"{code.full}: passed, grade not given")
                    status = "unknown" if status in ("met", "in_progress") else status
            out.append(_check(f"mingrade:{n.rule_id}", f"Minimum grade of {need}", status,
                              "; ".join(rows) + "." + (" Add your letter grades to check this." if status == "unknown" else ""),
                              n.text))
        elif kind == "binding":
            title = ("Enrolment rule this tool doesn't check" if re.search(r"eligible to (?:enrol|register)", n.text, re.I)
                     else "Calendar rule this tool doesn't check")
            out.append(_check(f"note:{n.rule_id}", title, "not_checked", n.text, n.text))

    grad = policy.get("graduation", "")
    gpa_done = False
    for sent in _sentences(grad):
        low = sent.lower()
        need = _overall_gpa(sent)
        if _MAJOR_AVG.search(sent):
            out.append(_check("policy:graduation-major-average", "Average in the major (not checked)", "not_checked",
                              "This program also sets a minimum average in the major, which this tool doesn't "
                              "calculate. Ask an advisor.", sent))
        if need is not None and not gpa_done:
            gpa_done = True
            title = f"Grade point average to graduate ({need:.2f})"
            if gpa is None:
                out.append(_check("gpa:graduation", title, "unknown",
                                  "Needs letter grades. Add them (step 3) to estimate your average; your official "
                                  "GPA is on your York record.", sent))
            else:
                out.append(_check("gpa:graduation", title, "met" if gpa >= need else "missing",
                                  f"Your average from the grades entered is about {gpa:.2f} ({_letter(gpa)}) over "
                                  f"{gpa_credits:g} credits; {need:.2f} is needed. This is an estimate: your official "
                                  "GPA is on your York record.", sent))
        elif _upper_level_rule(sent) and not has_upper_node:
            need3, need4 = _upper_level_rule(sent)
            out.append(_upper_check("upper:graduation", need3, need4, passed, ip, sent))
            has_upper_node = True
        elif re.search(r"total of at least \d+ credits|at least \d+ credits which meet", low) and not re.search(
                r"average|grade|level|major", low):
            continue                                  # total credits: already a requirement in the checklist
        elif _BINDING.search(sent) and not _ADVICE.search(sent):
            out.append(_check("policy:graduation", "Graduation rule this tool doesn't check", "not_checked", sent, sent))

    cont = policy.get("continuing", "")
    if cont:
        rows = _progression_table(cont)
        earned = passed(0)
        row = next(((lo, hi, g) for lo, hi, g in rows if lo <= earned <= hi), None)
        if row:
            lo, hi, need = row
            band = f"{lo}–{hi}" if hi < 10 ** 6 else f"{lo} or more"
            title = f"Grade point average to continue ({band} credits: {need:.2f})"
            if gpa is None:
                out.append(_check("gpa:continuing", title, "unknown",
                                  f"With {earned:g} credits earned, the calendar asks for a cumulative average of at "
                                  f"least {need:.2f} to stay in this program. Add letter grades to estimate yours.", cont))
            else:
                out.append(_check("gpa:continuing", title, "met" if gpa >= need else "missing",
                                  f"With {earned:g} credits earned you need at least {need:.2f}; your estimated "
                                  f"average is {gpa:.2f}. If it's below, ask an advisor about academic standing.", cont))
        if _MAJOR_AVG.search(cont):
            out.append(_check("policy:major-average", "Average in the major (not checked)", "not_checked",
                              "This program also sets a minimum average in the major, which this tool doesn't "
                              "calculate. Ask an advisor.", cont))
        elif not row and _BINDING.search(cont):
            out.append(_check("policy:continuing", "Rule to stay in the program this tool doesn't check",
                              "not_checked", cont, cont))

    res = policy.get("residency", "")
    if res:
        mn = re.search(r"minimum of (\d+) (?:course )?credits", res, re.I)
        half = re.search(r"half|50 per ?cent", res, re.I)
        york = sum(a.credits for a in counted if a.source == "york")
        york_done = sum(a.credits for a in counted if a.source == "york" and a.status == "passed")
        transfer = sum(a.credits for a in counted if a.source == "transfer")
        if mn:
            need = float(mn.group(1))
            status = "met" if york_done >= need else ("in_progress" if york >= need else "missing")
            msg = f"{york_done:g} credits taken at York" + (f" (+{york - york_done:g} in progress)" if york > york_done else "") \
                + f"; at least {need:g} must be York credits."
            if half:
                over = []
                for sec in result.children:
                    lab = (sec.node.label or "").lower()
                    if "major" in lab and "outside" not in lab and sec.node.credits:
                        tr = sum(a.credits for r in _iter(sec) for a in r.used if a.source == "transfer")
                        if tr > sec.node.credits / 2:
                            over.append(f"{tr:g} of the {sec.node.credits:g} {sec.node.label} credits are transfer "
                                        "credits (at most half may be)")
                if over:
                    status = "missing"
                    msg += " " + "; ".join(over) + "."
                elif transfer:
                    msg += f" Your {transfer:g} transfer credits are within the half-of-the-major limit as counted here."
            out.append(_check("residency", "Credits taken at York (residency)", status, msg, res))
        elif _BINDING.search(res):
            out.append(_check("policy:residency", "Residency rule this tool doesn't check", "not_checked", res, res))
    return out
