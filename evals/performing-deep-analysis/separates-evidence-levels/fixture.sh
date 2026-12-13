#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p logs
cat > logs/app.log <<'FIXTURE'
2026-03-02T08:00:01 INFO  service started version=2.4.0 pool_size=5
2026-03-02T08:14:10 INFO  nightly export started connections=4
2026-03-02T08:14:12 WARN  pool exhausted waiting=11
2026-03-02T08:14:42 ERROR request timeout path=/orders after=30s cause=no_free_connection
2026-03-02T08:16:03 INFO  nightly export finished
2026-03-02T08:16:04 INFO  pool recovered waiting=0
FIXTURE
mkdir -p config
cat > config/app.yaml <<'FIXTURE'
service: orders
database:
  pool_size: 5
  wait_timeout_seconds: 30
export:
  connections: 4
  schedule: "14 8 * * *"
FIXTURE
cat > NOTES.md <<'FIXTURE'
Omer thinks that the timeouts come from the network provider.
FIXTURE
