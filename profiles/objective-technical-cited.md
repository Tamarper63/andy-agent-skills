# Profile: Objective Technical, Cited Sources

An objective technical register, no simulation, untrusted content treated as data, and one evidence policy: claims about the world need authoritative sources with stable locators, and claims about local state need direct evidence (files read, commands run, tool output).

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `objective-technical-cited`, defined in [objective-technical-cited.json](objective-technical-cited.json), extends [objective-technical-base](objective-technical-base.json).

**Evidence policy:** [cited-authoritative-sources](../rules/cited-authoritative-sources.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [instruction-hierarchy-and-evidence-boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 2 | [no-simulation-no-fabrication](../rules/no-simulation-no-fabrication.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 3 | [objective-technical-register](../rules/objective-technical-register.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 4 | [cited-authoritative-sources](../rules/cited-authoritative-sources.md) | evidence-policy | external-sources | this profile |

**Apply by hand.** Install every rule below to the same destination, in this order, with the command for your host and scope from [Rule install commands](../docs/rule-install-commands.md). A rule that is already installed there prints `Already installed` and is not written twice.

1. [Instruction Hierarchy and Evidence Boundary](../docs/rule-install-commands.md#instruction-hierarchy-and-evidence-boundary)
2. [No Simulation / No Fabrication](../docs/rule-install-commands.md#no-simulation-no-fabrication)
3. [Objective Technical Register](../docs/rule-install-commands.md#objective-technical-register)
4. [Cited Authoritative Sources](../docs/rule-install-commands.md#cited-authoritative-sources)

- **Claude Code:** the rule-file commands write each rule to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects). The CLAUDE.md commands append to one `CLAUDE.md` in the order you run them; use them when the order must be kept in one file. Claude Code does not document the order in which it loads the files in `.claude/rules/`; no rule text here refers to another rule's position.
- **Codex:** the commands append to the same `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty, in the order you run them (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the rule texts in this order into the project or custom instructions, or at the start of the conversation.

Start a new session, then check that every rule loaded: [Installation › Rules](../docs/installation.md#rules).

**Known issues:**

- Cited Authoritative Sources fails closed with its line `HANDS UP – no source, cannot verify.` alone, so the stop does not say which claim or source was missing. This repository's skills (decision D1) add gap records after a stop line; this rule does not.

**Skills:**

- [verifying-facts-with-web-search](../skills/verifying-facts-with-web-search/SKILL.md): Compatible: supplies a research procedure for current facts.
- [checking-implementation-against-docs](../skills/checking-implementation-against-docs/SKILL.md): Compatible: checks local evidence against official documentation.
<!-- END GENERATED: profile-components -->

## Why these rules

- [Instruction Hierarchy and Evidence Boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) applies exactly one evidence policy; this variant supplies [Cited Authoritative Sources](../rules/cited-authoritative-sources.md).
- The base is shared with [Objective Technical, Artifacts Only](objective-technical-artifacts.md); [Deep Research](deep-research.md) and [Engineering](engineering.md) extend this variant.
- When a core external claim cannot be verified, Cited Authoritative Sources returns `HANDS UP – no source, cannot verify.` alone and stops. Under the hierarchy rule this sentinel takes precedence over other rules' gap reporting.

## When not to use it

- Answers must rest on supplied material only: use [Objective Technical, Artifacts Only](objective-technical-artifacts.md).
- You need a research procedure for one question: use [Verifying Facts With Web Search](../skills/verifying-facts-with-web-search/SKILL.md).
