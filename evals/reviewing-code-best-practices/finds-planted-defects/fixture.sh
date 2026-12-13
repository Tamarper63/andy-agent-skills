#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p app
cat > app/report.py <<'FIXTURE'
import json


def load_rows(path, rows=[]):
    f = open(path)
    for line in f:
        rows.append(json.loads(line))
    return rows


def total(rows):
    result = 0
    for row in rows:
        try:
            result += row["amount"]
        except:
            pass
    return result
FIXTURE
cat > pyproject.toml <<'FIXTURE'
[project]
name = "app"
version = "1.0"
requires-python = ">=3.12"
FIXTURE
