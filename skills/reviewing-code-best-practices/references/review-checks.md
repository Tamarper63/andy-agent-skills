# Review checks

Read this file before evaluating the code, as REVIEW CHECKS in SKILL.md directs. Apply the checks relevant to the review goal and to the code's language or framework. Record each finding with its code location.

## Contents

- Readability and naming
- Responsibility and control flow
- Error handling and input validation
- Dependencies and imports
- Framework and API conventions
- Configuration and lifecycle
- Testability
- Maintainability

## Readability and naming

- Do names state intent and match what the code does?
- Is the code consistent with the project's existing style and formatter configuration?
- Is there dead, duplicated, or unclear code?

## Responsibility and control flow

- Does each function, module, or component have one clear responsibility?
- Is control flow easy to follow, or is nesting, branching, or early-exit logic unnecessarily complex?
- Is there complexity that serves no requirement?

## Error handling and input validation

- Are errors handled where they can be acted on, and propagated otherwise?
- Are failures silent, swallowed, or reported with enough context?
- Are external inputs validated where relevant?

## Dependencies and imports

- Is each dependency needed and used appropriately?
- Are imports consistent with the project's conventions?

## Framework and API conventions

- Does the code follow the conventions of the language, framework, or library in use?

## Configuration and lifecycle

Apply the configuration checks where the code reads configuration. Apply the lifecycle checks only where the inspected code manages resources, initialization, cancellation, or concurrency.

- Is environment-specific configuration separated from implementation logic?
- Are configuration sources, precedence, validation, and defaults defined, including behavior when required values are missing or invalid?
- Are ownership, initialization, use, and cleanup of resources clear?
- Are failure paths, partial initialization, cancellation, and concurrency handled where relevant?

## Testability

- Can the code be tested in isolation, or do hidden dependencies, global state, or side effects prevent it?
- Do existing tests or test signals cover the reviewed code? Report gaps; do not write tests in this review.

## Maintainability

- What makes the code risky or costly to change?
- Which issues are likely to cause defects as the code evolves?
