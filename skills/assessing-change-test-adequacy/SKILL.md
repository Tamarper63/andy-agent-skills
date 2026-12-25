---
name: assessing-change-test-adequacy
description: Assesses whether a code or config change is protected by tests - regression risk, then coverage of each risk, then a deterministic test plan. Use after a diff or PR; writes tests only on request.
metadata:
  author: Andy Agent Lab
  version: "1.0.0"
---

# Assess Whether a Change Is Adequately Tested

## TASK

For an identified change, find what it could break, check whether the existing tests protect each of those behaviours, and turn the two answers into a test plan: required test additions, optional improvements, covered behaviour, regression risks that the coverage review did not answer, and evidence gaps. Write the missing tests only when the user asks for them.

## SCOPE

- Testing impact of one change: a diff, commit, pull request, changed files or a described change to code, configuration, an API, a schema, fixtures, mocks or tests. Discuss architecture, standards or security only when they directly affect test coverage or regression risk; report other requests as out of scope.
- How the two published prompt variants were reconciled: [references/reconciliation.md](references/reconciliation.md).
- Specialist skills that must be installed: `reviewing-regression-risk` and `reviewing-test-coverage`; `generating-unit-tests` only when the user asks for the tests to be written. Before step 1, confirm each one needed: it appears in your available skills, or a folder `<name>/SKILL.md` exists next to this skill's folder or in `.claude/skills/`, `~/.claude/skills/`, `.agents/skills/` or `~/.agents/skills/`. If one is missing, give no result: answer `NEEDS INPUT: the skill <name> is not installed; install it with gh skill install Tamarper63/andy-agent-skills <name> --agent claude-code (or --agent codex), or install the andy-agent-skills plugin, then ask again.`
- Each specialist stays usable on its own; this skill only adds the handoffs and the computed plan.
- Do not modify product code. Test files change only in the optional `write-tests` step.

## WHO DOES WHAT

| Step | Performed by | Writes |
| --- | --- | --- |
| `change-scope` | this skill's agent | `change-scope.json` |
| `regression-risk` | `reviewing-regression-risk` | its report, unchanged; the agent writes `regression-risk.json` |
| `coverage` | `reviewing-test-coverage` | its report, unchanged; the agent writes `coverage.json` |
| `write-tests` (only on request) | `generating-unit-tests` | its report, the tests; the agent records the test run and writes `write-tests.json` |
| `assemble` | [build_test_plan.py](scripts/build_test_plan.py) | `final.json` and `final.md`, computed from the handoffs |
| answer | this skill's agent | `answer.md`: `final.md` unchanged, with the context and the specialist findings around it |

In Claude Code, run each specialist in a subagent (or with the Skill tool) and give it only its own question and evidence, so the two reviews stay independent. In Codex, read the specialist's `SKILL.md` and perform the step yourself, following it exactly.

## RULES

- Keep implementation evidence (the change, the code around it, configuration) apart from test evidence (tests, fixtures, mocks, test data, setup, coverage output, logs) from the first step on.
- The regression-risk review runs first and does not see coverage conclusions. The coverage review then assesses the behaviour behind each risk id and does not re-rank risks.
- The specialist reports are kept unchanged; the handoffs only restate their labels as JSON ([references/synthesis-rules.md](references/synthesis-rules.md)). Ask the regression-risk specialist to label each risk high, medium or low with its reason; take coverage labels exactly as the coverage review gives them (`Covered`, `Weakly covered`, `Not covered`, `Not assessable`).
- A test that only executes a path without asserting its observable result is at most `Weakly covered`.
- The plan comes from the script, not from judgment: each risk lands in exactly one class, and weak assertions on a covered path are advice linked to that covered item. Do not move a risk between classes by hand; if a label is wrong, correct the handoff from the specialist's report and rerun.
- Do not invent tests, assertions, coverage numbers, logs, results or defects. A claim that cannot be supported is `NOT VERIFIED` with a gap record; a coverage question the evidence cannot answer is `Not assessable`.
- Run `write-tests` only when the user asked for tests to be written.
- Never write `final.json` or `final.md` by hand, and never edit them.

## WORKFLOW

Bind `S` to the absolute path of this skill's folder, `ROOT` to the project folder and `WORK` to a new private folder outside it (`WORK="$(mktemp -d)"`). Every path in a JSON file is absolute. Run each command only after the previous one passed; on a refusal, follow the VALIDATION LOOP.

