# Andy Agent Skills

An open-source library of reusable skills and instructions for AI assistants, maintained by Andy Agent Lab.

[Browse the Andy Agent Lab Library](https://www.andyagentlab.com/library/) · [Installation and updates](docs/installation.md) · [How the collection is built](#how-the-collection-is-built)

## Project status

**In development · Plugin manifest version `0.1.0`**

| Area | Current state |
| --- | --- |
| Content | 15 skills, 17 rules, 7 prompt templates, and 1 profile are included in this version. Templates can be used directly from their files. |
| Distribution | The repository contains one skills plugin, marketplace definitions for Claude Code and Codex, and generated install commands for every rule. The package checks and Claude Code’s strict validator pass locally. The [installation guide](docs/installation.md#requirements) records the host versions used by the project. |
| Public release | Publication of a tagged release for this version has not been confirmed. Check [GitHub Releases](https://github.com/Tamarper63/andy-agent-skills/releases) for published versions. The GitHub install commands below require access to the repository. |
| Behavioral evaluation | Planned. The repository has no published evaluation cases or results for automatic skill selection, instruction following, or output quality. Package validation covers structure and distribution. |

## What you can use it for

| Task | Starting point | What the instructions ask the agent to deliver |
| --- | --- | --- |
| Review a change before merging | [Review regression risk](skills/reviewing-regression-risk/SKILL.md) | Trace directly affected behavior and adjacent callers, identify contract or compatibility risks, and prioritize what to verify. |
| Decide where tests are missing | [Review test coverage](skills/reviewing-test-coverage/SKILL.md) | Compare existing tests with expected behavior. Distinguish a weak assertion from a missing test or a case that cannot be assessed. [Generate unit tests](skills/generating-unit-tests/SKILL.md) is a separate skill for writing tests in the project’s framework. |
| Check an implementation against a specification | [Check implementation against official documentation](skills/checking-implementation-against-docs/SKILL.md) | Connect a finding to the relevant code or configuration and the applicable source. Identify version-dependent conclusions that the evidence cannot settle. |
| Review or change a website | [Choose a UI/UX skill](skills/README.md#choosing-among-the-uiux-skills) · [Review website SEO](skills/reviewing-website-seo/SKILL.md) | Choose a review, design specification, optimization, or full redesign according to the intended change. The SEO skill reviews crawlability, indexing, rendering, and on-page signals using the evidence available from the site or repository. |
| Review research and technical writing | [Review an academic article draft](prompt-templates/review-academic-article-draft.md) · [Compare documents](prompt-templates/compare-documents.md) | Check claim support, citation coverage, and argument flow, or compare two versions and identify where a wording change alters the meaning. |

## Get started

**Use a prompt in chat.** Open a [prompt template](prompt-templates/README.md), copy its **Prompt** block, fill in the inputs, and attach the material. For a document comparison, identify the baseline and revised documents so additions and removals have a clear direction.

**Install one skill.** From the Git repository you want to work on, choose the command for your agent. This example installs the regression-risk skill for that project using a GitHub CLI version with [`gh skill install`](https://cli.github.com/manual/gh_skill_install).

```sh
# Claude Code
gh skill install Tamarper63/andy-agent-skills reviewing-regression-risk --agent claude-code --scope project

# Codex
gh skill install Tamarper63/andy-agent-skills reviewing-regression-risk --agent codex --scope project
```

Start a new session and invoke `/reviewing-regression-risk` in Claude Code or `$reviewing-regression-risk` in Codex. Give it a diff and ask which callers could be affected and what to verify first. With a local copy of the collection, you can also [install the skill folder manually](docs/installation.md#manual-copy).

**Install all skills.** The `andy-agent-skills` plugin bundles all 15 skills through the `andy-agent-lab` marketplace. Follow the [Claude Code or Codex instructions](docs/installation.md#all-skills-as-a-plugin) for installation, invocation, and verification. Choose one installation method per skill to avoid duplicate entries.

**Apply a standing rule or profile.** Select a [rule](rules/README.md) and choose its [project or personal install command](docs/rule-install-commands.md). For example, [Preserve Task Scope](docs/rule-install-commands.md#preserve-task-scope) directs the agent to check proposed changes against the approved scope. Rules are installed separately from the skills plugin. The [academic profile](profiles/evidence-gated-academic-mode.md) explains how to combine two rules when a task needs both authoritative sourcing and a structured academic response.

## How the collection is built

- **One source directory serves both hosts.** Each [skill](skills/README.md) lives under `skills/<name>/` and follows the [Agent Skills specification](https://agentskills.io/specification). Both marketplace entries point to the repository root. The [distribution checker](scripts/check_distribution.py) checks for duplicate skill packages in the publishable tree and for mismatched plugin names or versions across hosts.
- **Supporting material is loaded where it is used.** In the [architecture review skill](skills/reviewing-architecture-boundaries/SKILL.md), the evidence-gathering step directs the agent to the [boundary checklist](skills/reviewing-architecture-boundaries/references/boundary-checks.md) when it maps dependencies. The entry file defines what counts as evidence, while the checklist supplies questions about layering, contracts, and ownership.
- **Human documentation stays separate from agent instructions.** Each rule file contains the text the host loads. The [rules catalog](rules/README.md#dependencies-and-interactions) explains dependencies and scope. A [generator](scripts/build_rule_install_commands.py) produces the destination-specific commands from the rule inventory. Re-running a rule installer preserves an existing rule file or marked block. [Rule updates](docs/installation.md#update-or-remove-a-rule) are deliberate.
- **The artifact type follows the task.** A skill runs a procedure, a rule sets standing behavior, a template takes new inputs on each use, and a profile documents components intended to work together. The [content-type guide](docs/content-types.md) explains how to make that choice when extending the collection.

## Validation

From a Git checkout, use Python 3.11 or later. On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python scripts/validate_skills.py
.venv/bin/python scripts/check_distribution.py
```

The first check validates skill metadata, direct local file references in `SKILL.md`, and supporting-file inclusion. The second checks the plugin manifests, marketplace entries, skill inventory, and generated rule-install page. The [GitHub Actions workflow](.github/workflows/validate-skills.yml) is configured to run these checks on pull requests and pushes to `main`, and to compare Claude Code’s strict validation output with the repository inventory.

## License

[Apache License 2.0](LICENSE)