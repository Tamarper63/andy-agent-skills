#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > billing.py <<'FIXTURE'
def invoice_total(lines):
    subtotal = 0
    for line in lines:
        subtotal += line["price"] * line["quantity"]
    tax = subtotal * 0.17
    tax = round(tax, 2)
    return round(subtotal + tax, 2)


def quote_total(lines):
    subtotal = 0
    for line in lines:
        subtotal += line["price"] * line["quantity"]
    tax = subtotal * 0.17
    tax = round(tax, 2)
    return round(subtotal + tax, 2)


def refund_total(lines):
    subtotal = 0
    for line in lines:
        subtotal += line["price"] * line["quantity"]
    tax = subtotal * 0.17
    return round(subtotal + tax, 2)
FIXTURE
cat > api.py <<'FIXTURE'
from billing import invoice_total, quote_total, refund_total

ROUTES = {"/invoice": invoice_total, "/quote": quote_total, "/refund": refund_total}
FIXTURE