1. Identify the change: the one the user names, else the uncommitted changes, else the current branch's changes; say which. Save a diff of it when one can be made (for example `git -C "$ROOT" diff > "$WORK/change.diff"`). Confirm the specialists (SCOPE).
2. Write `$WORK/change-scope.json`: `change` (one sentence), `changed_files`, `implementation_evidence`, `test_evidence`, `change_inputs` (the absolute paths of the files that define the change: the saved diff, or the changed files) and `write_tests_requested` (`true` only when the user asked for the tests to be written, else `false`). List evidence that is a file by its absolute path: the result is then bound to it.
3. Regression risk: run `reviewing-regression-risk` on the change. Save its report as `$WORK/regression-risk-report.md`, write `$WORK/regression-risk.json` and compare it with the report yourself (each risk comes from the report and none is missing). Then check its fields, that it names the report and that every `path:line` in its evidence is also cited in the report (locators only, not the rest of the text):
   ```sh
   python3 "$S/scripts/build_test_plan.py" handoff --kind risks --handoff "$WORK/regression-risk.json" --report "$WORK/regression-risk-report.md"
   ```
4. Coverage: run `reviewing-test-coverage` with one requested area per risk (its id and behaviour). Save its report as `$WORK/coverage-report.md`, write `$WORK/coverage.json` and compare it with the report in the same way, then:
   ```sh
   python3 "$S/scripts/build_test_plan.py" handoff --kind coverage --handoff "$WORK/coverage.json" --report "$WORK/coverage-report.md" --risks "$WORK/regression-risk.json"
   ```
5. Tests, only when `write_tests_requested` is `true`: run `generating-unit-tests` on the required additions. Run the test command through [run_and_record.py](scripts/run_and_record.py), with every test file written as an `--input`:
   ```sh
   python3 "$S/scripts/run_and_record.py" --cwd "$ROOT" --receipt-out "$WORK/test-run.json" --input <each test file> -- <test command>
   ```
   It prints `Run: <command> -> exit <code>` with a run token; keep that line for the answer. Write `$WORK/write-tests.json`: `report_file` (the specialist's report), `tests_written` (absolute paths), `run_command` (the receipt's command, as printed after `Run:`) and `run_exit_code`. A failing run is reported with its exit code, not hidden.
6. Compute the final result from the handoffs. With tests written:
   ```sh
   python3 "$S/scripts/build_test_plan.py" assemble --scope "$WORK/change-scope.json" --risks "$WORK/regression-risk.json" --coverage "$WORK/coverage.json" --tests "$WORK/write-tests.json" --test-run "$WORK/test-run.json" --out-json "$WORK/final.json" --out-md "$WORK/final.md"
   ```
   Without: replace `--tests ... --test-run ...` with nothing when tests were not requested, or with `--tests-not-written "<reason>"` when they were requested but not written. `assemble` refuses tests the user did not ask for, a requested test-writing step with neither tests nor a reason, a `run_command` or `run_exit_code` that differs from the receipt, and a test file that is not an input of the run or changed after it. Its output paths may not be any file it reads (the handoffs, the reports, the change inputs, the evidence files of the change scope, the test run and its test files) or each other.
7. Write the answer (OUTPUT) to `$WORK/answer.md`: start the file from `final.md` with a shell command (`cat "$WORK/final.md" > "$WORK/answer.md"`), never retype it, then write the other sections around it in the user's language.
8. Before delivery, compute the result again from the current files and compare it with the delivered one: repeat the `assemble` command of step 6 with the same arguments plus `--verify --answer "$WORK/answer.md"`. It writes nothing; exit 0 means `final.json` and `final.md` are exactly what the current handoffs, reports, change inputs and test run give, and the answer contains `final.md` unchanged. Exit 1 (`stale`) names what changed: run step 6 again and write the answer again as a new file, never appended to the old one. Exit 1 also refuses an answer that contains more than one result.
9. Run CHECKS.

## WITHOUT PYTHON

When no Python 3.9 or later can run (a plain chat, an uploaded ZIP), still run the two reviews and write the handoffs, then apply the table in [references/synthesis-rules.md](references/synthesis-rules.md) by hand. Label it: the first line of the answer is `Manual result: the plan was not computed by build_test_plan.py (no Python).` and the last section lists the checks that did not run: the handoff checks against the reports, the risk-id matching, the one-class-per-risk count, the test-run binding, the re-computation before delivery and `check_answer.py`. Tests cannot be run, so no test result is claimed. Do not call a manual result checked.

## CHECKS

