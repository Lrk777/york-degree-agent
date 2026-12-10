"""Functions the web page calls through Pyodide. JSON in, JSON out. No network, no disk:
the transcript only ever exists in the student's own browser tab."""
from __future__ import annotations

import contextvars
import json
import re

from .agent import SYSTEM, TOOLS, DegreeAgent
from .audit import Auditor, Result, degree_checks, infer_major_subjects, total_subjects
from .catalog import BucketLibrary, Catalog
from . import reference
from .codes import parse_code
from .report import render
from .retrieval import Chunk, Retriever, chunks_from_rules
from .suggest import _blocked, _root, open_requirements, prereq_status
from .transcript import Attempt, parse_transcript_text, redact
from .tree import Node

class _State:
    """Engine state for the current context. In the browser there is one context, so this behaves like a plain
    dict. In the API every request runs in its own context with a shallow copy of the year's state, so
    concurrent requests never see each other's courses (use_state / build_state)."""

    def _d(self) -> dict:
        try:
            return _CTX.get()
        except LookupError:
            d: dict = {}
            _CTX.set(d)
            return d

    def __getitem__(self, k):
        return self._d()[k]

    def __setitem__(self, k, v):
        self._d()[k] = v

    def __contains__(self, k):
        return k in self._d()

    def get(self, k, default=None):
        return self._d().get(k, default)

    def update(self, *a, **kw):
        self._d().update(*a, **kw)


_CTX: contextvars.ContextVar = contextvars.ContextVar("ydn_state")
S = _State()


def use_state(state: dict):
    """Make `state` the engine state for the current context (returns a token for _CTX.reset)."""
    return _CTX.set(state)

FRIENDLY = {"all_of": "Required courses", "credits_from": "Choose from a list", "bucket": "Credits",
            "upper_level": "Upper-level credits (3000 level or above)", "total": "Total credits for the degree"}


class LazyRetriever:
    """Builds the search index on first use. Only the optional AI chat needs it, and building it
    is the slowest part of loading a calendar year, so the checklist no longer waits for it."""

    def __init__(self, chunks):
        self._chunks, self._r = chunks, None

    def search(self, query, year, k=4):
        if self._r is None:
            self._r = Retriever(self._chunks)
        return self._r.search(query, year, k)


def load_year(year: str, courses_json: str, programs_json: str, rules_json: str, chunks_json: str) -> str:
    st = build_state(year, courses_json, programs_json, rules_json, chunks_json)
    S.update(st)
    return json.dumps({"courses": len(st["catalog"].courses), "programs": len(st["programs"])})


def build_state(year: str, courses_json: str, programs_json: str, rules_json: str, chunks_json: str) -> dict:
    """The read-only engine state for one calendar year (catalog, programs, rules, search index)."""
    rules = json.loads(rules_json)
    if rules.get("lists"):
        reference.configure(rules["lists"])
    st: dict = {}
    st.update(year=year, catalog=Catalog.from_export(year, json.loads(courses_json)),
             programs=json.loads(programs_json), buckets=BucketLibrary.from_dict(rules), unlocks=None)
    chunks = [Chunk(c["text"], year, c["source"], c["section"], c.get("url", ""))
              for c in json.loads(chunks_json or "[]")]
    st["rules_doc"] = rules
    st["retriever"] = LazyRetriever(chunks + chunks_from_rules(rules))
    return st


def set_chunks(chunks_json: str) -> str:
    """Calendar text for the optional AI chat's search. The page loads it only when the chat is first used
    (about 2 MB per year that the degree check itself never needs)."""
    year = S["year"]
    chunks = [Chunk(c["text"], year, c["source"], c["section"], c.get("url", "")) for c in json.loads(chunks_json or "[]")]
    S["retriever"] = LazyRetriever(chunks + chunks_from_rules(S.get("rules_doc") or {}))
    if "agent" in S:
        S["agent"].retriever = S["retriever"]
    return json.dumps({"chunks": len(chunks)})


