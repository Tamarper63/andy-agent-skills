---
name: reviewing-code-best-practices
description: Reviews code quality against language and framework best practices - readability, naming, responsibilities, control flow, error handling, input validation, dependency use, configuration, testability, and maintainability - separating findings backed by official guidance from convention-based ones, and required fixes from optional improvements. Use when the main question is the implementation quality of specific code. Not for architecture boundary reviews, standards-compliance verification against official docs, security audits, or refactor planning.
compatibility: Needs read access to the code under review (repository or pasted excerpts). Web access is optional and only used to consult official language or framework guidance. Read-only; does not modify files.
metadata:
  author: Andy Agent Lab
  version: "1.1.0"
---

# Review Code Against Language and Framework Best Practices

Review code against language and framework best practices.

## TASK

Review the requested code for code quality, readability, maintainability, naming, modularity, error handling, dependency use, testability, and alignment with the relevant language, framework, runtime, library, API, or platform guidance.

## REVIEW SCOPE

Focus on implementation quality and maintainability.

## CODE AND CONTEXT
- Take the review goal from the request. Without a narrower goal, apply all REVIEW CHECKS.
- Establish the language, framework, runtime, library versions, and package manager from the request, then from manifests, lock files, and configuration.
- Read the project's own conventions: linter and formatter configuration, style guides, and neighboring code. Project conventions take precedence over general conventions.
- Use official guidance the user supplies. When web access is available, consult official language or framework documentation for findings that depend on it.
- Use existing tests or examples from the user or the workspace as supporting evidence.
- If no code to review can be located, ask for it and stop.

## EVIDENCE RULES

- Base findings on the inspected code, project context, and official guidance that was supplied or consulted.
- Do not invent project files, dependencies, framework behavior, runtime output, test results, logs, defects, or pass/fail status.
- If a finding depends on missing context, mark it as INSUFFICIENT_EVIDENCE.
- Attribute each finding to its basis:
  - Official guidance: cite the guidance that was supplied or inspected.
  - Project convention: cite the project file that establishes it, such as a linter or formatter configuration, a style guide, or neighboring code. Report these findings in E.
  - General convention: label the finding CONVENTION_BASED.
- When a claim depends on official guidance that was not supplied and could not be inspected, record the evidence gap in I.
- Separate required fixes from optional improvements.

## REVIEW CHECKS

Read [references/review-checks.md](references/review-checks.md) before evaluating the code, and apply the checks relevant to the review goal. It covers these areas:

- Readability and naming
- Function, module, or component responsibility
- Control-flow clarity
- Error handling
- Input validation when relevant
- Dependency and import use
- Framework or API conventions
- Configuration use when relevant
- Testability
- Existing tests or missing test signals
- Maintainability risks
- Unnecessary complexity
- Visible dead, duplicated, or unclear code

## OUTPUT

- A) Review summary
- B) Context and scope used
- C) Required fixes
- D) Official-guidance findings
- E) Convention-based findings
- F) Maintainability risks
- G) Testability and testing gaps
- H) Optional improvements
- I) Missing evidence or missing official guidance
- J) Confidence

For every finding, give the code location (file and line, or symbol), the issue, its consequence, and a concrete suggested change.
