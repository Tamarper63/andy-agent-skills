# Handoffs and synthesis rules

[build_test_plan.py](../scripts/build_test_plan.py) implements these rules. `plan` reads the two specialist handoffs, refuses any inconsistency and writes the plan as JSON (format `andy-agent-skills/test-plan`) and as Markdown. `assemble` computes the workflow's final result (format `andy-agent-skills/test-adequacy-result`) from the change scope, the same two handoffs and, when tests were written, the write-tests handoff and its test run. The same inputs always give the same bytes.

## Regression-risk handoff (`regression-risk.json`)

```json
{
  "report_file": "/abs/work/regression-risk-report.md",
  "risks": [
    {"id": "R1", "behavior": "Discount is capped at 50% for coupon codes", "severity": "high",
     "evidence": ["shop/pricing.py:42-47"], "test_level": "unit"}
  ],
  "gaps": []
}
```

- `id`: unique; the coverage handoff refers to it.
- `behavior`: the behaviour that could regress, in one sentence.
- `severity`: `high`, `medium` or `low`, from the specialist's prioritization (its verification focus areas). State the basis in the specialist's report, not here.
- `evidence`: a string or a list of strings, normally `path:line` locators from the change. Each `path:line` (a path with a file extension) must also be cited in the specialist's report: the same path with the same line, or a report range of the same path that covers all of it. The tool has no project folder to resolve paths against, so the path must be written as the report writes it: an absolute path does not cite a relative one, a bare file name does not cite `app/x.py`, and a file of the same name in another folder never counts.
- `test_level` (optional): unit, integration, API, end-to-end, security or regression.
- `gaps`: decision D1 gap records (`claim`, `checked`, `result` UNAVAILABLE or NOT FOUND, `would_establish`). When the specialist's report has no gap records, write each one from the report's statement of missing evidence (a missing-evidence section, a `NOT VERIFIED` item or an `INSUFFICIENT_EVIDENCE:` line): `claim` is what could not be established, `checked` what the report says was inspected for it (otherwise the pass's evidence list), `result` `UNAVAILABLE` when the evidence could not be reached and `NOT FOUND` when it was searched for and is absent, and `would_establish` the evidence the report names as missing.
- `report_file`: the specialist's report, saved unchanged; an empty or blank report is refused.

## Coverage handoff (`coverage.json`)

```json
{
  "report_file": "/abs/work/coverage-report.md",
  "coverage": [
    {"risk": "R1", "status": "Not covered", "evidence": ["tests/test_pricing.py (searched; no test calls apply_coupon)"]},
    {"risk": "R2", "status": "Covered", "evidence": ["tests/test_pricing.py:10-18"],
     "weak_assertions": ["tests/test_pricing.py:30 asserts only that no exception is raised"]}
  ],
  "gaps": []
}
```

- `risk`: the id of one risk. One entry per risk; list every relevant test in its `evidence`.
- `status`: exactly one of `Covered`, `Weakly covered`, `Not covered`, `Not assessable` (the labels of `reviewing-test-coverage`).
- `weak_assertions` (optional): weak assertions the coverage review reported for this behaviour.

## Rules

| Risk severity | Coverage status | Goes to |
| --- | --- | --- |
| high or medium | Weakly covered or Not covered | Required test additions |
| low | Weakly covered or Not covered | Optional improvements (reason: low-risk gap) |
| any | Covered, with `weak_assertions` | Covered, with linked advice (reason: weak assertions on a covered path) |
| any | Covered, without `weak_assertions` | Covered |
| any | Not assessable | Evidence gaps |
| any | no coverage entry | Regression risks without a test answer |

Refusals (exit 1, no plan written):
- a coverage entry whose `risk` is not a risk id (an unmatched id);
- two coverage entries for one risk, or two risks with one id;
- a severity, status or evidence value outside the lists above; a gap record without its fields.

Each risk lands in exactly one class. Advice linked to a covered item is not a second class and is not counted in optional improvements.

Order: severity (high, medium, low), then the order of the risks handoff. `specialist_gaps` carries the gaps of both handoffs unchanged, with the step that reported them. `counts` gives the size of each class (they add up to `risks`) and `covered_with_advice`.

## Change scope (`change-scope.json`)

```json
{
  "change": "Coupon discounts are now capped at 50%",
  "changed_files": ["shop/pricing.py"],
  "implementation_evidence": ["/abs/project/shop/pricing.py"],
  "test_evidence": ["/abs/project/tests/test_pricing.py"],
  "change_inputs": ["/abs/work/change.diff"],
  "write_tests_requested": false
}
```

- `write_tests_requested`: `true` only when the user asked for tests to be written. `assemble` refuses tests when it is `false`, and needs either the tests or `--tests-not-written` with the reason when it is `true`.
- `change_inputs` (optional): the absolute paths of the files that define the change (a saved diff, the changed files). They are inputs of the final result: a later change to one makes the delivered result stale.
- `implementation_evidence` and `test_evidence`: the evidence used, as strings. An entry that is the absolute path of an existing file is an input of the final result, like `change_inputs`: `assemble` refuses to write over it, and a later change to it makes the delivered result stale. Any other entry (a description, a relative name, a folder) is recorded as given; give the files themselves to have them checked.

## Write-tests handoff (`write-tests.json`, only when tests were written)

```json
{
  "report_file": "/abs/work/write-tests-report.md",
  "tests_written": ["/abs/project/tests/test_coupon_cap.py"],
  "run_command": "python3 -m pytest tests/test_coupon_cap.py",
  "run_exit_code": 0
}
```

`run_command` and `run_exit_code` must be the command and exit code of the `run_and_record.py` receipt given with `--test-run`, and every file of `tests_written` must be an `--input` of that run, unchanged since. Every other `--input` of the run (a fixture or data file the tests read) must be unchanged too: it becomes an input of the result, so an output may never replace it and a later edit makes the delivered result stale. A failing run (a non-zero exit code) is accepted and reported as it is; a run that did not complete, or whose test file changed during the run, is refused.

## Final result (`final.json`, computed by `assemble`; never written by hand)

The change and its changed files, the two report files, every class of the plan, `specialist_gaps`, `counts`, `tests` (`requested`, `written`, `run_command`, `run_exit_code`, `not_written_reason`) and `inputs`: the role, path and SHA-256 of every file it was computed from (change scope, handoffs, reports, change inputs, evidence files, write-tests handoff and report, test run and test files). `final.md` is the same result as Markdown. `assemble --verify` recomputes both and compares them byte for byte with the delivered files; `--answer` also requires the answer to contain `final.md` unchanged.

## What the rules decide and what they do not

The script decides only the mechanical part: which list a risk goes to, from two labels the specialists assigned. The labels themselves (severity, coverage status) and the risk and coverage findings are judgments of the specialist reviews, recorded unchanged in their reports. A risk without a test answer means the coverage review did not answer that risk; rerun the coverage step for it or report it as such.
