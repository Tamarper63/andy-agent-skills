# Profile: Artifacts-Only Analysis

For a project whose purpose is analysing supplied material, such as an incident, audit or evidence folder. The agent reads the relevant material before answering, uses nothing else as evidence, cites each claim to an artifact, and treats your own assertions as hypotheses until the material supports them.

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `artifacts-only-analysis`, defined in [artifacts-only-analysis.json](artifacts-only-analysis.json), extends [objective-technical-artifacts](objective-technical-artifacts.json).

**Evidence policy:** [facts-only-artifacts-only](../rules/facts-only-artifacts-only.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [instruction-hierarchy-and-evidence-boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 2 | [no-simulation-no-fabrication](../rules/no-simulation-no-fabrication.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 3 | [objective-technical-register](../rules/objective-technical-register.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 4 | [facts-only-artifacts-only](../rules/facts-only-artifacts-only.md) | evidence-policy | artifacts-only | [objective-technical-artifacts](objective-technical-artifacts.json) |
| 5 | [read-all-provided-artifacts-first](../rules/read-all-provided-artifacts-first.md) | layer | - | this profile |
| 6 | [do-not-confirm-without-evidence](../rules/do-not-confirm-without-evidence.md) | layer | - | this profile |

**Apply by hand.** Install every rule below to the same destination, in this order, with the command for your host and scope from [Rule install commands](../docs/rule-install-commands.md). A rule that is already installed there prints `Already installed` and is not written twice.

1. [Instruction Hierarchy and Evidence Boundary](../docs/rule-install-commands.md#instruction-hierarchy-and-evidence-boundary)
2. [No Simulation / No Fabrication](../docs/rule-install-commands.md#no-simulation-no-fabrication)
3. [Objective Technical Register](../docs/rule-install-commands.md#objective-technical-register)
4. [Facts-Only: Artifacts Only](../docs/rule-install-commands.md#facts-only-artifacts-only)
5. [Read All Provided Artifacts First](../docs/rule-install-commands.md#read-all-provided-artifacts-first)
6. [Do Not Confirm Without Evidence](../docs/rule-install-commands.md#do-not-confirm-without-evidence)

- **Claude Code:** the rule-file commands write each rule to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects). The CLAUDE.md commands append to one `CLAUDE.md` in the order you run them; use them when the order must be kept in one file. Claude Code does not document the order in which it loads the files in `.claude/rules/`; no rule text here refers to another rule's position.
- **Codex:** the commands append to the same `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty, in the order you run them (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the rule texts in this order into the project or custom instructions, or at the start of the conversation.

Start a new session, then check that every rule loaded: [Installation › Rules](../docs/installation.md#rules).

**Known issues:**

- Facts-Only: Artifacts Only does not stop: an unproven claim is labelled NOT VERIFIED, with what was searched and what would prove it, and the answer continues, also when the core result you asked for depends on that claim. Unlike this repository's skills (decision D1), it gives no stop line. Name the core result in your request and read the NOT VERIFIED labels before relying on the answer.

**Skills:**

- [scanning-artifacts-exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md): Compatible: use it for a single task that needs a coverage report.
- [summarizing-key-points](../skills/summarizing-key-points/SKILL.md): Compatible: summarises supplied material only.
- [verifying-facts-with-web-search](../skills/verifying-facts-with-web-search/SKILL.md): Conflicts: needs web sources, which this profile excludes.
<!-- END GENERATED: profile-components -->

## Why these rules

- It extends [Objective Technical, Artifacts Only](objective-technical-artifacts.md) with [Read All Provided Artifacts First](../rules/read-all-provided-artifacts-first.md), so that answers do not rest on the first matching excerpt, and [Do Not Confirm Without Evidence](../rules/do-not-confirm-without-evidence.md), so that a confident statement in the request is checked against the material rather than repeated.
- It is a standing profile because in such a folder every answer has these requirements. In a general project, a standing artifacts-only policy would also block documentation lookups in unrelated tasks.

## When not to use it

- For one review with a coverage report, use [Scanning Artifacts Exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md) instead.
- A task needs public sources: this profile excludes them. If you also turned off the host's web tools ([Host settings](README.md#host-settings-for-the-artifacts-only-profiles)), they stay off for every task in that scope.