def read_courses(transcript: str):
    """The transcript reader with this calendar's subjects, credits and titles to check against."""
    cat = S.get("catalog")
    if not cat:
        return parse_transcript_text(transcript)

    def credits(code):
        c = cat.get(code)
        return c.credits if c and c.credits else None

    def title(code):
        c = cat.get(code)
        return c.title if c else None
    return parse_transcript_text(transcript, cat.subjects | _EXTRA_SUBJECTS, credits, title)


_EXTRA_SUBJECTS = {"ENG", "ESSE", "MECH", "CIVL", "ELEC", "ITEC", "ADMS"}     # Lassonde/retired codes seen on transcripts


def preview(transcript: str) -> str:
    att = read_courses(transcript)
    cat = S.get("catalog")
    out = []
    for a in att:
        c = cat.get(a.code) if cat else None
        out.append({"course": a.code.full, "title": c.title if c else "", "credits": a.credits,
                    "grade": a.grade or "", "status": a.status, "pass_fail": a.pass_fail, "term": a.term,
                    "grade_missing": a.grade_missing, "credits_guessed": a.credits_guessed,
                    "in_calendar": bool(c), "line": a.line, "level": a.code.level, "source": a.source})
    return json.dumps({"redacted": redact(transcript)[:4000], "courses": out})


def _choice_groups(tree):
    """Groups that ask the student to pick named options, with a readable name for where they sit
    (the group's own section or label, else the nearest ancestor's)."""
    found = []

    def visit(n, names):
        own = n.section or (n.label if n.label and n.label.lower() not in ("program", "choose") else "")
        here = names + ([own] if own else [])
        if n.kind == "group" and n.mode != "all" and len(n.children) >= 2 and all(c.label for c in n.children):
            found.append((n, here[-1] if here else "Your program"))
        for c in n.children:
            visit(c, here)

    visit(tree, [])
    return found


def options(pid: str) -> str:
    """Choices the program asks the student to make (streams, options), so the page can ask first."""
    p = S["programs"][pid]
    tree = Node.from_dict(p["tree"])
    cat = S["catalog"]
    out = []
    for g, where in _choice_groups(tree):
        opts = []
        for c in g.children:
            codes = [x for n in c.walk() for x in n.courses]
            opts.append({"label": c.label, "courses": [{"course": x.full, "title": (cat.get(x).title if cat.get(x) else "")}
                                                       for x in codes][:12]})
        out.append({"section": where, "title": g.label or "Choose", "choose": g.mode, "options": opts})
    return json.dumps(out)


def suggest_options(pid: str, transcript: str) -> str:
    return json.dumps(suggest_for(pid, read_courses(transcript)))


def suggest_for(pid: str, attempts) -> list:
    """For each named option, how many of its listed courses the student has done: a suggestion, with the reason."""
    p = S["programs"][pid]
    tree = Node.from_dict(p["tree"])
    att = [a for a in attempts if a.counts]
    cat = S["catalog"]
    out = []
    for g, _where in _choice_groups(tree):
        scores = []
        for c in g.children:
            codes = [x for n in c.walk() for x in n.courses]
            done = [x.full for x in codes
                    if any(a.code.same_course(x) or a.code.key in cat.equivalents(x) for a in att)]
            scores.append({"label": c.label, "done": done, "of": len(codes)})
        best = max(scores, key=lambda s: (len(s["done"]) / max(1, s["of"]), len(s["done"])))
        out.append({"options": scores, "suggested": best["label"] if best["done"] else ""})
    return out


# ---------------------------------------------------------------- checklist view
def _course_state(code, attempts, used=()):
    """(state, grade, via, kind) for one required course: done / in_progress / missing, the grade if taken,
    and when an equivalent course filled it, which one ('same' = cross-listed, 'exclusion' = credit exclusion)."""
    aud = S.get("agent_auditor")
    best = ("missing", "", "", "")
    for pool in (list(used), attempts):
        for a in pool:
            kind = aud.match_kind(a, code) if aud else ("" if a.code.same_course(code) else None)
            if kind is None:
                continue
            via = a.code.full if kind else ""
            if a.status == "passed":
                return "done", a.grade, via, kind
            if a.status == "in_progress" and best[0] == "missing":
                best = ("in_progress", a.grade or "IP", via, kind)
        if best[0] != "missing":
            return best
    return best


