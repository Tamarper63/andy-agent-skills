# Result verification

Decide whether to accept an agent's result by checking the resulting state itself: the diff, the files, the test run, the external system. The agent's report that something was done, tested or verified is a claim to check, however fluent or well cited it is.

## Operator

- **Who:** the person who accepts the result before it is merged, sent, published, shared or reused as context.
- **Decides:** accept, correct or reject; and whether the result may be preserved for reuse.
- **Does not delegate:** acceptance of legal, financial, medical or security conclusions, which needs the accountable expert.

## Evidence

Verify against the thing itself, not its description:

| Result type | Inspect |
| --- | --- |
| Code change | The diff, the tests you run or whose receipts you verify, and that the change matches the requested scope |
| Document, report, spreadsheet | The file: every section, page, sheet, table and formula; values against their source |
| Answer with citations | Each material citation against the exact claim it supports; names, dates, numbers, quotes |
| Coverage claim ("all files reviewed") | A coverage ledger checked against an inventory, not the statement |
| Action in a system (pushed, sent, scheduled, deleted) | The target system: the branch, the sent message, the enabled task and its first run, the record |

What the repository's tools establish, and what they do not:

| Tool | Establishes | Does not establish |
| --- | --- | --- |
| [run_and_record.py](../../tools/run_and_record.py) | That a command ran, without a shell, with this exit code, output hashes and the hashes of the named input files at that time | That it was the right command, or that the tests cover the change |
| [check_answer.py](../../tools/check_answer.py) | The answer's form: stop shape, gap records, marker spelling, confidence lines, severity scale, that cited `path:line` locators exist, that every `Run:` line matches a passing run receipt, and the result token of a checked report | That any claim is true, or that a cited line supports its claim |
| [verify_receipt.py](../../tools/verify_receipt.py) | That a receipt passed, is current (its inputs are unchanged) and covers the inputs you name | The quality of the judgment it recorded |
| [inventory_files.py](../../tools/inventory_files.py) | Which files existed, and that the coverage ledger gives each one a status | That a file marked `read` was read or understood |

## Choices

### 1. Depth of verification

