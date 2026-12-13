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
| All skills (plugin) | Claude Code | `andy-agent-lab` marketplace | Plugin and marketplace format, `claude plugin` commands | With Claude Code 2.1.334 and 2.1.339: the plugin passes `claude plugin validate --strict`. With 2.1.339: evaluation sessions load the plugin and select its skills ([Evaluation](evaluation.md#behavioral-evaluations)) | Installation from the marketplace, and updates |
| All skills (plugin) | Codex | `andy-agent-lab` marketplace | Agent Plugins `plugin.json` and marketplace format, `codex plugin` commands | — | Installation, skill discovery, and whether `codex plugin add` updates an installed plugin |
| One skill | Claude.ai | Upload a release ZIP | Upload of a custom skill as a ZIP | — | Upload of these archives; see the [description length limit](installation.md#one-skill-as-a-zip-archive) |
| Rules | Claude Code | Rule file in `.claude/rules/`, or a `CLAUDE.md` block | Rules directory, `CLAUDE.md` and `@` imports | With Claude Code 2.1.334: loading alongside `AGENTS.md` ([Claude Code and AGENTS.md](installation.md#claude-code-and-agentsmd)) | — |
| Rules | Codex | `AGENTS.md` block | `AGENTS.md` and `AGENTS.override.md` | With Codex CLI 0.171.0: the rule text in `codex debug prompt-input` ([worked example](installation.md#worked-example-preserve-task-scope)) | — |
| Rules | Other assistants | Paste the rule text into an instruction field | — | — | Any specific assistant |
| Prompt templates | Any chat assistant | Copy, fill in and send | Not host-specific | — | — |
| Profiles | Claude Code, Codex | Install each listed rule | As for rules | — | The combined behavior |

GitHub CLI can install skills for many other agents. This repository targets Claude Code and Codex only and makes no claim for other agents.

## Prerequisites

- **Host and tool versions:** the [Requirements](installation.md#requirements) table lists the versions of GitHub CLI, Claude Code and Codex used in this repository's documentation and checks. Other versions are not verified.
- **`gh skill`** is a preview command of GitHub CLI, documented by GitHub as subject to change without notice.
- **Rule install commands** need a POSIX shell and `curl`: macOS, Linux or WSL. They download each rule from the latest release.
- **Validation and packaging scripts** need Python 3.11 or later and the packages in `scripts/requirements.txt` ([Development](../README.md#development)).
- **GitHub access:** the `gh skill`, plugin marketplace and release download commands need access to the repository on GitHub. Published versions are listed under [GitHub Releases](https://github.com/Tamarper63/andy-agent-skills/releases).

## Platform limitations

- **Plugin updates:** Claude Code delivers a plugin update only when the plugin version changes. Automatic updates are off by default for this marketplace. Codex documents no automatic plugin updates. See [Updates](installation.md#updates).
- **Duplicate skills:** neither host merges a standalone skill with the plugin's copy of the same skill. Install each skill one way ([Install and invoke](../skills/README.md#install-and-invoke)).
- **Claude.ai:** Claude's help center gives a [200-character limit](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) for the description of an uploaded skill. Every skill here stays within it.
- **Windows:** the rule install commands need WSL. The repository tests that create symbolic links are skipped on Windows. No Windows run is recorded.

## Verification boundaries

- **Repository checks** cover skill metadata and references, plugin manifests and marketplaces, archive packaging and the release rules ([Evaluation and Validation](evaluation.md)). They do not install anything in a host.
- **Behavior in a host** is not verified by any check in this repository: installation and discovery through `gh skill` and both plugin marketplaces, updates between releases, and Claude.ai upload. The [maintainer verification checklist](installation.md#maintainer-verification-checklist) describes these checks.
- **Skill quality**, such as how reliably a host selects a skill or how well the instructions are followed, has been evaluated in Claude Code only, with a small set of cases ([Results and limits](evaluation.md#behavioral-evaluations)).
