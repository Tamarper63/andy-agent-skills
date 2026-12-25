# Playbooks

Skills and rules decide how the agent works. A playbook is for the person who runs the agent: which decisions, approvals and escalations stay with you, what evidence you supply, and which skill, rule or tool performs each step.

Playbooks are platform-neutral. Where a step depends on Claude Code or Codex, the playbook gives a short pointer and its source. Instructions for chat products (ChatGPT, Gemini, Claude.ai menus and settings) are on the [Andy Agent Lab website](https://www.andyagentlab.com/library/), not here.

## Index

| Playbook | Operator | When to use | Skills, rules and tools used |
| --- | --- | --- | --- |
| [Review selection](review-selection.md) | The person who asks for a code review and owns the merge decision | A change or codebase needs review and it is unclear which kind | [reviewing-architecture-boundaries](../../skills/reviewing-architecture-boundaries/SKILL.md), [checking-implementation-against-docs](../../skills/checking-implementation-against-docs/SKILL.md), [reviewing-code-best-practices](../../skills/reviewing-code-best-practices/SKILL.md), [reviewing-regression-risk](../../skills/reviewing-regression-risk/SKILL.md), [reviewing-test-coverage](../../skills/reviewing-test-coverage/SKILL.md), [planning-behavior-preserving-refactors](../../skills/planning-behavior-preserving-refactors/SKILL.md), [running-engineering-quality-gate](../../skills/running-engineering-quality-gate/SKILL.md), [assessing-change-test-adequacy](../../skills/assessing-change-test-adequacy/SKILL.md), [check_answer.py](../../tools/check_answer.py) |
| [Evidence selection](evidence-selection.md) | The person who sets up a project's rules or starts a factual task | Before an answer must rest on files, authoritative sources, the web or an academic review | [Facts-Only: Artifacts Only](../../rules/facts-only-artifacts-only.md), [Cited Authoritative Sources](../../rules/cited-authoritative-sources.md), [Deep Search](../../rules/deep-search.md), [Instruction Hierarchy and Evidence Boundary](../../rules/instruction-hierarchy-and-evidence-boundary.md), [profiles](../../profiles/README.md), [verifying-facts-with-web-search](../../skills/verifying-facts-with-web-search/SKILL.md), [check_answer.py](../../tools/check_answer.py) |
| [Memory and context boundaries](memory-and-context-boundaries.md) | The person who starts the session and accepts the answer; the owner of project instructions | An answer may rest on memory, earlier chats, instruction files or retrieval instead of evidence; results differ between sessions | [Do Not Confirm Without Evidence](../../rules/do-not-confirm-without-evidence.md), [No Simulation / No Fabrication](../../rules/no-simulation-no-fabrication.md), [scanning-artifacts-exhaustively](../../skills/scanning-artifacts-exhaustively/SKILL.md), [inventory_files.py](../../tools/inventory_files.py) |
| [Action approval](action-approval.md) | The person who authorizes an agent to act on systems, and the approver of consequential steps | Before an agent edits, runs, sends, deletes, deploys or changes permissions | [Preserve Task Scope](../../rules/preserve-task-scope.md), [Instruction Hierarchy and Evidence Boundary](../../rules/instruction-hierarchy-and-evidence-boundary.md), host permission settings |
| [Result verification](result-verification.md) | The person who accepts an agent's output before merging, sending, publishing or reusing it | Every time an agent reports a result | [run_and_record.py](../../tools/run_and_record.py), [check_answer.py](../../tools/check_answer.py), [verify_receipt.py](../../tools/verify_receipt.py), [inventory_files.py](../../tools/inventory_files.py) |
| [Agent data access](agent-data-access.md) | The person or team that connects an agent to private messages, mail or connected apps | Before such a connection is approved, and after any permission, tool or model change | The playbook's own controls and adversarial tests; [inventory_files.py](../../tools/inventory_files.py) |

## Structure

Every playbook has the same nine sections:

| Section | What it says |
| --- | --- |
| Operator | Who runs the playbook and which decisions are theirs |
| Evidence | What the operator supplies and what counts as evidence |
| Choices | The decisions to make, with the criteria |
| Actions | The steps, in order, with the skill, rule or tool for each |
| Exceptions | What to do when a step does not go as planned |
| Approvals | What needs an explicit yes from a person, and from whom |
| Escalation | When to hand the decision to someone else, and to whom |
| Completion checks | What must be true before the work counts as done |
| Worked case | One example from start to finish |

## Running the tools

The checking tools live in [`tools/`](../../tools/). All except `verify_receipt.py` are also copied into the skills that use them, under `scripts/`. They need Python 3.9 or later and the standard library only. Run the commands in the playbooks from the root of the project or material you are checking, so that relative paths such as `src/…` or `answer.md` point into it. `$ANDY` stands for the folder of your checkout of this repository: `python3 "$ANDY"/tools/<tool>.py`. From an installed skill instead, use that skill's folder: `python3 <skill folder>/scripts/<tool>.py`. Exit status 0 is a pass, 1 a failure and 2 a usage error. Exit status 3 means there is no result: an input could not be read, or `run_and_record.py` could not start the command or could not write its receipt. Treat it as not checked.

The markers that appear in answers and checks (`NOT VERIFIED`, `INSUFFICIENT_EVIDENCE: …`, gap records, `NEEDS INPUT: …`, the confidence lines) are defined once in [output-conventions.json](../../policies/output-conventions.json). A tool pass shows form, locators and receipts only. It never shows that a claim is true; that judgment stays with you.
