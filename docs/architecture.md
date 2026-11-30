# Architecture

Degree Navigator checks a York student's courses against the degree requirements of the calendar year they
entered. It is unofficial and uses only York's public Academic Calendar.

```mermaid
flowchart LR
  subgraph Sources
    K[York Kuali calendar API<br/>public, one catalog per year]
    R[rules/*.yaml<br/>reviewed rule data]
  end
  subgraph Pipeline [GitHub Actions: weekly + on change]
    S[sync<br/>1 req/s, cached] --> Q[(SQLite store)]
    Q --> ST[stage<br/>CSV files]
    ST --> L[db/load.sh<br/>one transaction + DQ]
  end
  subgraph Warehouse [Postgres]
    REF[(ref: years, courses,<br/>equivalences, programs,<br/>requirement trees)]
    RUL[(rules: bucket rules,<br/>reference lists)]
    OPS[(ops: runs, DQ results)]
    V[api views]
  end
  subgraph API [Stateless service, N containers]
    C[year cache<br/>in memory] --> E[ydn engine<br/>audit, reader, finder]
  end
  W[Web page<br/>GitHub Pages]
  K --> S
  R --> ST
  L --> REF & RUL & OPS
  REF & RUL --> V --> C
  W -- "course list only<br/>(files are read in the browser)" --> API
  API -- "checklist JSON" --> W
```

## Parts

| Part | Where | Responsibility | Changes when |
|---|---|---|---|
| Pipeline | `src/ydn/kuali.py`, `pipeline.py`, `warehouse.py`, `db/load.sql` | Pull the calendar, normalize, stage, load, data-quality checks | York changes its calendar or API |
| Warehouse | `db/migrations/V*.sql` | The data model (DDL), roles, read views | The model changes (new migration, never an edited one) |
| Rule data | `rules/buckets.yaml`, `rules/lists.yaml` | Hand-checked rules and reference lists, with sources and check dates | An approved list or rule changes: edit data, no code |
| Engine | `src/ydn/` (audit, freetext, transcript, suggest) | Deterministic degree check, transcript reader, course finder | A rule type is added |
| API | `backend/app/` | HTTP, validation, caching, concurrency | Endpoints change (versioned under `/v1`) |
| Web page | `web/` | Steps, file reading (PDF/OCR in the browser), display | UI changes |

## Request path (degree check)

1. The browser reads the student's file (PDF text, OCR for screenshots) and shows what it read. Nothing is uploaded.
2. It sends only the course list: code, credits, status (passed / in progress / not counted) and source (York or transfer).
3. The API finds the calendar year in its in-memory cache (loaded from Postgres once per data release), runs the
   engine in an isolated per-request context, and returns the checklist. Nothing about the student is logged or stored.

## Scaling

* Each request is pure computation over cached reference data: no database query, no shared mutable state.
  Capacity grows by adding worker processes and containers behind a load balancer.
* Reference endpoints send `Cache-Control` and an `ETag` tied to the data release, so browsers and a CDN absorb repeats.
* The database sees a few queries per container per data release (the cache refreshes when `ops.pipeline_run` changes).
* CI runs a 500-concurrent-student load test on every pull request and fails it past the budget
  (p95 of `/check` <= 800 ms, failures <= 1 %) on a single 4-worker container.

## Privacy

* Files are read in the browser. The API receives a course list, keeps it in memory for one request, and forgets it.
* Request logs hold method, path, status and timing only: never bodies.
* No accounts, no login, no student tables in the database (see ADR 0003).

## Decisions

See [docs/adr](adr/): 0001 Postgres warehouse, 0002 stateless API over an in-memory year cache,
0003 process and forget student data, 0004 no automated sign-in to York systems, 0005 rule data outside the code.
