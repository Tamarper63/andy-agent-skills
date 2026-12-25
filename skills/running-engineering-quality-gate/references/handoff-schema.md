# Handoff and final result fields

All files are JSON objects (strict JSON: no duplicate keys, no NaN). Paths in them are absolute, except finding locators, which are relative to the reviewed project. [gate_findings.py](../scripts/gate_findings.py) checks the selection (`select`), each pass handoff (`pass`) and computes the final result from them (`assemble`).

## `select-route.json`

```json
{
  "route": "architecture-only",
  "dominant_question": "Does the service layer depend on the web framework?",
  "requested_reviews": ["architecture"],
  "route_reason": "The request asks about dependency direction only.",
  "evidence": {"architecture": ["/abs/project/app/", "/abs/project/docs/architecture.md"]},
  "routed_requests": [
    {"id": "REQ-1", "request": "Are the payment tests sufficient?", "route_to": "test-coverage-and-regression"}
  ]
}
```

- `route`: one of the routes in [routing.md](routing.md).
- `requested_reviews` lists every review the request asks for, taken from the request itself and not from the chosen route: `architecture` (structure), `implementation` (conformance to official guidance) and `code-quality` (best practices without a named official source). The check refuses a route that does not answer exactly these reviews and names the route that does. No route answers implementation and code quality together, or all three reviews: then the route that answers the most of them runs, and each review it leaves out is listed in `routed_requests` with its target (`architecture` → `architecture-boundaries`, `implementation` → `implementation-against-docs`, `code-quality` → `code-quality`); a route that answers less than another one could is refused. Missing official sources do not change `implementation` into `code-quality`: the implementation pass reports them as a gap.
- `evidence`: per pass, the absolute paths (files or folders) or URLs of the material the pass uses. A pass that ends with `findings` or `no-findings` needs at least one entry under its own name; evidence listed for another pass does not count. A pass without evidence ends with `evidence-missing`. The files listed are inputs of the final result: a later change to one makes the delivered result stale.
- `routed_requests`: the parts of the request outside the gate (an empty list when there are none). Each has an `id` (unique, and different from every finding id), the `request` and a `route_to` from [routing.md](routing.md) that is not a pass of the route.

## Pass handoff (`architecture-pass.json`, `implementation-pass.json`, `code-quality-pass.json`)

```json
{
  "pass": "architecture",
  "outcome": "findings",
  "report_file": "/abs/work/architecture-pass-report.md",
  "findings": [
    {"id": "ARCH-1", "pass": "architecture", "severity": "P1", "category": "Dependency Direction",
     "evidence": ["app/services/orders.py:3"], "recommendation": "Move the HTTP call behind the gateway interface.",
     "status": "open"},
    {"id": "ARCH-2", "pass": "architecture", "severity": "P2", "category": "Coupling",
     "evidence": ["app/api/views.py:40"], "recommendation": "Check the query for N+1 access.",
     "status": "routed", "route_to": "performance-review"}
  ],
  "gaps": [
    {"claim": "The intended layering of the project", "checked": "README.md; docs/", "result": "NOT FOUND",
     "would_establish": "an architecture note or decision record", "core": false}
  ]
}
```

- `pass`: `architecture`, `implementation` or `code-quality`, matching the step.
- `outcome`: `findings` (at least one finding), `no-findings` (none) or `evidence-missing` (none, and at least one gap with `core: true`). `no-findings` with a `core` gap is refused: a clean result cannot depend on missing evidence. When the specialist's report starts with a stop (`INSUFFICIENT_EVIDENCE: ...` or a HANDS UP line), the outcome must be `evidence-missing`.
- `report_file`: the specialist's report, saved unchanged; an empty or blank report is refused. It is an input of the final result.
- Finding fields: `id` (unique across the whole run, routed requests included), `pass`, `category`, `evidence` (at least one `path:line` or `path:line-line`, relative to the reviewed project; a locator that resolves outside the project is refused, and so is one that the report does not cite: the same line, a report range that covers all of it, or the same file given as an absolute path: both are resolved against `--root`, so a file of another project with the same ending, a bare file name, or a file of the same name in another folder does not count), `recommendation`, `status`, and the severity:
  - Architecture and implementation findings: `severity` `P0`, `P1` or `P2`, as the specialist assigned it.
  - Code-quality findings: `fix`, the class the specialist gave the item: `required` for its required fixes, `optional` for its optional improvements. `reviewing-code-best-practices` rates no severity, so the tool maps the class to the gate's scale: `required` → `P1`, `optional` → `P2`. The gate never assigns `P0` to a code-quality finding; a P0 needs a severity the specialist rated. Leave `severity` out; a given `severity` that differs from the mapping is refused.
  - Architecture categories: Layering, Dependency Direction, Boundary Leakage, Interface Contract, State Ownership, Coupling.
  - Implementation categories: Correctness, Compatibility, Reliability, Maintainability, Performance, Security Controls; every implementation finding also names its authoritative `source`, one of the pass's `sources`.
  - Code-quality findings use the category the specialist gave (for example Error handling).
  - `status: routed` needs `route_to` (not a pass of the route); `status: resolved` needs `resolution`, the text of how it was resolved.
- `gaps`: decision D1 gap records; `core` is true only when the pass's result depends on the gap. When the specialist's report has no gap records, write each one from the report's statement of missing evidence (a missing-evidence section, a `NOT VERIFIED` item or an `INSUFFICIENT_EVIDENCE:` line): `claim` is what could not be established, `checked` what the report says was inspected for it (otherwise the pass's evidence list), `result` `UNAVAILABLE` when the evidence could not be reached and `NOT FOUND` when it was searched for and is absent, and `would_establish` the evidence the report names as missing.
- `sources` (implementation pass): the authoritative sources actually used. Outcome `findings` or `no-findings` needs at least one; with none, the outcome is `evidence-missing` with a `core` gap.
- `resolved` (optional, a later pass only, checked with `--earlier`): `[{"id": "ARCH-1", "reason": "re-checked: ..."}]` closes a finding still open in the earlier pass, once. Only a pass with a result (`findings` or `no-findings`) may close one; an `evidence-missing` pass re-checked nothing. Without it, open findings stay open.

## `final.json` (computed by `assemble`; never written by hand)

Format `andy-agent-skills/quality-gate-result`:

- `route`, `passes_in_order`, `dominant_question`, `requested_reviews`.
- `outcome`: `stopped` exactly when every pass ended with `evidence-missing`; otherwise `complete`. A stopped result renders as the stop: `INSUFFICIENT_EVIDENCE: ...` followed only by gap records.
- `passes`: per pass, its step, outcome, report file and sources.
- `findings_by_pass`: every finding of each pass, with its severity (mapped for code quality), category, evidence, recommendation and status.
- `carried_findings`: every finding still open (open in its pass and not closed by a later `resolved`), with its step and severity.
- `resolved_findings`: every finding resolved in its pass (with its `resolution`) or by a later pass (with that pass's `reason`), and the step that resolved it.
- `routed`: every routed finding and every routed request, each once, with `route_to` and the skill of that target (or none).
- `gaps`: every gap of every pass, with its step.
- `counts`, and `inputs`: the role, path and SHA-256 of every file the result was computed from (selection, handoffs, reports, cited files, evidence files).

`final.md` is the same result as Markdown. `assemble --verify` recomputes both and compares them byte for byte with the delivered files; `--answer` also requires the answer to contain `final.md` unchanged.
