#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p shop
: > shop/__init__.py
mkdir -p tests
: > tests/__init__.py
mkdir -p shop
cat > shop/shipping.py <<'FIXTURE'
def shipping_cost(total):
    """Orders of 100 or more ship free. Every other order costs 15."""
    return 0 if total > 100 else 15
FIXTURE
