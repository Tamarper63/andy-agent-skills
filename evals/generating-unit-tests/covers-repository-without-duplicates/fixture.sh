#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p shop
: > shop/__init__.py
mkdir -p tests
: > tests/__init__.py
mkdir -p shop
cat > shop/pricing.py <<'FIXTURE'
def discount(total, percent):
    """Return total reduced by percent. percent must be between 0 and 100, inclusive."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return round(total * (100 - percent) / 100, 2)
FIXTURE
mkdir -p shop
cat > shop/cart.py <<'FIXTURE'
class Cart:
    def __init__(self):
        self.items = {}

    def add(self, sku, quantity=1):
        """Add quantity of sku. quantity must be positive."""
        if quantity < 1:
            raise ValueError("quantity must be positive")
        self.items[sku] = self.items.get(sku, 0) + quantity

    def remove(self, sku):
        """Remove sku. Raises KeyError when the cart does not hold it."""
        del self.items[sku]
FIXTURE
mkdir -p tests
cat > tests/test_pricing.py <<'FIXTURE'
import unittest

from shop.pricing import discount


class DiscountTest(unittest.TestCase):
    def test_reduces_total_by_percent(self):
        self.assertEqual(discount(200, 25), 150)

    def test_rejects_percent_above_100(self):
        with self.assertRaises(ValueError):
            discount(10, 101)
FIXTURE
