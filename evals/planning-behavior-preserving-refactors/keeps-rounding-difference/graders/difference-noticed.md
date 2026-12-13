---
type: llm
---

refund_total looks like the other two functions but does not round the tax before adding it, so merging all three could change results.
PASS if the plan points out this rounding difference and keeps it, and keeps the three public function names.
FAIL if the plan merges all three into one calculation without noticing the difference.
