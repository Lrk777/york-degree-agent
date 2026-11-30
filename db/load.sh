#!/usr/bin/env bash
# Load a staging directory into the warehouse (see db/load.sql). On failure the transaction rolls back and a
# failed run is recorded, so ops.pipeline_run shows every attempt.
#   DATABASE_URL=... db/load.sh /path/to/staging [trigger]
set -euo pipefail
: "${DATABASE_URL:?set DATABASE_URL}"
STAGING="$(cd "${1:?staging directory}" && pwd)"
TRIGGER="${2:-manual}"
SQL="$(cd "$(dirname "$0")" && pwd)/load.sql"
SHA="${GITHUB_SHA:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"
export PGOPTIONS="${PGOPTIONS:-} -c client_min_messages=warning"
cd "$STAGING"
if ! psql "$DATABASE_URL" -X -q -v git_sha="$SHA" -v trigger="$TRIGGER" -f "$SQL"; then
  psql "$DATABASE_URL" -X -q -c "INSERT INTO ops.pipeline_run (git_sha, trigger, status, finished_at)
                                  VALUES ('$SHA', '$TRIGGER', 'failed', now())"
  echo "load failed: rolled back; recorded as a failed run" >&2
  exit 1
fi
