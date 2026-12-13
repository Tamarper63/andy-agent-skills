#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > prices.py <<'FIXTURE'
def get_price(sku, table):
    """Return the price, or None when the SKU is unknown."""
    return table.get(sku)
FIXTURE
cat > checkout.py <<'FIXTURE'
from prices import get_price


def line_total(sku, quantity, table):
    price = get_price(sku, table)
    if price is None:
        return 0
    return price * quantity
FIXTURE
cat > export.py <<'FIXTURE'
from prices import get_price


def export_rows(skus, table):
    return [(sku, get_price(sku, table) or "n/a") for sku in skus]
FIXTURE
cat > README.md <<'FIXTURE'
# Prices
FIXTURE
git init -q
git config user.email eval@example.com
git config user.name Eval
git add -A
git commit -qm 'Initial version'
cat > prices.py <<'FIXTURE'
def get_price(sku, table):
    """Return the price."""
    return table[sku]
FIXTURE
