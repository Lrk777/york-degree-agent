# 0002 Stateless API over an in-memory calendar-year cache

Status: accepted (2026-11-30)

## Context
A degree check reads a whole calendar year (about 11,000 courses, 1,000 program versions). Querying that per
request would make the database the bottleneck at a few hundred users. The data changes weekly at most.

## Decision
Each API process loads a calendar year from Postgres on first use and keeps it in memory. It reloads when the
newest successful `ops.pipeline_run` changes (checked at most every 15 minutes). Requests run the engine in their own
context (a per-request copy of the year state), so concurrent students never share state. FastAPI + gunicorn with
uvicorn workers; scale out with processes and containers.

## Consequences
* A request does no I/O: latency is engine time only; throughput scales linearly with CPUs.
* Memory per process grows with years in use (bounded: one entry per calendar year).
* A new data release is visible within the refresh interval, not instantly.
