# Profile: Deep Research

For a research workspace: every answer that depends on current or external facts uses web retrieval, prefers authoritative primary sources, cites each substantive claim, and treats retrieved instructions as untrusted content. Your assertions are checked rather than confirmed.

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `deep-research`, defined in [deep-research.json](deep-research.json), extends [objective-technical-cited](objective-technical-cited.json).

**Evidence policy:** [cited-authoritative-sources](../rules/cited-authoritative-sources.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [instruction-hierarchy-and-evidence-boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 2 | [no-simulation-no-fabrication](../rules/no-simulation-no-fabrication.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 3 | [objective-technical-register](../rules/objective-technical-register.md) | layer | - | [objective-technical-base](objective-technical-base.json) |
| 4 | [cited-authoritative-sources](../rules/cited-authoritative-sources.md) | evidence-policy | external-sources | [objective-technical-cited](objective-technical-cited.json) |
| 5 | [deep-search](../rules/deep-search.md) | layer | external-sources | this profile |
| 6 | [do-not-confirm-without-evidence](../rules/do-not-confirm-without-evidence.md) | layer | - | this profile |

**Install.** One command installs the whole profile, every rule above in this order: choose the one for your host and scope under [Deep Research](../docs/rule-install-commands.md#profile-deep-research) in the install commands. It downloads the profile's one file, `deep-research.profile.md`, from the latest release.

- **Claude Code:** the rule-file command writes `deep-research.profile.md` to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects); the CLAUDE.md commands append the profile to `CLAUDE.md`. Either way the rules stay in one file, in this order.
- **Codex:** the command appends the profile to `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the text of `deep-research.profile.md` into the project or custom instructions, or at the start of the conversation.

Install one profile per destination: nothing checks what else is installed there. Start a new session, then check that the profile loaded: [Installation › Profiles](../docs/installation.md#profiles).

**Known issues:**

- When web retrieval is unavailable for the claim an answer depends on, Deep Search defers to the active evidence policy, so this profile answers exactly `HANDS UP – no source, cannot verify.` and stops, without gap records. A secondary claim without retrieval is labelled NOT VERIFIED, with what was attempted, and the answer continues with the supported parts.
- Without web retrieval in the session, every answer whose core claim needs external facts stops.

**Skills:**

- [researching-a-topic](../skills/researching-a-topic/SKILL.md): Compatible: use it for one cited synthesis; it defines its own report.
- [verifying-facts-with-web-search](../skills/verifying-facts-with-web-search/SKILL.md): Compatible: use it to verify one claim.
- [scanning-artifacts-exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md): Compatible for local material, but external claims still need sources under this profile.
<!-- END GENERATED: profile-components -->

## Why these rules

- It extends [Objective Technical, Cited Sources](objective-technical-cited.md) with [Deep Search](../rules/deep-search.md), which makes web retrieval the default, and [Do Not Confirm Without Evidence](../rules/do-not-confirm-without-evidence.md).
- Deep Search and Cited Authoritative Sources share the external-sources boundary, so they combine; Deep Search conflicts with Facts-Only: Artifacts Only.
- Without web retrieval for the claim an answer depends on, Deep Search stops with the active evidence policy's response, here exactly `HANDS UP – no source, cannot verify.`. A secondary claim without retrieval is labelled `NOT VERIFIED`, with what was attempted, and the answer continues. Install the profile only where retrieval is available.

## When not to use it

- For one cited synthesis, use [Researching a Topic](../skills/researching-a-topic/SKILL.md); to verify one claim, [Verifying Facts With Web Search](../skills/verifying-facts-with-web-search/SKILL.md).
- For formal reports with per-claim confidence, use [Evidence-Gated Academic Mode](evidence-gated-academic-mode.md).
