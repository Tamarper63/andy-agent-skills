# Routing: what the gate answers and where everything else goes

The gate answers structure and implementation questions only. Its sources are the Engineering Quality Gate guide and policy, and the code-review route selector, of the [Andy Agent Lab site](https://www.andyagentlab.com/library/).

## Routes

| Route | Dominant question | Passes, in order |
| --- | --- | --- |
| `architecture-only` | Is the system structure correct? Boundaries, layering, ownership, dependency direction, state flow, interface separation. | architecture |
| `implementation-only` | Is this implementation correct according to official framework, runtime, API, platform or standards guidance? | implementation |
| `architecture-then-implementation` | Both questions, asked explicitly. | architecture, then implementation |
| `code-quality-only` | Is this code good by language and framework best practices, with no named official source? | code quality |
| `architecture-then-code-quality` | Structure and code quality, asked explicitly. | architecture, then code quality |

Rules taken from the sources:
- Choose one dominant path first; run both only when both questions are present (site guide, "Choose the dominant review path" and "Run both only when both are needed").
- Architecture runs first; the two passes stay separate and their findings are not merged (policy rules 2 and 3).
- Each path needs its own evidence: structural evidence for architecture, authoritative guidance or a clearly supplied source boundary for implementation (policy rule 4).
- No route runs implementation and code quality together. When both are asked (with or without architecture), the dominant question picks the route among those that answer the most of the request, and the review it leaves out is routed (`implementation-against-docs` or `code-quality`); [gate_findings.py](../scripts/gate_findings.py) `select` enforces this from `route`, `requested_reviews` and `routed_requests` (`ROUTES` in that script is the source of the passes of each route).

The two code-quality routes are an addition of this skill: the site places code quality outside the gate and routes it to the code-review hub. This skill runs that review as a gate pass so that a request for "structure and code quality" is answered with the same separated, checked passes. The code-quality specialist rates no severity; [handoff-schema.md](handoff-schema.md) gives the mapping of its required fixes and optional improvements to P1 and P2. A code-quality pass never replaces an implementation pass whose official sources are missing; the implementation pass reports those sources as missing evidence instead.

## Targets for routed findings and requests

`route_to` must be one of these values ([gate_findings.py](../scripts/gate_findings.py) `ROUTE_TARGETS` is the source of this list). A target that is a pass of the current route is refused: record the finding in that pass instead.

| `route_to` | Review | Skill in this repository |
| --- | --- | --- |
| `architecture-boundaries` | Architecture and boundaries | `reviewing-architecture-boundaries` |
| `implementation-against-docs` | Implementation against official guidance | `checking-implementation-against-docs` |
| `code-quality` | Language and framework code quality | `reviewing-code-best-practices` |
| `test-coverage-and-regression` | Test coverage and regression risk | `assessing-change-test-adequacy` |
| `refactor-planning` | Behavior-preserving refactor planning | `planning-behavior-preserving-refactors` |
| `unit-test-generation` | Writing unit tests | `generating-unit-tests` |
| `ui-ux-review` | UI/UX review | `reviewing-ui-ux` |
| `seo-review` | Website SEO | `reviewing-website-seo` |
| `analytics-tracking` | Analytics and funnel tracking | `auditing-ga4-funnel-tracking` |
| `security-review` | Code security review | `reviewing-code-security` |
| `performance-review` | Performance review | none in this repository |

A routed item is reported with its target; the gate does not answer it. When the target has no skill here, say so.
