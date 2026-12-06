---
name: generating-unit-tests
description: Generates focused unit tests for specified code in a repository, ZIP, or code sample, following the project's existing test framework, runner, file layout, fixtures, and conventions, then runs the narrowest relevant test command when possible and reports the actual result. Use when new unit tests are needed for a file, function, class, module, or component. Not for auditing whether existing tests are adequate.
compatibility: Needs read access to the project and its existing tests. Writing test files and running tests require file-write and command-execution permission; without them, returns the proposed tests and marks them not written and not run.
metadata:
  author: Andy Agent Lab
  version: "1.1.0"
---

# Generate Unit Tests From a Repository, ZIP, or Code

Generate unit tests for code in a repository, ZIP, or code sample.

## TASK

Inspect the code and its project, and create focused unit tests for the specified code.

## INSTRUCTIONS

- Test the code the user names, pastes, or points to. When the request refers to code in the workspace, locate the file, function, class, module, or component and read it with its dependencies. If several candidates fit, ask which one.
- Identify the language, test framework, test runner, file structure, and existing testing conventions from the project: test configuration, package or build files, and existing tests. Follow any project constraints the user states.
- Use neighboring tests as the primary reference for naming, setup, fixtures, mocks, helpers, and assertions.
- Use supplied requirements, expected behavior, or a described bug as the test basis. If none are supplied, test the code’s current observable behavior and state that this is the basis.
- Cover the relevant normal, invalid-input, boundary, error, state-change, and side-effect cases.
- Test observable behavior rather than private implementation details.
- Keep tests focused, fast, isolated, deterministic, and runnable in any order.
- Reuse existing project test utilities and isolate external dependencies with the project’s established mechanisms.
- Add the tests in the correct project location and avoid duplicating existing coverage.
- Limit changes to test files. If correct testing requires a production-code, configuration, or dependency change, report it before expanding the scope.
- If the test framework or test location cannot be determined from the project, as with a standalone code sample, ask one precise question and wait for the answer before writing the tests.
- Write test files only when file-write permission is available. Otherwise return the complete test code with its intended path, marked as proposed and not written.
- Run the narrowest supported test command when command execution is available and permitted. Otherwise report the command with the result Not run. Report only the actual result.
- If the code to test cannot be located or identified, ask for it and stop.

## OUTPUT

1. Target test file path, and whether the file was written or is proposed and not written
2. Complete test code
3. Test command
4. Execution result: Passed / Test failure / Execution blocked / Not run
5. Exact failure evidence or reason when the result is not Passed
