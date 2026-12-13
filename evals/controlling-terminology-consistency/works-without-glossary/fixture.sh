#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > guide.md <<'FIXTURE'
# Scheduler guide

A job is one scheduled execution of a script. Create a job on the Schedule page. The task starts at the time you set. If the run fails, the job is started again after five minutes.
FIXTURE