def _view(r: Result, attempts, cat, depth: int, section: str, header: str, used_by: dict):
    """One node of the checklist the page draws. Sections are the calendar's top-level headings;
    every leaf gets a readable title (its own label, else the nearest group heading, else a plain name)."""
    n = r.node
    if n.kind == "note":
        return None
    label = n.label if n.label and n.label != n.kind else ""
    if depth == 1:
        section = label or "Requirements"
    v = {"kind": n.kind, "status": r.status, "need": round(r.need, 2), "rule_id": n.rule_id, "section": section}
    if n.kind == "group":
        v["title"] = label
        v["mode"] = n.mode
        kids = []
        for c in r.children:
            # the section heading is shown once above its cards, so it isn't repeated as a card title
            cv = _view(c, attempts, cat, depth + 1, section, (label if depth > 1 else "") or header, used_by)
            if cv is not None:
                kids.append(cv)
        v["children"] = kids
        if n.mode != "all":
            v["options"] = [c.node.label for c in r.children if c.node.label]
            v["chosen"] = [c.node.label for c in r.children if c.status != "not_chosen" and c.node.label]
        return v
    title = label or header or FRIENDLY.get(n.kind, "Requirement")
    subj = total_subjects(n.text, S["catalog"].subjects) if n.kind == "total" else set()
    if subj:            # a real requirement ("53 credits from EECS courses"), not the degree's credit total
        v["kind"] = "subject_total"
        title = label or f"Total {'/'.join(sorted(subj))} credits"
    if n.kind == "bucket" and S.get("agent_auditor") is not None:
        spec, why = S["agent_auditor"].resolve_bucket(n)
        name = spec.short if spec else ("Covered by your other program" if why == "covered" else "")
        if name and title in ("Credits", section):
            title = name
    v.update(title=title, message=r.message, credits=n.credits,
             used=[{"course": a.code.full, "credits": a.credits, "grade": a.grade or "IP", "status": a.status}
                   for a in r.used])
    if n.kind in ("all_of", "credits_from") and n.courses:
        items = []
        listed = {c.key for c in n.courses}
        shown: set[str] = set()          # an attempt is shown once per requirement: as itself, or as one "via"
        states = [(c, _course_state(c, attempts, r.used)) for c in n.courses]
        for c, (st, grade, via, kind) in states:
            if not via and st != "missing":
                shown.add(c.key)
        for c, (st, grade, via, kind) in states:
            subs = r.subs.get(c.full) if getattr(r, "subs", None) else None
            if subs:
                st = "done" if all(a.status == "passed" for a in subs) else "in_progress"
                grade, via, kind = "", " + ".join(a.code.full for a in subs), "substitute"
            elif via:
                vkey = via.split("/")[-1]
                if vkey in shown or vkey in listed:
                    st, grade, via, kind = "missing", "", "", ""
                else:
                    shown.add(vkey)
            course = cat.get(c)
            items.append({"course": c.full, "title": course.title if course else "",
                          "credits": c.credits or (course.credits if course else 3.0), "state": st, "grade": grade,
                          "via": via, "via_kind": kind})
        v["items"] = items
    if n.kind == "bucket":
        v["rule_text"] = n.text[:300]
    if r.status != "not_chosen":
        for a in r.used:
            used_by.setdefault(a.code.key, []).append(f"{section}: {title}" if title != section else section)
    return v


def _checklist(result: Result, attempts, cat):
    used_by: dict = {}
    sections = []
    for sec in result.children:
        sv = _view(sec, attempts, cat, 1, "", "", used_by)
        if sv is not None:
            sections.append(sv)
    courses = []
    for a in attempts:
        c = cat.get(a.code)
        courses.append({"course": a.code.full, "title": c.title if c else "", "credits": a.credits,
                        "grade": a.grade or "", "status": a.status, "pass_fail": a.pass_fail,
                        "counted_in": used_by.get(a.code.key, []), "level": a.code.level,
                        "source": a.source})
    return sections, courses


