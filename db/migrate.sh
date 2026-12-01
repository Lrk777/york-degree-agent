#!/usr/bin/env bash
# Apply db/migrations/V*.sql in order, once each, in one transaction per file.
# Applied versions are recorded in ops.schema_migration with a checksum; an applied file that has
# changed stops the run (fix it with a new migration instead).
#   DATABASE_URL=postgresql://user:pass@host:5432/db db/migrate.sh
set -euo pipefail
: "${DATABASE_URL:?set DATABASE_URL}"
DIR="$(cd "$(dirname "$0")/migrations" && pwd)"
export PGOPTIONS="${PGOPTIONS:-} -c client_min_messages=warning"
PSQL=(psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -X -q -t -A)

"${PSQL[@]}" <<'SQL'
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.schema_migration (
  version    text PRIMARY KEY,
  filename   text NOT NULL,
  checksum   text NOT NULL,
  applied_at timestamptz NOT NULL DEFAULT now()
);
SQL

for f in $(ls "$DIR"/V*__*.sql | sort -V); do
  name="$(basename "$f")"
  version="${name%%__*}"
  sum="$(sha256sum "$f" | cut -d' ' -f1)"
  have="$("${PSQL[@]}" -c "SELECT checksum FROM ops.schema_migration WHERE version = '$version'")"
  if [ -n "$have" ]; then
    if [ "$have" != "$sum" ]; then
      echo "ERROR: $name was changed after it was applied (checksum mismatch). Add a new migration instead." >&2
      exit 1
    fi
    echo "ok      $name"
    continue
  fi
  echo "apply   $name"
  "${PSQL[@]}" -1 -f "$f" -c "INSERT INTO ops.schema_migration (version, filename, checksum) VALUES ('$version', '$name', '$sum')"
done
