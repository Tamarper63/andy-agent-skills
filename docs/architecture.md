# Architecture

This page describes how the repository is laid out. For each part it gives its owner, what it may depend on, and who uses it. Every behaviour has one maintained source. Copies are generated from that source and checked, so a copy that drifts fails the repository checks.

[Layout](#layout) · [Dependency direction](#dependency-direction) · [Generated copies](#generated-copies) · [Adding a skill](#adding-a-skill)

## Layout

| Path | Contents | Source of | Used by |
| --- | --- | --- | --- |
| `skills/<name>/` | One skill: `SKILL.md`, `references/`, `scripts/`, optional `assets/` | The skill's procedure, its own scripts and its answer contract (`scripts/answer-contract.json`) | Claude Code and Codex, as a standalone install or through the plugin; `hooks/completion_gate.py` reads the contract; `scripts/build_profile_assets.py` checks that each skill a profile names has a `SKILL.md` |
| `tools/` | Shared deterministic tools: answer check, run receipts, file inventory, version detection, change inventory, receipt check | Each shared tool | Skills, through generated copies in `skills/<name>/scripts/`; the hook; `scripts/validate_skills.py` |
| `policies/output-conventions.json` | Markers, stop lines, gap record format, confidence format, pause token | The output vocabulary | `tools/check_answer.py` (as the generated `output_conventions.json` in each skill), `scripts/validate_skills.py` |
| `policies/evidence-policies.json` | For each rule: its kind, its evidence boundary, what it requires and what it conflicts with | Rule compatibility data | `scripts/build_profile_assets.py` |
| `rules/` | Standing instructions | Rule texts | Users (install commands), profiles |
| `profiles/` | Profile definitions (`<id>.json`) and their pages | Which rules load together, and in what order | `scripts/build_profile_assets.py`, which checks each profile and writes its page's generated sections; `scripts/package_skills.py`, which builds each profile's release file; `scripts/build_rule_install_commands.py`, which writes its install commands |
| `catalog/skills.json` | How each skill is described to people | Catalog text | `scripts/build_skill_catalog.py`, which generates `skills/README.md` |
| `hooks/` | `hooks.json` and the optional completion gate (on only when `ANDY_COMPLETION_GATE` is `on`, `1`, `true` or `yes`) | Hook registration and the Stop decision | Claude Code and Codex plugin hooks |
| `docs/playbooks/` | Procedures that a person carries out, with the skills and tools each step uses | Human procedures | People |
| `prompt-templates/` | Prompts for a single chat | Template texts | People; `scripts/package_skills.py` |
| `evals/` | Behavioural evaluation cases | Expected agent behaviour | `claude plugin eval` (run by hand) |
| `scripts/` | Repository tooling: validation, generators, packaging, release | — | CI and maintainers; not published in skills |
| `tests/` | Unit and integration tests | — | CI and maintainers |

Educational material and website text stay in the Andy Agent Lab Knowledge Hub. This repository holds only what an agent or a person runs.

## Dependency direction

```
policies/, rules/, profiles/, catalog/   (data)
        │
tools/  ──generated copies──▶ skills/<name>/scripts/   (runtime, standard library only)
        │                              ▲
hooks/completion_gate.py ──reads───────┘ (answer contracts)
        │
scripts/  (repository tooling: may read everything above; nothing at runtime imports it)
```

- **Skills run on their own.** At runtime a skill imports only its own `scripts/`. A standalone install, a ZIP or a copy in `~/.agents/skills/` has every file it needs.
- **`tools/` imports only the standard library and `andy_common.py`.** It never imports `scripts/` or a skill.
- **`hooks/` imports `tools/`** from the plugin root, and reads skill contracts as data.
- **`scripts/` may import `tools/`.** `validate_skills.py` reuses the marker checks and the copy check, so that the repository and the runtime apply the same rules.

## Generated copies

| Generator | Source | Output | Check |
| --- | --- | --- | --- |
| `tools/sync_skill_tools.py` | `tools/*.py`, `policies/output-conventions.json` | `skills/<name>/scripts/<tool>` for each tool that `SKILL.md` links, plus the tool's imports and data files | `--check`; also per skill in `validate_skills.py` |
| `scripts/build_skill_catalog.py` | `catalog/skills.json` | `skills/README.md` entries | `--check` |
| `scripts/build_profile_assets.py` | `profiles/*.json`, `policies/evidence-policies.json`, `rules/*.md` (titles from `rules/README.md`), and whether each skill a profile names has a `skills/<id>/SKILL.md` | The generated sections of `profiles/README.md` and of each profile page, including **Install** | `--check`; it reads only `profiles/`, `policies/`, `rules/` and the existence of those `SKILL.md` files, and installs nothing |
| `scripts/build_rule_install_commands.py` | `rules/*.md`, `profiles/*.json` | `docs/rule-install-commands.*` | `--check` |

`scripts/check_distribution.py` runs every `--check` above. CI runs `check_distribution.py`. Each generated Python file starts with a `GENERATED` header that names its source. Edit the source, then run its generator.

## Adding a skill

1. Write `SKILL.md` following the requirements in [`templates/skill/`](../templates/skill/README.md). The procedure goes in the WORKFLOW section and mechanical steps go in `scripts/`.
2. Link every shared tool the skill uses as `scripts/<tool>`. Then run `python3 tools/sync_skill_tools.py`.
3. Add `scripts/answer-contract.json`, and a CHECKS section that ends with `check_answer.py`, only when the skill's answer has something of its own to check: cited `path:line` locators, a severity scale, a renderer's result token, or `require`/`forbid` rules. A skill without a contract is valid; when the optional completion gate is on, its answers are reported as not checked. Use `"answer": "text"` only when the answer is the user's own text, revised.
4. Add the skill's entry to `catalog/skills.json`, run `scripts/build_skill_catalog.py`, then add tests and evaluation cases.
5. Run `scripts/validate_skills.py`, `scripts/check_distribution.py` and the tests.
