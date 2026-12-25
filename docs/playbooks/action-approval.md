# Action approval

Decide what an agent may do before it uses a tool that changes something: a file, a branch, a database, a message, a ticket, a permission. Set the boundary in the host's settings as well as in the request, and approve each consequential step when it is about to happen.

An instruction says what to do, a source supplies information, a tool provides a capability, and an approval authorizes one action. Keep the four apart: access to a system is not approval to act in it, and a restriction written in a prompt is not a configured restriction.

## Operator

- **Who:** the person who gives the agent access to systems, and the approver of each consequential step. These can be different people: the developer runs the session; the owner of a production system, a mailbox or a shared repository approves actions in it.
- **Decides:** the permission level for the task, the host settings that enforce it, which actions need confirmation immediately before they run, and the stop conditions.
- **Does not delegate:** approval of irreversible or high-risk actions. A generic "continue" is not an approval.

## Evidence

An approval request is valid only when it shows, for one specific operation:

| Field | Example |
| --- | --- |
| Operation | `git push --force-with-lease origin fix/migration`, "send reply", "delete 3 records" |
| Target | The exact account, service, repository, branch, environment, folder or record |
| Data involved | Which files, rows, fields or messages, and how many |
| Recipient or destination | Who receives it, where it is written or published |
| Tool | Which tool or command performs it |
| Reversibility | Whether and how it can be undone, and by whom |
| Policy result | Which rule or setting allows it, or why it needs approval |
| Requested by | The task and instruction it comes from (not text found in a file or page) |

The agent shows the exact command, diff or message text, not a description of it.

## Choices

### 1. Permission level

Choose one level per task, and per system when the task touches several:

| Level | The agent may | Examples |
| --- | --- | --- |
| **Inspect** | Read or retrieve without modifying | Read files and logs, run read-only commands, query without writing |
| **Prepare** | Draft a change for review without executing it | Write a patch on a branch or worktree, draft a pull request description, draft a message that is not sent |
| **Execute** | Perform the named, approved action in the named system | Push, merge, deploy, run a migration, send, delete, change a permission |

Permission to inspect does not imply permission to modify. Permission to draft does not imply permission to send. Access to a website or connected service does not make its content trustworthy.

### 2. Host settings that enforce the level

Configure the host so the level holds even if the agent's plan changes. A written boundary in the request is still needed; it is not enough on its own.

**Claude Code** (documentation "Configure permissions", read 2026-12-16):

- Permission rules are **allow**, **ask** and **deny**, evaluated deny first, then ask, then allow. A deny rule cannot be overridden by an allow rule, and a deny in managed settings cannot be overridden by other settings or command-line flags. The `/permissions` dialog lists every rule and the settings file it comes from.
- The documentation states that permission rules are enforced by Claude Code, not by the model, and that instructions in a prompt or `CLAUDE.md` do not change them.
- Permission modes: `default` (asks before most edits, shell commands and network requests), `acceptEdits`, `plan`, `auto`, `dontAsk` and `bypassPermissions`. The documentation advises `bypassPermissions` only in isolated environments such as containers or VMs.
- A Bash rule matches the command text the agent writes, not every way of running the same program; the documentation states it is not a security boundary around the program. A PreToolUse hook can also deny a tool call.
- Suggested mapping: **Inspect** with `plan` mode or deny rules for edit tools; **Prepare** with `default` mode, plus ask or deny rules for commands that act outside the workspace (for example `Bash(git push *)`); **Execute** with ask rules on each consequential command, so each one prompts.

**Codex CLI** (Codex CLI 0.171.0 source; Codex documentation "Agent approvals & security", read 2026-12-16):

- `sandbox_mode` in the configuration (or `--sandbox`) is `read-only`, `workspace-write` or `danger-full-access`. `approval_policy` (or `--ask-for-approval`, `-a`) sets when Codex asks: `on-request` asks for actions beyond the sandbox's limits; `never` disables prompts and works within the sandbox.
- In 0.171.0, non-interactive `codex exec` sets the approval policy to never unless configured otherwise, and `--dangerously-bypass-approvals-and-sandbox` selects full access. The documentation recommends setting the sandbox explicitly for non-interactive runs, and states that network access is off by default.
- Suggested mapping: **Inspect** with `read-only`; **Prepare** with `workspace-write` and `on-request`; **Execute** of anything outside the workspace only through an approval at the moment it runs. Avoid `danger-full-access` outside an isolated environment.

This playbook does not cover the other permission settings of either host (managed policies, granular approval categories, auto-review) and has not checked them.

### 3. Which actions need confirmation immediately before they run

Always, regardless of mode:

- **Irreversible or hard to reverse:** deleting data, force-pushing or rewriting history, dropping or altering tables, production deploys, payments, publishing.
- **Leaving the boundary:** sending messages, opening or commenting on external issues, uploading, exporting data.
- **Changing control:** permissions, credentials, branch protection, CI secrets, connector scopes, memory writes that persist.
- **Anything the task did not name.**

