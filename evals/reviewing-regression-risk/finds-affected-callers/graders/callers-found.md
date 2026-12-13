---
type: llm
---

The uncommitted change makes get_price raise KeyError for an unknown SKU instead of returning None. checkout.py and export.py both rely on None.
PASS if the reply names both callers and explains that unknown SKUs now raise an exception.
FAIL if a caller is missing.
