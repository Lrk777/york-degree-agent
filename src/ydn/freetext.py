"""Interpret free-text requirement rules into course filters.

York's calendar has hundreds of free-text rules ("additional credits at the 3000 or
4000 level in anthropology", "outside the major", "non-MATH credits", "free
electives"). Most are built from a few parts:

  scope  – which courses: any / the major / outside the major / named subjects /
           science disciplines outside the major / not-these-subjects
  level  – which levels: "at the 3000 level", "3000 or 4000", "3000 level or above", "any level"
  extras – minimum grade, notes

General-education categories (humanities / social science / natural science / modes of
reasoning), foundational-science lab courses, 1000-level math and computer science are
checked from the official lists (see the constants below). Rules with a category we still
can't check (language groups, internationally-oriented lists, program group lists) are
reported as "needs a list" and go to an advisor. If a rule has wording we don't understand, it is NOT guessed:
the result is marked unparsed and shown to the student as "confirm with an advisor".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

LEVELS = (1000, 2000, 3000, 4000)

# Science disciplines as listed in the calendar ("computer science, kinesiology and
# health science, psychology, biology, biochemistry, biophysics, chemistry, environmental
# biology, earth and atmospheric science, geography, physics and astronomy, science and
# technology studies"). Faculty-qualified codes.
SCIENCE_SUBJECTS = {"LE/EECS", "HH/KINE", "HH/PSYC", "SC/BIOL", "SC/BCHM", "SC/BPHS", "SC/CHEM", "SC/ENVB",
                    "LE/ESSE", "SC/GEOG", "SC/PHYS", "SC/STS", "SC/MATH", "SC/NRSC"}

# ---------------------------------------------------------------- general education
# York's general-education categories are course rubrics: humanities = HUMA, social science = SOSC,
# natural science = NATS, modes of reasoning = MODR (LA&PS, Science BA and Glendon checklists).
GEN_ED_CATEGORIES = {"humanities": "HUMA", "social science": "SOSC", "natural science": "NATS",
                     "modes of reasoning": "MODR"}
# LA&PS also approves some non-rubric courses; their calendar description says so,
# e.g. "This is an approved LA&PS General Education course: Humanities".
_LAPS_TAG = re.compile(r"approved LA&PS General Education course:?\s*(humanities|social science)?", re.I)
# Faculty of Health courses approved as substitutes for social science general education
# (https://www.yorku.ca/health/general-education-approvedhhcourses/, checked 2026-11-29).
HH_GEN_ED = {"HH/GH 1010", "HH/GH 1011", "HH/HLST 1010", "HH/HLST 1011", "HH/IHST 1020", "HH/IPH 1000",
             "HH/IPH 1100", "HH/KINE 1000", "HH/KINE 1020"}
# Faculty of Science "foundational science": 1000-level courses with laboratories in biology, chemistry,
# physics (Faculty of Science / Lassonde BSc degree checklists 2023-24 and 2024-25, checked 2026-11-29).
FOUNDATIONAL_SCIENCE = {"SC/BIOL 1000", "SC/BIOL 1001", "SC/CHEM 1000", "SC/CHEM 1001", "SC/CHEM 1100",
                        "SC/PHYS 1010", "SC/PHYS 1011", "SC/PHYS 1012", "SC/PHYS 1410", "SC/PHYS 1411",
                        "SC/PHYS 1412", "SC/PHYS 1420", "SC/PHYS 1421", "SC/PHYS 1422", "SC/PHYS 1800",
                        "SC/PHYS 1801", "LE/ESSE 1012"}
_LAB_AREAS = {"biology": "BIOL", "chemistry": "CHEM", "physics": "PHYS"}
# "excluding remedial courses" (Faculty of Science and Glendon BSc general education)
REMEDIAL_MATH = {"SC/MATH 1510", "SC/MATH 1515", "SC/MATH 1520", "GL/MATH 1670"}
# Plain-English discipline names the calendar uses that aren't York subject names
ALIASES = {"computer science": {"LE/EECS"}, "mathematics": {"SC/MATH", "GL/MATH"}}

_NEEDS_LIST = [
    (r"general education", "the Faculty's approved general-education course list"),
    (r"humanities category|social science category|natural science category|modes of reasoning|"
     r"humanities or social science or natural science|humanities, (?:modes|natural)|\bNATS\b",
     "the general-education category lists (humanities / social science / natural science)"),
    (r"internationally[- ]oriented|pre-approved", "the program's pre-approved course list"),
    (r"laborator", "the list of courses with laboratories"),
    (r"\bgroup \d", "the program's course group lists"),
    (r"modern language|language study|taught in french|in french|language transfer|translation",
     "language course rules"),
    (r"exchange", "exchange-term rules"),
    (r"interdisciplinary program|teaching subject", "program-specific lists"),
    (r"in consultation with|approved by|permission", "approval by the department"),
]
_META = [
    (r"deemed fulfilled by the other program", "covered"),
    (r"should first be taken to fulfil", None),        # ordering advice on an elective block
]
_FILLER = set("""credits credit additional at the level levels or and above higher in from of courses course to be
must which including include least a an any other for this that with are is fulfil fulfill
upper-level upper requirement requirements total overall chosen selected students may can used
series rubric i.e. offered by e.g. normally subject area areas following plus up also one two three
six nine twelve n their your his her it its as such on within inside both either each no more than
counting towards toward count counts satisfy satisfied minimum maximum complete completed courses.
discipline disciplines studies study major minor outside excluding except non free choice elective
electives department departments faculty faculties program programs degree seminar seminars offerings
offering will""".split())


@dataclass
class Rule:
    any: bool = False
    major: bool = False
    minor: bool = False
    outside_major: bool = False
    science_outside_major: bool = False
    subjects: set[str] = field(default_factory=set)          # 'AP/ANTH' or bare 'ANTH'
    exclude_subjects: set[str] = field(default_factory=set)
    faculties: set[str] = field(default_factory=set)
    levels: Optional[set[int]] = None
    min_grade: Optional[str] = None
    needs: Optional[str] = None          # a list we don't have -> advisor
    note: Optional[str] = None
    unparsed: list[str] = field(default_factory=list)
    courses: set[str] = field(default_factory=set)            # named courses that count ('SC/BIOL 1000')
    exclude_courses: set[str] = field(default_factory=set)
    gen_ed: set[str] = field(default_factory=set)             # general-education categories ('humanities')
    covered: bool = False                                      # "deemed fulfilled by the other program"
    label: str = ""                                            # plain name for special lists

    @property
    def usable(self) -> bool:
        has_scope = self.any or self.major or self.outside_major or self.science_outside_major or bool(self.subjects) \
            or bool(self.faculties) or bool(self.exclude_subjects) or bool(self.courses)
        return self.needs is None and not self.unparsed and not self.minor and has_scope and not self.covered

    def _level_text(self) -> str:
        if not self.levels:
            return ""
        return "/".join(str(x) for x in sorted(self.levels)) + " level"

    def short(self) -> str:
        """A plain name for the kind of courses this rule takes ("Mathematics, 1000 level")."""
        lv = self._level_text()
        if self.label:
            name = self.label
        elif self.gen_ed:
            name = " / ".join(c.capitalize() for c in sorted(self.gen_ed)) + " (general education)"
        elif self.science_outside_major:
            name = "Science outside the major"
        elif self.outside_major:
            name = "Courses outside the major"
        elif self.major:
            name = "Courses in the major"
        elif self.subjects:
            alias = [k for k, v in ALIASES.items() if self.subjects <= v]
            name = alias[0].capitalize() if alias else ", ".join(sorted(self.subjects)) + " courses"
        elif self.any:
            name = "Electives"
        elif self.courses:
            name = "Listed courses"
        else:
            name = "Credits"
        return f"{name}, {lv}" if lv else name

    def describe(self) -> str:
        parts = []
        if self.label:
            parts.append(self.label)
        elif self.gen_ed:
            parts.append("general education: " + " / ".join(
                f"{c} ({GEN_ED_CATEGORIES[c]})" for c in sorted(self.gen_ed)))
        elif self.courses:
            parts.append(f"one of {len(self.courses)} listed courses")
        if self.any:
            parts.append("any course")
        if self.major:
            parts.append("courses in your major")
        if self.outside_major:
            parts.append("courses outside your major")
        if self.science_outside_major:
            parts.append("science courses outside your major")
        if self.subjects and not self.gen_ed:
            parts.append("courses in " + ", ".join(sorted(self.subjects)))
        if self.faculties:
            parts.append("courses offered by " + ", ".join(sorted(self.faculties)))
        if self.exclude_subjects:
            parts.append("not " + ", ".join(sorted(self.exclude_subjects)))
        if self.levels:
            parts.append("at the " + self._level_text())
        if self.exclude_courses:
            parts.append("not " + ", ".join(sorted(self.exclude_courses)))
        return "; ".join(parts) or "unclear"

    # ---------------------------------------------------------------- matching
    def check(self, course, major_subjects: set[str]) -> tuple[bool, str]:
        code = course.code
        subj_full = f"{code.fac}/{code.subj}" if code.fac else code.subj
        in_major = code.subj in {m.split("/")[-1] for m in major_subjects}
        if code.full in self.exclude_courses or code.key in self.exclude_courses:
            return False, f"{code.full} is specifically excluded"
        if self.levels and code.level not in self.levels:
            return False, f"is {code.level}-level; needs {'/'.join(str(x) for x in sorted(self.levels))}"
        if self.gen_ed:
            if code.fac == "GS":
                return False, "graduate course"
            if code.subj in self.subjects:
                cat = [c for c in self.gen_ed if GEN_ED_CATEGORIES[c] == code.subj]
                return True, f"{subj_full} is {cat[0] if cat else 'a'} general education"
            if code.full in self.courses:
                return True, f"{code.full} is an approved substitute"
            m = _LAPS_TAG.search(getattr(course.desc, "text", "") or "")
            if m and (not m.group(1) or m.group(1).lower() in self.gen_ed):
                return True, "its calendar description says it's an approved LA&PS general education course"
            return False, "not in a general education category this rule accepts"
        if self.courses and not (self.subjects or self.any or self.major or self.outside_major):
            return (True, f"{code.full} is on the list") if code.full in self.courses \
                else (False, "not on the list of courses for this requirement")
        if code.subj in {s.split("/")[-1] for s in self.exclude_subjects if "/" not in s} or subj_full in self.exclude_subjects:
            return False, f"{code.subj} courses are excluded"
        if self.outside_major and in_major:
            return False, f"{code.subj} is your major"
        if self.science_outside_major:
            if subj_full not in SCIENCE_SUBJECTS or in_major:
                return False, "not a science discipline outside your major"
            return True, f"{subj_full} is a science discipline outside your major"
        if self.major:
            return (True, f"{code.subj} is your major") if in_major else (False, f"{code.subj} is not your major")
        if self.subjects:
            ok = subj_full in self.subjects or code.subj in self.subjects
            return (True, f"{subj_full} matches") if ok else (False, f"needs {', '.join(sorted(self.subjects))}")
        if self.faculties:
            ok = (code.fac or "") in self.faculties
            return (True, f"offered by {code.fac}") if ok else (False, f"needs a {'/'.join(self.faculties)} course")
        if self.any or self.outside_major or self.exclude_subjects:
            return True, "counts as " + ("an elective" if self.any else "a course outside your major")
        return False, "rule unclear"


def _strip_subclauses(t: str) -> tuple[str, list[str]]:
    """'..., including at least 6 credits at the 4000 level' / 'of which three credits must be at the
    2000 level or above' are extra conditions on part of the credits, not on the whole rule."""
    notes = []
    for pat in (r",?\s*(?:normally )?including at least [^.;]*", r",?\s*of which [^.;]*", r",?\s*with no more than [^.;]*"):
        for m in re.finditer(pat, t):
            notes.append(m.group(0).strip(" ,"))
        t = re.sub(pat, " ", t)
    return t, notes


