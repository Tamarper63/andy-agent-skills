---
name: planning-behavior-preserving-refactors
description: Plans a small, staged refactor that improves code structure, readability, or maintainability while preserving externally visible behavior - identifying the behavior to preserve, current structure issues, required versus optional changes, behavior-change risks, and the tests or checks to run. Use before extracting functions, reducing duplication, simplifying control flow, renaming internals, or separating responsibilities. Produces a plan only; does not edit code or claim the refactor was run or tested.
compatibility: Needs read access to the code to refactor (repository or pasted excerpts); searching callers and existing tests improves the plan. Running existing tests for a baseline is optional and requires command-execution permission. Does not modify files.
metadata:
  author: Andy Agent Lab
  version: "1.1.0"
---

# Plan a Behavior-Preserving Code Refactor

Plan a behavior-preserving code refactor.

## TASK

Review the requested code and produce a refactor plan that improves structure, readability, or maintainability without changing existing behavior.

## REFACTOR SCOPE

Focus on planning a small behavior-preserving refactor.

Do not introduce new product behavior unless the user explicitly asks for it.

Do not claim the refactor was implemented, run, tested, or verified unless execution evidence is supplied.

Do not invent project files, dependencies, tests, runtime output, logs, or hidden architecture.

## CODE AND CONTEXT

- Plan the refactor for the code the user names, pastes, or points to. When the request refers to code in the workspace, locate it and read it in full. If several files or symbols fit, ask which one.
- Take the refactor goal from the request. If the request names the code but not what should improve, ask before planning; the goal determines which changes belong in the plan.
- With repository access, find callers and usages of the affected symbols, the public or exported surface, configuration keys the code reads, and the tests that exercise it. Identify the behavior to preserve from this evidence, from examples or expected inputs and outputs the user supplies, and from the files, APIs, or names the user says must not change.
- Run existing tests to record a baseline only when command execution is permitted and the user agrees; report the actual command and result. Otherwise list the commands in H as not run.
- When callers or tests cannot be searched, as with a pasted excerpt, still plan the refactor. Flag steps that touch public or shared symbols as BEHAVIOR_CHANGE_RISK and list the missing search in I.
- If the code cannot be located or identified, ask for it and stop.

## BEHAVIOR-PRESERVATION RULES

- Identify the behavior that must remain unchanged.
- Identify inputs, outputs, side effects, API contracts, configuration behavior, and error behavior that may be affected.
- If behavior is unclear, mark it as INSUFFICIENT_EVIDENCE.
- If the requested refactor may change behavior, flag it as BEHAVIOR_CHANGE_RISK.
- Prefer the smallest staged refactor that achieves the stated goal.
- Separate required refactor steps from optional cleanup.
- Do not remove code unless the inspected material shows that it is unused, duplicated, or unnecessary.
- Do not rename public APIs, exported symbols, routes, configuration keys, or externally used fields unless the user explicitly approves that scope.

## REVIEW CHECKS

- Current responsibility boundaries
- Duplication
- Function or module size
- Naming clarity
- Control-flow complexity
- Data-flow clarity
- Side effects
- Public API or interface stability
- Configuration or environment coupling
- Test impact
- Regression-sensitive paths

## OUTPUT

- A) Refactor goal check
- B) Behavior that must be preserved
- C) Current structure issues
- D) Refactor plan
- E) Required changes
- F) Optional cleanup
- G) Behavior-change risks
- H) Tests or checks to run
- I) Missing evidence
- J) Confidence