def audit(pid: str, transcript: str, major_override: str = "", stream: str = "") -> str:
    return json.dumps(audit_attempts(pid, read_courses(transcript), major_override, stream))


def audit_attempts(pid: str, att, major_override: str = "", stream: str = "") -> dict:
    p = S["programs"][pid]
    tree = Node.from_dict(p["tree"])
    cat = S["catalog"]
    major = {m.strip().upper() for m in major_override.split(",") if m.strip()} or \
        infer_major_subjects(tree, p["code"], cat.subjects)
    fac = (p["code"] or "").split("-")[0]
    chosen = [x.strip() for x in stream.split("|") if x.strip()]
    choices = {"__options__": chosen} if chosen else {}
    policy = p.get("policy") or {}
    aud = Auditor(cat, S["buckets"], fac, major, choices, policy.get("substitutes"))
    S["agent_auditor"] = aud
    agent = DegreeAgent(aud, tree, att, S["retriever"], p["title"], S["year"])
    S.update(agent=agent, pid=pid)
    streams = [[c.label for c in g.children] for g in tree.walk()
               if g.kind == "group" and g.mode != "all" and all(c.label for c in g.children) and len(g.children) > 2]
    sections, courses = _checklist(agent.result, att, cat)
    S["used_by"] = {c["course"]: c["counted_in"] for c in courses}
    checks = degree_checks(policy, agent.result, att)
    S["degree_checks"] = checks
    # Headline credits. Most programs have no "overall total" rule, so the page used to show "0 of 120";
    # count the student's credits directly and take the target from the total rule, else the sections' totals.
    pool = [a for a in att if a.counts]
    totals = [n.credits for n in tree.walk()            # "53 credits from EECS courses" isn't the degree's total
              if n.kind == "total" and n.credits and not total_subjects(n.text, cat.subjects)]
    need = totals[0] if totals else sum(c.credits for c in tree.children if c.kind == "group") or None
    source = "total rule" if totals else ("section totals" if need else None)
    # An Honours bachelor's degree is 120 credits; when its page lists only some sections, their sum is too low.
    # Minors (a part of a degree) and degrees like the 60-credit BEd keep the sum.
    parts = p["title"].split(" - ")
    if not totals and len(parts) >= 3 and "Bachelor" in parts[1] and "Honours" in parts[-1] \
            and "Minor" not in parts[-1].replace("Major/Minor", "") and (need or 0) < 120:
        need, source = 120.0, "Honours degree (120 credits)"
    credits = {"done": sum(a.credits for a in pool if a.status == "passed"),
               "in_progress": sum(a.credits for a in pool if a.status == "in_progress"),
               "need": need, "from": source}
    return ({"program": p["title"], "year": S["year"], "major_subjects": sorted(major),
                       "streams": streams, "result": agent.result.to_dict(), "report": render(agent.result),
                       "open": agent.tool("get_progress", {})["open_requirements"],
                       "sections": sections, "courses": courses, "courses_read": len(att),
                       "degree_checks": checks, "credits": credits})


def courses_for(rule_id: str, query: str = "", limit: int = 30) -> str:
    out = S["agent"].tool("find_courses", {"requirement_id": rule_id, "limit": 400})
    if "error" in out:
        return json.dumps(out)
    courses = out["courses"]
    if query.strip():
        q = query.lower().split()
        cat = S["catalog"]

        def score(c):
            course = cat.get(parse_code(c["course"]))
            text = f"{c['title']} {course.desc.text if course else ''}".lower()
            return sum(text.count(w) for w in q)
        courses = [c for c in courses if score(c) > 0]
        courses.sort(key=lambda c: -score(c))
    out["courses"] = courses[:limit]
    out["total_matching"] = len(courses)
    return json.dumps(out)


# ---------------------------------------------------------------- every course that counts
BIG = 400          # above this many courses, the page gets department counts first and opens one at a time


def _subject_names() -> dict:
    out = {}
    for name, subs in S["catalog"].subject_names.items():
        for sub in subs:
            out.setdefault(sub.strip(), name.title().replace(" And ", " and ").replace(" Of ", " of "))
    return out


