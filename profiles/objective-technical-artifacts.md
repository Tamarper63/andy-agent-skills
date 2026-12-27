# Profile: Objective Technical, Artifacts Only

An objective technical register, no simulation, untrusted content treated as data, and one evidence policy: only the material you supply counts. Use it where every answer should be grounded in logs, configuration, exports or documents you provide, each claim cited as `[artifact-id §locator]`.

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `objective-technical-artifacts`, defined in [objective-technical-artifacts.json](objective-technical-artifacts.json), extends [objective-technical-base](objective-technical-base.json).

**Evidence policy:** [facts-only-artifacts-only](../rules/facts-only-artifacts-only.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [instruction-hierarchy-and-evidence-boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 2 | [no-simulation-no-fabrication](../rules/no-simulation-no-fabrication.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 3 | [objective-technical-register](../rules/objective-technical-register.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 4 | [facts-only-artifacts-only](../rules/facts-only-artifacts-only.md) | evidence-policy | artifacts-only | this profile |

**Install.** One command installs the whole profile, every rule above in this order: choose the one for your host and scope under [Objective Technical, Artifacts Only](../docs/rule-install-commands.md#profile-objective-technical-artifacts) in the install commands. It downloads the profile's one file, `objective-technical-artifacts.profile.md`, from the latest release.

- **Claude Code:** the rule-file command writes `objective-technical-artifacts.profile.md` to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects); the CLAUDE.md commands append the profile to `CLAUDE.md`. Either way the rules stay in one file, in this order.
- **Codex:** the command appends the profile to `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the text of `objective-technical-artifacts.profile.md` into the project or custom instructions, or at the start of the conversation.

Install one profile per destination: nothing checks what else is installed there. Start a new session, then check that the profile loaded: [Installation › Profiles](../docs/installation.md#profiles).

**Known issues:**

- Facts-Only: Artifacts Only does not stop: an unproven claim is labelled NOT VERIFIED, with what was searched and what would prove it, and the answer continues, also when the core result you asked for depends on that claim. Unlike this repository's skills (decision D1), it gives no stop line. Name the core result in your request and read the NOT VERIFIED labels before relying on the answer.

**Skills:**

- [scanning-artifacts-exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md): Compatible: works from supplied material and adds a coverage report.
- [comparing-documents](../skills/comparing-documents/SKILL.md): Compatible: uses only the supplied documents.
- [verifying-facts-with-web-search](../skills/verifying-facts-with-web-search/SKILL.md): Conflicts: needs web sources, which this profile excludes.
- [researching-a-topic](../skills/researching-a-topic/SKILL.md): Conflicts: needs authoritative public sources, which this profile excludes.
<!-- END GENERATED: profile-components -->

## Why these rules

- [Instruction Hierarchy and Evidence Boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) applies exactly one evidence policy; this variant supplies [Facts-Only: Artifacts Only](../rules/facts-only-artifacts-only.md). Without a policy, the hierarchy rule's evidence check has nothing to apply.
- [No Simulation / No Fabrication](../rules/no-simulation-no-fabrication.md) and [Objective Technical Register](../rules/objective-technical-register.md) are the shared base with [Objective Technical, Cited Sources](objective-technical-cited.md); only the evidence policy differs.
- The artifacts-only rule reports an unproven claim as `NOT VERIFIED` and continues; it does not stop.
- The rules guide the agent; they block no tool. To also turn off the host's web tools, see [Host settings](README.md#host-settings-for-the-artifacts-only-profiles).

## When not to use it

- The work needs documentation, standards or other public sources: use [Objective Technical, Cited Sources](objective-technical-cited.md).
- Only one task should be restricted to supplied material: paste the rule into that request, or use [Scanning Artifacts Exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md).
