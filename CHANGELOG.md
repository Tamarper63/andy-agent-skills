# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-27

Changes since 0.4.0.

### Added

- Profiles install as one unit. Each release has every profile that can be applied alone as one file, `<id>.profile.md`, with its rules in load order, each between its own rule markers, built from `rules/` by `scripts/package_skills.py`. One install command per host and destination installs it: `.claude/rules/<id>.profile.md`, or a block between `<!-- BEGIN library profile: <id> -->` and `<!-- END library profile: <id> -->` in `CLAUDE.md` or `AGENTS.md`, with the same guarantees for existing files as the rule commands. `docs/rule-install-commands.md` lists the commands under **Profiles**, and `docs/rule-install-commands.json` under the new `profiles` key; `rules` is unchanged and `format_version` stays 1. Each profile page has **Install** in place of **Apply by hand**. Nothing tracks installed profiles or resolves conflicts between them: install one profile per destination.
- `scripts/check_distribution.py` fails when a profile that can be applied alone has no release file or no install commands.

### Changed

- The `CLAUDE.md` and `AGENTS.md` install commands of rules and profiles compare an installed block with the release when they are run again. They printed `Already installed` whenever the block's markers were there, also for a block from an older release; now a block whose text differs, line endings aside, is reported as `Kept your version`, as the rule-file commands report a different file, and is still left unchanged. Running a command again checks for updates.

### Fixed

- Installation guide: `gh skill install <skill>@<tag>` installs that tag without pinning it in GitHub CLI 2.101.0, so pinned installs use `--pin`; the plugin inventory check in the maintainer checklist reads only the `Skills (N)` line; Codex plugin cache under `CODEX_HOME` and a repeated `codex plugin add` are recorded as observed behavior.

## [0.4.0] - 2026-12-25

Changes since 0.3.0.

### Added

- Five skills:
  - `fact-checking-drafts`: a claim-by-claim fact check of a draft, with a checked ledger and a rendered report. The draft is never accepted as evidence for itself under its own path or a link to it; a byte-identical copy of it passes with a warning.
  - `reviewing-code-security`: a static security review of code or a diff. Scanners list candidate sinks, likely hard-coded secrets and pinned dependencies; each candidate becomes a finding or a dismissal with a reason. Findings carry a CWE id, an OWASP ASVS 5.0.0 ID (the review checklist's IDs were checked against the 5.0.0 release; a finding's ID is checked for its format and chapter only), a verified locator and a source-to-sink path. Secret values are never printed; a secret is identified by a keyed fingerprint. The OSV dependency lookup runs only with your permission. It never states that code is secure.
  - Three workflows that run specialist skills in order and compute their final result from the specialists' handoffs with a bundled script, which is run again before delivery to confirm that the result and its inputs are unchanged. Each handoff must name its specialist report, which may not be empty, and every `path:line` locator of a handoff finding must also be cited in that report, for the same file and lines (a locator comparison: it does not show that a finding was copied faithfully or that none was left out). A quality-gate pass that reports findings, or none, needs evidence listed for that pass; the evidence files and every other input are never written over, and a later change to one makes the delivered result stale. The workflows are `running-engineering-quality-gate`, `assessing-change-test-adequacy` and `auditing-search-and-conversion-visibility`. Each specialist skill stays usable on its own. Without Python, each gives a result labelled as manual.
