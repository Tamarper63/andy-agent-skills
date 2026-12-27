# Profile: Evidence-Gated Academic Mode

Formal, academic-register answers in which every claim about the world is backed by an authoritative source with a stable locator. The answer is organized as VERIFIED, NOT VERIFIED, CONFIDENCE and NEXT STEPS, and stops with a fixed reply when a core claim or a required artifact cannot be verified.

## Components

<!-- BEGIN GENERATED: profile-components (scripts/build_profile_assets.py) -->
Profile `evidence-gated-academic-mode`, defined in [evidence-gated-academic-mode.json](evidence-gated-academic-mode.json).

**Evidence policy:** [cited-authoritative-sources](../rules/cited-authoritative-sources.md) (exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).

**Components, in load order:**

| Order | Rule | Kind | Evidence boundary | Added by |
|---|---|---|---|---|
| 1 | [cited-authoritative-sources](../rules/cited-authoritative-sources.md) | evidence-policy | external-sources | this profile |
| 2 | [evidence-gated-academic-mode](../rules/evidence-gated-academic-mode.md) | layer | external-sources | this profile |

**Install.** One command installs the whole profile, every rule above in this order: choose the one for your host and scope under [Evidence-Gated Academic Mode](../docs/rule-install-commands.md#profile-evidence-gated-academic-mode) in the install commands. It downloads the profile's one file, `evidence-gated-academic-mode.profile.md`, from the latest release.

- **Claude Code:** the rule-file command writes `evidence-gated-academic-mode.profile.md` to `.claude/rules/` (this project) or to `$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects); the CLAUDE.md commands append the profile to `CLAUDE.md`. Either way the rules stay in one file, in this order.
- **Codex:** the command appends the profile to `AGENTS.md`, or to `AGENTS.override.md` when that file is not empty (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).
- **Chat assistants:** paste the text of `evidence-gated-academic-mode.profile.md` into the project or custom instructions, or at the start of the conversation.

Install one profile per destination: nothing checks what else is installed there. Start a new session, then check that the profile loaded: [Installation › Profiles](../docs/installation.md#profiles).

**Known issues:**

- Both of its lines, `HANDS UP – no source, cannot verify.` and `HANDS UP – no artifact, cannot verify.`, are returned alone, so a stop does not say which claim, source or artifact was missing. This repository's skills (decision D1) add gap records after a stop line; these rules do not.
- There is no artifacts-only variant: the EGAM rule (E1) binds it to Cited Authoritative Sources, so answers restricted to supplied material need a different rule.

**Skills:**

- [reviewing-academic-article-drafts](../skills/reviewing-academic-article-drafts/SKILL.md): Defines its own report: the profile's section order applies to every answer, so the two formats compete. Use one or the other.
- [researching-a-topic](../skills/researching-a-topic/SKILL.md): Defines its own report: the same competition of formats applies.
<!-- END GENERATED: profile-components -->

The second rule names the first as its base ("This profile is layered on top of: FACTS-ONLY: AUTHORITATIVE SOURCES REQUIRED (CITATIONS REQUIRED)"), and that base text exists only in the first rule.

| Order | Rule | Responsibility |
|---|---|---|
| 1 | [Cited Authoritative Sources](../rules/cited-authoritative-sources.md) | Base evidence policy: authoritative sources, stable locators (DOI, ISBN with edition and section, standard ID with section, institution with document and locator), DISPUTED labelling for conflicting sources, a 25-word quote limit, local-state claims needing direct evidence, and the sentinel `HANDS UP – no source, cannot verify.` |
| 2 | [Evidence-Gated Academic Mode](../rules/evidence-gated-academic-mode.md) | Added constraints: academic register, the VERIFIED / NOT VERIFIED / CONFIDENCE / NEXT STEPS section order and section contents, per-claim citations, 0–100 confidence scores for the whole output and for each key VERIFIED claim, and the sentinel `HANDS UP – no artifact, cannot verify.` for missing private artifacts. Its POLICY RULES section carries the EGAM policy's rules: E1 base-policy inheritance and no source laundering, E2 claim taxonomy, E3 register, E6 OpenAI-scope restriction. |

Settings: none. The profile consists only of these two rules.

## How to apply

Install the profile with one command for your host and scope, as **Install** under [Components](#components) describes. Its file, `evidence-gated-academic-mode.profile.md`, holds both rules, base rule first. In a chat assistant, paste the file's text.

Choosing a destination and checking that the profile loaded: [Installation › Profiles](../docs/installation.md#profiles). A reference to another rule by name or Markdown link does not load that rule: both texts must be installed, and the profile's file has both.

## Using a component alone

- **Cited Authoritative Sources alone:** a complete evidence policy on its own.
- **Evidence-Gated Academic Mode alone:** this is incomplete. It keeps the requirement that world-claims have authoritative sources with stable locators, and it keeps both sentinels. It loses the base rule's definition of an authoritative source, the locator formats, DISPUTED labelling and the quote limit.

## Optional companions

- [Evidence-Based Confidence Score](../rules/confidence-score.md) is not needed: this profile already requires confidence scores in its CONFIDENCE section. If both are installed, the confidence-score rule adds a final `Confidence: <0–100>/100` line after every response, except when the response is a sentinel alone.
- [Instruction Hierarchy and Evidence Boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) can be added when the work involves untrusted files, web pages or tool output. It applies the active evidence policy, which in this profile is Cited Authoritative Sources.

## Why this profile is unchanged

It keeps its two components and its path. It is not rebuilt on the objective technical base: EGAM prescribes its own register and section order for every answer, and the objective register's "lead with the direct answer" would compete with it. There is no artifacts-only variant: EGAM's rule E1 binds it to Cited Authoritative Sources, so answers restricted to supplied material need a different rule. See [Design decisions](README.md#design-decisions).