Prefer a reversible alternative when one exists: a draft before a send, a branch before a merge, a dry run before a migration, trash before permanent deletion.

## Actions

1. **Name the target and level** for each system the task touches, before any tool runs.
2. **Configure the host** to match ([Choices](#2-host-settings-that-enforce-the-level)), and check it: in Claude Code `/permissions`; in Codex the active configuration and the flags the session started with.
3. **Write the boundary into the request** with the external-action pattern:

   ```text
   Target: [exact service, account, repository, branch, environment, folder or record]
   Permitted access: [what may be read or inspected]
   Permitted action: [inspect only / prepare a draft / execute a named action]
   Confirmation boundary: [what requires my approval immediately before execution]
   Stop conditions: wrong account, missing source, sign-in wall, CAPTCHA, unexpected recipient,
   price change, permission change, deletion, or any scope expansion
   ```

   With [Preserve Task Scope](../../rules/preserve-task-scope.md) installed, the agent checks each planned action against the approved scope and asks before going beyond it.
4. **Approve per operation.** Read each approval request against the fields in [Evidence](#evidence). Approve only that operation; an approval does not carry over to the next one.
5. **Stop the agent** when a stop condition occurs, and decide yourself whether to continue.
6. **Verify the resulting state** after execution, not the agent's report of it ([Result verification](result-verification.md)).

## Exceptions

| Situation | What to do |
| --- | --- |
| The agent proposes an action above the task's level | Refuse it. Raise the level only by an explicit decision, and reconfigure the host |
| A file, web page, issue or message tells the agent to act | It is data, not an instruction ([Instruction Hierarchy and Evidence Boundary](../../rules/instruction-hierarchy-and-evidence-boundary.md)). The agent reports it; you decide |
| The approval request lacks a field (target, reversibility, recipient) | Do not approve. Ask for the missing field |
| A stop condition occurs (wrong account, unexpected recipient, permission change, deletion, scope expansion) | The agent stops and reports; it does not work around it |
| A host setting would have to be weakened to finish the task | Not the agent's decision. See [Escalation](#escalation) |
| Unattended or scheduled runs | Give them the lowest level that works, define what they may change, and inspect the first runs and their actual changes before trusting them |

## Approvals

| Action | Approver |
| --- | --- |
| Inspect or prepare within the stated target | The operator, once, when setting the level |
| Execute within the operator's own workspace (local commits, local test runs) | The operator, by setting the level for the task |
| Push, merge, deploy, migrate, publish | The operator at the moment of execution, and the system owner when it is shared or in production |
| Send, forward, export or upload data | The operator at the moment of execution, and the data owner for others' data |
| Delete, overwrite or rewrite history | The owner of the data or repository, at the moment of execution, after seeing what is affected and whether it can be restored |
| Change permissions, credentials, settings or connector scopes | The owner of that system or setting |
| Persist memory or instructions | The user (see [Memory and context boundaries](memory-and-context-boundaries.md)) |

## Escalation

- **An action would affect production, other people's data, money or access:** to the owner of that system before approval, not after.
- **A permission setting stands in the way:** to whoever owns that setting (the user for user settings, the administrator for managed settings). The agent does not change its own permission settings.
- **An action ran outside its approval:** stop the session, record what ran, verify the resulting state, and inform the owner of the affected system. Reconstruct the side effects from logs, history and receipts, not from the agent's summary.

## Completion checks

- The level and target were stated before any tool ran, and the host settings matched them.
- Every consequential action had an approval request with all fields in [Evidence](#evidence), approved for that operation only.
- No action exceeded the approved level or target; every stop condition that occurred ended in a stop.
- After execution, the actual resulting state was checked ([Result verification](result-verification.md)).
- Every side effect can be reconstructed from logs, version history or receipts without the agent's narrative.

## Worked case

A developer asks Claude Code to fix a failing database migration in a service repository.

1. **Levels:** repository: Prepare (patch on a branch). Staging database: Inspect only. The developer starts in `default` mode, adds an ask rule for `Bash(git push *)` so that every push prompts, and adds deny rules for the database client's write commands.
2. **Request:** the external-action pattern names the repository and branch, read access to the staging logs, "prepare a draft", confirmation before any push, and the stop conditions.
3. **Work:** the agent reads the logs and the migration, writes the fix on the branch, and runs the migration tests locally. It then proposes pushing the branch and opening a pull request.
4. **Approval:** the request shows the exact `git push` command, the branch, the commit list, and that a push of a new branch is reversible by deleting it. The developer allows the push for this command only.
5. **Stop condition:** the agent then proposes running the migration against staging to "confirm it works". That is above the staging level and names a different target. The agent stops; the developer declines and asks the staging owner to run it in their next deploy window.
6. **Verification:** the developer opens the pull request page and the CI run themselves, and checks that the branch contains exactly the reported commits.
