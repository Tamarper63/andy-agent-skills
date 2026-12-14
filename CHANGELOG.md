# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-14

### Added

- Seven skills that do the work of the seven prompt templates: `classifying-material-with-labels` (template `classify-provided-material`), `comparing-documents` (`compare-documents`), `auditing-ga4-funnel-tracking` (`ga4-and-funnel-visibility-audit`), `writing-beginner-friendly-code` (`generate-beginner-friendly-code-with-assumption-checks`), `reviewing-grammar-and-clarity` (`grammar-and-clarity-review-without-changing-claims`), `researching-a-topic` (`research-a-topic`) and `reviewing-academic-article-drafts` (`review-academic-article-draft`). Each template defined a procedure for a kind of task, with steps, checks and an output, which is what a skill is (see [Content Types](docs/content-types.md)). As skills they load when a task matches them, and they take their inputs from the request and the workspace instead of placeholders. `auditing-ga4-funnel-tracking` keeps its GA4 event baseline and the official sources in `references/`.

### Changed

- The automatic checks no longer require evaluation cases for every skill. A skill may have none, and the evaluation page reports the latest run of the published cases.
- The skill catalog group "Writing & Documents" is now "Writing & Editing", and the summarizing, comparing and classifying skills form a new group, "Document Analysis".

## [0.2.0] - 2026-12-13

First public release: 18 skills, 14 rules, 7 prompt templates and the Evidence-Gated Academic Mode profile. The changes below are relative to 0.1.0, which was never published as a release.

### Added

- Three skills that replace rules of the same purpose: `performing-deep-analysis` (was the rule `deep-analysis`), `scanning-artifacts-exhaustively` (`scan-all-artifacts-exhaustively`) and `controlling-terminology-consistency` (`terminology-consistency-control`). A rule loads in every session, so a fixed report format belongs in a skill, which loads only for its task. The three rules are removed; see Removed.
- Behavioral evaluations in `evals/`: three cases for every skill, run with `claude plugin eval`.
- `catalog/skills.json`, which describes each skill to people. `scripts/build_skill_catalog.py` generates the entries of `skills/README.md` from it.
- One file per item attached to each GitHub Release: `<skill>.zip`, `<rule>.md` and `<template>.prompt.md`.
- `scripts/package_skills.py` to build and verify the release files. It replaces only output it created itself, recorded in `.package-skills.json`, and refuses a source directory that is a symbolic link.
- A release workflow started by pushing a `vMAJOR.MINOR.PATCH` tag: it validates the tagged commit, builds and verifies the release files, and publishes the release.
- Release version policy: a release tag `vX.Y.Z` must equal the `version` in `plugin.json` and `.claude-plugin/plugin.json`; otherwise the release stops before anything is published.
- Regression tests for packaging, release rules and manifest checks, run by the validation workflow.
- Issue forms for bug reports and for questions or suggestions. Blank issues are turned off, and the chooser links to the private security and conduct reporting instructions.
- Usage and Compatibility guides, and an `.editorconfig` with the repository's formatting conventions.

### Changed

- Skills work autonomously: where they used to stop and ask for a target, a goal or a missing detail, they now decide from the request and the project, state the decision and continue. Choosing a design direction and changing shared test infrastructure still need approval.
- `generating-unit-tests` was rewritten. Without a target it covers the whole repository, it checks existing suites so that no test is duplicated, and it validates its tests in a loop.
- `verifying-facts-with-web-search` is now defined for current facts. It accepts a source older than 12 months when it has checked that the source is still in force.
- `designing-ui-ux-specs` drafts a redesign without approved findings and labels its changes `PROPOSED_CHANGE`.
- Every skill `description` was rewritten as "Use when…" and shortened to at most 200 characters, the limit for skills uploaded to Claude.ai.
- Rule `cited-authoritative-sources`: files the agent read and commands it ran count as evidence of local state, in addition to artifacts from the user.
- Rule `facts-only-artifacts-only`: the agent searches the provided material in depth, reports a claim that stays unproven as `NOT VERIFIED` and continues, instead of stopping with a fixed sentence.
- Rule `read-all-provided-artifacts-first`: the agent finds and reads the material relevant to the task before starting, instead of everything in a repository.
- Rule `preserve-task-scope`: without a specification, the agent helps the user create one.
- Rules `evidence-gated-academic-mode` and `instruction-hierarchy-and-evidence-boundary` follow the changed evidence policies.
- Rule install commands download the rule from the latest release instead of the `main` branch.
- Both plugin marketplaces install the plugin from its release tag instead of the default branch.
- The `skills/README.md` entries were reviewed against each skill: they show the skill's `description` as written, and their inputs say which information the agent finds on its own.

### Removed

- The rules `deep-analysis`, `scan-all-artifacts-exhaustively` and `terminology-consistency-control`, replaced by the skills listed under Added.
- The `compatibility` field of every `SKILL.md`. The read-only boundary it stated for checking-implementation-against-docs, reviewing-architecture-boundaries, reviewing-code-best-practices and reviewing-regression-risk is now in their instructions, and `skills/README.md` lists the access each skill needs.

### Fixed

- `scripts/check_distribution.py` now reports an empty `plugin.json`, `.claude-plugin/plugin.json` or `.claude-plugin/marketplace.json` instead of skipping its checks.
- `scripts/check_distribution.py` checks the types and values of the Codex marketplace entry: `source`, `policy.installation`, `policy.authentication`, `category` and `interface`.
- `scripts/check_distribution.py` validates `plugin.json` against the official Agent Plugins 1.0.0 schema, kept in `scripts/schemas/`. Wrong field types, such as a numeric `description`, were previously accepted. This adds `jsonschema` to `scripts/requirements.txt`.

## 0.1.0

Initial version, not published as a release, so it has no release date or tag.

### Added

- 15 reusable agent skills.
- 17 standalone rules.
- 7 prompt templates.
- An evidence-gated academic profile.
- Individual skill installation through GitHub CLI.
- Plugin and marketplace definitions for Claude Code and Codex.
- Project-level and user-level rule installation commands.
- Skill validation and distribution checks.
- Installation, usage, and content-type documentation.

[Unreleased]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Tamarper63/andy-agent-skills/releases/tag/v0.2.0