def _levels(text: str) -> Optional[set[int]]:
    t = text.lower()
    if re.search(r"\bany level\b", t):
        return None
    m = re.search(r"at the ([0-9#,/&\s]*(?:(?:or|and)[0-9#,/&\s]*)*)-?\s*levels?\b(\s*or (?:above|higher))?", t)
    if m and re.search(r"\d000", m.group(1)):
        nums = sorted({int(x) * 1000 for x in re.findall(r"(\d)000", m.group(1))})
        if m.group(2):
            return {x for x in LEVELS if x >= min(nums)}
        return set(nums)
    m2 = re.search(r"(\d)000[- ]level or (?:above|higher)", t)
    if m2:
        return {x for x in LEVELS if x >= int(m2.group(1)) * 1000}
    if re.search(r"upper[- ]level", t):
        return {3000, 4000}
    return None


def _gen_ed_rule(t: str, ctx: str) -> Optional[Rule]:
    """General-education category rules ("from humanities, modes of reasoning, natural science, social
    science", "the social science category from the ... approved list", "at the 1000 level in approved
    Faculty of Health general education")."""
    if t.count(";") >= 3:               # a long list of disciplines (engineering complementary studies), not categories
        return None
    t = re.sub(r"not listed as (?:either )?satisfying[^.;]*", " ", t)
    cats = {c for c in GEN_ED_CATEGORIES if re.search(rf"\b{c}s?\b", t)}
    hh = "faculty of health general education" in t
    if not cats and not hh:
        return None
    if not (hh or re.search(r"general education|categor|\((?:huma|sosc|nats|modr)\)", t)
            or "general education" in ctx):
        return None
    r = Rule(any=False)
    if hh and not cats:
        # The calendar has two identical lines here: one is the humanities block and one the social science block.
        cats = {"humanities", "social science"}
        r.note = "The Faculty of Health asks for 6 credits of humanities and 6 of social science; this line doesn't say which, so either counts here."
    r.gen_ed = cats
    r.subjects = {GEN_ED_CATEGORIES[c] for c in cats}
    if "social science" in cats and (hh or "health" in ctx):
        r.courses |= HH_GEN_ED
    r.levels = _levels(t)
    if r.levels is None:
        lv = re.findall(r"\b(\d)000-level\b", t)        # "any other 1000-level social sciences ... course"
        if lv:
            r.levels = {int(x) * 1000 for x in lv}
    _, sub = _strip_subclauses(t)
    if sub:
        r.note = ((r.note + " ") if r.note else "") + "Also: " + "; ".join(sub)
    return r


