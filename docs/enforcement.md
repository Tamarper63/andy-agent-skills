# Checks and Enforcement

Some skills in this repository do more than describe a procedure. When a step is mechanical, a script performs it. When a result has a checkable form, a script checks it, and the skill tells the agent to run that check before delivering. In this release five skills have scripts and an answer contract: `fact-checking-drafts`, `reviewing-code-security`, `running-engineering-quality-gate`, `assessing-change-test-adequacy` and `auditing-search-and-conversion-visibility`. The other skills are instructions only (layer 1). This page describes each mechanism: what triggers it, what it decides, what happens on failure, and where its guarantee ends.

[Layers](#layers) · [Shared tools](#shared-tools) · [Receipts](#receipts-current-evidence-for-the-same-inputs) · [Workflows](#workflows) · [Completion gate](#completion-gate-hook) · [Failure behaviour](#failure-behaviour) · [Limits](#what-the-checks-do-not-prove) · [Run the checks yourself](#run-the-checks-yourself)

## Layers

| Layer | Component | Who triggers it | What it can stop |
| --- | --- | --- | --- |
| 1. Instructions | `SKILL.md`, rules, profiles | The agent reads them | Nothing by itself. It depends on the model following the text. |
| 2. Deterministic operations | Scripts in a skill's `scripts/` folder, for the skills that have one | The agent, at the workflow step that names them, or you on the command line | Mechanical errors in extraction, inventory, joins and synthesis. The script does the work instead of the model. |
| 3. Checks | `check_answer.py`, each skill's ledger checker and renderer, `inventory_files.py check`, each workflow's `assemble --verify` | The agent before delivering, or you | A renderer refuses an invalid ledger. A workflow's final result is recomputed and compared before delivery. |
| 4. Completion gate (optional) | `hooks/completion_gate.py` (plugin hook) | The host, at the end of a turn in which an Andy skill was used, only when you turn the gate on | A final answer that breaks the skill's answer contract. The host makes the agent continue and correct it. |
| 5. Repository assurance | `scripts/validate_skills.py`, `scripts/check_distribution.py`, unit tests, behavioural evals | CI and maintainers | Contract, vocabulary and copy drift before release. Evals measure behaviour. They do not show that a check ran in your session. |

Profiles change no host settings. A profile is a set of rules installed together, as instruction text ([Profiles](../profiles/README.md)).

## Shared tools

Each tool has one source in `tools/`. `tools/sync_skill_tools.py` copies it into the `scripts/` folder of every skill whose `SKILL.md` links it, so an installed skill runs on its own without this repository. All tools use only the Python standard library and need Python 3.9 or later; `detect_versions.py` needs 3.11 to read TOML files.

| Tool | Decides | Exit codes |
| --- | --- | --- |
| `check_answer.py` | Whether an answer meets its skill's answer contract. It checks the language-independent form only:<br>• the D1 stop shape and gap records;<br>• exact marker spelling, and `NOT ATTEMPTED` is refused;<br>• the D2 confidence lines;<br>• the P0–P2 scale;<br>• `path:line` locators, relative to `--root` or absolute: inside `--root` a missing file or line is an error, outside it a warning and the file is not read; a locator into a file that is not UTF-8 text is not checked and is reported as a warning;<br>• every `Run:` claim backed by its own run receipt;<br>• result tokens backed by renderer receipts. | 0 pass, 1 fail, 2 usage, 3 an input could not be read |
| `run_and_record.py` | Records a command's real exit code, output hashes and input hashes, so an answer can cite the run instead of a command string. | 0 exit 0 with unchanged inputs, 1 non-zero exit, timeout or an input changed during the run, 2 usage error, including a refused receipts folder or `--receipt-out` path (found before the command runs), 3 could not start, or ran but its receipt could not be written |
| `inventory_files.py` | Inventories every file in the material, and checks that a coverage ledger accounts for each one, including files added since the inventory. | 0, 1, 3 |
| `detect_versions.py` | Reads declared and resolved dependency versions from manifests and lock files, with file and line. An exact pin without a lock file has no resolved version. | 0, 3 |
| `verify_receipt.py` | Whether a receipt passed, is current (every recorded input unchanged) and covers a given file. | 0 accepted, 1 refused, 3 missing |

Skill-specific checkers, such as `fact_check_ledger.py`, `check_security_review.py` and each workflow's synthesis tool, live in the skill that owns them, in its `scripts/` folder; its `SKILL.md` says when each runs.

Two contract details:
- **`"answer": "text"`** is for skills whose answer is the user's own text, revised. For those skills, only the contract's own `require` and `forbid` rules apply, because markers or confidence lines in that text belong to its author.
- **A rule's `HANDS UP` stop line** is accepted on its own, because the rules that define it tell the agent to give that line alone. Anything after it other than gap records is still refused.

A skill with an answer contract runs `check_answer.py` only when there is something objective to check: the answer cites local `path:line` locators, contains `Run:` lines, or is a stop. Each skill's CHECKS section says when.

The vocabulary the checks use is defined once, in [policies/output-conventions.json](../policies/output-conventions.json):
- markers;
- stop lines;
- the gap record format;
- the confidence format;
- the pause token `NEEDS INPUT:`.

## Receipts: current evidence for the same inputs

Run receipts (`run_and_record.py`) and renderer receipts (for example the fact-check and security reports) record:
- the check and the tool version;
- every input file with its SHA-256;
- the decision and its facts.

A run receipt records the full command line with every argument (`command_display`, the form a `Run:` line quotes), its working folder, the exit code, the hashes of its output and the hashes of each `--input` file taken before the run. It keeps no output text. Because the arguments are kept, and shown in the `Run:` line, pass a secret to the command through an environment variable or a file, never as an argument. The shared receipts folder is created with mode 0700 and run receipts with mode 0600; a receipts folder owned by another user is refused. `check_answer.py` writes an answer receipt only with `--receipt-out`.

`verify_receipt.py` and `check_answer.py` accept a receipt only if the check passed (for a run, that the run completed with the stated exit code and no input changed during it), every recorded file still has its recorded hash, and the tool is the current one. So a result that was edited after its check, a source file that changed, or a receipt from an older tool is refused as **stale**. A missing receipt counts as "the check did not run". It never counts as a pass.

- **`Run:` lines.** Every `Run: <command> -> exit <code>` claim needs a receipt for that command and exit code; a line with several claims (a table row) is checked claim by claim. The last `Run:` line of a command states its current outcome, so only the newest run of that command can back it, on the command line as in the gate; with a run token, runs are compared per working folder. An older passing run cannot hide a newer failing one. Earlier `Run:` lines of the same command, which record the history of a fix, may cite older runs.
- **Run token.** `run_and_record.py` ends the `Run:` line it prints with `<!-- andy-run: <receipt path> -->`, an HTML comment that is invisible when Markdown is rendered. A line copied with its token is checked against exactly that receipt. The token's file is read only when it is a regular file of at most 1 MiB.
- **Result token.** A renderer, such as the fact-check or security report, ends its output with `<!-- andy-result: <check> <receipt> -->`. When a skill's contract names that check (`fact-checking-drafts`, `reviewing-code-security`), the answer must contain the renderer's output unchanged. A hand-edited report fails.

Checks never write over what they check. A renderer or workflow tool refuses an output path that is one of its inputs, the ledger, the draft, the labels, a cited or recorded evidence file, or its other output. The comparison uses the file itself, so a relative alias, a symlink or a hard link to a protected file is refused as well, and nothing is written.

## Workflows

The three workflows (`running-engineering-quality-gate`, `assessing-change-test-adequacy`, `auditing-search-and-conversion-visibility`) are ordered steps in their `SKILL.md`. Each step runs a specialist skill, which stays usable on its own, and hands its findings on as JSON. The workflow's bundled tool then computes the result:

1. `assemble` builds `final.json` and `final.md` from the handoffs and records every input file with its SHA-256. It checks that each handoff names its specialist report, that the report is not empty, and that every `path:line` locator of a handoff finding is also cited in that report (the same file and lines that cover the locator), so a finding with a location the report never gave is refused. In `running-engineering-quality-gate`, a pass that ends with findings or with none needs evidence listed for that pass in the route selection; without it the pass can only end with `evidence-missing`. In `assessing-change-test-adequacy`, evidence entries that are absolute file paths are inputs of the result, protected from being written over like every other input. It compares locators only: it does not show that a finding says what the report says, that no report finding was left out, or that a severity was copied unchanged; comparing those is the agent's step in the workflow. The report's SHA-256 makes a later change to the report visible as `stale`. It refuses duplicate or dropped findings, a locator outside the project, or inconsistent classes.
2. Before delivery, the agent runs `assemble ... --verify --answer answer.md`. It recomputes the result, compares it byte for byte with the delivered files, names any input that changed, and checks that the answer contains `final.md` unchanged.

Without Python, each workflow gives a result labelled as manual and lists the checks that did not run. A test run claimed by `assessing-change-test-adequacy` is backed by a `run_and_record.py` receipt, and the test files must be unchanged since the run.

The completion gate does not check that a workflow answer contains `final.md`; only the `--verify --answer` step does.

## Decision codes

Answers, check messages and these pages refer to three decisions by code:

| Code | Decision |
| --- | --- |
| D1 | Continue by default. Stop only when the core result you asked for depends on a claim that is not verified. A stop is a stop line followed only by gap records (`GAP: <claim>` with `Checked`, `Result` and `Would establish`), with no conclusion. A gap is declared only after every permitted, reachable source was checked, so `NOT ATTEMPTED` is not a result. |
| D2 | A confidence score, where a skill gives one, is two closing lines: `Confidence: N/100 (evidence strength, not a probability)` and `Basis: <what the score rests on>`. |
| D5 | A vendor's documentation is evidence only for what the vendor states. Performance, security and comparison claims need an independent source. |

The machine-readable form of D1 and D2 is [policies/output-conventions.json](../policies/output-conventions.json).

## Completion gate (hook)

The plugin registers [hooks/hooks.json](../hooks/hooks.json) for both hosts. **The gate is off by default.** It runs only when the environment variable `ANDY_COMPLETION_GATE` is `on`, `1`, `true` or `yes` (case and surrounding spaces ignored). With any other value, or none, the hooks exit at once, write nothing and change nothing. Skills with a CHECKS step run it either way.

When it is on:

1. **UserPromptSubmit** starts a new turn, and registers a skill you typed: `/andy-agent-skills:<skill>` at the start of the message, and in Codex `$<skill>`. In Claude Code a `/andy-agent-skills:<skill>` later in the message is recorded as named, not as used: it may be a skill stacked after another one, which runs, or a command after the file path or selection the VS Code extension puts before it, or only a mention in a question. If no other registration below confirms it, the stop shows that its answer was **NOT checked**.
2. **PostToolUse** (`Skill`, `Read` and `Bash` only) notes which of this plugin's skills the turn used: a `Skill` call with the `andy-agent-skills:` prefix, or a read or command that names an installed skill's `SKILL.md` or `scripts/` by its path in this plugin. Skills from other plugins and files elsewhere do not count.
3. **Stop** checks the host's `last_assistant_message` with `check_answer.py` and the contract in each used skill's `scripts/answer-contract.json`.
   - The answer must meet the contract of every skill used in the turn. A workflow's contract replaces the contracts of the specialist skills it names in `specialists` (its answer is its final report, built from theirs), and no other: a skill the workflow does not name keeps its contract, whichever was used first.
   - **Limit:** the hook events show which skills a turn used, not why. A specialist that you also use on its own in the same turn as its workflow is checked against the workflow's contract only.
   - `Run:` lines are backed only by run receipts from the last 24 hours whose command ran in the session folder or below it.
   - A pause (`NEEDS INPUT:`) may not carry a result: no result token, `Confidence:` line, `Run:` line, heading, table row or, in a skill that rates severity, a severity token, and at most 12 non-empty lines.
   - On failure, the hook returns a block decision with the list of problems, and the host makes the agent correct the answer. After two blocks in one turn, the turn ends with a message that the answer was **not accepted**.
   - A skill without an answer contract (every skill except the five listed at the top of this page) has nothing for the gate to check: the hook reports the answer as **NOT checked** and does not block.
   - When the gate cannot check (an invalid contract, a broken install, an error in the check, more than 45 seconds, or unreadable state), it does not block. It shows a message that the answer was **NOT checked**, so an unchecked answer is never passed silently. The 45-second limit needs `SIGALRM`, so it does not apply on Windows.
   - The gate keeps one append-only state file per session in a folder only you can read (`$CLAUDE_PLUGIN_DATA` or `$PLUGIN_DATA`, otherwise a per-user temporary folder). It does not follow symbolic links. These files are not deleted automatically.

**What was observed:** before this release, with the gate always on, a session in Claude Code 2.1.348 (`claude -p --plugin-dir`) and in Codex CLI 0.171.0 (hooks registered as session flags) blocked an answer that broke the contract twice and accepted the corrected answer. The opt-in switch, typed-skill registration and the NOT checked path are covered by unit tests only; they were not observed in a host session for this release. See [compatibility](compatibility.md).

**Host conditions:**
- **Turning the gate on:** set `ANDY_COMPLETION_GATE=on` in the environment the host starts its hooks from. Whether a given host passes it to plugin hooks is not verified.
- **Codex:** every hook that is not managed must be reviewed and trusted with `/hooks` before it runs. Installing a plugin does not trust its hooks. Codex reads a plugin's `hooks/hooks.json` and documents that plugin hook commands receive `PLUGIN_ROOT` and `PLUGIN_DATA`, and also `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` "for compatibility with existing plugin hooks" ([Codex hooks](https://learn.chatgpt.com/docs/hooks), [Build plugins](https://developers.openai.com/plugins/build/plugins), checked 2026-12-21). That the hooks file's `${CLAUDE_PLUGIN_ROOT}` path resolves in a Codex session was not observed for this release. Codex also documents that plugins with lifecycle hooks are not eligible for its public plugin directory; this plugin is distributed through its own marketplace file.
- **Off still starts Python:** with the gate off, each hook event still starts `python3`, which exits at once. On a machine without `python3` on PATH the hook command fails; how each host shows that failure was not tested.
- **Claude Code:** plugin hooks do not run when managed settings set `allowManagedHooksOnly`, or under `--bare`.

## Failure behaviour

| Situation | Result |
| --- | --- |
| The check fails | The renderer or workflow tool refuses to produce the result. `check_answer` exits 1. With the gate on, the gate blocks the stop. The agent must fix the cause at its source and run the check again. |
| The check was skipped | There is no receipt, so `verify_receipt` exits 3. A renderer refuses to proceed. With the gate on, it still checks the final answer itself. |
| The check is unavailable (no Python, execution not permitted) | The skill's direct-review path applies. The answer must say which checks did not run. It must not describe them as passed. |
| The evidence is stale (a file changed after the check) | The receipt or the workflow verification is refused and names the file. Rerun the check on the current files. |
| The check passes | The result is accepted for what the check covers. Read the limits below. |

## What the checks do not prove

- A valid `path:line` shows that the line exists. It does not show that the line supports the claim.
- A quote found verbatim at a locator shows that the text is there. Whether it supports the exact claim is a judgment.
- A run receipt shows that a command ran with a given exit code. It does not show that the tests exercise the behaviour in question.
- A coverage ledger shows that every file has a declared status. It does not show that a file marked `read` was understood.
- The checks are run by the agent, as each skill's CHECKS step says. Without the gate, nothing outside the agent makes it run them.
- The completion gate cannot withdraw text that the host has already shown. It makes the agent correct the answer in the same turn. It runs only where the host runs plugin hooks and only when you turn it on.
- A passing behavioural eval does not show that a check ran in your session.
- Receipts and state files are local files, and the agent can write files and run code. An agent that sets out to forge a receipt or edit the gate's state can do so. The checks catch mistakes, stale evidence and answers that drift from the evidence. They are not a security boundary against a deliberately adversarial agent in the same account. For that, review the rendered report and its cited evidence yourself, or rerun the check, for example `verify_receipt.py` or the skill's `check` command.

## Run the checks yourself

Every check runs without the plugin and without an agent. Run the commands in the root of the project you are checking. `$SKILL` is the folder of an installed skill that bundles the tool you run, and `$WORK` a folder outside the project for receipts and ledgers. Each skill bundles only the tools its `SKILL.md` links: for example, `.claude/skills/reviewing-code-security/scripts/` has `check_answer.py` and `inventory_files.py`, and `.claude/skills/assessing-change-test-adequacy/scripts/` has `run_and_record.py`.

```sh
python3 "$SKILL"/scripts/check_answer.py --contract "$SKILL"/scripts/answer-contract.json --answer answer.md --root .
python3 "$SKILL"/scripts/run_and_record.py --receipt-out "$WORK"/run.json -- python3 -m pytest -q
python3 "$SKILL"/scripts/inventory_files.py build ./material --output "$WORK"/inventory.json
```

`verify_receipt.py` is in the repository's `tools/` folder only. From a checkout of this repository (`$ANDY`): `python3 "$ANDY"/tools/verify_receipt.py "$WORK"/run.json`. Inside the skills, `check_answer.py` applies the same receipt check to every `Run:` line.