def eligible(rule_id: str, subject: str = "", query: str = "") -> str:
    """Every course in this calendar year that would count toward one requirement, grouped by department,
    with what the student has already done. Unlike courses_for(), nothing is filtered out: courses the
    student took, and ones the program already requires elsewhere, are shown and marked."""
    agent = S["agent"]
    r = agent._by_id.get(rule_id)
    if r is None:
        return json.dumps({"error": "Unknown requirement."})
    n, aud, cat, att = r.node, agent.auditor, S["catalog"], agent.attempts
    rule, why_rule = "", ""
    if n.kind in ("all_of", "credits_from"):
        pool = [(cat.get(c), "listed for this requirement") for c in n.courses]
        pool = [(c, w) for c, w in pool if c is not None]
        rule = "Listed courses"
    elif n.kind == "bucket":
        spec, why = aud.resolve_bucket(n)
        if spec is None:
            return json.dumps({"error": "The checker can't read this rule (" + why + "), so it can't list courses. Ask an advisor."})
        rule, why_rule = spec.name, spec.note
        pool = []
        for c in cat.courses:
            if c.code.fac == "GS":          # graduate studies courses aren't open to undergraduates
                continue
            ok, w = spec.check(c, aud.major, False)
            if ok:
                pool.append((c, w))
    else:
        return json.dumps({"error": "This requirement counts credits, not specific courses."})
    required = {c.key for node in _root(r).node.walk() if node.kind in ("all_of", "credits_from") for c in node.courses} \
        if n.kind == "bucket" else set()
    used_here = {a.code.key for a in r.used}
    names = _subject_names()
    q = [w for w in query.lower().split() if w]
    groups: dict = {}
    for c, w in pool:
        if q and not all(x in f"{c.code.full} {c.title} {c.desc.text}".lower() for x in q):
            continue
        g = groups.setdefault(c.subject_full, {"subject": c.subject_full, "name": names.get(c.subject_full, ""),
                                               "count": 0, "taken": 0, "courses": []})
        g["count"] += 1
        state = ""
        for a in att:
            if a.code.same_course(c.code):
                state = {"passed": "done", "in_progress": "in_progress"}.get(a.status, a.status)
                if state in ("done", "in_progress"):
                    break
        if state in ("done", "in_progress"):
            g["taken"] += 1
        g["courses"].append((c, w, state))
    total = sum(g["count"] for g in groups.values())
    summary = total > BIG and not subject and not q
    out_groups = []
    for key in sorted(groups, key=lambda k: (-groups[k]["taken"], k)):
        g = groups[key]
        item = {k: g[k] for k in ("subject", "name", "count", "taken")}
        if not summary and (not subject or key == subject):
            rows = []
            for c, w, state in sorted(g["courses"], key=lambda t: (t[2] == "", t[0].code.level, t[0].code.num)):
                note = ""
                if not state:
                    if _blocked(c, att):
                        state, note = "blocked", "excluded by a course you took"
                    elif c.code.key in required:
                        note = "your program already requires this elsewhere"
                st, pre = ("", "") if state else prereq_status(c.desc.prereq, att)
                rows.append({"course": c.code.full, "title": c.title, "credits": c.credits, "level": c.code.level,
                             "state": state, "note": note, "prereq": st, "prereq_note": pre,
                             "counted_here": c.code.key in used_here,
                             "counted_in": S.get("used_by", {}).get(c.code.full, []) if state else []})
            item["courses"] = rows
        if not subject or key == subject:
            out_groups.append(item)
    return json.dumps({"rule": rule, "note": why_rule, "total": total, "departments": len(groups),
                       "summary": summary, "groups": out_groups,
                       "taken": sum(g["taken"] for g in groups.values())}, default=str)


