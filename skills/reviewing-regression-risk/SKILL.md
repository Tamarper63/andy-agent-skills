---
name: reviewing-regression-risk
description: Identifies what a specific code, API, schema, configuration, dependency, integration, or runtime-behavior change could break - directly affected behavior, adjacent flows, interface and contract risks, shared state, backward compatibility, permissions, error handling, and data validation - and prioritizes where verification should focus. Use when assessing the regression risk of a diff, pull request, or described change. Does not review test coverage, write tests, create patches, or produce a change set.
compatibility: Works from a specific change description, a diff, changed files, or an accessible pull request. Tracing callers or adjacent paths in code requires read access to the relevant code. Read-only.
metadata:
  author: Andy Agent Lab
  version: "1.1.0"
---

# Review Regression Risk After a Change

## TASK

Identify behavior, interfaces, flows, dependencies, contracts, configuration, and adjacent paths that may regress because of the identified change.

## SCOPE

Limit the review to regression risk introduced by the identified change.

Separate direct impact from adjacent impact.

Use existing tests only as optional supporting evidence.

Do not perform a test coverage review.

## EVIDENCE RULES

Start with the change the user describes or points to. When the request refers to a change in the workspace, locate the relevant diff, commit, or changed files. Inspect related code and documentation where needed to trace the impact of that change. If several changes fit the request, ask which one to review.

Base findings on the material inspected. Use it to write the change snapshot and distinguish observed changes from potential regressions. Do not invent architecture, dependencies, runtime behavior, logs, coverage, test results, defects, or pass/fail status.

Complete the parts of the review supported by the available evidence. In `Missing evidence`, identify gaps that limit a specific conclusion or verification recommendation.

If the change cannot be identified or the available information is too vague to assess any regression risk, report `INSUFFICIENT_EVIDENCE` and ask for the specific detail or artifact needed to proceed.

## RISK LENSES

- changed behavior
- directly affected interfaces
- adjacent flows
- contracts / schemas / API boundaries
- dependency and integration points
- shared state
- configuration or runtime behavior
- backward compatibility
- authorization or permission boundaries
- error handling
- data shape or validation

## OUTPUT

- A) Change snapshot
- B) Directly affected behavior
- C) Potentially affected adjacent behavior
- D) Regression-sensitive paths
- E) Interface / contract / dependency risks
- F) Risk-prioritized verification focus areas
- G) Missing evidence
- H) Out-of-scope requests
- I) Confidence

## FORBIDDEN

- Do not claim test coverage without inspected test evidence.