# Installation

How to install, check and update the content of this repository in Claude Code and Codex.

| Content | Install with | Section |
|---|---|---|
| One skill | `gh skill install` | [One skill](#one-skill-with-gh-skill) |
| All skills | The `andy-agent-skills` plugin, from the `andy-agent-lab` marketplace | [All skills as a plugin](#all-skills-as-a-plugin) |
| One skill, as a file | A ZIP archive from GitHub Releases, for manual installation or upload to Claude.ai | [One skill as a ZIP archive](#one-skill-as-a-zip-archive) |
| One rule | A terminal command that downloads only that rule | [Rules](#rules) |
| A profile | A terminal command that downloads the profile's one file, with all its rules | [Profiles](#profiles) |
| A prompt template | Nothing to install: copy and fill it in | [Prompt templates](#prompt-templates) |

## Requirements

| Tool | Needed for | Version this repository was tested with |
|---|---|---|
| [GitHub CLI](https://cli.github.com/) (`gh`) | One skill, with `gh skill` (a preview command) | 2.101.0 |
| [Claude Code](https://code.claude.com/docs/en/skills) | Claude Code skills, plugin and rules | 2.1.334 (strict plugin validation) and 2.1.348 (plugin install, hooks) |
| [Codex CLI](https://developers.openai.com/codex/skills/) | Codex skills, plugin and rules | 0.171.0 |
| A POSIX shell with `curl` (macOS, Linux or WSL) | Rule install commands | `sh`, `bash` and `zsh` on macOS |
| Python 3.9 or later (`python3` on PATH) | The scripts bundled in skills and the optional completion gate; standard library only. Reading TOML files (`pyproject.toml`, `poetry.lock`, `uv.lock`) in `detect_versions.py` needs 3.11; on 3.9 they are listed as not read | 3.9.6 (the macOS system `python3`) and 3.14.7 |

## Skills

A skill can be installed on its own or as part of the plugin. Install each skill only one way: see [Install and invoke](../skills/README.md#install-and-invoke) for the names each way gives and why a double install shows the skill twice.

### One skill with gh skill

`gh skill` is a preview command of GitHub CLI: GitHub documents it as "in preview and subject to change without notice". Run project-scope commands inside the project's Git repository: at project scope, `gh skill` installs relative to the repository root. User scope installs into your home directory and works from any folder. Example with [Reviewing Website SEO](../skills/reviewing-website-seo/SKILL.md):

```sh
# Claude Code, this project: .claude/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent claude-code --scope project

# Claude Code, all your projects: ~/.claude/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent claude-code --scope user

# Codex, this project: .agents/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent codex --scope project

# Codex, all your projects: ~/.agents/skills/reviewing-website-seo/
gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent codex --scope user
```

`--agent claude-code` and `--agent codex` are the GitHub CLI identifiers for the two hosts. Without `--agent`, a non-interactive run installs for `github-copilot`, so always name the agent.

| Host | `--scope project` (default) | `--scope user` |
|---|---|---|
| Claude Code (`--agent claude-code`) | `.claude/skills/<skill>/` | `~/.claude/skills/<skill>/` |
| Codex (`--agent codex`) | `.agents/skills/<skill>/` | `~/.agents/skills/<skill>/` |

- `.agents/skills/` is shared: GitHub CLI documents that Codex and several other agents read it.
- `--all` installs every skill in `skills/`, each once, without asking which ones.
- `gh skill install` copies the whole skill folder, including `references/` and `agents/openai.yaml`, and adds source-tracking metadata to the `SKILL.md` frontmatter. `gh skill update` reads that metadata.
- Without a version, `gh skill` installs from the latest tagged release of the repository, or from the default branch when there is no release. It reads the repository's files at that tag; the ZIP archives attached to the release are not used.
- `--pin v0.2.0` installs that tag (or commit SHA) and marks the skill as pinned, so `gh skill update` skips it. GitHub CLI's help says that `reviewing-website-seo@v0.2.0` pins as well, but in GitHub CLI 2.101.0 it installs that tag without pinning: `gh skill list` shows `"pinned": false`, and `gh skill update` treats the skill as unpinned. Use `--pin` when the skill must stay at that version.
- If the skill is already installed, `--force` overwrites it without asking. GitHub CLI does not document what happens without `--force` in a non-interactive run.

A skill installed with `--scope project` (or extracted into `.claude/skills/` or `.agents/skills/`) is a new folder in your project. Until you commit it or add it to `.gitignore`, Git lists it as an uncommitted change, and skills that review "the current change", such as `reviewing-regression-risk`, count its files as part of that change.

Check the install:

- `gh skill list --json skillName,path,sourceURL,version,pinned` lists installed skills and where they are.
- **Claude Code:** start a new session and run `/skills`, which lists the loaded skills (bundled skills are left out), or type `/reviewing-website-seo`.
- **Codex:** start a new session and run `/skills`, or type `$reviewing-website-seo`.

### All skills as a plugin

The repository is one plugin, `andy-agent-skills`, in a marketplace named `andy-agent-lab`. The plugin contains every skill in `skills/` and the hooks of the optional [completion gate](#the-completion-gate). It installs no rules, no profiles and no MCP servers.

**Claude Code:**

```sh
claude plugin marketplace add Tamarper63/andy-agent-skills
claude plugin install andy-agent-skills@andy-agent-lab --scope user
```

- `--scope user` (the default) makes it available in all your projects. `--scope project` enables it in the project's `.claude/settings.json`, which you can commit, and `--scope local` in `.claude/settings.local.json`, for you in this project only.
- In a session, the same steps are `/plugin marketplace add Tamarper63/andy-agent-skills` and `/plugin install andy-agent-skills@andy-agent-lab`.
- In one step: `claude plugin install andy-agent-skills --marketplace Tamarper63/andy-agent-skills` adds the marketplace to your user settings if it is not there yet, then installs the plugin (the `--marketplace` option of Claude Code 2.1.348).
- The skills are named `andy-agent-skills:<skill>`, for example `/andy-agent-skills:reviewing-website-seo`.
- Check: `claude plugin list --json` shows `andy-agent-skills@andy-agent-lab` with its version and `"enabled": true`. `claude plugin details andy-agent-skills` shows its component inventory, which lists every skill in `skills/`. In a new session, `/skills` lists them as `andy-agent-skills:<skill>`.

**Codex:**

```sh
codex plugin marketplace add Tamarper63/andy-agent-skills
codex plugin add andy-agent-skills@andy-agent-lab
```

- OpenAI documents the install location as `~/.codex/plugins/cache/<marketplace>/<plugin>/<version>/`. Codex loads the plugin from that copy and enables it in `config.toml`.
- OpenAI documents that Codex uses the plugin name as the namespace of the plugin's components. It does not document how `/skills` shows plugin skills. Select a skill from `/skills`, or type `$` to mention one.
- Check: `codex plugin list --json` shows the plugin in `installed`, with `"installed": true`, `"enabled": true` and its version. Then start a new session and look for the skills in `/skills`.

Both marketplaces install the plugin from a release tag, `v<version>`, so changes that are not released are not installed. Before that tag exists, the install fails. In the plugin, Claude Code reads `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. Codex reads `plugin.json` (the [Agent Plugins](https://agent-plugins.org/specification) manifest) and `.agents/plugins/marketplace.json`. Both discover skills in `skills/`.

### The completion gate

The plugin registers three hooks in [`hooks/hooks.json`](../hooks/hooks.json): `UserPromptSubmit`, `PostToolUse` and `Stop`. They run `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/completion_gate.py"`. **The gate is off by default:** the hooks do nothing unless `ANDY_COMPLETION_GATE` is `on`, `1`, `true` or `yes` in the environment the host starts them from. When it is on, in a turn that used one of the plugin's skills, the `Stop` hook checks the final answer against that skill's answer contract. Five skills have one (`fact-checking-drafts`, `reviewing-code-security`, `running-engineering-quality-gate`, `assessing-change-test-adequacy` and `auditing-search-and-conversion-visibility`); for any other skill there is nothing to check, and the hook says the answer was NOT checked. If the answer fails, the hook returns a block decision, and the host makes the agent correct it. After two blocks in one turn, the turn ends with a message that the answer was not accepted. If the gate cannot check, it says the answer was NOT checked instead of blocking. What the gate checks and does not check: [Checks and Enforcement](enforcement.md#completion-gate-hook).

- **Turn it on:** start the host with `ANDY_COMPLETION_GATE=on` in its environment, for example `ANDY_COMPLETION_GATE=on claude`. The hooks can only see the environment the host was started with, so a change takes effect when you start the host again; a variable exported in your shell profile turns the gate on in every session. Whether a host passes the variable to plugin hooks in every setup is not verified.
- **Claude Code:** plugin hooks are active while the plugin is enabled. They do not run under `--bare`, or when managed settings set `allowManagedHooksOnly`. `/hooks` lists them.
- **Codex:** hooks that are not managed run only after you review and trust them. Run `/hooks` in a session and trust the plugin's three hooks. Installing the plugin does not trust them.
- **Turn it off:** start the host again with `ANDY_COMPLETION_GATE` unset or set to any other value (remove it from your shell profile if you set it there), or disable the plugin. The skills that have a CHECKS step still run it.
- **Standalone skills** (gh skill, manual copy, ZIP) have no hooks. A skill with an answer contract bundles the same `check_answer.py`, and the agent runs it in the skill's CHECKS step.

### Manual copy

Copy the whole skill folder, not only `SKILL.md`: some skills read files from `references/`. Use the destinations in the table under [One skill](#one-skill-with-gh-skill). The folder can come from a clone of the repository or from a [ZIP archive](#one-skill-as-a-zip-archive).

```sh
mkdir -p .claude/skills
cp -R /path/to/andy-agent-skills/skills/reviewing-website-seo .claude/skills/
```

A copied skill has no tracking metadata. An interactive `gh skill update` asks for its source repository and downloads it again with metadata; `gh skill update --all` and non-interactive runs skip it. See [Updates](#skills-installed-with-gh-skill).

### One skill as a ZIP archive

Each [GitHub Release](https://github.com/Tamarper63/andy-agent-skills/releases) has one archive per skill, named `<skill>.zip`, next to its [rules](#install-a-rule-manually), [prompt templates](#prompt-templates) and [profiles](#profiles). Each archive holds a single folder, `<skill>/`, with the skill's complete contents: `SKILL.md` and any `references/`, `agents/` or other supporting files. Single-file skills are packaged the same way.

| Download | URL |
|---|---|
| The latest release | `https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/<skill>.zip` |
| A specific release | `https://github.com/Tamarper63/andy-agent-skills/releases/download/<tag>/<skill>.zip` |

The latest URL follows the release that GitHub marks as **Latest**, so it can return a newer version tomorrow. A release URL always returns the same file. Both work only after a release with archives has been published, and a skill that a later release no longer contains has no file at the latest URL.

Install a downloaded skill in Claude Code or Codex by extracting its folder into a skills directory:

```sh
tmp=$(mktemp -d)
curl -fL -o "$tmp/reviewing-website-seo.zip" https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/reviewing-website-seo.zip
mkdir -p .claude/skills          # Codex: .agents/skills
unzip "$tmp/reviewing-website-seo.zip" -d .claude/skills/
rm -r "$tmp"
```

The archive is downloaded outside the project, so it does not become a file of your project.

**Claude.ai:** the archive already has the layout Claude.ai asks for, with the skill folder at the root of the ZIP. Skills need code execution to be turned on (Settings › Capabilities). Then open **Customize › Skills**, select **+**, **Create skill**, **Upload a skill**, and choose the archive. See [Using skills in Claude](https://support.claude.com/en/articles/12512180-using-skills-in-claude) for plan requirements. Claude's [custom skills guide](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) allows descriptions of up to 1,024 characters; every skill here stays within 200. Uploading these archives to Claude.ai has not been tested.

The **Source code (zip)** file that GitHub adds to every release is the whole repository, not a skill: do not upload it.

**Updating a downloaded skill:** download the newer archive, delete the installed skill folder, and extract the new one, so that files removed from the skill do not stay behind. In Claude.ai, delete the uploaded skill and upload the new archive. Nothing updates a downloaded skill automatically.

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
| Claude Code | `~/.claude/rules/<rule>.md` (`$CLAUDE_CONFIG_DIR/rules/` when it is set) | Any folder | In all your projects, at session start |
| Claude Code | Marked block at the end of `./CLAUDE.md` | Project root | In this project, at session start |
| Claude Code | Marked block at the end of `~/.claude/CLAUDE.md` (`$CLAUDE_CONFIG_DIR/CLAUDE.md` when it is set) | Any folder | In all your projects, at session start |
| Codex | Marked block at the end of `AGENTS.md`, or of `AGENTS.override.md` when it is not empty | Project root | In this project, at session start |
| Codex | Marked block at the end of `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), or of the non-empty `AGENTS.override.md` there | Any folder | In all your projects, at session start |

The commands download the rule from the latest release into a temporary file first. They never replace an existing rule file, never add a second block, and change nothing when the download fails. [Rule install commands](rule-install-commands.md) lists every message they print.

### Worked example: Preserve Task Scope

1. **Find the rule.** In [`rules/README.md`](../rules/README.md#preserve-task-scope), the entry *Preserve Task Scope* has an **Install** link.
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

Running an install command again never changes an installed rule, and tells you whether it is the latest release's text: `Already installed` when it is, `Kept your version` when it differs, because you edited it or it came from an older release. The rule-file commands compare the whole file; the `CLAUDE.md` and `AGENTS.md` commands compare the text between the rule's markers, line endings (CRLF or LF) aside. To check for updates, run the command again. A `CLAUDE.md` or `AGENTS.md` that holds the rule's BEGIN line without its END line gives `Incomplete install` and exit 1, and is left unchanged: remove the partial block, then run the command again.

- **See what changed,** rule file: `curl -fsSL https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/preserve-task-scope.md | diff .claude/rules/preserve-task-scope.md -`
- **See what changed,** marked block (here in `AGENTS.md`):

  ```sh
  curl -fsSL https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/preserve-task-scope.md > /tmp/preserve-task-scope.md
  sed -n '/<!-- BEGIN library instruction: preserve-task-scope -->/,/<!-- END library instruction: preserve-task-scope -->/p' AGENTS.md | sed '1d;$d' | diff - /tmp/preserve-task-scope.md
  ```
- **Rule file:** to take the new version, delete your file or move it out of `.claude/rules/` (every `.md` file there loads, whatever its name), then run the install command again. To keep your edits, merge the changes into your file by hand.
- **Marked block:** delete the lines from `<!-- BEGIN library instruction: <rule> -->` to `<!-- END library instruction: <rule> -->`, then run the install command again. The command appends the new version at the end of the file.
- **Remove:** delete the rule file, or the block with its two markers.

The markers are the ones the Andy Agent Lab website uses, so these commands recognize rules installed from the website, and the reverse.

### Install a rule manually

Each release has every rule as `<rule>.md`: `https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/<rule>.md`, or `https://github.com/Tamarper63/andy-agent-skills/releases/download/<tag>/<rule>.md` for a specific release.

- **Claude Code rules directory:** copy the file into `.claude/rules/` (project) or `~/.claude/rules/` (all projects; `$CLAUDE_CONFIG_DIR/rules/` when it is set). All `.md` files there are discovered recursively. User-level rules load before project rules, and neither set overrides the other.
- **Claude Code `CLAUDE.md`:** paste the text into `./CLAUDE.md`, `./.claude/CLAUDE.md` or `~/.claude/CLAUDE.md`. Or import the file with `@path/to/rule.md`: relative paths resolve from the importing file, and imports from outside the working directory ask for approval the first time. A plain Markdown link is not documented as loading the linked file; only `@` imports are.
- **Codex:** append the text to `AGENTS.md` in the project, or to `~/.codex/AGENTS.md` (`$CODEX_HOME/AGENTS.md` when it is set). A non-empty `AGENTS.override.md` at the same level is read instead of `AGENTS.md`. Codex stops adding instruction files once their combined size reaches `project_doc_max_bytes`, 32 KiB by default.
- **Other assistants:** paste the rule text into the custom-instruction or project-instruction field, or at the start of a conversation.

## Profiles

A profile is a set of rules that are installed together, in a stated order. Each release has every profile that can be applied alone as one file, `<profile>.profile.md`: its rules in load order, each between its own rule markers. One command installs it, for each host and destination the [Rules](#rules) table lists; the commands are under [Install commands › Profiles](rule-install-commands.md#profiles), and each profile page links to its own under **Install** ([Install a profile](../profiles/README.md#install-a-profile)).

- **Where it goes:** a rule-file command writes `.claude/rules/<profile>.profile.md` (or the same name in `~/.claude/rules/`), one file, so the rules keep their order. The `CLAUDE.md` and `AGENTS.md` commands append the profile between `<!-- BEGIN library profile: <profile> -->` and `<!-- END library profile: <profile> -->`. The commands treat your files as the rule commands do: they never replace an existing file, never add a second block of the same profile, and change nothing when the download fails.
- **One profile per destination.** Nothing checks what else is installed there. A second profile adds its whole text, also the rules the two share, and a rule installed on its own before the profile is then in the file twice. Exactly one evidence policy may be active, artifacts only or authoritative sources ([One evidence policy at a time](../profiles/README.md#choosing-a-profile)).
- **Check:** in Claude Code, `/context` lists `.claude/rules/<profile>.profile.md` under **Memory Files**, or the `CLAUDE.md` that holds it. In Codex, `codex debug prompt-input` prints the profile's text.
- **Update or remove:** as for a rule ([Update or remove a rule](#update-or-remove-a-rule)), with `<profile>.profile.md` as the file name and the profile's markers.
- **By hand or in chat:** download `https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/<profile>.profile.md`, then copy it into `.claude/rules/`, append it to `CLAUDE.md` or `AGENTS.md`, or paste its text into an assistant's instructions.

A profile changes no host settings. An Andy profile is not a Codex profile: a Codex profile (`codex --profile <name>`) layers configuration settings, such as the model or approvals, over `config.toml`.

## Prompt templates

Prompt templates are not installed. Copy the **Prompt** block from a template, replace its placeholder blocks with your material, and send it. Each release also has the text of every **Prompt** block as `<template>.prompt.md`: `https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/<template>.prompt.md`. See [Prompt Templates](../prompt-templates/README.md).

## Updates

Skills, the plugin and rules update separately. Publishing a release makes a new version available; it does not change any existing installation. Each installation is updated only when its update step runs.

| Installed with | Check for updates | Apply updates | Automatic |
|---|---|---|---|
| `gh skill` | `gh skill update <skill> --dry-run` | `gh skill update <skill>` | No |
| Plugin, Claude Code | `claude plugin marketplace update andy-agent-lab` refreshes the listing | `claude plugin update andy-agent-skills@andy-agent-lab` | Off by default for this marketplace; can be turned on |
| Plugin, Codex | `codex plugin marketplace upgrade andy-agent-lab` refreshes the marketplace | `codex plugin remove`, then `codex plugin add` (see [Codex](#codex-plugin-updates)) | Not documented |
| ZIP archive or manual copy | Compare with the [latest release](https://github.com/Tamarper63/andy-agent-skills/releases/latest) | Replace the folder ([details](#one-skill-as-a-zip-archive)) | No |
| Rules and profiles | Run the install command again: `Already installed` or `Kept your version` ([details](#update-or-remove-a-rule)) | Delete the installed file or block, then run the install command again | No |

### Skills installed with gh skill

`gh skill update` scans every host it knows (Claude Code, Codex, GitHub Copilot and others) in both project and user scope, so it sees skills from every repository you installed from, not only this one. Project scope is the Git repository you run it in.

| Command | Checks | Changes files | Asks first |
|---|---|---|---|
| `gh skill update --dry-run` | Every installed skill | No | — |
| `gh skill update reviewing-website-seo --dry-run` | That skill only | No | — |
| `gh skill update reviewing-website-seo` | That skill only (several names are allowed) | Yes, if an update exists | Yes, in an interactive terminal |
| `gh skill update` | Every installed skill | Yes, after confirmation | Yes, in an interactive terminal; it also asks for the source repository of skills without tracking metadata |
| `gh skill update reviewing-website-seo --unpin` | That skill, even if pinned | Yes: clears the pin and updates in the same run | Yes, in an interactive terminal |
| `gh skill update --all` | Every installed skill, **from any repository** | Yes | **No**: it updates every eligible skill without asking |

- Prefer naming the skill. `--all` also updates skills installed from other repositories, in every host and both scopes, without confirmation. Pinned skills stay pinned under `--all`.
- `update` accepts `--all`, `--dir`, `--dry-run`, `--force` and `--unpin`. It has no `--agent` or `--scope` flag; those belong to `install` and `list`.
- `--dir <folder>` makes `update` and `list` scan that folder, such as `.claude/skills`. GitHub CLI does not document whether `update --dir` then skips the other host folders, so do not rely on it to protect other installations: name the skill as well.
- GitHub CLI does not document what `update` does without `--all` in a non-interactive run, such as a script.
- `gh skill list` lists installed skills. `--json skillName,path,scope,version,pinned,sourceURL` adds details, and `--agent`, `--scope` and `--dir` filter the list.
- An update is detected by comparing the installed skill's recorded tree SHA with the source repository. A skill is updated only from the repository it was installed from. GitHub CLI does not document which revision of the repository an update compares against: the latest release or the default branch.
- Pinned skills, installed with `--pin`, are skipped with a notice. In GitHub CLI 2.101.0, a skill installed with `@<tag>` is not pinned (see [One skill with gh skill](#one-skill-with-gh-skill)). GitHub CLI documents that `--unpin` clears the pin and includes the skill in the same update. In GitHub CLI 2.101.0, when the source had no newer content for the skill, `--unpin` printed `All skills are up to date.` and the skill stayed pinned.
- An update downloads the skill again. `--force` downloads it even when it is current, overwriting locally modified files but leaving extra files you added. Keep your own changes outside the installed skill's files.
- Skills without tracking metadata, such as a manual copy or an extracted ZIP archive: an interactive run asks for the source repository and reinstalls them with metadata; `--all` and non-interactive runs skip them.

### The plugin

The plugin's version is the `version` in its manifests. Claude Code installs a plugin into a cache folder per version and keeps users on that copy until the version string changes: new commits with the same version are not delivered. Codex also requires a `version` in its plugin format; its documentation does not say how the version affects updates. Each release raises the plugin version (see [Three version numbers](#three-version-numbers)).

**Claude Code** (documented by Anthropic):

```sh
claude plugin marketplace update andy-agent-lab
claude plugin update andy-agent-skills@andy-agent-lab
```

- `claude plugin marketplace update` refreshes the marketplace listing only; installed plugins stay at their version.
- `claude plugin update` installs the plugin's newer version. When there is none, it reports that the plugin is already at the latest version. The new version loads in the next session, or after `/reload-plugins`.
- Check the installed version with `claude plugin list` (or `--json`).
- There is no command that updates every plugin at once.
- Automatic updates are off by default for third-party marketplaces such as `andy-agent-lab`. To turn them on, run `/plugin`, open the **Marketplaces** tab, select `andy-agent-lab` and turn auto-update on.

#### Codex plugin updates

`codex plugin marketplace upgrade andy-agent-lab` refreshes Codex's copy of the marketplace: its help says "Refresh configured Git marketplace snapshots". OpenAI's guide adds that during a marketplace refresh, Codex "can install or refresh files for configured plugins". Neither source says that an installed plugin moves to the new version.

The update that uses only documented commands removes the plugin and installs it again from the refreshed marketplace. `codex plugin remove` uninstalls a plugin and removes its local cache; `codex plugin add` installs the plugin the marketplace offers:

```sh
codex plugin marketplace upgrade andy-agent-lab
codex plugin list --json                                 # note the installed version
codex plugin remove andy-agent-skills@andy-agent-lab
codex plugin add andy-agent-skills@andy-agent-lab
codex plugin list --json                                 # the version must now be the new one
```

Then start a new session.

- Whether running `codex plugin add` again for an installed plugin, without `remove`, installs the newer version is **not documented**. Observed with Codex CLI 0.171.0, from 0.3.0 to 0.4.0 with a marketplace in a local folder: a second `codex plugin add` installed 0.4.0, and the 0.3.0 cache folder was removed. Because the behavior is not documented, `remove` then `add` remains the procedure here. Step 11 of the [maintainer checklist](#maintainer-verification-checklist) records the observed behavior.
- OpenAI's documentation does not describe automatic plugin updates.

### Release notifications

To be notified of new versions, open the [repository](https://github.com/Tamarper63/andy-agent-skills) on GitHub and select **Watch › Custom**, then check **Releases**. GitHub notifies watchers when a release is published. The notification says that a version exists; it does not update anything. Apply the update for the installation method you use, as described above.

## For maintainers: publishing a version

Pushing a tag `vMAJOR.MINOR.PATCH` publishes a release. The [release workflow](../.github/workflows/release-skills.yml) runs on that tag only, never on branch pushes or pull requests, and needs no further approval.

### Three version numbers

| Version | Where | Used by |
|---|---|---|
| Repository release | The tag, such as `v0.2.0` | `gh skill install` without a version installs from the latest release tag; the release files are attached to that release |
| Plugin | `version` in `plugin.json` and `.claude-plugin/plugin.json` | Claude Code and Codex plugin installs, from the tag `v<version>` that `ref` names in both marketplace files. Claude Code delivers an update only when this string changes |
| Skill | `metadata.version` in each `SKILL.md` | Describes that skill's own revisions. `gh skill` detects updates by content, not by this field |

**Release version policy.** None of the platforms requires the release tag and the plugin version to be equal; this repository does, so that a release always delivers a new plugin version. A release tag `vX.Y.Z` is accepted only when:

- `plugin.json` and `.claude-plugin/plugin.json` both have a `version` in `MAJOR.MINOR.PATCH` form;
- the two versions are equal;
- they equal the tag without its `v`.

The release workflow checks this before it creates or changes a draft or uploads anything, and stops otherwise. Ordinary pushes and pull requests check only that the two manifests agree and that `ref` in both marketplace files is `v` and that version. Skill versions are independent: change a skill's `metadata.version` when that skill changes, whatever the release version.

### Procedure

1. Confirm that `main` contains the intended content and that the [validation workflow](../.github/workflows/validate-skills.yml) passed on it.
2. Choose the release version `X.Y.Z` (higher than the last release, following [Semantic Versioning](https://semver.org/)) and set it as `version` in both `plugin.json` and `.claude-plugin/plugin.json`. Set `ref` to `vX.Y.Z` in `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json`, and do not set `version` there. Change a skill's `metadata.version` only when that skill changed. Check the policy before tagging; the command prints the problem and exits with status 1 if the tag would be refused:

   ```sh
   python scripts/publish_release.py check-tag vX.Y.Z
   ```
3. In `CHANGELOG.md`, move the entries under `Unreleased` to a new `## [X.Y.Z] - YYYY-MM-DD` heading with the release date, and update the comparison links at the end of the file. If rules were added or renamed, run `python scripts/build_rule_install_commands.py` and add each new rule to `rules/README.md`.
4. Build and check the release files locally, from a checkout of that commit:

   ```sh
   python scripts/package_skills.py build --output dist/release
   git ls-files -z -- skills rules prompt-templates profiles > dist/source-files
   python scripts/package_skills.py verify --output dist/release --expected-files dist/source-files
   python -m unittest discover -s tests
   ```

   `dist/` is ignored by Git. `build` writes `.package-skills.json` next to the release files, recording each one and its SHA-256. It replaces an existing output folder only when the folder is empty or holds nothing but those recorded, unchanged files. Otherwise it stops and names the files it will not delete. It replaces the files only after every one has been built and verified, and restores the previous folder if the replacement fails.
5. Merge to `main`, then tag the merged commit and push the tag:

   ```sh
   git tag -a v0.2.0 -m "v0.2.0"
   git push origin v0.2.0
   ```

   Tag right after merging: the marketplace files on `main` name the new tag, so new plugin installs fail until it exists. Push one release tag at a time: GitHub creates no workflow events when more than three tags are pushed at once.
6. Follow the **Release skills** run in the repository's **Actions** tab. Its jobs run in order:
   - **validate** runs the validation workflow at the tagged commit.
   - **package** applies the release version policy, builds one file per skill, rule, prompt template and profile and compares them with the files Git tracks at the tag.
   - **publish** applies the version policy again, confirms that the tag still points to the validated commit, creates a draft release with generated notes, uploads the files, downloads them again and compares their SHA-256 with the built files, and publishes the release. It is marked **Latest** only when its version is higher than every published release, so a delayed run for an older version cannot replace a newer Latest release. Publish jobs for different tags run one at a time.
7. Verify the result:

   ```sh
   gh release view v0.2.0 --json tagName,isDraft,isImmutable,assets --jq '{tagName, isDraft, isImmutable, assets: [.assets[].name]}'
   curl -fsSL -o /dev/null -w '%{http_code} %{url_effective}\n' https://github.com/Tamarper63/andy-agent-skills/releases/download/v0.2.0/reviewing-website-seo.zip
   curl -fsSL -o /dev/null -w '%{http_code} %{url_effective}\n' https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/reviewing-website-seo.zip
   curl -fsSL -o /dev/null -w '%{http_code} %{url_effective}\n' https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/preserve-task-scope.md
   curl -fsSL -o /dev/null -w '%{http_code} %{url_effective}\n' https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/compare-documents.prompt.md
   curl -fsSL -o /dev/null -w '%{http_code} %{url_effective}\n' https://github.com/Tamarper63/andy-agent-skills/releases/latest/download/engineering.profile.md
   ```

   The release must not be a draft and must have exactly one `<skill>.zip` for each folder in `skills/`, one `<rule>.md` for each rule, one `<template>.prompt.md` for each prompt template and one `<profile>.profile.md` for each profile that can be applied alone. Then check installation and updates with the [maintainer verification checklist](#maintainer-verification-checklist).

### When a release run fails

Nothing is published until every check passes, and a published release is never changed by the workflow. The plugin is the exception: hosts install it from the tag, not from the release, so a pushed tag is installable even when its release run fails. Delete the tag when its content must not be installed.

| Failure | What to do |
|---|---|
| `validate` or `package` failed | Nothing was created on GitHub. Fix the problem on `main`, then release it under a new tag. A tag that has no published release can also be deleted and pushed again at a corrected commit. |
| The tag is not `vMAJOR.MINOR.PATCH`, or does not match the plugin versions | The run stops in `package`, before anything is created on GitHub. The log names the file and version at fault. Delete the tag, set both plugin versions to the tag's version on `main` if they were wrong, and tag that commit. |
| `publish` failed before publishing | The draft stays unpublished. Read the run log: it lists each missing, differing, unexpected or incomplete asset. Delete those assets, or the whole draft, in the release page, then use **Re-run jobs**. A re-run reuses the draft, keeps its notes and title, and uploads only what is missing. |
| More than one release for the tag | Delete the extra drafts, keeping at most one, then re-run. |
| The draft changed on GitHub during the run (it became a pre-release, its tag changed, it was published or deleted) | The workflow reads the release again after the uploads and just before publishing, and stops without publishing if it is no longer a stable draft for the tag. If someone published it, re-run the workflow: the re-run checks the published release and changes nothing. Otherwise delete the draft and re-run. GitHub has no conditional publish, so a change in the moment between the last read and publication is reported by the check after publication instead. |
| The tag was moved after the run started | The run stops without publishing. Restore the tag to the validated commit, or delete the draft and release under a new tag. |
| The release is already published | A re-run succeeds only if the release is a stable release with assets identical to the build, and the expected release is Latest; it changes nothing. Otherwise it stops: publish a new version instead, or set the Latest release in the web interface if the log asks for it. |

### Repository settings

These are configured in the GitHub repository settings, not in this repository's files:

- **Immutable releases** (Settings › General › Releases › Enable release immutability): after publication, assets cannot be changed and the tag cannot be moved or deleted. The workflow already attaches every asset to a draft before publishing, as GitHub recommends for immutable releases. It applies to releases published after the setting is turned on.
- **A tag ruleset for `v*`** that restricts creation, updates and deletion to maintainers, so that only they can start a release and published tags cannot be moved.
- **Actions › General › Workflow permissions:** read-only by default. The release workflow requests `contents: write` only for its publish job.

### Pinning the workflow actions

GitHub recommends referencing actions by full commit SHA, because a tag such as `v7` can be moved. Both workflows still use major-version tags (`actions/checkout@v7`, `actions/setup-python@v7`, `actions/setup-node@v7`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`). Each SHA has to be resolved from the action's repository and checked before use:

```sh
# Find the newest release tag of the major version in use, then the commit it points to
git ls-remote --tags https://github.com/actions/checkout 'refs/tags/v7*'
# For an annotated tag, use the commit on the line ending in ^{}
```

Then replace the reference, keeping the version as a comment, for example `uses: actions/checkout@<40-character SHA> # v7.x.y`. Check that the same SHA appears on the release's page under `https://github.com/actions/checkout/releases` before committing. Repeat for each action, and run the validation workflow on a pull request before tagging a release.

### Maintainer verification checklist

These checks need GitHub access, published releases and installed hosts, so neither the workflows nor the repository tests can run them. Steps 1 to 8 need one release. Steps 9 to 11 need two: a release A, and a later release B in which one skill changed (here `reviewing-website-seo`; use any skill that changed, ideally including a file under `references/`). The release version policy gives B a higher plugin version than A, which Claude Code needs to see a plugin update.

#### Isolation

Run every check in throwaway Git repositories, with Claude Code and Codex pointed at temporary state. A variable set in front of a single command applies to that command only, so start one subshell with the variables exported and run all the steps in it:

```sh
ISO=$(mktemp -d)
mkdir -p "$ISO/claude" "$ISO/codex"
(
  export ISO
  export CLAUDE_CONFIG_DIR="$ISO/claude"                    # Claude Code settings, plugins and ~/.claude.json
  export CLAUDE_CODE_PLUGIN_CACHE_DIR="$ISO/claude/plugins" # Claude Code plugins root, set explicitly as well
  export CODEX_HOME="$ISO/codex"                            # Codex config, auth and sessions; must exist
  cd "$ISO"
  exec "$SHELL"                                             # an interactive shell with these variables
)
rm -rf "$ISO"                                               # afterwards: remove everything the checks created
```

Each step that installs something creates its own repository with `mkdir "$ISO/<name>" && cd "$ISO/<name>" && git init -q`, so `--scope project` writes only there.

What this isolates, and what it does not:

- Inside that shell, `echo $CLAUDE_CONFIG_DIR $CODEX_HOME` must print the temporary folders.
- Claude Code documents that `CLAUDE_CONFIG_DIR` moves every `~/.claude` path, including settings and plugins, and `~/.claude.json`. Its plugins root is `~/.claude/plugins` unless `CLAUDE_CODE_PLUGIN_CACHE_DIR` is set; even then, `synced/` and `.trash/` stay under `~/.claude/plugins`.
- OpenAI documents `CODEX_HOME` as the location of Codex's local state. It documents the plugin cache only as `~/.codex/plugins/cache/...` and does not say whether `CODEX_HOME` moves it. Observed with Codex CLI 0.171.0: with `CODEX_HOME` set, `codex plugin add` installed into `$CODEX_HOME/plugins/cache/<marketplace>/<plugin>/<version>/`, and `codex plugin marketplace add` cloned a GitHub marketplace into `$CODEX_HOME/.tmp/marketplaces/<marketplace>/`.
- `gh skill update` and `gh skill list` scan user scope (`~/.claude/skills`, `~/.agents/skills`) as well as the current repository. Codex also reads `~/.agents/skills`. Neither variable moves these folders.
- Before starting, run `gh skill list --scope user --json skillName,path` and `ls ~/.claude/skills ~/.agents/skills`. If any skill named in `skills/` is installed there, an update by name could change that installation too, and Codex would list it next to the plugin's skills. Stop and use a disposable user account or virtual machine instead.
- Starting a Claude Code or Codex session in the temporary state requires signing in there. Where the credentials are stored (for example the macOS keychain) is not documented for these variables. Use a disposable user account or virtual machine if your existing sign-in must not be touched.
- Never use `gh skill update --all` in these checks: it updates skills from every repository, in every host and scope, without asking.

**Expected inventory.** The plugin must provide exactly the skills in `skills/*/SKILL.md` of the tested tag. Write that list once per tag:

```sh
git clone --quiet --depth 1 --branch <tag> https://github.com/Tamarper63/andy-agent-skills "$ISO/src-<tag>"
awk 'FNR==1{n=0} /^---[[:space:]]*$/{n++; next} n==1 && /^name:/{print $2}' \
  "$ISO"/src-<tag>/skills/*/SKILL.md | sort > "$ISO/expected-<tag>.txt"
wc -l < "$ISO/expected-<tag>.txt"; sort "$ISO/expected-<tag>.txt" | uniq -d   # count; no duplicate names
```

#### Steps

1. **Clean checkout:** clone the repository into an empty folder. Run `python -m pip install --group dev` (pip 25.1 or later), then `python scripts/validate_skills.py`, `python scripts/check_distribution.py` and `python -m unittest discover -s tests`. All must pass. `check_distribution.py` and the tests in `test_check_distribution.py` and `test_change_inventory.py` need Git.
2. **One skill:** in a new repository `$ISO/one`, run `gh skill install Tamarper63/andy-agent-skills optimize-existing-ui-ux --agent claude-code --scope project`. Expect `.claude/skills/optimize-existing-ui-ux/` with `SKILL.md`, `references/formal-ui-ux-sources.md` and `agents/openai.yaml`.
3. **Supporting files, both hosts:** in `$ISO/one`, install `reviewing-website-seo` with `--agent claude-code` and with `--agent codex`, both `--scope project`. Expect `references/input-and-evidence.md`, `references/review-domains.md` and `agents/openai.yaml` under both `.claude/skills/reviewing-website-seo/` and `.agents/skills/reviewing-website-seo/`.
4. **All skills once:** in a new repository `$ISO/all`, run `gh skill install Tamarper63/andy-agent-skills --all --agent claude-code --scope project`. Then `gh skill list --dir "$PWD/.claude/skills" --json skillName --jq '.[].skillName' | sort | diff - "$ISO/expected-<tag>.txt"` must print nothing.
5. **Plugin, Claude Code: native discovery.** Use a new repository `$ISO/plugin` that has no `.claude/skills` or `.agents/skills` folder, so no standalone skill can be mistaken for a plugin skill.
   - `claude plugin marketplace add Tamarper63/andy-agent-skills`, then `claude plugin marketplace list --json`: it lists a marketplace named `andy-agent-lab`.
   - `claude plugin install andy-agent-skills@andy-agent-lab --scope project`.
   - `claude plugin list --json`: one entry with `"id": "andy-agent-skills@andy-agent-lab"`, `"enabled": true`, `"scope": "project"`, `version` equal to the `version` in `.claude-plugin/plugin.json` at the tag, and no `errors`.
   - `claude plugin details andy-agent-skills | tee "$ISO/claude-details.txt"`. The **Component inventory** must list `Skills (N)` with N equal to `wc -l < "$ISO/expected-<tag>.txt"`, and the same names. This output is for people to read, and Claude Code documents no `--json` for it. The command below compares the names on the `Skills (N)` line with the expected list and must print nothing. It reads that line only: Claude Code 2.1.348 also prints each skill in a per-component token table under the inventory.

     ```sh
     sed -n 's/^  Skills ([0-9]*)  //p' "$ISO/claude-details.txt" | tr ',' '\n' | sed 's/^ *//; s/ *$//' | sort | diff - "$ISO/expected-<tag>.txt"
     ```

   - Start a new session in `$ISO/plugin` with `claude` and run `/skills`. Each expected name must appear once as `andy-agent-skills:<name>`, and no other `andy-agent-skills:` entry may appear. Under `/plugin`, the **Installed** tab must list the plugin and the **Errors** tab must show nothing for it. Invoke one skill, for example `/andy-agent-skills:reviewing-website-seo`.
   - Optional diagnostic, not proof of discovery: `find "$CLAUDE_CODE_PLUGIN_CACHE_DIR/cache/andy-agent-lab" -name SKILL.md | wc -l` shows how many skill files were copied. It also counts files the host may not load.
6. **Plugin, Codex: native discovery.** Use the same `$ISO/plugin` repository. Codex also reads `~/.agents/skills`, which `CODEX_HOME` does not move, and it does not merge same-named skills; the check in [Isolation](#isolation) must have found none of these skills there.
   - `codex plugin marketplace add Tamarper63/andy-agent-skills`, then `codex plugin marketplace list --json`: `marketplaces` includes one named `andy-agent-lab`.
   - `codex plugin add andy-agent-skills@andy-agent-lab --json` prints the installed `version` and `installedPath`.
   - `codex plugin list --json`: `installed` has one entry with `"name": "andy-agent-skills"`, `"marketplaceName": "andy-agent-lab"`, `"installed": true`, `"enabled": true` and `version` equal to the `version` in `plugin.json` at the tag.
   - Start a new session in `$ISO/plugin` with `codex` and run `/skills`. Compare the plugin's skills with `$ISO/expected-<tag>.txt`: each name once, none missing, no others. Codex documents no command or JSON output that lists loaded skills, and does not document how `/skills` labels plugin skills, so this comparison is manual. Record how the skills are shown. Invoke one by typing `$` and selecting it.
   - Optional diagnostic, not proof of discovery: `find <installedPath> -name SKILL.md | wc -l`.
7. **Release:** after the workflow finishes, run the commands in step 7 of the [procedure](#procedure). Expect `200` from every `curl` command, `isDraft` false, and the asset names described there.
8. **Archive contents:** download one archive and run `unzip -l reviewing-website-seo.zip`. Expect a single top-level `reviewing-website-seo/` folder with the same files as `skills/reviewing-website-seo/` at the tag.
9. **Standalone skill, Scenario A: normal unpinned update.** Run it once for each host, each in its own repository: Claude Code with `AGENT=claude-code` and `DIR="$PWD/.claude/skills"`, Codex with `AGENT=codex` and `DIR="$PWD/.agents/skills"`. Every `update` and `list` names the skill and passes `--dir "$DIR"`.

   While A is the latest release:

   - a. `mkdir "$ISO/update-a-$AGENT" && cd "$ISO/update-a-$AGENT" && git init -q`, then set `DIR` as above.
   - b. Install without a version: `gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --agent "$AGENT" --scope project`. Pinning a version with `--pin` is Scenario B; `@<tag>` installs that tag without pinning in GitHub CLI 2.101.0.
   - c. `gh skill list --dir "$DIR" --json skillName,path,scope,pinned,sourceURL,version`: `path` under `$DIR`, `"scope": "project"`, `"pinned": false`, `sourceURL` this repository. Record `version`; GitHub CLI does not document its format.
   - d. Compare with A's archive, then keep a copy:

     ```sh
     curl -fL -o "$ISO/a.zip" https://github.com/Tamarper63/andy-agent-skills/releases/download/<A>/reviewing-website-seo.zip
     mkdir -p "$ISO/ref-a" && unzip -q -o "$ISO/a.zip" -d "$ISO/ref-a"
     diff -r "$ISO/ref-a/reviewing-website-seo" "$DIR/reviewing-website-seo"   # only gh's tracking lines in SKILL.md
     cp -R "$DIR/reviewing-website-seo" "$ISO/before-$AGENT"
     ```

   After B is published:

   - e. `gh skill update reviewing-website-seo --dir "$DIR" --dry-run` reports an update.
   - f. `diff -r "$ISO/before-$AGENT" "$DIR/reviewing-website-seo"` prints nothing: the dry run changed no file.
   - g. `gh skill update reviewing-website-seo --dir "$DIR"`, and confirm the prompt.
   - h. Repeat the comparison in d with B's archive (`.../download/<B>/reviewing-website-seo.zip` into `$ISO/ref-b`). Only gh's tracking lines in `SKILL.md` may differ. `references/` and `agents/openai.yaml` must be identical at the same relative paths, including the files B changed. If the files match the default branch rather than B, record that: GitHub CLI does not document which revision it updates to.
   - i. `gh skill list --dir "$DIR" --json skillName,pinned,version` shows a changed `version` and `"pinned": false`.
   - j. `gh skill update reviewing-website-seo --dir "$DIR" --dry-run` reports no update.
10. **Standalone skill, Scenario B: pinned installation of an older release.** Run it after B is published, once for each host, each in a new repository `$ISO/update-b-$AGENT`, with `AGENT` and `DIR` set as in step 9. A pinned skill does not behave like an unpinned one: ordinary updates skip it.
    - a. Install release A pinned: `gh skill install Tamarper63/andy-agent-skills reviewing-website-seo --pin <A> --agent "$AGENT" --scope project`. Use `--pin`, not `@<A>`: in GitHub CLI 2.101.0, `@<A>` does not pin.
    - b. `gh skill list --dir "$DIR" --json skillName,pinned,version` shows `"pinned": true`. Compare the files with A's archive as in step 9 d, and keep a copy in `$ISO/pinned-$AGENT`.
    - c. `gh skill update reviewing-website-seo --dir "$DIR" --dry-run`, then `gh skill update reviewing-website-seo --dir "$DIR"`. GitHub CLI documents that pinned skills are skipped with a notice: expect the notice, and `diff -r "$ISO/pinned-$AGENT" "$DIR/reviewing-website-seo"` printing nothing.
    - d. `gh skill update reviewing-website-seo --dir "$DIR" --unpin`, and confirm the prompt. GitHub CLI documents that `--unpin` clears the pin and includes the skill in the same update, so do not run a second update. Use a skill whose files differ between A and B: in GitHub CLI 2.101.0, when the skill had no newer content, `--unpin` printed `All skills are up to date.` and left the pin in place.
    - e. `gh skill list --dir "$DIR" --json skillName,pinned,version` shows `"pinned": false`. Compare the files with B's archive as in step 9 h.
    - f. `gh skill update reviewing-website-seo --dir "$DIR" --dry-run` reports no update and no pinned-skill notice: the skill is now checked like an unpinned one. To see it receive an ordinary update, repeat step 9 e to j after a later release C.
11. **Plugin updates, A to B.** Separate from the standalone skills: use the `$ISO/plugin` repository from steps 5 and 6, installed while A was the latest release, and write `$ISO/expected-<B>.txt`.
    - **Claude Code.** Before: `claude plugin list --json` shows A's plugin version.
      - Run `claude plugin marketplace update andy-agent-lab`, then `claude plugin list --json` again. Record whether the version changed. Claude Code documents that refreshing listings leaves installed plugins at their version, but only for the form without a name.
      - Run `claude plugin update andy-agent-skills@andy-agent-lab --scope project`. `claude plugin list --json` must show B's version.
      - `diff -r "<installPath>/skills/reviewing-website-seo" "$ISO/ref-b/reviewing-website-seo"` must print nothing, with `installPath` taken from that output.
      - Start a new session, because the update applies on the next launch or after `/reload-plugins`. Repeat the inventory checks of step 5 with `$ISO/expected-<B>.txt`, and invoke the changed skill.
    - **Codex.** Before: `codex plugin list --json` shows A's version.
      - Run `codex plugin marketplace upgrade andy-agent-lab --json`, then `codex plugin list --json`. Record whether the version changed.
      - If not, run `codex plugin add andy-agent-skills@andy-agent-lab --json` and record the version it reports. This behavior is undocumented.
      - If the version is still A, use the documented commands: `codex plugin remove andy-agent-skills@andy-agent-lab`, then `codex plugin add andy-agent-skills@andy-agent-lab --json`. The version must now be B's.
      - Compare `<installedPath>/skills/reviewing-website-seo` with `$ISO/ref-b/reviewing-website-seo`.
      - Start a new session and repeat the inventory check of step 6 with `$ISO/expected-<B>.txt`.
      - Update [Codex plugin updates](#codex-plugin-updates) with the observed results and the Codex version.
12. **Profiles.** In a new repository `$ISO/profile`, in the shell from [Isolation](#isolation), run the **Claude Code, this project, rule file** and **Codex, this project** commands of [Engineering](rule-install-commands.md#profile-engineering). Expect `.claude/rules/engineering.profile.md` byte for byte equal to `engineering.profile.md` of the release, and `AGENTS.md` holding that file between the profile's markers. Run both again: each prints `Already installed` and changes nothing. Change one line inside the block in `AGENTS.md` and run the Codex command again: it prints `Kept your version` and changes nothing. Start a new session: `/context` lists `.claude/rules/engineering.profile.md`, and `codex debug prompt-input` prints the profile's text.

## Sources

Read on 2026-12-02, and for packaging, releases and updates on 2026-12-07:

- Agent Skills specification: https://agentskills.io/specification
- Agent Plugins specification 1.0.0: https://agent-plugins.org/specification
- GitHub CLI: https://cli.github.com/manual/gh_skill, https://cli.github.com/manual/gh_skill_install, https://cli.github.com/manual/gh_skill_update, https://cli.github.com/manual/gh_skill_list, https://cli.github.com/manual/gh_release_view
- GitHub Docs, releases and notifications: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases, https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases, https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/immutable-releases, https://docs.github.com/en/rest/releases/releases, https://docs.github.com/en/rest/releases/assets, https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications
- GitHub Actions: https://docs.github.com/en/actions/reference/security/secure-use, https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax, https://docs.github.com/en/actions/reference/workflows-and-actions/reusable-workflows, https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-github-cli
- Claude Code: https://code.claude.com/docs/en/skills, https://code.claude.com/docs/en/memory, https://code.claude.com/docs/en/plugin-marketplaces, https://code.claude.com/docs/en/plugins-reference, https://code.claude.com/docs/en/discover-plugins
- Claude.ai: https://support.claude.com/en/articles/12512180-using-skills-in-claude, https://support.claude.com/en/articles/12512198-how-to-create-custom-skills
- Codex: https://developers.openai.com/codex/skills/ (redirects to https://learn.chatgpt.com/docs/build-skills), https://developers.openai.com/codex/guides/agents-md (redirects to https://learn.chatgpt.com/docs/agent-configuration/agents-md), https://developers.openai.com/codex/plugins/build

Behavior marked "observed" was checked with the tool versions under [Requirements](#requirements).
