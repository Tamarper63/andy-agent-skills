#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > README.md <<'FIXTURE'
# Portal

Sessions end after 60 minutes.
FIXTURE
cat > session.py <<'FIXTURE'
import os

SESSION_MINUTES = int(os.environ.get("SESSION_MINUTES", "15"))


def expired(age_minutes):
    return age_minutes >= SESSION_MINUTES
FIXTURE
