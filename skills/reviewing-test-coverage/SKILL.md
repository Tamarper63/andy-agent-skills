---
name: reviewing-test-coverage
description: Audits existing tests against the features, behavior, requirements, or implementation they should cover - classifying coverage per feature as Covered, Weakly covered, Not covered, or Not assessable, and reporting weak assertions, fixture, mock, and setup problems, and missing scenarios as coverage gaps. Use when the question is whether existing tests adequately cover specified behavior. Does not write tests, analyze broader regression risk, or produce a remediation plan.
compatibility: Needs read access to the tests and to the behavior, requirements, or implementation they should cover (repository or pasted excerpts). Running tests or coverage tools is optional, requires command-execution permission, and is done only when the user asks. Does not modify files.
metadata:
  author: Andy Agent Lab
  version: "1.1.0"
---

# Review Test Coverage

Run a test coverage review for the requested areas.

## TASK

Audit existing tests against the feature, behavior, requirement, or implementation evidence for the requested areas.

For each requested feature, behavior, requirement, or implementation area:
- identify the expected behavior from the test basis
- identify matching existing tests
- determine what the tests assert
- classify coverage quality
- identify missing test scenarios as coverage gaps
- mark missing evidence where the available evidence is insufficient

## SCOPE

Review the test evidence for the requested areas only.

Do not generate tests or produce a remediation plan.

## LOCATE THE EVIDENCE

- Review the features, behavior, requirements, or implementation areas the user names or points to. When they are in the workspace, locate the implementation and the tests that exercise it: test directories, files that follow the project's test naming, and tests that import or call the implementation. If several areas fit the request, ask which one.
- Use requirements, specifications, or acceptance criteria the user supplies or points to as the test basis. Without them, derive the expected behavior from the implementation and its documentation, and state that basis in A.
- Use coverage output, logs, or execution results when they are supplied or present in the workspace. Run tests or coverage tools only when the user asks and command execution is permitted; report the actual command and result.
- When no matching test is found after searching the relevant test locations, classify the item Not covered and name the locations searched.
- If the area to review cannot be identified, or neither requirements nor implementation for it can be found, ask for the specific material and stop.

## EVIDENCE RULES

Base findings only on the inspected materials.

Do not invent requirements, expected behavior, tests, assertions, fixtures, mocks, logs, coverage numbers, execution results, defects, or pass/fail status.

If a feature, behavior, requirement, implementation area, or matching test cannot be assessed from the available evidence, classify it Not assessable and list the missing material in D.

## COVERAGE QUALITY LABELS

- Covered: matching tests directly exercise the expected behavior and include meaningful assertions for the expected result.
- Weakly covered: matching tests touch the behavior but assertions, setup, inputs, edge cases, or expected-result checks are incomplete.
- Not covered: no matching test was found for the expected behavior.
- Not assessable: the available evidence is insufficient to determine coverage.

## CHECK

- expected behavior
- matching tests
- assertions and expected results
- positive paths
- negative paths
- edge and boundary cases
- error paths
- authorization or permission behavior, when relevant
- integration behavior, when relevant
- fixtures, mocks, setup, cleanup, and test data
- coverage output, only if available

## OUTPUT

### A) Coverage status by feature

For each requested feature, behavior, requirement, or implementation area:
- expected behavior
- matching tests
- assertion summary
- coverage quality: Covered / Weakly covered / Not covered / Not assessable
- evidence basis
- missing scenario gaps

### B) Test quality findings

- weak assertions
- missing expected-result checks
- fixture, mock, setup, cleanup, or test-data issues
- overbroad or non-specific tests
- tests that execute behavior without verifying observable outcomes

### C) Missing test scenarios by feature

List missing scenarios only as coverage gaps.

Do not write test cases, code, fixtures, mocks, or implementation steps.

### D) Missing evidence

List the exact missing material needed to complete the review.

### E) Confidence

State High / Medium / Low and explain the evidence basis.

## OUT OF SCOPE

- writing or modifying test code
- creating patches or implementation changes
- producing a remediation or changeset plan
- analyzing broader regression risk beyond the test-coverage evidence
- claiming coverage, execution results, defects, or pass/fail status that are not supported by the inspected materials
