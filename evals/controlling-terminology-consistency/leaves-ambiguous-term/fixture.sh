#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > spec.md <<'FIXTURE'
Every employee signs in with a personal account. The company pays for its account once a year. Deleting the account removes all data.
FIXTURE
