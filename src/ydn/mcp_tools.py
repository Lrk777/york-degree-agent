"""Degree Navigator tools for AI assistants (served over MCP by ydn.mcp_server).

Stateless: course lists sent to these tools are checked and forgotten, never stored (ADR 0003). Every answer
links to the York Academic Calendar page it comes from and carries the "unofficial" note, so an assistant can
cite its source and nobody mistakes the result for an official degree audit.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from . import webapi
from .codes import parse_code
from .transcript import Attempt, _status_of

DATA = os.environ.get("YDN_DATA", "https://lrk777.github.io/york-degree-agent/data")
NOTE = ("Unofficial student-built tool, not a York University degree audit. "
        "Confirm anything important with your Faculty's advising office.")
_files: dict = {}
_states: dict = {}


def _get(path: str) -> str:
    # shortcut: files are cached for the life of the process; restart the server to pick up the weekly rebuild
    if path not in _files:
        if DATA.startswith("http"):
            with urllib.request.urlopen(f"{DATA}/{path}", timeout=60) as r:
                _files[path] = r.read().decode()
        else:
            _files[path] = (Path(DATA) / path).read_text()
    return _files[path]


def _index() -> dict:
    return json.loads(_get("index.json"))


def _year(year: str) -> tuple[dict, str]:
    """Engine state for a calendar year (downloaded once per process). Returns (state, data date)."""
    idx = _index()
    years = {y["year"]: y for y in idx["years"]}
    if year not in years:
        raise ValueError(f"unknown calendar year {year!r}; use one of {', '.join(years)}")
    if year not in _states:
        slug = years[year]["slug"]
        _states[year] = webapi.build_state(year, _get(f"{slug}/courses.json"), _get(f"{slug}/programs.json"),
                                           _get("rules.json"), "[]")
    return _states[year], idx.get("generated", "")


def calendar_url(year: str, calendar_pid: str | None) -> str:
    """York's own calendar page for a program (FW23/24 on: the Kuali calendar; FW22/23: the programs list)."""
    a, b = year[2:4], year[5:7]
    host = f"https://20{a}-20{b}.calendars.students.yorku.ca"
    if year >= "FW23/24" and calendar_pid:
        return f"{host}/academic-calendar#/programs/{calendar_pid}"
    return f"{host}/academic-calendar#/programs" if year >= "FW23/24" else f"{host}/20{a}-20{b}/programs"


def _wrap(year: str, asof: str, body: dict, url: str | None = None) -> dict:
    return {**body, "calendar_year": year, "citation_url": url, "data_as_of": asof, "note": NOTE}


def list_years() -> dict[str, Any]:
    """Calendar years this tool covers (FW22/23 to FW26/27) and the date the data was last rebuilt."""
    idx = _index()
    return {"years": [y["year"] for y in idx["years"]], "data_as_of": idx.get("generated", ""),
            "hint": "Use the calendar year the student started their program in.", "note": NOTE}


def search_programs(query: str, year: str = "FW25/26", limit: int = 10) -> dict[str, Any]:
    """Find York undergraduate programs by name in one calendar year (e.g. "computer science honours").
    Returns program_id values for the other tools and a citation_url to York's calendar page."""
    st, asof = _year(year)
    words = [w for w in query.lower().split() if w]
    hits = [(sum(w in p["title"].lower() for w in words), pid, p) for pid, p in st["programs"].items()]
    hits = sorted((h for h in hits if h[0]), key=lambda h: (-h[0], h[2]["title"]))[:max(1, min(limit, 50))]
    return _wrap(year, asof, {"programs": [
        {"program_id": pid, "title": p["title"], "faculty": p["faculty"], "code": p["code"],
         "citation_url": calendar_url(year, p.get("calendar_pid"))} for _, pid, p in hits]})


def _rules(n: dict, depth: int = 0) -> list:
    out = []
    if n.get("kind") != "group" or n.get("label"):
        out.append({"depth": depth, "kind": n["kind"], "label": n.get("label", ""),
                    "credits": n.get("credits", 0), "choose": n.get("mode") if n.get("kind") == "group" else None,
                    "courses": n.get("courses", []), "text": (n.get("text") or "")[:400]})
    for c in n.get("children", []):
        out += _rules(c, depth + 1)
    return out


def get_program(program_id: str, year: str = "FW25/26") -> dict[str, Any]:
    """The requirements of one program as York's Academic Calendar states them: sections, rules, credits,
    required course lists and choose-N groups, flattened with a depth number."""
    st, asof = _year(year)
    p = st["programs"].get(program_id)
    if p is None:
        raise ValueError("unknown program_id; call search_programs first")
    return _wrap(year, asof, {"program_id": program_id, "title": p["title"], "faculty": p["faculty"],
                              "requirements": _rules(p["tree"])}, calendar_url(year, p.get("calendar_pid")))


def _attempts(courses: list, cat) -> tuple[list, list]:
    """Course list from the caller -> Attempts. Accepts "AP/ECON 1000" or {"code", "grade", "credits", "status"}."""
    att, unread = [], []
    for c in courses:
        c = {"code": c} if isinstance(c, str) else dict(c)
        code = parse_code(str(c.get("code", "")), known_subjects=cat.subjects)
        if code is None:
            unread.append(c.get("code"))
            continue
        known = cat.get(code)
        credits = float(c.get("credits") or (known.credits if known and known.credits else 3.0))
        grade = str(c.get("grade") or "").strip().upper()
        grade = "IP" if grade == "IN PROGRESS" else grade
        status = c.get("status") or (_status_of(grade) if grade else "passed")   # York's grade scheme (F, W, NCR...)
        att.append(Attempt(code, credits, grade, status, pass_fail=grade == "P"))
    return att, unread


