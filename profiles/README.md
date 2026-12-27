# Profiles

A profile is a named set of rules from [`rules/`](../rules/README.md) that are meant to be loaded together, because one depends on another or because they only produce the intended behaviour in combination. Each profile is defined once, as data, in `profiles/<id>.json`, and checked against [`policies/evidence-policies.json`](../policies/evidence-policies.json), which records for every rule its kind, its evidence boundary, what it requires and what it conflicts with.

A profile installs as one unit. Each release has every profile that can be applied alone as one file, `<id>.profile.md`, with its rules in load order, and one [install command](../docs/rule-install-commands.md#profiles) per host and destination installs that file. Every profile page links to its commands under **Install**, and says how to use the file in a chat assistant. Nothing in this repository keeps track of installed profiles or resolves conflicts between them: install one profile per destination.

A profile here is not a Codex profile. A Codex profile is a configuration file, `$CODEX_HOME/<name>.config.toml`, that `codex --profile <name>` layers over `config.toml` to change settings such as the model or approvals ([Codex advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced)). It does not install these rules, and these profiles do not change Codex settings.

[Profiles](#profiles-1) · [Choosing a profile](#choosing-a-profile) · [Install a profile](#install-a-profile) · [What a profile does and does not do](#what-a-profile-does-and-does-not-do) · [Design decisions](#design-decisions)

## Profiles

<!-- BEGIN GENERATED: profiles-table (scripts/build_profile_assets.py) -->
| Profile | Extends | Evidence policy | Components in load order |
|---|---|---|---|
| Objective Technical (shared base) ([`objective-technical-base`](objective-technical-base.json), not applied alone) | - | - | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register |
| [Artifacts-Only Analysis](artifacts-only-analysis.md) | objective-technical-artifacts | facts-only-artifacts-only | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register, facts-only-artifacts-only, read-all-provided-artifacts-first, do-not-confirm-without-evidence |
| [Deep Research](deep-research.md) | objective-technical-cited | cited-authoritative-sources | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register, cited-authoritative-sources, deep-search, do-not-confirm-without-evidence |
| [Engineering](engineering.md) | objective-technical-cited | cited-authoritative-sources | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register, cited-authoritative-sources, preserve-task-scope, read-all-provided-artifacts-first, analyze-before-answering |
| [Evidence-Gated Academic Mode](evidence-gated-academic-mode.md) | - | cited-authoritative-sources | cited-authoritative-sources, evidence-gated-academic-mode |
| [Objective Technical, Artifacts Only](objective-technical-artifacts.md) | objective-technical-base | facts-only-artifacts-only | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register, facts-only-artifacts-only |
| [Objective Technical, Cited Sources](objective-technical-cited.md) | objective-technical-base | cited-authoritative-sources | instruction-hierarchy-and-evidence-boundary, no-simulation-no-fabrication, objective-technical-register, cited-authoritative-sources |
<!-- END GENERATED: profiles-table -->

## Choosing a profile

| If every session in this project (or all your projects) should... | Profile |
|---|---|
| Answer in an objective technical register from the material you supply only | [Objective Technical, Artifacts Only](objective-technical-artifacts.md) |
| Answer in an objective technical register, citing authoritative sources for claims about the world | [Objective Technical, Cited Sources](objective-technical-cited.md) |
| Analyse an evidence folder: read the material first, use nothing else, check your assertions | [Artifacts-Only Analysis](artifacts-only-analysis.md) |
| Research current or external facts on the web with authoritative sources | [Deep Research](deep-research.md) |
| Produce formal reports in VERIFIED / NOT VERIFIED / CONFIDENCE / NEXT STEPS form | [Evidence-Gated Academic Mode](evidence-gated-academic-mode.md) |
| Implement changes in a repository within an approved scope, reading first and citing docs | [Engineering](engineering.md) |

For one task, do not install a profile: use the matching skill, or paste the rule text into the request. A profile stays loaded in every session at its scope until you remove it.

**One evidence policy at a time.** [Instruction Hierarchy and Evidence Boundary](../rules/instruction-hierarchy-and-evidence-boundary.md) applies exactly one evidence policy: artifacts only, or authoritative sources. A profile whose rules would make both active is refused when the profile pages are built ([Combining rules](../rules/README.md#combining-rules)).

## Install a profile

1. Choose the host and the scope: this project, or all your projects.
2. On the profile's page, under **Install**, open its commands and run the one for your host and destination. Run project commands from the project root. Run it again later to check for updates: it changes nothing and prints `Already installed` when the profile is the latest release's text, or `Kept your version` when it differs, edited by you or from an older release ([Update or remove a rule](../docs/installation.md#update-or-remove-a-rule)).
3. Start a new session and check that the profile loaded: in Claude Code, `/context` lists the memory files; in Codex, `codex debug prompt-input` prints the instructions Codex sends ([Installation › Profiles](../docs/installation.md#profiles)).

In a chat assistant, paste the text of the profile's file, `<id>.profile.md` from the latest release, into the project or custom instructions.

## What a profile does and does not do

A profile is instruction text. The agent reads it from the next session on; it shapes what the agent tries and blocks nothing. A tool the rules exclude, such as web search under an artifacts-only profile, stays available unless you also change a host setting.

### Host settings for the artifacts-only profiles

For [Objective Technical, Artifacts Only](objective-technical-artifacts.md) and [Artifacts-Only Analysis](artifacts-only-analysis.md) you can also turn off the host's web tools yourself. This is optional, applies to every task in that scope, and does not establish where evidence came from: the model's prior knowledge and local files you did not supply stay available, and the rule's citations (`[artifact-id §locator]`) are what make provenance checkable.

- **Claude Code:** add `"WebSearch"` and `"WebFetch"` to `permissions.deny` in `.claude/settings.json` (this project) or in the user `settings.json` (`$CLAUDE_CONFIG_DIR/settings.json`, default `~/.claude/settings.json`). A bare tool name in a deny rule removes the tool from Claude's context. Shell commands such as `curl` can still reach the network while Bash is allowed, and other tools that fetch content, such as MCP tools, are not covered by these two entries ([permissions](https://code.claude.com/docs/en/permissions)).
- **Codex:** set `web_search = "disabled"`, which turns off the web search tool, in `.codex/config.toml` (this project; loaded only when you trust the project) or in your user configuration (`$CODEX_HOME/config.toml`, default `~/.codex/config.toml`). Command-line flags such as `--search` or `-c web_search=...` take precedence over configuration files, and the setting covers the web search tool only, not network access by shell commands ([Codex configuration](https://learn.chatgpt.com/docs/config-file/config-basic)).

## Design decisions

Five standing use cases were assessed. For each, three designs were compared: a **named profile** (one fixed set of rules), a **shared base with variants** (common rules defined once, each variant adding what differs), and a **task-specific alternative** (a skill, or the rule text in one request, instead of a standing profile). The rule texts are the evidence: what each rule requires, excludes and how it stops.

| Use case | Compared | Chosen | Reason |
|---|---|---|---|
| Objective Technical | One named profile without an evidence policy; a profile with a `--policy` parameter; a shared base with two variants | Shared base `objective-technical-base` (instruction hierarchy, no simulation, objective register) with the variants `objective-technical-artifacts` and `objective-technical-cited` | The base's hierarchy rule applies "exactly one active facts-only evidence policy" (rule 3) and names none, so the base alone is incomplete, and including both policies is forbidden. Two named variants keep each combination validated, tested and documented; a free parameter would allow untested combinations. |
| Artifacts-Only Analysis | A named profile; the variant `objective-technical-artifacts` alone; the skill [Scanning Artifacts Exhaustively](../skills/scanning-artifacts-exhaustively/SKILL.md) | Variant `artifacts-only-analysis`, extending `objective-technical-artifacts` with Read All Provided Artifacts First and Do Not Confirm Without Evidence; the skill for single tasks | For a folder whose purpose is reviewing supplied material, reading the material first and treating the user's own assertions as hypotheses apply to every answer, which is what a standing profile is for. For one review with a coverage report, the skill is the right tool: it defines the report, and a standing artifacts-only policy would block web sources in unrelated tasks. |
| Deep Research | A named profile; the skills [Researching a Topic](../skills/researching-a-topic/SKILL.md) and [Verifying Facts With Web Search](../skills/verifying-facts-with-web-search/SKILL.md) | Variant `deep-research`, extending `objective-technical-cited` with Deep Search and Do Not Confirm Without Evidence; the skills for single questions | Deep Search makes web retrieval the default for every answer that needs external facts. When retrieval is unavailable for the claim an answer depends on, it stops with the evidence policy's response; a secondary claim is labelled `NOT VERIFIED` and the answer continues. That suits a research workspace, not a general project. Its evidence boundary matches Cited Authoritative Sources, so it is a variant of the cited base. |
| Evidence-Gated Academic Mode | Keep the existing two-rule profile; rebuild it as a variant of `objective-technical-cited`; an artifacts-only EGAM variant | Keep `evidence-gated-academic-mode` unchanged (Cited Authoritative Sources, then EGAM) | The published profile and its path stay as they were. EGAM prescribes its own register and section order for every answer, which overlaps the objective register's "lead with the direct answer"; layering both adds a second, competing format. There is no artifacts-only EGAM variant: EGAM's E1 binds it to Cited Authoritative Sources, so answers restricted to supplied material need a different rule. |
| Engineering | A named profile; `objective-technical-cited` alone; task skills such as [Reviewing Code Best Practices](../skills/reviewing-code-best-practices/SKILL.md) | Variant `engineering`, extending `objective-technical-cited` with Preserve Task Scope, Read All Provided Artifacts First and Analyze Before Answering | Implementation work needs scope control, reading before acting and a check of conflicts before answering in every session, which the cited base lacks. Cited Authoritative Sources also covers local-state claims with direct evidence (files read, commands run). Reviews and refactor plans stay task skills; they define their own reports and work under this profile. |

**Why not one new profile.** A single new profile cannot serve these use cases, because they need different evidence boundaries, and exactly one may be active. Nor are five unrelated profiles needed: four of them share the same three base rules, so the base is defined once and each variant adds only what differs. The variants are named rather than assembled by the user, so that every combination offered has been checked against `evidence-policies.json` and covered by tests.

**Not included.** [Evidence-Based Confidence Score](../rules/confidence-score.md) is in no profile: its single `Confidence: <0–100>/100` line differs from the two-line form this repository's skills use (decision D2), and with Evidence-Gated Academic Mode it adds a second score. Formatting rules ([Structured Copy/Paste-Ready Output](../rules/structured-copy-paste-ready-output.md), [RTL/LTR BiDi-Safe Hebrew Output](../rules/rtl-ltr-bidi-safe-hebrew-output.md)) are preferences, not part of an evidence profile; install them separately.

**Stop forms.** The rules do not all stop the way this repository's skills do (decision D1: continue by default; a stop line followed by gap records). Facts-Only: Artifacts Only never stops, and Cited Authoritative Sources and Evidence-Gated Academic Mode stop with their `HANDS UP – …` line alone. Each profile page states this under **Known issues**; the [stop table](../docs/playbooks/evidence-selection.md#3-stop-or-continue) compares the forms.

**Distribution.** A profile is released as one file built from its rules, rather than installed as one command per rule. In one file the rules keep their order wherever it is installed, while Claude Code does not document the order in which it loads separate files in `.claude/rules/` ([memory](https://code.claude.com/docs/en/memory)). The file is a release asset with its own checksum, like a rule, and a chat assistant takes it in one paste. It is built from `rules/` at every release (`scripts/package_skills.py`), so it cannot drift from the rule texts. Its file name and markers name the profile (`<id>.profile.md`, `library profile: <id>`), because a profile can share its id with a rule: Evidence-Gated Academic Mode is both. A Claude Code plugin cannot carry the profile instead: a `CLAUDE.md` in a plugin is not loaded, and instructions in a plugin load only as skills ([plugins reference](https://code.claude.com/docs/en/plugins-reference)), on demand rather than in every session. Not built: tracking what is installed, or resolving conflicts between profiles installed at one destination.

**Maintenance.** `python scripts/build_profile_assets.py` checks every profile against [`evidence-policies.json`](../policies/evidence-policies.json) (one evidence policy, no conflicts, required rules present and loaded first, known skills) and regenerates the sections between the GENERATED markers in this folder; `--check` changes nothing and fails when a profile is invalid or a section is out of date. `scripts/package_skills.py` builds each profile's release file, and `scripts/build_rule_install_commands.py` its install commands.
