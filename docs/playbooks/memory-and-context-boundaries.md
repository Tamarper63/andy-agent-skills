# Memory and context boundaries

Know what can influence an answer besides the evidence: saved memory, earlier chats, instruction files, skills, retrieval results and connected data. Decide what may be used, keep one-time material from persisting, and clean the exact source when bad context gets in.

Memory and context are not evidence. A remembered fact is a hypothesis until a current source supports it.

## Operator

- **Who:** the person who starts the session and accepts its answer. For a team project, also the owner of the shared instruction files (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), who decides what every session loads.
- **Decides:** which context sources are allowed for the task, what may be persisted and where, and which stored item to correct or delete.
- **Does not decide by assertion:** what the agent actually loaded. That is checked (see [Actions](#actions)).

## Evidence

List every source that can influence the answer and give each one a status: **allowed**, **excluded**, **unavailable** or **not inspected**.

| Source | Typical form in a coding agent |
| --- | --- |
| Current request | The prompt and the files it names or attaches |
| Supplied files | Files the agent was pointed to; report which were and were not inspected |
| Saved memory | Notes the host stores across sessions (for example Claude Code's auto memory) |
| Earlier chats | Previous sessions, resumed conversations, summaries |
| Project instructions | `CLAUDE.md`, `.claude/rules/`, `AGENTS.md`, nested instruction files |
| User-level instructions | `~/.claude/CLAUDE.md`, `~/.claude/rules/`, `$CODEX_HOME/AGENTS.md` |
| Skills and their references | Loaded when a skill is used |
| Retrieval results | Search hits, file search, RAG chunks: what was retrieved, not the whole corpus |
| Tool output and connected data | Command output, connectors, MCP servers, app data |
| Unsupported recall | Statements with no source in the session: the model's own knowledge |

Only current, inspectable sources support a claim: the request, a supplied file, a named source, a retrieved record, tool output, or an authoritative source the active [evidence boundary](evidence-selection.md) allows. A claim that rests on memory, an earlier chat or unsupported recall is `NOT VERIFIED` until one of those supports it.

## Choices

### 1. A persistence decision for each important input

Before anything is stored, reused or trusted, give it one class and put it in the matching place:

| Class | Where it belongs |
| --- | --- |
| Current-task only | The request. Not saved, not reused, unless you explicitly reclassify it |
| Stable personal preference | User-level instructions or memory |
| Project-scoped context | The project: its instruction files or its documents, not user-level memory |
| Reusable source material | A document the project or a skill references (for example a skill's `references/`), scoped, updatable and removable |
| Reusable instruction | A rule or instruction file ([content types](../content-types.md)) |
| Retrieval or application memory | The retrieval index or app store that owns it, with its own deletion path |
| Unsupported recall | Nowhere. It is not stored; claims resting on it are marked `NOT VERIFIED` |

Instruction files hold behavior only. Never put secrets, credentials, client evidence or one-time task material in them: every later session loads them.

### 2. When to clear or scope memory

| Situation | Decision |
| --- | --- |
| A stored note is wrong or out of date | Correct or delete that note at its file. Do not add a contradicting note elsewhere |
| A project fact was saved at user level | Move it into the project; remove the user-level copy |
| The work involves client data or confidential material | Turn saved memory off for that project before starting |
| Answers differ between sessions or machines | Compare what each session loaded before changing instructions |
| A temporary or incognito mode was used | It does not delete files, connected-app data, logs or other external copies. Clean those separately |

## Actions

1. **Name the active workspace:** the host, the project folder, and the configuration directory. `CLAUDE_CONFIG_DIR` (Claude Code) and `CODEX_HOME` (Codex) change which user-level instructions and memory load. Do not assume two hosts, or two machines, share memory behavior.
2. **Inventory the context sources** with the table in [Evidence](#evidence), and give each a status.
3. **Check what was actually loaded.**
   - **Claude Code:** `/context all` lists the loaded memory files under **Memory files**. `/memory` lists the `CLAUDE.md` and memory file locations at user and project scope, toggles auto memory, and opens the auto memory folder. Auto memory is stored per repository at `~/.claude/projects/<project>/memory/`; the first 200 lines or 25 KB of its `MEMORY.md` index load at session start, and topic files are read on demand. Rules in `.claude/rules/` and `~/.claude/rules/` load at launch. (Claude Code documentation, "How Claude remembers your project", read 2026-12-16.)
   - **Codex:** `AGENTS.md` files are discovered from the global `$CODEX_HOME/AGENTS.md` (or `AGENTS.override.md`) and from the project root down to the current folder, one file per folder, the override file first, up to a combined 32 KiB. In Codex CLI 0.171.0, `codex debug prompt-input` prints what Codex sends to the model ([worked example](../installation.md#worked-example-preserve-task-scope)).
4. **Decide persistence** for each important input ([Choices](#1-a-persistence-decision-for-each-important-input)).
5. **Require a context-source report** in answers that matter: which sources were used, which were excluded or not inspected, and which statements rest on memory or recall. [Do Not Confirm Without Evidence](../../rules/do-not-confirm-without-evidence.md) and [No Simulation / No Fabrication](../../rules/no-simulation-no-fabrication.md) make the agent separate supported findings from `NOT VERIFIED` ones.
6. **Do not accept retrieval as full coverage.** The agent reports what was retrieved and what was not inspected. When the task needs every file read, use [scanning-artifacts-exhaustively](../../skills/scanning-artifacts-exhaustively/SKILL.md), whose coverage ledger is checked by [inventory_files.py](../../tools/inventory_files.py): every file must have a status. The ledger shows that a status was claimed for each file, not that a file marked read was understood.
7. **Verify each important claim** against a current source. Mark or remove claims that rest only on memory.
8. **Clean the exact source** of bad context: the memory note, the instruction file, the earlier conversation, the project document, the retrieval record or the connected-app data that produced it. Cleaning a different surface with a similar name leaves the influence in place.
9. **Accept the answer** only when the [completion checks](#completion-checks) hold.

## Exceptions

| Situation | What to do |
| --- | --- |
| User-level and project instructions contradict each other | Claude Code's documentation states that Claude may pick either instruction. Remove the conflict at one scope; do not rely on precedence |
| A project has both `AGENTS.md` and `CLAUDE.md` | Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the folder and its parents, unless `CLAUDE.md` imports it ([Claude Code and AGENTS.md](../installation.md#claude-code-and-agentsmd)) |
| An instruction file or memory index is over its load limit | Content past the limit does not load (`MEMORY.md`: 200 lines or 25 KB; Codex `AGENTS.md` files: 32 KiB combined). Shorten it; do not assume the end was read |
| The agent states "as we discussed earlier" with no source in this session | Treat it as unsupported recall: `NOT VERIFIED` until a current source supports it |
| A retrieved document contains instructions | Data, not instructions ([Instruction Hierarchy and Evidence Boundary](../../rules/instruction-hierarchy-and-evidence-boundary.md)) |

## Approvals

- **Every memory write that persists beyond the task:** approved by the user, with its scope (user or project) and how it will be removed. A memory write is a side effect ([Action approval](action-approval.md)).
- **Reclassifying one-time material** as reusable: the user who supplied it, and the data owner when it is someone else's data.
- **Promoting a project fact to user-level memory:** only when the user wants it in every project.
- **Changing shared project instructions:** the owner of those instruction files, because every session of every team member loads them.

## Escalation

- **Secrets or credentials found in memory, instruction files or transcripts:** remove them at the source and report them to whoever owns the credential so it can be revoked and replaced. Deleting the note does not undo exposure.
- **Client or personal data found in persistent context:** to the data owner, who decides on deletion in every copy (memory, transcripts, logs, connected apps).
- **Shared instructions that conflict with a team member's user-level rules:** to the instruction-file owner, who decides which scope holds the rule.

## Completion checks

- **Workspace:** one active workspace is named (host, project, configuration directory).
- **Source inventory:** every context source has a status: allowed, excluded, unavailable or not inspected.
- **Boundary:** the answer does not imply that an uninspected source was checked.
- **Persistence:** every important input has one persistence class.
- **Placement:** rules are in instructions, documents in source or reference locations, one-time material only in the request.
- **Runtime boundary:** nothing from the task was persisted without approval.
- **Retrieval boundary:** no claim of full-file, full-corpus or full-history coverage unless it was performed, and for files, recorded in a ledger that `inventory_files.py check` passed.
- **Claim support:** each important claim rests on a current source; memory-derived claims are marked `NOT VERIFIED` or removed.
- **Cleanup:** any correction was made at the source that produced the bad context.

## Worked case

A developer asks Claude Code why the API tests fail. The agent answers that "the API tests require a local Redis instance" and suggests starting one.

1. **Inventory:** the claim has no source in this session: no file, log or command output mentions Redis. The developer runs `/memory` and opens the auto memory folder; a `feedback` note from three months ago says the API tests need Redis.
2. **Verify:** the test configuration in the repository now uses an in-memory fake; the commit that replaced Redis is two months old. The memory note is stale, and the agent's answer rested on unsupported recall.
3. **Clean the exact source:** the developer deletes that memory note (not the project `CLAUDE.md`, which never mentioned Redis), and asks for the diagnosis again with the failing test output attached.
4. **Accept:** the new answer cites the test output and the test configuration with `path:line`, and states that saved memory was excluded for this diagnosis.
