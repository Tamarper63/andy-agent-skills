# Installation

How to install, check and update the content of this repository in Claude Code and Codex.

| Content | Install with | Section |
|---|---|---|
| One skill | `gh skill install` | [One skill](#one-skill-with-gh-skill) |
| All skills | The `andy-agent-skills` plugin, from the `andy-agent-lab` marketplace | [All skills as a plugin](#all-skills-as-a-plugin) |
| One rule | A terminal command that downloads only that rule | [Rules](#rules) |
| A profile | The command for each rule it lists | [Profiles](#profiles) |
| A prompt template | Nothing to install: copy and fill it in | [Prompt templates](#prompt-templates) |

## Requirements

| Tool | Needed for | Version this repository was tested with |
|---|---|---|
| [GitHub CLI](https://cli.github.com/) (`gh`) | One skill, with `gh skill` (a preview command) | 2.101.0 |
| [Claude Code](https://code.claude.com/docs/en/skills) | Claude Code skills, plugin and rules | 2.1.334 |
| [Codex CLI](https://developers.openai.com/codex/skills/) | Codex skills, plugin and rules | 0.171.0 |
| A POSIX shell with `curl` (macOS, Linux or WSL) | Rule install commands | `sh`, `bash` and `zsh` on macOS |

## Skills

A skill can be installed on its own or as part of the plugin. Install each skill only one way: see [Install and invoke](../skills/README.md#install-and-invoke) for the names each way gives and why a double install shows the skill twice.

### One skill with gh skill

Run the command inside the project's Git repository: at project scope, `gh skill` installs relative to the repository root. Example with [Reviewing Website SEO](../skills/reviewing-website-seo/SKILL.md):

```sh
# Claude Code, this project: .claude/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent claude-code --scope project

# Codex, this project: .agents/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent codex --scope project
```

| Host | `--scope project` (default) | `--scope user` |
|---|---|---|
| Claude Code (`--agent claude-code`) | `.claude/skills/<skill>/` | `~/.claude/skills/<skill>/` |
| Codex (`--agent codex`) | `.agents/skills/<skill>/` | `~/.agents/skills/<skill>/` |

- `.agents/skills/` is shared: GitHub CLI documents that Codex and several other agents read it.
- `--all` installs every skill in `skills/`, each once.
- `gh skill install` copies the whole skill folder, including `references/` and `agents/openai.yaml`, and adds source-tracking metadata to the `SKILL.md` frontmatter. `gh skill update` reads that metadata.
- Without a version, `gh skill` installs from the latest tagged release of the repository, or from the default branch when there is no release. To pin a version, use `reviewing-website-seo@<tag>` or `--pin <tag>`.

Check the install:

- `gh skill list --json skillName,path,sourceURL,version,pinned` lists installed skills and where they are.
- **Claude Code:** start a new session, run `/context` and look under **Skills** for `reviewing-website-seo` (Project or User), or type `/reviewing-website-seo`.
- **Codex:** start a new session and run `/skills`, or type `$reviewing-website-seo`.

### All skills as a plugin

The repository is one plugin, `andy-agent-skills`, in a marketplace named `andy-agent-lab`. The plugin contains every skill in `skills/`. It installs no rules, hooks or MCP servers.

**Claude Code:**

```sh
claude plugin marketplace add Tamarper63/andy-agent-skills
claude plugin install andy-agent-skills@andy-agent-lab --scope user
```

- `--scope user` (the default) makes it available in all your projects. `--scope project` enables it in the project's `.claude/settings.json`, which you can commit, and `--scope local` in `.claude/settings.local.json`, for you in this project only.
- In a session, the same steps are `/plugin marketplace add Tamarper63/andy-agent-skills` and `/plugin install andy-agent-skills@andy-agent-lab`.
- The skills are named `andy-agent-skills:<skill>`, for example `/andy-agent-skills:reviewing-website-seo`.
- Check: `claude plugin list --json` shows `andy-agent-skills@andy-agent-lab` with its version. `claude plugin details andy-agent-skills` lists its 15 skills. In a new session, `/context` lists them under **Skills** as Plugin (andy-agent-skills).

**Codex:**

```sh
codex plugin marketplace add Tamarper63/andy-agent-skills
codex plugin add andy-agent-skills@andy-agent-lab
```

- Codex copies the plugin into `~/.codex/plugins/cache/andy-agent-lab/andy-agent-skills/<version>/` (under `$CODEX_HOME` when it is set) and enables it in `config.toml`.
- The skills are listed as `andy-agent-skills:<skill>`. Name one with `$andy-agent-skills:reviewing-website-seo`, or select it from `/skills`.
- Check: `codex plugin list --json` shows the plugin as installed and enabled, with its version.

Both hosts read the plugin from the repository root. Claude Code reads `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. Codex reads `plugin.json` (the [Agent Plugins](https://agent-plugins.org/specification) manifest) and `.agents/plugins/marketplace.json`. Both discover skills in `skills/`.

### Manual copy

Copy the whole skill folder, not only `SKILL.md`: some skills read files from `references/`. Use the destinations in the table under [One skill](#one-skill-with-gh-skill). A copied skill has no tracking metadata, so `gh skill update` cannot update it until you reinstall it with `gh skill install`.

```sh
mkdir -p .claude/skills
cp -R /path/to/andy-agent-skills/skills/reviewing-website-seo .claude/skills/
```

### How the hosts use installed skills

- **Claude Code:** by default, both you and Claude can invoke a skill. The frontmatter fields `disable-model-invocation` and `user-invocable` restrict this; no skill here sets either field.
- **Codex:** you can name a skill explicitly, or Codex can choose one when the task matches its description. `policy.allow_implicit_invocation: false` in `agents/openai.yaml` turns implicit selection off; no skill here sets it.
- **Supporting files:** both hosts load a skill's full instructions only when the skill is used. Files under `references/` are linked from `SKILL.md` and read when the instructions call for them.
- **`agents/openai.yaml`:** optional Codex interface metadata (display name, short description, default prompt). The Claude Code documentation does not mention it.

## Rules

Each rule's entry in [`rules/README.md`](../rules/README.md) has an **Install** link to its commands in [Rule install commands](rule-install-commands.md). There is one command per host and destination:

| Host | Destination | Run in | Loaded |
|---|---|---|---|
| Claude Code | `.claude/rules/<rule>.md` (recommended) | Project root | In this project, at session start |
| Claude Code | `~/.claude/rules/<rule>.md` | Any folder | In all your projects, at session start |
| Claude Code | Marked block at the end of `./CLAUDE.md` | Project root | In this project, at session start |
| Claude Code | Marked block at the end of `~/.claude/CLAUDE.md` | Any folder | In all your projects, at session start |
| Codex | Marked block at the end of `AGENTS.md`, or of `AGENTS.override.md` when it is not empty | Project root | In this project, at session start |
| Codex | Marked block at the end of `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), or of the non-empty `AGENTS.override.md` there | Any folder | In all your projects, at session start |

The commands download the rule into a temporary file first. They never replace an existing rule file, never add a second block, and change nothing when the download fails. [Rule install commands](rule-install-commands.md) lists every message they print.

### Worked example: Preserve Task Scope

1. **Find the rule.** In [`rules/README.md`](../rules/README.md#preserve-task-scope), the entry *Preserve Task Scope* has the link **Install: commands for Claude Code and Codex**.
2. **Pick the command.** The link opens [its section](rule-install-commands.md#preserve-task-scope). For Claude Code in one project, copy **Claude Code, this project, rule file**.
3. **Run it** in the project's root folder. It prints `Installed: .claude/rules/preserve-task-scope.md`. Running it again prints `Already installed: .claude/rules/preserve-task-scope.md` and changes nothing.
4. **Start a new session.** Rules without `paths` frontmatter, which includes every rule here, load when a session starts.
5. **Check.** In Claude Code, run `/context`: **Memory Files** lists `.claude/rules/preserve-task-scope.md` as Project. For Codex, the rule text appears in `AGENTS.md` (or `AGENTS.override.md`) between `<!-- BEGIN library instruction: preserve-task-scope -->` and `<!-- END library instruction: preserve-task-scope -->`. In Codex CLI 0.171.0, `codex debug prompt-input` prints what Codex sends to the model, including that text.

### Claude Code and AGENTS.md

Claude Code reads `AGENTS.md` only when the folder and its parents have no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md`. Observed in Claude Code 2.1.334, in a project with `AGENTS.md` and no `CLAUDE.md`:

| Install | Loaded at session start |
|---|---|
| Rule file in `.claude/rules/` | `AGENTS.md` and the rule |
| `CLAUDE.md` block, starting with `@AGENTS.md` (what the project `CLAUDE.md` command creates) | `CLAUDE.md`, and `AGENTS.md` through the import |
| `CLAUDE.md` block without `@AGENTS.md` | `CLAUDE.md` only: `AGENTS.md` is no longer read |

- **For a project that both hosts use,** prefer the rule file: it does not change whether `AGENTS.md` is read.
- **The project `CLAUDE.md` command** creates `CLAUDE.md` starting with `@AGENTS.md` when the folder has an `AGENTS.md` and no `.claude/CLAUDE.md` or `CLAUDE.local.md`. It prints a line saying so. It does not check parent folders.
- **Add `@AGENTS.md` yourself** to an existing `CLAUDE.md` when `AGENTS.md` holds instructions both hosts should follow. Leave it out when `AGENTS.md` is meant for Codex only.

### Update or remove a rule

Running an install command again never changes an installed rule: it prints `Already installed`, or `Kept your version` for a rule file you edited.

- **See what changed:** `curl -fsSL https://raw.githubusercontent.com/Tamarper63/andy-agent-skills/main/rules/preserve-task-scope.md | diff .claude/rules/preserve-task-scope.md -`
- **Rule file:** to take the new version, delete or rename your file, then run the install command again. To keep your edits, merge the changes into your file by hand.
- **Marked block:** delete the lines from `<!-- BEGIN library instruction: <rule> -->` to `<!-- END library instruction: <rule> -->`, then run the install command again. The command appends the new version at the end of the file.
- **Remove:** delete the rule file, or the block with its two markers.

The markers are the ones the Andy Agent Lab website uses, so these commands recognize rules installed from the website, and the reverse.

### Install a rule manually

- **Claude Code rules directory:** copy the file into `.claude/rules/` (project) or `~/.claude/rules/` (all projects). All `.md` files there are discovered recursively. User-level rules load before project rules, and neither set overrides the other.
- **Claude Code `CLAUDE.md`:** paste the text into `./CLAUDE.md`, `./.claude/CLAUDE.md` or `~/.claude/CLAUDE.md`. Or import the file with `@path/to/rule.md`: relative paths resolve from the importing file, and imports from outside the working directory ask for approval the first time. A plain Markdown link is not documented as loading the linked file; only `@` imports are.
- **Codex:** append the text to `AGENTS.md` in the project, or to `~/.codex/AGENTS.md` (`$CODEX_HOME/AGENTS.md` when it is set). A non-empty `AGENTS.override.md` at the same level is read instead of `AGENTS.md`. Codex stops adding instruction files once their combined size reaches `project_doc_max_bytes`, 32 KiB by default.
- **Other assistants:** paste the rule text into the custom-instruction or project-instruction field, or at the start of a conversation.

## Profiles

A profile lists rules that are installed together. Run the install command for each rule it lists, to the same destination, in the stated order. See [Profiles](../profiles/README.md).

## Prompt templates

Prompt templates are not installed. Copy the **Prompt** block from a template, replace its placeholder blocks with your material, and send it. See [Prompt Templates](../prompt-templates/README.md).

## Updates

Skills, the plugin and rules update separately.

### Skills installed with gh skill

- `gh skill update --dry-run` reports which installed skills have a newer version, without changing files.
- `gh skill update reviewing-website-seo` updates one skill; `gh skill update --all` updates all without prompting.
- Pinned skills are skipped until you run `gh skill update --unpin`.
- An update downloads the skill again. Keep your own changes outside the installed skill's files: `--force` explicitly overwrites locally modified files.
- Which version you get: while the repository has no release, installs and updates follow the default branch. After the first release, they follow the latest release.

### The plugin

The plugin's version is the `version` in its manifests. A host offers an update only when that version changes.

**Claude Code:**

```sh
claude plugin marketplace update andy-agent-lab
claude plugin update andy-agent-skills@andy-agent-lab
```

The second command prints `updated from <old> to <new>`. The new version loads in the next session, or after `/reload-plugins`. Check with `claude plugin list --json`.

**Codex:**

```sh
codex plugin marketplace upgrade andy-agent-lab
codex plugin add andy-agent-skills@andy-agent-lab
```

`codex plugin marketplace upgrade` refreshes a marketplace added from GitHub. `codex plugin add` then installs the version the marketplace now offers. Check with `codex plugin list --json`, and start a new session.

### Rules

See [Update or remove a rule](#update-or-remove-a-rule).

### Release notifications

To be notified of new versions, open the [repository](https://github.com/Tamarper63/andy-agent-skills) on GitHub and select **Watch › Custom**, then check **Releases**. GitHub notifies watchers when a release is published.

## For maintainers: publishing a version

1. Set the same `version` in `plugin.json` and `.claude-plugin/plugin.json`. Codex reads the first and Claude Code the second, and CI fails when they differ. Do not set `version` in either marketplace file.
2. Record the changes in `CHANGELOG.md`.
3. If rules were added or renamed, run `python scripts/build_rule_install_commands.py`, and add each new rule to `rules/README.md`.
4. Merge to `main`, then publish a GitHub Release with tag `v<version>`. Publishing the release sends the notifications above. It also becomes the version `gh skill` installs by default.

Rule install commands download from `main`, so a rule change reaches new installs once it is merged, without a release.

## Sources

Read on 2026-12-02:

- Agent Skills specification: https://agentskills.io/specification
- Agent Plugins specification 1.0.0: https://agent-plugins.org/specification
- GitHub CLI: https://cli.github.com/manual/gh_skill_install, https://cli.github.com/manual/gh_skill_update
- GitHub Docs, releases and notifications: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases, https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications
- Claude Code: https://code.claude.com/docs/en/skills, https://code.claude.com/docs/en/memory, https://code.claude.com/docs/en/plugin-marketplaces, https://code.claude.com/docs/en/plugins-reference
- Codex: https://developers.openai.com/codex/skills/ (redirects to https://learn.chatgpt.com/docs/build-skills), https://developers.openai.com/codex/guides/agents-md (redirects to https://learn.chatgpt.com/docs/agent-configuration/agents-md), https://developers.openai.com/codex/plugins/build

Behavior marked "observed" was checked with the tool versions under [Requirements](#requirements).
