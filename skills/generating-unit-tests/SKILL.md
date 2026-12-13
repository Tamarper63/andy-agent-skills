---
name: generating-unit-tests
description: Use when asked to write, add, or strengthen unit tests, or set up unit testing, for a repository, ZIP, code sample, or specific target. Not for review-only requests or product code fixes.
metadata:
  author: Andy Agent Lab
  version: "2.0.0"
---

# Generate Unit Tests

## TASK

Generate or improve unit tests for the requested code.
Verify the results against the expected behavior and the original scope.

## SCOPE

- If the user specifies a target, limit the work to that target and its required test setup.
- Without a specified target, cover the whole repository: all relevant packages and testable units. Do not ask for a target.
- If a named target matches several units, cover all of them.
- For partial project files or code samples, limit conclusions to the supplied material.

## RULES

- Do not modify product code.
- Improve existing tests and test-local helpers within scope without additional approval.
- Obtain explicit approval before modifying existing test infrastructure or shared build settings. Treat shared fixtures as infrastructure, even inside a test file.
- Do not weaken assertions, remove tests, skip failures, or change coverage exclusions to obtain a passing result.
- Follow project constraints and the conventions of each language and framework. Verify version-specific decisions against official documentation when needed and permitted.
- Do not duplicate tests. Before writing a test, search the existing suites, including other files and test levels, for an assertion of the same behavior. If one exists, strengthen it when it is weak, and otherwise leave it.
- Work autonomously. Resolve open decisions from the project's code, configuration, and conventions, record the decision, and continue.
- Respect applicable evidence restrictions and permissions when writing files, installing dependencies, or running commands.

## WORKFLOW

1. Identify the code under test and its dependencies - DEEP READ
2. Inspect each package's build files, test runner, configuration, fixtures, mocks, and existing tests.
3. Run the existing tests before making changes when feasible. Record pre-existing failures.
4. Determine expected behavior from requirements, documented contracts, and confirmed bug reports. If expectations conflict, apply STOP CONDITIONS to the affected scenario. If only current behavior is known, label the tests as characterization tests.
5. Map each unit to its expected behavior and existing assertions. Identify missing scenarios, weak assertions, and tests that already cover the same behavior.
6. Prioritize scenarios by risk. Include relevant normal, boundary, invalid-input, error, state-change, and side-effect cases. Record any exclusions and their reasons.
7. Reuse working test infrastructure. If none exists, create compatible test setup and add only the required test dependencies. If existing setup does not fit, apply STOP CONDITIONS.
8. Write or improve tests for each gap. Assert observable behavior. Isolate external dependencies. Follow existing naming and file layout conventions. Keep tests fast, deterministic, independent, and free of duplicate cases.
9. Run the VALIDATION LOOP.

## VALIDATION LOOP

After writing or modifying tests or test infrastructure:

1. Run the narrowest relevant test command.
2. Verify that the intended tests were discovered and executed. Investigate missing, skipped, or unexpectedly excluded tests.
3. Compare failures with the expected behavior, baseline results, and execution evidence.
4. Identify the cause of each failure. Distinguish test defects, infrastructure issues, environment failures, suspected product defects, and unresolved failures.
5. Correct defective in-scope tests. Repair mocks, fixtures, and setup created during this task. Limit changes to existing infrastructure to the approved fix. After each correction, restart at step 1.
6. Run all affected suites, including consumers of changed shared setup. Apply steps 2–5 to these results.
7. Measure coverage when feasible. Compare the executed assertions with the behavior mapped in WORKFLOW step 5.
8. If an unblocked scenario is missing or weakly tested, return to WORKFLOW step 8.

Invalidate affected results after every relevant change.
Repeat until all ACCEPTANCE CHECKS pass or no authorized action can make further progress.

## STOP CONDITIONS

These conditions limit only the affected scenario. Complete everything else, and report them at the end instead of stopping to ask.

- If no code is available at all, report what is missing.
- If a setup decision is not settled by the project, use the language's or framework's documented default and record the choice.
- If the expected behavior is disputed, follow the strongest evidence, in this order: requirements, documented contracts, confirmed bug reports. If none settles it, do not write an assertion that fixes either answer; report the scenario and the conflict.
- If existing infrastructure would have to change, add separate setup next to the new tests instead. If that is not possible, skip the affected scenario and report the smallest change that would allow it.
- If a valid test exposes a suspected product defect, preserve the failing test. Report the expected and actual behavior. Do not attempt a product fix.
- If write access is unavailable, provide complete proposed files. Do not attribute an existing test run to proposed changes.
- If execution is unavailable, provide the command and mark the affected tests as not run.
- If evidence is insufficient or repeated attempts produce no progress, stop the affected work. Report the blocker and what would allow work to resume.

## ACCEPTANCE CHECKS

- Every in-scope package, unit, and planned scenario is accounted for.
- Each required behavior is verified by a relevant assertion.
- No new test repeats a behavior that an existing test already verifies.
- The intended tests and affected suites ran and passed against the latest changes.
- No empty run, skipped test, or stale result was counted as a pass.
- Coverage was measured where feasible. Remaining gaps and measurement limits are documented.
- All changes stayed within the authorized scope.

## OUTPUT

1. Scope, tested behaviors, exclusions, and remaining gaps.
2. Files and setup changes, each marked as written or proposed. Include the complete code only for proposed files; for written files, give the path and the behaviors covered.
3. Exact commands, observed counts, and results for each run.
4. Failure evidence, identified causes, corrections, and rerun results.
5. Coverage tool, metric, scope, and result, or the reason measurement was unavailable.
6. Unmet acceptance checks, blockers, and pending approvals.

Report completion only when all acceptance checks pass.
Mark unsupported conclusions INSUFFICIENT_EVIDENCE and identify the missing evidence.
