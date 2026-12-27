# Compatibility

Where each type of content can be used, and how far that has been confirmed. The commands are in [Installation](installation.md).

Each entry uses one of three statuses:

- **Documented:** the host's or tool's official documentation describes the mechanism this repository uses.
- **Observed:** recorded in this repository's documentation from a local run, with the host version stated there.
- **Not verified:** no run of this repository's content has confirmed it.

## Installation targets

| Content | Host | How | Documented | Observed | Not verified |
|---|---|---|---|---|---|
| One skill | Claude Code | `gh skill install --agent claude-code`, manual copy, or a release ZIP | Agent Skills in `.claude/skills/` or `~/.claude/skills/` | — | Installation and discovery of these skills |
| One skill | Codex | `gh skill install --agent codex`, manual copy, or a release ZIP | Agent Skills in `.agents/skills/` or `~/.agents/skills/` | — | Installation and discovery of these skills |
| All skills (plugin) | Claude Code | `andy-agent-lab` marketplace | Plugin and marketplace format, `claude plugin` commands | With Claude Code 2.1.334 and 2.1.339: the plugin passes `claude plugin validate --strict`. With 2.1.339: evaluation sessions of an earlier version load the plugin and select its skills ([Evaluation](evaluation.md#behavioral-evaluations)). For 0.4.0 (2026-12-21): with 2.1.334 the candidate passes `plugin validate --strict`; with 2.1.348 it installs from a local marketplace into an empty configuration folder and `claude plugin details` lists 30 skills and 3 hooks. No session was run | Installation from the published marketplace (before the release tag exists), updates, and the 0.4.0 skills in a session |
| All skills (plugin) | Codex | `andy-agent-lab` marketplace | Agent Plugins `plugin.json` and marketplace format, `codex plugin` commands | For 0.4.0 (2026-12-21), with Codex CLI 0.171.0: the candidate installs from a local marketplace into an empty `CODEX_HOME`, `codex plugin list` shows it installed and enabled, and the installed copy has the 30 skills and the hooks file. No session was run | Installation from the published marketplace, skill discovery in a session, hook trust, and whether `codex plugin add` updates an installed plugin |
| One skill | Claude.ai | Upload a release ZIP | Upload of a custom skill as a ZIP | — | Upload of these archives; see the [description length limit](installation.md#one-skill-as-a-zip-archive) |
| Rules | Claude Code | Rule file in `.claude/rules/`, or a `CLAUDE.md` block | Rules directory, `CLAUDE.md` and `@` imports | With Claude Code 2.1.334: loading alongside `AGENTS.md` ([Claude Code and AGENTS.md](installation.md#claude-code-and-agentsmd)) | — |
| Rules | Codex | `AGENTS.md` block | `AGENTS.md` and `AGENTS.override.md` | With Codex CLI 0.171.0: the rule text in `codex debug prompt-input` ([worked example](installation.md#worked-example-preserve-task-scope)) | — |
| Rules | Other assistants | Paste the rule text into an instruction field | — | — | Any specific assistant |
| Prompt templates | Any chat assistant | Copy, fill in and send | Not host-specific | — | — |
| Profiles | Claude Code, Codex, chat | One install command per host and destination, which installs the profile's one file (**Install** on each profile page), or paste that file's text | The same as for rules | The install commands in temporary home folders; profile definitions checked by `scripts/build_profile_assets.py --check` | The combined behavior of a profile's rules in a session |
| Completion gate (plugin hooks, off by default) | Claude Code | `hooks/hooks.json` in the plugin | Plugin hooks; `Stop` with `last_assistant_message` and block decisions | With Claude Code 2.1.348, in a `claude -p --plugin-dir` session with only project settings, the hook recorded the skill from the `Skill` tool. It blocked an answer that broke the contract twice, then accepted the corrected answer. That was before this release, with the gate always on; the opt-in switch (`ANDY_COMPLETION_GATE=on`) and typed-skill registration are covered by unit tests only ([Checks and Enforcement](enforcement.md#completion-gate-hook)) | Hooks delivered through a marketplace install; whether the host passes `ANDY_COMPLETION_GATE` to plugin hooks |
| Completion gate (plugin hooks, off by default) | Codex | `hooks/hooks.json` in the plugin, trusted with `/hooks` | Hooks (stable, on by default), plugin-provided hooks, hook trust | With Codex CLI 0.171.0, the same script registered as session hooks (`-c hooks.*`, `--dangerously-bypass-hook-trust`) blocked an answer that broke the contract twice, then accepted the corrected answer, before this release with the gate always on ([Checks and Enforcement](enforcement.md#completion-gate-hook)) | Hooks delivered through the installed plugin, the trust flow, and whether the host passes `ANDY_COMPLETION_GATE` to plugin hooks |
| Bundled check scripts | Any host that can run `python3` | Part of each skill that has a `scripts/` folder (`fact-checking-drafts`, `reviewing-code-security`, `running-engineering-quality-gate`, `assessing-change-test-adequacy` and `auditing-search-and-conversion-visibility`) | — | The script test modules pass with Python 3.9.6 and 3.14.7 on macOS; the `check_answer.py` of every skill ZIP that bundles it ran from an extracted copy with Python 3.9.6 in isolated mode (`-I`) | Python 3.10 to 3.13; Windows; Linux |

GitHub CLI can install skills for many other agents. This repository targets Claude Code and Codex only and makes no claim for other agents.

## Prerequisites

- **Host and tool versions:** the [Requirements](installation.md#requirements) table lists the versions of GitHub CLI, Claude Code and Codex used in this repository's documentation and checks. Other versions are not verified.
- **`gh skill`** is a preview command of GitHub CLI, documented by GitHub as subject to change without notice.
- **Rule install commands** need a POSIX shell and `curl`: macOS, Linux or WSL. They download each rule from the latest release.
- **Scripts bundled in skills and the optional completion gate** need `python3` 3.9 or later, standard library only. Hosts that cannot run commands, such as Claude.ai without code execution, use each skill's direct-review path. In that case the answer says which checks did not run.
- **Validation and packaging scripts** need Python 3.11 or later and the `dev` dependency group in `pyproject.toml`, installed with pip 25.1 or later ([Development](../README.md#development)).
- **GitHub access:** the `gh skill`, plugin marketplace and release download commands need access to the repository on GitHub. Published versions are listed under [GitHub Releases](https://github.com/Tamarper63/andy-agent-skills/releases).

## Platform limitations

- **Plugin updates:** Claude Code delivers a plugin update only when the plugin version changes. Automatic updates are off by default for this marketplace. Codex documents no automatic plugin updates. See [Updates](installation.md#updates).
- **Duplicate skills:** neither host merges a standalone skill with the plugin's copy of the same skill. Install each skill one way ([Install and invoke](../skills/README.md#install-and-invoke)).
- **Claude.ai:** Claude's [custom skills guide](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) allows a description of up to 1,024 characters. This repository keeps every description within 200 characters by its own convention (`scripts/validate_skills.py`).
- **Windows:** the rule install commands need WSL. The repository tests that create symbolic links are skipped on Windows. No Windows run is recorded.

## Verification boundaries

- **Repository checks** cover skill metadata and references, plugin manifests and marketplaces, archive packaging and the release rules ([Evaluation and Validation](evaluation.md)). They do not install anything in a host.
- **Checks inside a skill** prove only what [Checks and Enforcement](enforcement.md#what-the-checks-do-not-prove) lists. For example, a valid line locator shows that the line exists, not that it supports the claim.
- **Behavior in a host** is not verified by any check in this repository: installation and discovery through `gh skill` and both plugin marketplaces, updates between releases, and Claude.ai upload. The [maintainer verification checklist](installation.md#maintainer-verification-checklist) describes these checks.
- **Skill quality**, such as how reliably a host selects a skill or how well the instructions are followed, has been evaluated in Claude Code only, with a small set of cases ([Results and limits](evaluation.md#behavioral-evaluations)).