- Checks that run on a skill's own result. Shared tools in `tools/` are copied into the skills that use them, so a standalone install has every file it needs; all need only `python3` 3.9 or later (`detect_versions.py` reads TOML files such as `pyproject.toml` and `poetry.lock` only on 3.11 or later):
  - `check_answer.py`: the answer's form: stop shape and gap records, marker spelling, confidence lines, the P0–P2 scale, `path:line` locators that exist, and every `Run:` claim backed by a run receipt;
  - `run_and_record.py`: a command's real exit code and the hashes of its inputs and output, in a private receipt without the output text;
  - `inventory_files.py` (coverage ledgers) and `change_inventory.py` (read-only Git: programs named by the repository's own configuration are switched off, Git runs nothing inside a submodule, and objects missing from a partial clone are not fetched). `tools/detect_versions.py` (declared and resolved versions) and `tools/verify_receipt.py` (re-checks a receipt) are in the repository only, not in the skills; [Review selection](docs/playbooks/review-selection.md) runs `detect_versions.py` directly.

  The five new skills run the answer check only when there is something objective to check: local locators, `Run:` lines or a stop. See [Checks and Enforcement](docs/enforcement.md).
- An optional completion gate in the plugin (`hooks/hooks.json`). **It is off by default** and runs only when `ANDY_COMPLETION_GATE` is `on`, `1`, `true` or `yes`. When on, it checks the final answer of a turn that used one of this plugin's skills against that skill's answer contract and makes the agent correct a failing answer, at most twice per turn. A workflow's contract replaces only the contracts of the specialist skills it names; any other skill used in the same turn is still checked. When it cannot check, it says so instead of passing the answer silently. In Codex, hooks run only after you trust them with `/hooks`.
- `policies/output-conventions.json` (markers, stop lines, gap records, the confidence format and the `NEEDS INPUT:` pause) and `policies/evidence-policies.json` (what each rule requires and conflicts with).
- Profiles as data: `profiles/<id>.json`, checked by `scripts/build_profile_assets.py --check`. Six profiles: Objective Technical, Artifacts Only; Objective Technical, Cited Sources; Artifacts-Only Analysis; Deep Research; Engineering; and Evidence-Gated Academic Mode. The first five share an Objective Technical base. Each profile page lists its rules in load order and steps to apply it by hand in Claude Code, Codex or chat; profiles combine only with one evidence policy active. Nothing installs, tracks or removes a profile as a unit, and profiles change no host settings. An Andy profile is not a Codex `--profile`.
- Six playbooks for people in `docs/playbooks/`: review selection, evidence selection, agent data access, memory and context boundaries, action approval, and result verification.
- `docs/architecture.md` and `docs/enforcement.md`.
- A plugin icon, `assets/icon.png`: the Andy Agent Lab site icon (512 × 512 PNG). Codex reads it from `extensions.com.openai.interface` (`logo` and `composerIcon`) in `plugin.json`. The Claude Code manifest (`.claude-plugin/plugin.json`) does not name an icon.

### Changed

- **Deep Search rule (behaviour):** when web retrieval is unavailable, the rule now stops only when the claim the answer depends on cannot be retrieved. It then gives the active evidence policy's stop response where one is defined (in the Deep Research profile, exactly `HANDS UP – no source, cannot verify.`), otherwise it labels the claim NOT VERIFIED and stops. A secondary claim is labelled NOT VERIFIED, with what was attempted, and the answer continues. Before, any unavailable retrieval stopped the answer. `cited-authoritative-sources` is unchanged.
- The 200-character limit on skill descriptions is documented as this repository's convention; the specification and Claude.ai allow 1,024.
- The development dependencies moved from `scripts/requirements.txt` to the `dev` dependency group in `pyproject.toml` (`python -m pip install --group dev`, pip 25.1 or later).

### Fixed

- The Claude Code all-projects rule install commands wrote to `~/.claude` and printed `Installed` while `CLAUDE_CONFIG_DIR` was set, where Claude Code does not read them. They now write to `$CLAUDE_CONFIG_DIR` when it is set.
- Reinstalling a rule as a marked block after deleting the block added one more blank line each time. The blank line before the block is now added only when the file does not already end with one.
- The marked-block install commands (`CLAUDE.md`, `AGENTS.md`) printed `Already installed` when the file held the block's BEGIN line without its END line, for example after an interrupted edit. They now report `Incomplete install`, exit 1 and change nothing until the partial block is removed.
- A rule file that differs from the release is reported as `Kept your version: … differs from this release (your edits, or an older version)`; the old message suggested that only edited files were kept.

## [0.3.0] - 2026-12-15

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

[Unreleased]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Tamarper63/andy-agent-skills/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Tamarper63/andy-agent-skills/releases/tag/v0.2.0