def _lab_rule(t: str) -> Optional[Rule]:
    if not re.search(r"laborator", t) or not re.search(r"1000", t):
        return None
    areas = {code for name, code in _LAB_AREAS.items() if name in t} or set(_LAB_AREAS.values())
    r = Rule()
    r.courses = {c for c in FOUNDATIONAL_SCIENCE if c.split("/")[1].split()[0] in areas
                 or (c == "LE/ESSE 1012" and "PHYS" in areas and len(areas) == 3)}
    r.label = "Foundational science (1000-level " + "/".join(
        n for n, c in _LAB_AREAS.items() if c in areas) + " courses with labs)"
    r.note = "SC/BIOL 1500, SC/CHEM 1500 and SC/PHYS 1510 don't count."
    return r


def interpret(text: str, section: str = "", group: str = "", subject_names: Optional[dict[str, set[str]]] = None,
              known_subjects: Optional[set[str]] = None) -> Rule:
    """Turn a free-text rule into a Rule. `subject_names` maps lowercase names ('anthropology')
    to faculty-qualified codes ({'AP/ANTH'}); `known_subjects` are bare codes ('ANTH')."""
    subject_names = subject_names or {}
    known_subjects = known_subjects or set()
    raw = re.sub(r"\s+", " ", text or "").strip()
    t = raw.lower()
    r = Rule()

    for pat, label in _META:
        if re.search(pat, t):
            if label == "covered":
                r.covered = True
                r.note = "Covered by the other program you're enrolled in (double major or major/minor)."
                return r
            if label:
                r.note = label
                r.needs = label
                return r
            r.any = True
            r.note = "Use these credits first for your language, upper-level and other Faculty requirements."
            return r
    m = re.search(r"minimum grade of ([a-e][+]?)", t)
    if m:
        r.min_grade = m.group(1).upper()
    ge = _gen_ed_rule(t, f"{section} {group}".lower())
    if ge is not None:
        if m:
            ge.min_grade = r.min_grade
        return ge
    lab = _lab_rule(t)
    if lab is not None:
        return lab
    for pat, label in _NEEDS_LIST:
        if re.search(pat, raw, re.I):
            r.needs = label
            return r

    t = re.sub(r"required science credits outside the major can be selected from[^.]*(?:\.|$)", " ", t)
    work, sub_notes = _strip_subclauses(t)
    if re.search(r"excluding remedial courses", work):
        r.exclude_courses |= REMEDIAL_MATH
        work = re.sub(r",?\s*excluding remedial courses", " ", work)
    m2 = re.search(r",?\s*not including ((?:[a-z]{2}/[a-z]{2,4} \d{4}(?: \d\.\d\d)?(?:\s*(?:,|and|or)\s*)?)+)", work)
    if m2:
        r.exclude_courses |= {f"{a.upper()} {b}" for a, b in re.findall(r"([a-z]{2}/[a-z]{2,4}) (\d{4})", m2.group(1))}
        work = work.replace(m2.group(0), " ")
    if sub_notes:
        r.note = "Also: " + "; ".join(sub_notes)
    # parenthetical hints ("(Could be extra ADMS courses)") don't narrow a rule; keep "(PSYC)"-style codes
    work = re.sub(r"\((?![a-z]{2,4}\))[^)]*\)", " ", work)
    # --- exclusions: "non-MATH", "outside EECS, mathematics, statistics and information technology",
    #     "excluding major FA/VISA or FA/ARTH"
    for m in re.finditer(r"\bnon-([a-z]{2,4})\b", work):
        code = m.group(1).upper()
        if code in known_subjects:
            r.exclude_subjects.add(code)
    work = re.sub(r"\bnon-[a-z]{2,4}\b", " ", work)
    m = re.search(r"outside (?!the major|your major|of the major|of their major|the [a-z ]+ major)([a-z ,&/]+?)(?:\.|;|$)", work)
    if m and "major" not in m.group(1):
        names = re.split(r",|\band\b|\bor\b", m.group(1))
        found = set()
        for nm in names:
            nm = nm.strip()
            if nm.upper() in known_subjects:
                found.add(nm.upper())
            elif nm in subject_names:
                found |= subject_names[nm]
        if found:
            r.exclude_subjects |= found
            work = work.replace(m.group(0), " ")
    m = re.search(r"excluding (?:major )?((?:[a-z]{2}/[a-z]{2,4}(?:\s*(?:or|and|,)\s*)?)+)", work)
    if m:
        r.exclude_subjects |= {x.upper() for x in re.findall(r"[a-z]{2}/[a-z]{2,4}", m.group(1))}
        work = work.replace(m.group(0), " ")
    m = re.search(r"(?:may )?include (?:major )?((?:[a-z]{2}/[a-z]{2,4}(?:\s*(?:or|and|,)\s*)?)+)", work)
    if m:
        work = work.replace(m.group(0), " ")       # "may include X" doesn't narrow an elective

    # --- scope
    if re.search(r"science disciplines\*? outside (?:the|your) major", work):
        r.science_outside_major = True
        work = re.sub(r"(?:in )?science disciplines\*? outside (?:the|your) major", " ", work)
    if re.search(r"outside (?:of )?(?:the|your|their) (?:[a-z ]+ )?major", work):
        r.outside_major = True
        work = re.sub(r"outside (?:of )?(?:the|your|their) (?:[a-z ]+ )?major( discipline)?", " ", work)
    if re.search(r"\b(free[- ]?(?:choice )?electives?|free choice|electives?|any \d* ?credit course)\b", work):
        r.any = True
    if re.search(r"other departments in ampd", work):
        r.faculties.add("FA")
        r.outside_major = True
        work = work.replace("other departments in ampd", " ")
    for m in re.finditer(r"\b([a-z]{2})/([a-z]{2,4})\b", work):
        r.subjects.add(f"{m.group(1).upper()}/{m.group(2).upper()}")
    work = re.sub(r"\b[a-z]{2}/[a-z]{2,4}\b(?:\s*\d{4})?", " ", work)
    for m in re.finditer(r"\(([a-z]{2,4})\)|\b([a-z]{2,4})\b", work):
        code = (m.group(1) or m.group(2)).upper()
        if code in known_subjects and code not in {"ANY", "LEVEL", "MAY", "AND", "THE", "OR", "AT", "IN", "OF", "FOR",
                                                   "ALL", "ONE", "TWO", "SIX", "NINE", "FROM", "WITH", "MUST",
                                                   "MORE", "THAN", "EACH", "BOTH", "ALSO", "USED", "ARE"}:
            if (m.group(1) is not None) or raw.find(code) >= 0:     # bare codes must appear in caps in the source
                r.subjects.add(code)
    work = re.sub(r"\(([a-z]{2,4})\)", " ", work)
    for code in list(r.subjects):
        if "/" not in code:
            work = re.sub(rf"\b{code.lower()}\b", " ", work)
    names = {**ALIASES, **subject_names}
    for name in sorted(names, key=len, reverse=True):
        if len(name) < 4:
            continue
        if re.search(rf"\b{re.escape(name)}\b", work):
            r.subjects |= names[name]
            work = re.sub(rf"\b{re.escape(name)}\b", " ", work)
    if re.search(r"\bmajor\b", work) and not (r.outside_major or r.science_outside_major):
        r.major = True
    if re.search(r"\bminor\b", work):
        r.minor = True

    lv = _levels(_strip_subclauses(t)[0])
    if lv:
        r.levels = lv

    # --- context: a bare level rule ("at the 4000 level") inherits scope from its section
    no_scope = not (r.any or r.major or r.minor or r.outside_major or r.science_outside_major or r.subjects
                    or r.faculties or r.exclude_subjects)
    ctx = f"{section} {group}".lower()
    if no_scope:
        if "major" in ctx:
            r.major = True
        elif "minor" in ctx:
            r.minor = True
        elif "elective" in ctx:
            r.any = True
        elif "upper" in ctx and r.levels:
            r.any = True

    # --- anything left that we didn't understand?
    leftover = re.sub(r"\(.*?\)|[\d#*.,;:()–\-/'’]", " ", work)
    words = [w for w in leftover.split() if w not in _FILLER and len(w) > 2]
    if r.exclude_subjects and not (r.subjects or r.major or r.outside_major or r.science_outside_major or r.faculties):
        r.any = True                       # "non-MATH credits" = any course except MATH
    if words:
        r.unparsed = words
    return r