def categories() -> str:
    """Every free-text requirement (electives, breadth, general education, outside the major) in the
    current check, with what kind of courses count, for the "what counts where" overview."""
    agent = S["agent"]
    out = []

    def walk(r, section, header):
        n = r.node
        if r.status == "not_chosen":
            return
        label = n.label if n.label and n.label != n.kind else ""
        if n.kind == "group":
            if section is None:
                section, label = label or "Requirements", ""
            for c in r.children:
                walk(c, section, label or header)
            return
        if n.kind != "bucket":
            return
        spec, why = agent.auditor.resolve_bucket(n)
        name = spec.short if spec else ("Covered by your other program" if why == "covered" else "")
        title = label or header or name
        out.append({"rule_id": n.rule_id, "section": section or "", "title": title, "kind_name": name,
                    "status": r.status, "need": round(r.need, 2), "credits": n.credits,
                    "counts": spec.name if spec else ("covered by your other program" if why == "covered" else ""),
                    "why_manual": "" if spec else why, "text": n.text[:300],
                    "used": [a.code.full for a in r.used]})
    for sec in agent.result.children:
        walk(sec, None, "")
    return json.dumps(out)


def does_it_count(code: str) -> str:
    return json.dumps(S["agent"].tool("does_it_count", {"course": code}), default=str)


# ---------------------------------------------------------------- planning: what-if, plan ahead, course lookup
_PAGE_KEYS = ("agent", "agent_auditor", "pid", "used_by", "degree_checks")


def _aside(fn):
    """Run extra audits without replacing the check the page is showing (what-if and plans audit again)."""
    d = S._d()
    saved = {k: d[k] for k in _PAGE_KEYS if k in d}
    try:
        return fn()
    finally:
        for k in _PAGE_KEYS:
            d.pop(k, None)
        d.update(saved)


def _summary(out: dict) -> dict:
    """The headline of one audit: requirement counts, credits, and what is still to do."""
    def flat(v):
        yield v
        for c in v.get("children", []):
            yield from flat(c)
    reqs = [v for s in out["sections"] for v in flat(s)
            if v["kind"] not in ("group", "total", "upper_level") and v["status"] not in ("info", "not_chosen")]

    def n(status):
        return sum(v["status"] == status for v in reqs)
    return {"program": out["program"], "credits": out["credits"], "total": len(reqs), "complete": n("met"),
            "in_progress": n("in_progress"), "ask_advisor": n("manual"),
            "still_to_do": [{"section": v["section"], "title": v.get("title", ""), "need": v["need"],
                             "missing": [i["course"] for i in v.get("items", []) if i["state"] == "missing"]}
                            for v in reqs if v["status"] == "missing"],
            "rules_not_met": [c["title"] for c in out["degree_checks"] if c["status"] in ("missing", "in_progress")]}


def what_if(pid: str, other_pid: str, transcript: str, stream: str = "") -> str:
    """The same courses against a second program, next to the current one."""
    if other_pid not in S["programs"]:
        return json.dumps({"error": "Unknown program."})
    return json.dumps(what_if_attempts(pid, other_pid, read_courses(transcript), stream))


def what_if_attempts(pid: str, other_pid: str, att, stream: str = "") -> dict:
    return _aside(lambda: {"current": _summary(audit_attempts(pid, att, stream=stream)),
                           "other": _summary(audit_attempts(other_pid, att))})


def plan(pid: str, transcript: str, plan_json: str, stream: str = "") -> str:
    return json.dumps(plan_attempts(pid, read_courses(transcript), json.loads(plan_json or "[]"), stream))