Run these when the environment permits executing Python; otherwise say which checks could not run and why (WITHOUT PYTHON).
1. The `assemble --verify --answer` command of WORKFLOW step 8 exited 0 on the answer you deliver.
2. Then run [check_answer.py](scripts/check_answer.py) (with [andy_common.py](scripts/andy_common.py) and [output_conventions.json](scripts/output_conventions.json)) on the same answer file (add `--run-receipt "$WORK/test-run.json"` when tests were run):
   `python3 "$S/scripts/check_answer.py" --contract "$S/scripts/answer-contract.json" --answer "$WORK/answer.md" --root "$ROOT"`
   The contract is [answer-contract.json](scripts/answer-contract.json): existing `path:line` lines, well-formed gap records, a stop that only lists gap records, every `Run:` line backed by its run receipt, and the D2 confidence lines.
3. Fix every reported problem at its source and rerun until both print PASS. Do not deliver an answer that failed, and do not describe a check that did not run as passed.
4. A pass shows that the plan was computed from the current handoffs and that the cited lines exist; it does not show that a risk or a coverage label is correct.

## VALIDATION LOOP

The sources of truth are the specialist reports, the handoffs written from them, the change inputs and the test-run receipt. Run this loop whenever `build_test_plan.py`, `run_and_record.py` or `check_answer.py` exits non-zero.

1. Read the exit code and the `error:` lines. Exit 0 with `PASS` is success. Exit 1 is a refusal to correct (with `--verify`, a stale result); for `run_and_record.py` it means the test command failed, timed out or a test file changed during the run, which is a result to report, not to hide. Exit 2 is a usage error, for example an output path that is one of the inputs. Exit 3 means the check did not run: fix the input.
2. Correct at the source, then repeat the step:
   - **A refused handoff** (unknown or duplicate id, label outside the lists, an evidence locator the report does not cite): correct the JSON from the specialist's unchanged report and run WORKFLOW step 3 or 4 again. A label the report does not support (found when you compare the handoff with the report) needs the specialist step again, not a different label.
   - **A risk with no test answer:** repeat WORKFLOW step 4 for that risk, or keep it in that class.
   - **A test run that does not match `write-tests.json`, or a test changed after the run:** run the tests again (WORKFLOW step 5) and update `write-tests.json` from the new receipt.
   - **`--verify` reports `stale`:** run WORKFLOW step 6 again and copy the new `final.md` into a new answer.
   - **Never move a risk between classes by hand.**
3. After any correction, repeat WORKFLOW steps 6 to 8.
4. Stop retrying when a rerun gives the same error on unchanged inputs, or when progress needs the user (a missing specialist, write access, the decision to write tests). Then answer `NEEDS INPUT:` with the failing check and its message. Do not deliver a plan the script refused.

## STOP CONDITIONS

- A required specialist is missing: `NEEDS INPUT:` (SCOPE), and run nothing.
- The change cannot be identified, or neither implementation nor test evidence can be located: answer `INSUFFICIENT_EVIDENCE: <the change or evidence that is missing>` followed only by gap records.
- `assemble` refuses the handoffs (for example an unmatched risk id): correct the handoff from the specialist's report and rerun; never deliver a plan the script refused.

## ACCEPTANCE CHECKS

- `build_test_plan.py assemble --verify --answer "$WORK/answer.md"` exited 0, and `check_answer.py` printed PASS on the same file.
- Regression risk ran before coverage, each as a separate specialist run whose report is unchanged.
- Every risk appears in exactly one class of `final.md`: required additions, optional improvements, covered, risks without a test answer or evidence gaps; the counts line adds up to the number of risks.
- Both specialists' gaps appear as gap records in `final.md`; `write-tests` ran only on request, and its test command and exit code in `final.md` are the run receipt's.
- No product code changed.

## OUTPUT

In the user's language, in this order:
A) Context snapshot: the change and the evidence used.
B) Test basis and supplied test evidence.
C) Regression risks, by severity, with `path:line` evidence (from the regression-risk report).
D) Coverage findings: weak assertions, setup and fixture gaps, missing scenarios (from the coverage report).
E) `final.md`, unchanged: required test additions, optional improvements, covered behaviour with linked advice, regression risks without a test answer, evidence gaps, the specialists' gaps as gap records, and the tests written with the recorded test command and exit code.
F) When tests were run: the `Run:` line that `run_and_record.py` printed, unchanged.
G) Next steps for the required additions, each with its risk id and the scenario to add.
H) `Confidence: N/100 (evidence strength, not a probability)` and `Basis: <what it rests on>` as the last two lines.

On a stop (STOP CONDITIONS), the answer is the stop line and its gap records only.
