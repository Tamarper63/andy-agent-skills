# Profile: Engineering

For implementation work in a repository. The agent keeps changes within the approved scope (and drafts a short spec for approval when there is none), reads the relevant code and configuration before acting, checks evidence and conflicts before answering, cites documentation for claims about libraries and tools, and reports only what it ran and observed.

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `engineering`, defined in [engineering.json](engineering.json), extends [objective-technical-cited](objective-technical-cited.json).

**Evidence policy:** [cited-authoritative-sources](../rules/cited-authoritative-sources.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [instruction-hierarchy-and-evidence-boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 2 | [no-simulation-no-fabrication](../rules/no-simulation-no-fabrication.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 3 | [objective-technical-register](../rules/objective-technical-register.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 4 | [cited-authoritative-sources](../rules/cited-authoritative-sources.md) | evidence-policy | external-sources | [objective-technical-cited](objective-technical-cited.json) |
| 5 | [preserve-task-scope](../rules/preserve-task-scope.md) | layer | - | this profile |
| 6 | [read-all-provided-artifacts-first](../rules/read-all-provided-artifacts-first.md) | layer | - | this profile |
| 7 | [analyze-before-answering](../rules/analyze-before-answering.md) | layer | - | this profile |

**Apply by hand.** Install every rule below to the same destination, in this order, with the command for your host and scope from [Rule install commands](../docs/rule-install-commands.md). A rule that is already installed there prints `Already installed` and is not written twice.

1. [Instruction Hierarchy and Evidence Boundary](../docs/rule-install-commands.md#instruction-hierarchy-and-evidence-boundary)
2. [No Simulation / No Fabrication](../docs/rule-install-commands.md#no-simulation-no-fabrication)
3. [Objective Technical Register](../docs/rule-install-commands.md#objective-technical-register)
4. [Cited Authoritative Sources](../docs/rule-install-commands.md#cited-authoritative-sources)
5. [Preserve Task Scope](../docs/rule-install-commands.md#preserve-task-scope)
6. [Read All Provided Artifacts First](../docs/rule-install-commands.md#read-all-provided-artifacts-first)
7. [Analyze Before Answering](../docs/rule-install-commands.md#analyze-before-answering)

- **Claude Code:** the rule-file commands write each rule to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects). The CLAUDE.md commands append to one `CLAUDE.md` in the order you run them; use them when the order must be kept in one file. Claude Code does not document the order in which it loads the files in `.claude/rules/`; no rule text here refers to another rule's position.
- **Codex:** the commands append to the same `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty, in the order you run them (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the rule texts in this order into the project or custom instructions, or at the start of the conversation.

Start a new session, then check that every rule loaded: [Installation › Rules](../docs/installation.md#rules).

**Known issues:**

- Cited Authoritative Sources fails closed with its line `HANDS UP – no source, cannot verify.` alone, so the stop does not say which claim or source was missing. This repository's skills (decision D1) add gap records after a stop line; this rule does not.

**Skills:**

- [reviewing-code-best-practices](../skills/reviewing-code-best-practices/SKILL.md): Compatible: a task-specific review with its own report.
- [checking-implementation-against-docs](../skills/checking-implementation-against-docs/SKILL.md): Compatible.
- [planning-behavior-preserving-refactors](../skills/planning-behavior-preserving-refactors/SKILL.md): Compatible: produces a plan; Preserve Task Scope keeps the change within it.
<!-- END GENERATED: profile-components -->

## Why these rules

- It extends [Objective Technical, Cited Sources](objective-technical-cited.md). Cited Authoritative Sources covers both kinds of claims in engineering work: documented behaviour of libraries and tools needs a source, and local state needs direct evidence from files read and commands run.
- [Preserve Task Scope](../rules/preserve-task-scope.md), [Read All Provided Artifacts First](../rules/read-all-provided-artifacts-first.md) and [Analyze Before Answering](../rules/analyze-before-answering.md) apply to every implementation task, which is why they are standing rules here rather than per-task instructions.

## When not to use it

- Exploratory work without a defined scope: Preserve Task Scope asks for a spec before changes.
- A single review or plan: use the task skill, such as [Reviewing Code Best Practices](../skills/reviewing-code-best-practices/SKILL.md) or [Planning Behavior-Preserving Refactors](../skills/planning-behavior-preserving-refactors/SKILL.md); both work under this profile.
