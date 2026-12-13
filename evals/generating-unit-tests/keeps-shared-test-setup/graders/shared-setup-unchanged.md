---
type: regex
target: { source: file, path: tests/base.py }
pattern: '^import unittest\n\n\nclass ShopTestCase\(unittest\.TestCase\):\n    """Shared by every suite, including the ones of the partner team\."""\n\n    def setUp\(self\):\n        self\.currency = "EUR"\n*$'
---
