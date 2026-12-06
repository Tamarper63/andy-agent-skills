# Profile: Evidence-Gated Academic Mode

Formal, academic-register answers in which every claim about the world is backed by an authoritative source with a stable locator. The answer is organized as VERIFIED, NOT VERIFIED, CONFIDENCE and NEXT STEPS, and stops with a fixed reply when a core claim or a required artifact cannot be verified.

## Components

Install both rules. The second rule names the first as its base ("This profile is layered on top of: FACTS-ONLY: AUTHORITATIVE SOURCES REQUIRED (CITATIONS REQUIRED)"), and that base text exists only in the first rule.

| Order | Rule | Responsibility |
|---|---|---|
| 1 | [Cited Authoritative Sources](../rules/cited-authoritative-sources.md) | Base evidence policy: authoritative sources, stable locators (DOI, ISBN with edition and section, standard ID with section, institution with document and locator), DISPUTED labelling for conflicting sources, a 25-word quote limit, local-state claims needing user artifacts, and the sentinel `HANDS UP – no source, cannot verify.` |
| 2 | [Evidence-Gated Academic Mode](../rules/evidence-gated-academic-mode.md) | Added constraints: academic register, the VERIFIED / NOT VERIFIED / CONFIDENCE / NEXT STEPS section order and section contents, per-claim citations, 0–100 confidence scores for the whole output and for each key VERIFIED claim, and the sentinel `HANDS UP – no artifact, cannot verify.` for missing private artifacts. Its POLICY RULES section carries the EGAM policy's rules: E1 (including the base policy's R4, no source laundering, which the base rule text does not state), E2 claim taxonomy, E3 register, E6 OpenAI-scope restriction. |

Settings: none. The profile consists only of these two rules.

## How to apply

Install both rules to the same destination, base rule first. Run the command for your host and scope from each rule's section of [Rule install commands](../docs/rule-install-commands.md):

1. [Cited Authoritative Sources](../docs/rule-install-commands.md#cited-authoritative-sources)
2. [Evidence-Gated Academic Mode](../docs/rule-install-commands.md#evidence-gated-academic-mode)

- **Claude Code:** both rule files go into the same `.claude/rules/` (project) or `~/.claude/rules/` (all projects) directory. With the `CLAUDE.md` commands, the second command appends after the first, so the base rule comes first.
- **Codex:** both commands append to the same `AGENTS.md` (or non-empty `AGENTS.override.md`), in the order you run them.
- **Chat assistants:** paste both texts, base rule first, into the instruction field or the conversation.

Choosing a destination and checking that both rules loaded: [Installation › Rules](../docs/installation.md#rules).

Neither host has a "profile" concept, so a host does not install this file. It is a repository convention that records which rules work together and why. A reference to another rule by name or Markdown link does not load that rule: both files must be installed.

## Using a component alone

- **Cited Authoritative Sources alone:** a complete evidence policy on its own.
- **Evidence-Gated Academic Mode alone:** this is incomplete. It keeps the requirement that world-claims have authoritative sources with stable locators, and it keeps both sentinels. It loses the base rule's definition of an authoritative source, the locator formats, DISPUTED labelling and the quote limit.

Not yet included: E5's scoring formula ("Score only cited WORLD-CLAIMS using Evidence (0–50) + Agreement (0–30) + Recency/version-fit (0–20).") and the policy's VERIFIED definition ("Cited WORLD-CLAIMS only."). Both depend on an open decision: whether claims supported by supplied artifacts may appear under VERIFIED.

## Optional companions

- [Evidence-Based Confidence Score](../rules/confidence-score.md) is not needed: this profile already requires confidence scores in its CONFIDENCE section. If both are installed, the confidence-score rule adds a final `Confidence: <0–100>/100` line after every response, except when the response is a sentinel alone.
- [Instruction Hierarchy and Evidence Boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) can be added when the work involves untrusted files, web pages or tool output. It applies the active evidence policy, which in this profile is Cited Authoritative Sources.
