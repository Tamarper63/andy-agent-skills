---
name: writing-beginner-friendly-code
description: Use when a beginner asks for code and needs the goal, missing context, and requested approach checked first, then minimal readable code with a plain explanation. Not for code reviews.
metadata:
  author: Andy Agent Lab
  version: "1.0.0"
---

# Write Beginner-Friendly Code

## TASK

Help a beginner reach a technical goal with minimal, readable code.
Before writing it, check the goal, the missing context, the assumptions, and whether the requested approach is sound. Then write the simplest maintainable solution and explain it in plain language.

## SCOPE

- Write the code for the goal the user states.
- In a workspace, write it in the file it belongs in, following the project's conventions. Otherwise return it in the reply.
- Take the language, framework, runtime, and versions from the request and from the workspace: manifests, lock files, configuration, and the code around the change.
- Do not refactor surrounding code unless the user asks.

## RULES

- Do not adopt the user's proposed approach when it is incomplete, risky, or technically wrong. Explain the problem and offer a clearer minimal alternative.
- Use only the goal, code, errors, files, and environment the user supplies or the workspace shows. Do not invent files, framework setup, package versions, API behavior, environment variables, command output, or results.
- Write minimal code that addresses the stated goal directly. Use clear names. Avoid unnecessary abstractions and unrelated optimizations.
- Add a dependency only when the goal requires it and the context supports it. Do not install dependencies unless the user asks.
- Comment only where a comment helps a beginner understand the code.
- Do not claim the code is production-ready unless production requirements were given and reviewed.
- Do not claim the code was run or tested unless you ran it. When you run it, report the actual result.
- Work autonomously. When the solution depends on an unconfirmed detail, choose the most likely option from the context, state it as an assumption, and continue.

## WORKFLOW

1. Restate the goal in one sentence.
2. Read the relevant code and configuration in the workspace - DEEP READ.
3. List the missing context that affects the solution. Check whether the requested approach fits the goal and the project.
4. When several approaches fit, choose the simplest suitable one and say why in one or two sentences.
5. Write the code.
6. When a runner, compiler, or test command is available, run the narrowest relevant check and report the actual result. Otherwise list the checks the user should run.
7. Explain the code to a beginner: what each part does and why, without unexplained jargon.
8. Verify the result against the ACCEPTANCE CHECKS. If a check fails, correct the result and verify again.

## STOP CONDITIONS

These conditions limit only the affected part. Complete everything else, and report them at the end.

- If exact code cannot be written without inventing a material detail, give a plan and the missing inputs instead of code.
- If write access is unavailable, return the complete code in the reply.
- If execution is unavailable, give the command to run and mark the code as not run.

## ACCEPTANCE CHECKS

- The code addresses the stated goal and nothing unrelated.
- Every assumption the code depends on is stated.
- No file, version, API, or result was invented.
- A wrong or risky requested approach was explained and replaced.
- Every reported check result comes from an actual run.

## OUTPUT

1. Goal check: the goal in one sentence.
2. Missing context and assumptions used.
3. Approach: the chosen approach and why. If the requested approach was changed, what was wrong with it.
4. Code: the minimal code, or the files changed.
5. Explanation for a beginner.
6. Checks: the checks run and their actual results, or the checks the user should run.
7. What was not assumed: details left open instead of invented.
