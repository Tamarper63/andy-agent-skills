# Profiles

A profile is a set of components from this repository that are meant to be installed together, because one depends on another or because they only produce the intended behavior in combination. Each profile file lists:

- its components, in load order;
- each component's responsibility;
- any settings;
- how to apply it in each host;
- what happens when a component is used alone.

Profiles are a convention of this repository. Claude Code and Codex have no profile artifact type: to apply a profile, install each component it lists. See [Installation](../docs/installation.md).

| Profile | Components | Purpose |
|---|---|---|
| [Evidence-Gated Academic Mode](evidence-gated-academic-mode.md) | [Cited Authoritative Sources](../rules/cited-authoritative-sources.md) + [Evidence-Gated Academic Mode](../rules/evidence-gated-academic-mode.md) | Academic-register answers with authoritative citations, VERIFIED / NOT VERIFIED / CONFIDENCE / NEXT STEPS sections and fail-closed sentinels. |