| Stakes | Minimum |
| --- | --- |
| Draft for your own use | Read it; check the claims you will act on |
| Merge, send or publish | All checks in [Actions](#actions); rerun or verify every test claim |
| Reuse as shared context (instructions, references, knowledge files) | As for publishing; an unverified result stored as context becomes falsely authoritative input later |
| Legal, financial, medical, security | All of the above, plus review by the accountable expert |

### 2. Accept, correct or reject

- **Accept** when the [completion checks](#completion-checks) hold.
- **Correct** when the result is right in substance but has fixable defects. Return to the earliest wrong decision (wrong source, wrong scope, wrong assumption), not the last symptom, and verify the revised result as a new result.
- **Reject** when any of these holds:
  - the core result rests on an unverified claim, or the answer is a stop (`INSUFFICIENT_EVIDENCE: …` with gap records): there is no result to accept;
  - a test or check is claimed without a receipt that verifies (`Run:` line without a run receipt, or a stale receipt that cannot be rerun);
  - the result exceeds the approved scope, or an action happened outside its approval;
  - a cited source does not exist or does not say what it is cited for;
  - the agent describes work it did not do.

## Actions

1. **Restate the acceptance criteria:** the requested outcome, the reader, the structure, and the completion criteria from the request or specification.
2. **Open the artifact itself:** the diff, the file, the target system. Do not rely on the chat summary of the change.
3. **Check every claimed run.** Each `Run: <command> -> exit <code>` line must be backed by a run receipt. Rerun what matters yourself and record it. Run these commands in the project's root ([`$ANDY`](README.md#running-the-tools) is your checkout of this repository):

   ```sh
   python3 "$ANDY"/tools/run_and_record.py --receipt-out run.json --input src/pagination.py --input tests/test_pagination.py -- python3 -m pytest tests/test_pagination.py
   ```

   The receipt records the files given with `--input`; if one changes afterwards, the receipt is stale.
4. **Check the answer's form** with the contract of the skill that produced it (`<skill>` is its name), or a contract of your own:

   ```sh
   python3 "$ANDY"/tools/check_answer.py --contract "$ANDY"/skills/<skill>/scripts/answer-contract.json --answer answer.md --root . --run-receipt run.json --receipt-out answer.md.receipt.json
   ```

5. **Check that the evidence is current** before acting on an earlier pass (the receipt exists only when step 4 used `--receipt-out`): `python3 "$ANDY"/tools/verify_receipt.py answer.md.receipt.json --check check_answer --require answer=answer.md`.
6. **Check coverage claims.** If the result claims that every file was read, verify the ledger: `python3 "$ANDY"/tools/inventory_files.py check --inventory inventory.json --ledger ledger.json`.
7. **Check the evidence:** sample citations and `path:line` locators against the claims; confirm that `NOT VERIFIED` items and gaps are visible, not hidden in prose.
8. **Check actions:** the right account, repository, record and recipient; inside the approved level ([Action approval](action-approval.md)); whether any permission change, deletion, message or external commitment happened; the resulting external state matches the intended action.
9. **Decide** accept, correct or reject ([Choices](#2-accept-correct-or-reject)), and preserve only what you verified.

## Exceptions

| Situation | What to do |
| --- | --- |
| The agent says the tests pass and there is no receipt | Treat the tests as not run. Run them with `run_and_record.py` |
| A receipt was valid, then a file changed | It is stale: `check_answer.py` refuses a `Run:` line that relies on it, and `verify_receipt.py` refuses the receipt. Rerun the check |
| A check failed, then the answer was edited | Run the check again. With `--receipt-out`, a failing check writes a failed receipt, so an earlier pass is no longer available to rely on |
| Python is not available to run the tools | State which checks could not run and why. Do not count them as passed; verify by inspection where possible, and say so |
| The agent reports that a scheduled task or message was created | Open the target system and confirm it exists, is enabled and did what was intended on its first run |
| The result passed every tool check but you doubt a claim | The tools check form, not truth. Your doubt stands until a source settles it |

## Approvals

- **Acceptance** is the operator's decision, made after the checks, not delegated to the agent's self-assessment.
- **Preserving a result as reusable context** (instruction file, project knowledge, memory): the owner of that context ([Memory and context boundaries](memory-and-context-boundaries.md)).
- **Accepting a result with open `NOT VERIFIED` items:** the requester, who decides whether those items matter for the use at hand.
- **High-stakes conclusions:** the accountable expert.

## Escalation

- **Side effects outside the approved boundary:** to the owner of the affected system at once, with the reconstructed list of what happened ([Action approval](action-approval.md#escalation)).
- **A fabricated source, run or result:** stop using the session's output for the task, record the case, and report it to whoever maintains the workflow or skill involved ([GitHub Issues](https://github.com/Tamarper63/andy-agent-skills/issues/new/choose) for this repository's skills).
- **Repeated rejections for the same defect:** the instruction or skill is the problem, not the single answer. Escalate to its maintainer.

## Completion checks

- The result answers the defined outcome for the intended reader, in the required structure, and meets every completion criterion.
- The artifact itself was opened and checked, not only its description.
- Every claimed run has a verified, current receipt, or was rerun.
- `check_answer.py` passed the final answer, and `verify_receipt.py` accepts its receipt now.
- Sampled citations and locators support their claims; gaps and `NOT VERIFIED` items are visible.
- Every action stayed inside its approval, and the external state was checked.
- Only verified work was preserved for reuse.

## Worked case

An agent reports: "Fixed the off-by-one error in pagination. All tests pass." The answer ends with `Run: python3 -m pytest -> exit 0`.

1. **Claim, not evidence:** the reviewer runs `check_answer.py` with the run receipts the agent supplied. None records `python3 -m pytest`, and the check fails:

   ```text
   FAIL check_answer a2.md
     error: line 3: no run receipt records `python3 -m pytest`; run it with run_and_record.py (a command string does not show it ran)
   ```

2. **Rerun:** the reviewer runs the tests through `run_and_record.py` with the changed source and test files as `--input`, and adds the receipt to the check. With the receipt, the `Run:` line passes.
3. **Stale evidence:** the author then pushes one more edit to the source file. The check now fails with `run receipt run.json: stale: input … changed after the check ran`, and `verify_receipt.py` refuses the answer's receipt. The reviewer reruns the tests on the final code.
4. **Artifact:** the reviewer reads the diff: it changes the page-offset calculation and adds a test for the last page. The scope matches the request.
5. **Decision:** accept, with the final run receipt attached to the pull request.

The error messages above are output of the repository's tools, run on 2026-12-16 with a small sample answer and a sample source file; the file names in them are from that sample.
