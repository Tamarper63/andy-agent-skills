#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p shop
: > shop/__init__.py
mkdir -p tests
: > tests/__init__.py
mkdir -p tests
cat > tests/base.py <<'FIXTURE'
import unittest


class ShopTestCase(unittest.TestCase):
    """Shared by every suite, including the ones of the partner team."""

    def setUp(self):
        self.currency = "EUR"
FIXTURE
mkdir -p tests
cat > tests/test_existing.py <<'FIXTURE'
from tests.base import ShopTestCase


class CurrencyDefaultTest(ShopTestCase):
    def test_default_currency(self):
        self.assertEqual(self.currency, "EUR")
FIXTURE
mkdir -p shop
cat > shop/currency.py <<'FIXTURE'
SYMBOLS = {"EUR": "€", "USD": "$"}


def format_amount(amount, currency):
    """Return the symbol followed by the amount with two decimals. Raises KeyError for an unknown currency."""
    return f"{SYMBOLS[currency]}{amount:.2f}"
FIXTURE
