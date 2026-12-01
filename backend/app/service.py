"""Degree-check service: everything the HTTP layer calls, with no web framework in it (so it is unit-tested alone).

Design
  * Reference data (calendar years, rules) comes from Postgres through ydn.repository and is cached per process,
    one calendar year at a time. A request never queries the database; it computes over that snapshot.
  * The cache refreshes itself when the pipeline publishes a new run (ops.pipeline_run), checked at most every
    `refresh_seconds`.
  * Student data is processed and forgotten: course lists live only for the duration of a request and are never
    logged or stored.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ydn import repository, webapi
from ydn.codes import CourseCode
from ydn.transcript import Attempt

_CODE = re.compile(r"^\s*(?:([A-Z]{2})\s*/\s*)?([A-Z]{2,4})\s*([0-9]{4}[A-Z]?|[1-4]XXX)\s*$")
STATUS_GRADE = {"passed": "P", "in_progress": "", "failed": "F", "withdrawn": "W", "no_credit": "NCR"}


class NotFound(Exception):
    pass


@dataclass
class YearCache:
    connect: Callable                     # () -> DB-API connection (context manager)
    refresh_seconds: int = 900
    _states: dict = field(default_factory=dict)
    _rules: str | None = None
    _run_id: int | None = None
    _checked: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _maybe_refresh(self):
        if time.monotonic() - self._checked < self.refresh_seconds and self._rules is not None:
            return
        with self.connect() as conn:
            run = repository.latest_run(conn)
            if run != self._run_id or self._rules is None:
                self._rules = json.dumps(repository.rules_document(conn), default=str)
                self._states.clear()               # new data published: drop every cached year
                self._run_id = run
            self._checked = time.monotonic()

    def years(self) -> list[dict]:
        with self.connect() as conn:
            return repository.years(conn)

    def state(self, year: str) -> dict:
        with self._lock:
            self._maybe_refresh()
            st = self._states.get(year)
            if st is None:
                with self.connect() as conn:
                    if year not in {y["year"] for y in repository.years(conn)}:
                        raise NotFound(f"calendar year {year} is not loaded")
                    docs = repository.year_documents(conn, year)
                st = webapi.build_state(year, json.dumps(docs["courses"]), json.dumps(docs["programs"]), self._rules,
                                        json.dumps(docs["chunks"]))
                self._states[year] = st
            return st

    def run_id(self) -> int | None:
        """Newest published data release (refreshing if due); None if nothing has been loaded yet."""
        with self._lock:
            self._maybe_refresh()
            return self._run_id


def to_attempts(courses: list[dict]) -> list[Attempt]:
    """API course entries -> engine attempts. Status is what matters; a letter grade is optional and only used
    where a rule needs a minimum grade (e.g. prerequisites)."""
    out = []
    for i, c in enumerate(courses):
        m = _CODE.match(c["course"].upper())
        if not m:
            raise ValueError(f"courses[{i}]: {c['course']!r} is not a course code")
        fac, subj, num = m.groups()
        credits = float(c.get("credits") or 3.0)
        status = c.get("status", "passed")
        transfer = c.get("source") == "transfer"
        grade = c.get("grade") or ("TR" if transfer and status == "passed" else STATUS_GRADE[status])
        out.append(Attempt(CourseCode(subj, num, fac, credits), credits, grade, status,
                           "Transfer credit" if transfer else (c.get("term") or ""), bool(c.get("pass_fail")),
                           order=float(i)))
    return out


class _Scope:
    """Run engine calls against a private copy of the year's state (one per request)."""

    def __init__(self, base: dict):
        self.state = dict(base)

    def __enter__(self):
        self.token = webapi.use_state(self.state)
        return self

    def __exit__(self, *exc):
        webapi._CTX.reset(self.token)
        return False


def _program(st: dict, pid: str) -> dict:
    p = st["programs"].get(pid)
    if p is None:
        raise NotFound(f"program {pid} not found in {st['year']}")
    return p


def programs(cache: YearCache, year: str) -> list[dict]:
    st = cache.state(year)
    return [{"pid": pid, "code": p["code"], "title": p["title"], "faculty": p["faculty"]}
            for pid, p in sorted(st["programs"].items(), key=lambda kv: kv[1]["title"])]


def options(cache: YearCache, year: str, pid: str) -> list[dict]:
    st = cache.state(year)
    _program(st, pid)
    with _Scope(st):
        return json.loads(webapi.options(pid))


def suggest(cache: YearCache, year: str, pid: str, courses: list[dict]) -> list[dict]:
    st = cache.state(year)
    _program(st, pid)
    with _Scope(st):
        return webapi.suggest_for(pid, to_attempts(courses))


def check(cache: YearCache, year: str, pid: str, courses: list[dict], chosen: list[str],
          major_subjects: list[str] | None = None) -> dict:
    st = cache.state(year)
    _program(st, pid)
    with _Scope(st):
        out = webapi.audit_attempts(pid, to_attempts(courses), ",".join(major_subjects or []), "|".join(chosen))
        out["categories"] = json.loads(webapi.categories())
        out["advisor_summary"] = webapi.advisor_summary()
        for k in ("result", "report", "open"):          # internal views the page doesn't use
            out.pop(k, None)
        return out


def eligible(cache: YearCache, year: str, pid: str, courses: list[dict], chosen: list[str], rule_id: str,
             subject: str = "", query: str = "") -> dict:
    st = cache.state(year)
    _program(st, pid)
    with _Scope(st):
        webapi.audit_attempts(pid, to_attempts(courses), "", "|".join(chosen))
        return json.loads(webapi.eligible(rule_id, subject, query))


def parse_transcript(cache: YearCache, year: str, text: str) -> dict:
    st = cache.state(year)
    with _Scope(st):
        out = json.loads(webapi.preview(text))
        out.pop("redacted", None)          # never echo the document back
        for c in out["courses"]:
            c.pop("line", None)
        return out
