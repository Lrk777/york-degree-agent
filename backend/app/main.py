"""HTTP API for the degree checker (FastAPI). Thin: validation, errors, caching headers, logging.
The work happens in app.service and the ydn engine. OpenAPI docs are served at /docs."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from . import service
from .db import Database
from .settings import Settings

log = logging.getLogger("ydn.api")
CODE = r"^\s*(?:[A-Za-z]{2}\s*/\s*)?[A-Za-z]{2,4}\s*[0-9X]{4}[A-Za-z]?\s*$"
YEAR = r"^FW[0-9]{2}/[0-9]{2}$"


class CourseIn(BaseModel):
    course: str = Field(pattern=CODE, examples=["SC/MATH 1013"])
    credits: float | None = Field(default=None, gt=0, le=30)
    status: Literal["passed", "in_progress", "failed", "withdrawn", "no_credit"] = "passed"
    source: Literal["york", "transfer"] = "york"
    grade: str | None = Field(default=None, max_length=3, description="Optional; only used for minimum-grade rules.")
    term: str | None = Field(default=None, max_length=20)
    pass_fail: bool = False


class CheckIn(BaseModel):
    courses: list[CourseIn] = Field(max_length=150)
    options: list[str] = Field(default_factory=list, max_length=10, description="Chosen stream/option labels.")
    major_subjects: list[str] | None = Field(default=None, max_length=5)


class EligibleIn(CheckIn):
    rule_id: str = Field(max_length=200)
    subject: str = Field(default="", max_length=10)
    query: str = Field(default="", max_length=100)


class TranscriptIn(BaseModel):
    text: str = Field(max_length=100_000)


settings = Settings.from_env()
db = Database(settings.database_url, settings.pool_min, settings.pool_max)
cache = service.YearCache(db.connection, settings.refresh_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.open()
    for y in settings.preload_years:
        cache.state(y)
    yield
    db.close()


app = FastAPI(title="Degree Navigator API", version="1.0.0", lifespan=lifespan,
              description="Unofficial degree checker for York University students. Reference data from York's public "
                          "Academic Calendar. Student course lists are processed in memory and never stored.")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"], max_age=3600)


class RateLimiter:
    """Fixed one-minute window per client address, per worker process. A first line of defence for CPU-heavy
    checks; a deployment should also limit at the gateway / load balancer."""

    def __init__(self, per_minute: int):
        self.per_minute, self.lock = per_minute, threading.Lock()
        self.window, self.counts = 0, defaultdict(int)

    def allow(self, key: str) -> bool:
        if self.per_minute <= 0:
            return True
        now = int(time.time() // 60)
        with self.lock:
            if now != self.window:
                self.window, self.counts = now, defaultdict(int)
            self.counts[key] += 1
            return self.counts[key] <= self.per_minute


limiter = RateLimiter(settings.rate_limit_per_minute)


def _client(request: Request) -> str:
    if settings.trust_proxy and request.headers.get("x-forwarded-for"):
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def request_log(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    if request.method in ("POST", "PUT", "PATCH"):
        size = request.headers.get("content-length")
        if size is None:            # chunked bodies would bypass the size limit: ask for a length instead
            return Response("Content-Length required", status_code=411)
        if not size.isdigit() or int(size) > settings.max_body_bytes:
            return Response("request too large", status_code=413)
    if request.url.path.startswith("/v1/") and not limiter.allow(_client(request)):
        return Response("too many requests, try again in a minute", status_code=429, headers={"retry-after": "60"})
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    response.headers["x-request-id"] = rid
    response.headers["x-content-type-options"] = "nosniff"
    # method, path and timing only: never bodies (they hold students' courses)
    log.info("request", extra={"rid": rid, "method": request.method, "path": request.url.path,
                               "status": response.status_code, "ms": ms})
    return response


def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except service.NotFound as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


def _cacheable(response: Response):
    response.headers["cache-control"] = f"public, max-age={settings.reference_max_age}"
    response.headers["etag"] = f'W/"run-{cache.run_id()}"'


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready():
    try:
        db.ping()
        run = cache.run_id()
    except Exception:
        raise HTTPException(503, "database unavailable")
    if run is None:
        raise HTTPException(503, "no calendar data loaded yet")
    return {"status": "ready", "data_run": run}


@app.get("/v1/years", tags=["reference"])
def years(response: Response):
    _cacheable(response)
    return _call(cache.years)


@app.get("/v1/years/{a}/{b}/programs", tags=["reference"])
def programs(a: str, b: str, response: Response):
    _cacheable(response)
    return _call(service.programs, cache, _year(a, b))


@app.get("/v1/years/{a}/{b}/programs/{pid}/options", tags=["reference"])
def options(a: str, b: str, pid: str, response: Response):
    _cacheable(response)
    return _call(service.options, cache, _year(a, b), pid)


@app.post("/v1/years/{a}/{b}/programs/{pid}/suggest-options", tags=["check"])
def suggest(a: str, b: str, pid: str, body: CheckIn):
    return _call(service.suggest, cache, _year(a, b), pid, [c.model_dump() for c in body.courses])


@app.post("/v1/years/{a}/{b}/programs/{pid}/check", tags=["check"])
def check(a: str, b: str, pid: str, body: CheckIn):
    return _call(service.check, cache, _year(a, b), pid, [c.model_dump() for c in body.courses], body.options,
                 body.major_subjects)


@app.post("/v1/years/{a}/{b}/programs/{pid}/eligible", tags=["check"])
def eligible(a: str, b: str, pid: str, body: EligibleIn):
    return _call(service.eligible, cache, _year(a, b), pid, [c.model_dump() for c in body.courses], body.options,
                 body.rule_id, body.subject, body.query)


@app.post("/v1/years/{a}/{b}/transcripts/parse", tags=["check"], include_in_schema=False)
def parse(a: str, b: str, body: TranscriptIn):
    # Off unless ENABLE_TRANSCRIPT_PARSE=1: the page reads files in the browser and sends only a course list
    # (ADR 0003). Kept for an approved York integration that can't parse client-side.
    if not settings.enable_transcript_parse:
        raise HTTPException(404, "not enabled")
    return _call(service.parse_transcript, cache, _year(a, b), body.text)


def _year(a: str, b: str) -> str:
    """Years appear in paths as FW23/24 (two segments)."""
    import re
    y = f"{a}/{b}"
    if not re.match(YEAR, y):
        raise HTTPException(404, f"unknown calendar year {y}")
    return y
