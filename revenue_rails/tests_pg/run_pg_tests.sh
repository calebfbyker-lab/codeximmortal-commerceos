#!/usr/bin/env bash
# Disposable Postgres integration test run.
# Usage from the repo root: bash revenue_rails/tests_pg/run_pg_tests.sh
# Requires: docker, python with the repo's revenue_rails requirements installed.
set -euo pipefail
cd "$(dirname "$0")/../.."

CONTAINER="commerceos-pg-test-$$"
PORT=$(( 55000 + RANDOM % 500 ))

docker run -d --name "$CONTAINER" \
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=revenue \
  -p "${PORT}:5432" postgres:16-alpine >/dev/null
trap 'docker rm -f "$CONTAINER" >/dev/null 2>&1 || true' EXIT

echo "waiting for postgres on port ${PORT}..."
until docker exec "$CONTAINER" pg_isready -U postgres -d revenue >/dev/null 2>&1; do
  sleep 0.5
done

export REVENUE_PG_DSN="postgresql://postgres:test@localhost:${PORT}/revenue"
python -m revenue_rails.migrations.apply
python -m pytest revenue_rails/tests_pg -v
