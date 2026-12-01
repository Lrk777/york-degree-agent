# 0001 Postgres as the warehouse

Status: accepted (2026-11-30)

## Context
Calendar data lived in a SQLite file built by CI and exported to JSON for the static page. That works for one
reader, but a service with several containers needs one shared, consistent copy, with a schema others can read and
change safely, and a record of what each load did.

## Decision
Postgres 16, with the model as versioned SQL migrations (`db/migrations/V*.sql`, applied by `db/migrate.sh` with
checksums). Three schemas: `ref` (calendar data), `rules` (reviewed rule data), `ops` (runs, data quality), plus
`api` views as the service's contract. Separate roles: `ydn_etl` writes, `ydn_api` reads.
Loads go CSV -> temp staging -> merge in one transaction; a calendar year is replaced as a whole, so readers see
either the old or the new version, never a mix. Hard data-quality failures roll the load back.

## Consequences
* SQLite stays as the pipeline's local cache (cheap, resumable crawls); Postgres is the system of record.
* Schema changes are reviewed SQL files; an applied migration is never edited.
* The static page can still be built from the same data (export), so it keeps working without the API.