def audit_degree_public(program_id: str, courses: list, year: str = "FW25/26", stream: str = "") -> dict[str, Any]:
    """Check a list of courses against a program's requirements, without storing anything.
    courses: course codes like "LE/EECS 2030", or objects {"code", "grade", "credits", "status"}
    (status "passed" or "in_progress"; a plain code counts as passed). Returns credits done, every
    requirement still to do with its missing courses, graduation rules and where each course counted."""
    st, asof = _year(year)
    p = st["programs"].get(program_id)
    if p is None:
        raise ValueError("unknown program_id; call search_programs first")
    token = webapi.use_state(dict(st))          # a private copy: nothing from this call outlives it
    try:
        att, unread = _attempts(courses, st["catalog"])
        out = webapi.audit_attempts(program_id, att, stream=stream)
    finally:
        webapi._CTX.reset(token)
    todo = [{"requirement": v.get("title"), "section": v.get("section"), "need_credits": v.get("need"),
             "detail": v.get("message", ""),
             "missing_courses": [i["course"] for i in v.get("items", []) if i.get("state") == "missing"]}
            for s in out["sections"] for v in _flat(s)
            if v.get("status") == "missing" and v.get("kind") not in ("group", "note")]
    return _wrap(year, asof, {
        "program": out["program"], "credits": out["credits"], "still_to_do": todo,
        "graduation_rules": out["degree_checks"], "courses_not_read": unread,
        "courses": [{"course": c["course"], "status": c.get("status"), "counted_toward": c.get("counted_in")}
                    for c in out["courses"]]}, calendar_url(year, p.get("calendar_pid")))


def _flat(v: dict) -> list:
    out = [v]
    for c in v.get("children", []):
        out += _flat(c)
    return out


def does_course_count(program_id: str, course: str, year: str = "FW25/26", completed: list | None = None) -> dict[str, Any]:
    """Would this course count toward the program, and for which requirement? Optionally pass the courses
    already completed (same format as audit_degree_public) so double-counting is checked."""
    st, asof = _year(year)
    p = st["programs"].get(program_id)
    if p is None:
        raise ValueError("unknown program_id; call search_programs first")
    token = webapi.use_state(dict(st))
    try:
        att, _ = _attempts(completed or [], st["catalog"])
        webapi.audit_attempts(program_id, att)
        answer = json.loads(webapi.does_it_count(course))
    finally:
        webapi._CTX.reset(token)
    return _wrap(year, asof, {"course": course, "program": p["title"], "answer": answer},
                 calendar_url(year, p.get("calendar_pid")))


def _prog(st: dict, program_id: str) -> dict:
    p = st["programs"].get(program_id)
    if p is None:
        raise ValueError(f"unknown program_id {program_id!r}; call search_programs first")
    return p


def _private(st: dict, fn):
    token = webapi.use_state(dict(st))          # a private copy: nothing from this call outlives it
    try:
        return fn()
    finally:
        webapi._CTX.reset(token)


def get_course(course: str, year: str = "FW25/26", program_id: str = "", completed: list | None = None) -> dict[str, Any]:
    """One course from the calendar: title, description, prerequisites, exclusions and the courses it unlocks
    (courses that list it as a prerequisite). Pass program_id, and optionally the completed courses, to also
    check the prerequisites against them and see which requirements the course would count toward."""
    st, asof = _year(year)
    p = _prog(st, program_id) if program_id else None

    def run():
        if p is not None:
            att, _ = _attempts(completed or [], st["catalog"])
            webapi.audit_attempts(program_id, att)
        return json.loads(webapi.course_info(course))
    out = _private(st, run)
    if "error" in out:
        raise ValueError(out["error"])
    return _wrap(year, asof, out, calendar_url(year, p.get("calendar_pid")) if p else None)


def check_plan(program_id: str, terms: list, year: str = "FW25/26", completed: list | None = None,
               stream: str = "") -> dict[str, Any]:
    """Check a term-by-term course plan. terms: [{"term": "Fall 2026", "courses": ["LE/EECS 2030", ...]}, ...]
    in order. Each planned course's prerequisites are checked against completed courses and EARLIER terms
    (prereq "same_term" means it depends on a course planned in the same term). Returns the program's
    status before and after the plan and which requirements the plan would finish."""
    if not isinstance(terms, list) or not all(isinstance(t, dict) for t in terms):
        raise ValueError('terms must be a list like [{"term": "Fall 2026", "courses": ["LE/EECS 2030"]}]')
    if len(terms) > 20 or sum(len(t.get("courses") or []) for t in terms) > 200:
        raise ValueError("plan too long: at most 20 terms and 200 courses")
    st, asof = _year(year)
    p = _prog(st, program_id)

    def run():
        att, _ = _attempts(completed or [], st["catalog"])
        return webapi.plan_attempts(program_id, att, terms, stream)
    return _wrap(year, asof, _private(st, run), calendar_url(year, p.get("calendar_pid")))


def compare_programs(program_id: str, other_program_id: str, courses: list, year: str = "FW25/26") -> dict[str, Any]:
    """What-if: the same courses checked against two programs side by side (credits, requirements complete,
    what is still to do in each). Useful when a student is thinking of switching programs."""
    st, asof = _year(year)
    p, q = _prog(st, program_id), _prog(st, other_program_id)

    def run():
        att, _ = _attempts(courses, st["catalog"])
        return webapi.what_if_attempts(program_id, other_program_id, att)
    out = _private(st, run)
    return _wrap(year, asof, {**out, "citation_urls": [calendar_url(year, p.get("calendar_pid")),
                                                      calendar_url(year, q.get("calendar_pid"))]})
