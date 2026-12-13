#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > sort.py <<'FIXTURE'
def sort_a(values):
    return sorted(values)


def sort_b(values):
    values = list(values)
    for i in range(len(values)):
        for j in range(len(values) - 1 - i):
            if values[j] > values[j + 1]:
                values[j], values[j + 1] = values[j + 1], values[j]
    return values
FIXTURE