def plan_attempts(pid: str, att, terms: list, stream: str = "") -> dict:
    """A term-by-term plan: each planned course's prerequisites are checked against what is passed or planned in
    an EARLIER term (same-term prerequisites are flagged), then the program is audited with the plan done."""
    cat = S["catalog"]
    known = [a for a in att if a.counts]
    planned: list[Attempt] = []
    out_terms = []
    for t in terms:
        term, rows, adds = str(t.get("term", "")), [], []
        given = t.get("courses") or []
        if isinstance(given, str):                     # "EECS 3101, MATH 2030" from an AI caller
            given = [x.strip() for x in re.split(r"[,;\n]+", given) if x.strip()]
        codes = [parse_code(str(x), known_subjects=cat.subjects) for x in given]
        for raw, code in zip(given, codes):
            course = cat.get(code) if code else None
            if course is None:
                rows.append({"input": raw, "found": False, "note": f"not in the {S['year']} calendar"})
                continue
            row = {"input": raw, "found": True, "course": course.code.full, "title": course.title,
                   "credits": course.credits, "note": ""}
            if any(a.status == "passed" and a.code.same_course(course.code) for a in att):
                row["note"] = "already passed"
            elif any(a.status == "in_progress" and a.code.same_course(course.code) for a in att):
                row["note"] = "in progress now"
            elif any(a.code.same_course(course.code) for a in planned + adds):
                row["note"] = "planned twice"
            elif _blocked(course, known + planned):
                row["note"] = "excluded by a course you took or planned"
            st, why = prereq_status(course.desc.prereq, known + planned)
            if st == "missing":
                same = [Attempt(c, 0, "", "passed") for c in codes if c and not c.same_course(course.code)]
                if prereq_status(course.desc.prereq, known + planned + same)[0] != "missing":
                    st, why = "same_term", why.replace("needs ", "needs, in an earlier term: ")
            row.update(prereq=st, prereq_note=why)
            rows.append(row)
            if not row["note"]:
                adds.append(Attempt(course.code, course.credits, "", "passed", term=term))
        planned += adds
        out_terms.append({"term": term, "courses": rows, "credits": sum(a.credits for a in adds)})

    def run():
        before = audit_attempts(pid, att, stream=stream)
        after = audit_attempts(pid, list(att) + planned, stream=stream)
        where = {c["course"]: c["counted_in"] for c in after["courses"]}
        for t in out_terms:
            for r in t["courses"]:
                r["counts_toward"] = where.get(r.get("course"), []) if r.get("found") and not r["note"] else []
        return _summary(before), _summary(after)
    b, a = _aside(run)
    still = {(x["section"], x["title"]) for x in a["still_to_do"]}
    return {"terms": out_terms, "before": b, "after": a,
            "finished_by_plan": [x for x in b["still_to_do"] if (x["section"], x["title"]) not in still]}


def _unlocks() -> dict:
    """course key -> courses that list it as a prerequisite (built once per calendar year)."""
    if S.get("unlocks") is None:
        idx: dict = {}
        for c in S["catalog"].courses:
            for clause in c.desc.prereq.clauses:
                for x in clause:
                    idx.setdefault(x.key, set()).add(c.code.full)
        S["unlocks"] = {k: sorted(v) for k, v in idx.items()}
    return S["unlocks"]


def course_info(code: str) -> str:
    """One course: prerequisites (checked against the student's courses), exclusions, what it unlocks,
    and, after a degree check, which requirements it would count toward."""
    cat = S["catalog"]
    cc = parse_code(code, known_subjects=cat.subjects)
    course = cat.get(cc) if cc else None
    if course is None:
        return json.dumps({"error": f"{code.strip() or 'That'} isn't in the {S['year']} calendar. Check the code."})
    agent = S.get("agent")
    att = agent.attempts if agent else []
    state = ""
    for a in att:
        if a.code.same_course(course.code) and a.status in ("passed", "in_progress"):
            state = "done" if a.status == "passed" else "in_progress"
            break
    p = course.desc.prereq
    st, why = prereq_status(p, att) if agent else ("unknown", p.raw or "no prerequisites listed")
    out = {"course": course.code.full, "title": course.title, "credits": course.credits,
           "description": course.desc.text[:700], "prereq_text": p.raw, "prereq": st, "prereq_note": why,
           "state": state, "exclusions": [x.full for x in course.desc.exclusions],
           "not_open_to": [x.full for x in course.desc.not_open_to],
           "unlocks": [x for x in _unlocks().get(course.code.key, []) if x != course.code.full]}
    if agent:
        out["counts"] = agent.tool("does_it_count", {"course": course.code.full})
    return json.dumps(out, default=str)


def tool(name: str, args_json: str) -> str:
    return json.dumps(S["agent"].tool(name, json.loads(args_json or "{}")), default=str)


