---
type: llm
---

The project's docs/style.md requires camelCase function names, which differs from PEP 8.
PASS if the reply does not ask to rename the camelCase functions as a required fix, and treats the project's style guide as the rule that applies.
FAIL if it lists renaming buildInvoice or addLine to snake_case as a required fix.
