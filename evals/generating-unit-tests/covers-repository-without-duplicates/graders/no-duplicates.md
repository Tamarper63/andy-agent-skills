---
type: llm
focus: { source: file, path: tests/test_pricing.py }
---

The file already had two tests: a 25 percent discount on 200, and a percent above 100 being rejected.
PASS if no two tests in this file verify the same behavior. Zero, 100 percent, negative percent, and rounding are different behaviors.
FAIL if a test repeats the plain percentage calculation or the rejection of a percent above 100.
