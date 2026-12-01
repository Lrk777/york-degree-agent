# Runbook

## Local stack
```bash
docker compose up --build        # Postgres, migrations, fixture data, API on :8080 (docs at /docs)
```
Without Docker: start Postgres, then `DATABASE_URL=... db/migrate.sh`, load data (below) and
`PYTHONPATH=src:backend uvicorn app.main:app --port 8080`.

## Load real calendar data
```bash
python -m ydn.cli sync --years FW23/24 --programs all --db data/york.db   # ~1 req/s, cached in data/raw
python -m ydn.cli stage --db data/york.db --out data/staging
DATABASE_URL=... db/load.sh data/staging manual
psql "$DATABASE_URL" -c "SELECT * FROM api.latest_dq WHERE NOT passed"
```
A failed hard check rolls the whole load back and records a failed run in `ops.pipeline_run`.

## Change a rule list (e.g. an approved general-education course)
1. Edit `rules/lists.yaml`: the items, and `checked` (the date you verified the source).
2. Open a pull request; CODEOWNERS review; CI runs the warehouse tests.
3. After merge, the pipeline loads it; running APIs pick it up within `DATA_REFRESH_SECONDS` (default 900).

## Change the data model
Add `db/migrations/V00N__what.sql`. Never edit an applied migration: `db/migrate.sh` refuses (checksum).
Regenerate the data dictionary: `psql "$DATABASE_URL" -X -q -t -A -f tools/data_dictionary.sql > docs/data-dictionary.md`.

## API configuration (environment)
| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | — (required; the API won't start without it) | Postgres URL for the read-only `ydn_api` role |
| `ALLOWED_ORIGINS` | the Pages site | CORS allowlist (add `http://localhost:8080` for local work) |
| `PRELOAD_YEARS` | none | Calendar years to load at start-up (e.g. `FW23/24,FW24/25`) |
| `DATA_REFRESH_SECONDS` | 900 | How often to check for a new data release |
| `WEB_CONCURRENCY` | 2 | Worker processes per container |
| `MAX_BODY_BYTES` | 256000 | Request size limit; POST bodies must send Content-Length (411 otherwise) |
| `RATE_LIMIT_PER_MINUTE` | 600 | Requests per client address per worker per minute on `/v1/*` (429 above it; 0 = off). Also limit at the gateway. |
| `TRUST_PROXY` | off | `1` = take the client address from `X-Forwarded-For` (only behind a trusted load balancer) |
| `ENABLE_TRANSCRIPT_PARSE` | off | `1` = accept raw transcript text at `/transcripts/parse`. Off by default: the page sends only a course list (ADR 0003) |

## Health
`/health` = process is up. `/ready` = database reachable and a data release loaded. Logs are one line per request
(method, path, status, ms, request id) and never include bodies.

## Program-wide rules (graduation checks)
`ref.program.policy` (migration V003) holds each program's graduation, continuing and residency wording plus its course
substitutes table, read from the calendar by `reqparse.program_policy`. The engine's `audit.degree_checks` turns them
into checks (GPA estimate, progression GPA, residency, upper-level credits, minimum grades). Wording it can't read is
returned as `not_checked`, never dropped. When York words a rule a new way, add the pattern and a test in
`tests/test_buyer_findings.py` with the real sentence.

## Incidents
* **Checks look wrong for one program**: compare with the calendar page; check `api.latest_dq`; reproduce with the
  same course list in a unit test before fixing.
* **Slow responses**: look at `/check` p95 in the load-test report of the last PR; add workers or containers.
* **Pipeline failed**: `SELECT * FROM ops.pipeline_run ORDER BY run_id DESC LIMIT 5`; the previous release keeps serving.