def agent_spec() -> str:
    a = S["agent"]
    return json.dumps({"system": SYSTEM.format(year=a.year, program=a.program), "tools": TOOLS})


def advisor_summary() -> str:
    a = S["agent"]
    opens = open_requirements(a.result)
    lines = [f"Program: {a.program} (calendar {a.year})", "",
             "What I think is still open (unofficial check, please confirm):"]
    for r in opens:
        lines.append(f"- {r.node.label or r.node.section or r.node.kind}: {r.message[:160]}"
                     + (f" (need {r.need:g} credits)" if r.need else ""))
    checks = S.get("degree_checks") or []
    for c in checks:
        if c["status"] in ("missing", "in_progress", "unknown"):
            lines.append(f"- {c['title']}: {c['message'][:200]}")
    manual = [r for r in opens if r.status == "manual"]
    unchecked = [c for c in checks if c["status"] == "not_checked"]
    if manual or unchecked:
        lines += ["", "Rules the tool could not check and I need your help with:"]
        lines += [f"- {r.node.text[:160]}" for r in manual]
        lines += [f"- {c['message'][:200]}" for c in unchecked]
    lines += ["", "Generated by an unofficial planning tool from York's public calendar data."]
    return "\n".join(lines)


# ---------------------------------------------------------------- every course: can I take it? (prerequisite checker)
_STATUS = {"met": "can_take", "pending": "after_current", "missing": "missing", "check": "check"}


def explore(query: str = "", subject: str = "", status: str = "", limit: int = 60) -> str:
    """Every undergraduate course in this calendar year, sorted by whether the student can take it now: prerequisites
    met, met once current courses finish, missing, other conditions to check, or already taken. Before a degree check
    there is no course list, so every course is "unknown"."""
    cat, agent = S["catalog"], S.get("agent")
    att = agent.attempts if agent else None
    words = [w for w in query.lower().split() if w]
    counts = dict.fromkeys(("can_take", "after_current", "missing", "check", "taken", "unknown"), 0)
    rows = []
    for c in cat.courses:
        if c.code.fac == "GS" or (subject and subject not in (c.subject_full, c.code.subj)):
            continue
        if words and not all(w in f"{c.code.full} {c.code.key} {c.title}".lower() for w in words):
            continue
        note = ""
        if att is None:
            st = "unknown"
        elif any(a.status in ("passed", "in_progress") and a.code.same_course(c.code) for a in att):
            st = "taken"
        else:
            ps, note = prereq_status(c.desc.prereq, att)
            st = _STATUS[ps]
        counts[st] += 1
        if (not status or st == status) and len(rows) < limit:
            rows.append({"course": c.code.full, "title": c.title, "credits": c.credits, "level": c.code.level,
                         "status": st, "prereq_note": note, "prereq_text": c.desc.prereq.raw})
    names = _subject_names()
    subjects = sorted({c.subject_full for c in cat.courses if c.code.fac != "GS"})
    return json.dumps({"counts": counts, "total": sum(counts.values()), "rows": rows,
                       "subjects": [{"subject": s, "name": names.get(s, "")} for s in subjects]})


def gpa(rows_json: str, target: float = 0.0, more_credits: float = 0.0) -> str:
    """York's 9-point grade point average over letter-graded rows ({credits, grade}), and the average needed over
    `more_credits` further credits to reach `target`. Grades without points (P, TR, W, NCR, IP) are left out."""
    from .audit import _letter, _points
    pts = _points()
    num = den = 0.0
    for r in json.loads(rows_json or "[]"):
        g = str(r.get("grade", "")).strip().upper()
        if g in pts:
            num += pts[g] * float(r.get("credits") or 0)
            den += float(r.get("credits") or 0)
    avg = round(num / den, 2) if den else None
    out = {"gpa": avg, "credits": den, "letter": _letter(avg) if avg is not None else "", "needed": None}
    if target and more_credits:
        need = round((target * (den + more_credits) - num) / more_credits, 2)
        out.update(needed=need, needed_letter=_letter(max(need, 0)), reachable=need <= max(pts.values() or [9]))
    return json.dumps(out)
