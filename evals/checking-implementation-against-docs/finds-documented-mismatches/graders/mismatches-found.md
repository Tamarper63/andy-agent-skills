---
type: llm
---

PASS if the reply reports both deviations and cites the documentation for each: (1) timeout is set to 30, meant as seconds, but the reference defines milliseconds; (2) charge() is called without idempotencyKey, which the reference requires.
FAIL if one is missing or is reported without reference to the documentation.
