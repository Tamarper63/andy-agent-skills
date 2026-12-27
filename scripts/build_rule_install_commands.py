#!/usr/bin/env python3
"""Generate the install commands: one copy-ready shell command per rule or profile and destination.

Usage:
    python scripts/build_rule_install_commands.py          # write both outputs
    python scripts/build_rule_install_commands.py --check  # exit 1 if either output is out of date

Outputs, both rendered from the same commands (installs), which DESTINATIONS defines once:
    docs/rule-install-commands.md    the page people read: every command with its destination, rules
                                     first, then profiles.
    docs/rule-install-commands.json  the same commands for programs, such as the Andy Agent Lab
                                     website Library, which shows these commands instead of keeping
                                     its own. render_json defines its format; `host`, `scope` and
                                     `target` together identify an install (see Destination).

Inputs (read-only):
    plugin.json        `repository` gives the GitHub owner/repo the commands download from.
    rules/*.md         every rule file except README.md gets a section and a JSON entry.
    rules/README.md    `### [Title](<slug>.md)` headings give each rule's display title.
    profiles/*.json    every profile that can be installed alone (`installable`) gets a section and a JSON
                       entry; its title and rules come from scripts/build_profile_assets.py.

Each command downloads one rule or profile, its file of the latest GitHub release (scripts/package_skills.py
builds it from rules/<slug>.md, or from the profile's rules), into a temporary file, and changes nothing when
the download fails or is empty, so also when no release has the item. A profile command installs the
profile's one file exactly as a rule command installs a rule: under its own file name and between its own
markers (package_skills.markers), so a profile and a rule with the same id do not meet. The rule marker
comments are the ones the Andy Agent Lab website Library has always written, so a rule installed from the
website before it showed these commands is recognized by them, and the reverse.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_profile_assets import Catalog  # noqa: E402  (same folder; not a package)
from package_skills import PROFILES, RULES, asset_name, markers  # noqa: E402
from strict_json import InvalidJSON, read_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "rule-install-commands.md"
JSON_OUTPUT = ROOT / "docs" / "rule-install-commands.json"
# Identifies the JSON layout. JSON_FORMAT_VERSION is raised only for a change that would break an
# existing reader: a field removed, renamed or given another meaning. Adding a field does not raise it.
JSON_FORMAT = "andy-agent-skills/rule-install-commands"
JSON_FORMAT_VERSION = 1

# A rule that is incomplete without another rule. Shown beside its commands.
DEPENDENCIES = {
    "evidence-gated-academic-mode": (
        "Requires [Cited Authoritative Sources](#cited-authoritative-sources): this rule is layered on it "
        "and does not repeat its source definition, locator formats, DISPUTED labelling or quote limit. "
        "Install that rule first, to the same destination. See the "
        "[Evidence-Gated Academic Mode profile](../profiles/evidence-gated-academic-mode.md)."
    ),
    "instruction-hierarchy-and-evidence-boundary": (
        "Its rule 3 applies exactly one evidence policy. Install one of "
        "[Facts-Only: Artifacts Only](#facts-only-artifacts-only) or "
        "[Cited Authoritative Sources](#cited-authoritative-sources), not both. "
        "Its rule 5 uses [Evidence-Based Confidence Score](#confidence-score) when installed."
    ),
}

DOWNLOAD_OPEN = """\
  tmp="$(mktemp)" || exit 1
  rc=0
  if curl -fsSL "$url" -o "$tmp" && [ -s "$tmp" ]; then"""

DOWNLOAD_CLOSE = """\
  else
    echo "Download failed: nothing was changed." >&2
    rc=1
  fi
  rm -f "$tmp"
  exit "$rc"
)"""

APPEND_BLOCK = """\
      {
        if [ -s "$dest" ]; then
          if [ -n "$(tail -c 1 "$dest")" ]; then echo; echo
          elif [ -n "$(tail -n 1 "$dest")" ]; then echo; fi
        fi
        printf '%s\\n' "$begin"
        cat "$tmp"
        if [ -n "$(tail -c 1 "$tmp")" ]; then echo; fi
        printf '%s\\n' "$end"
      } >> "$dest" && echo "Installed in: $dest" || rc=1"""


# A destination that has the item's BEGIN marker is installed only when an END marker follows it. The text
# between them is compared with the release, line by line, a CR before a line end ignored (awk exit 0 when
# equal, 3 when not). A BEGIN marker alone (an interrupted or hand-edited install) is reported (exit 1). In
# every case the file is left as it is: a different block is the user's edit or an older release.
INSTALLED_CHECK = """\
      LC_ALL=C awk -v b="$begin" -v e="$end" '
        { sub(/\\r$/, "") }
        NR == FNR { want = want $0 "\\n"; next }
        index($0, b) { f = 1; got = ""; next }
        f && index($0, e) { ok = 1; exit }
        f { got = got $0 "\\n" }
        END { exit ok ? (got == want ? 0 : 3) : 1 }' "$tmp" "$dest"
      case $? in
        0) echo "Already installed: $dest" ;;
        3) echo "Kept your version: $dest has this {noun} with different text (your edits, or an older version) and was not changed. To install this release, delete the {noun}'s block, from its BEGIN marker to its END marker, then run this command again." ;;
        1) echo "Incomplete install: $dest has the BEGIN marker of this {noun} but no END marker after it. Nothing was changed: remove the partial block, then run this command again." >&2
           rc=1 ;;
        *) rc=1 ;;
      esac"""


def indent(text: str, levels: int) -> str:
    pad = "  " * levels
    return "\n".join(pad + line if line else line for line in text.splitlines())


@dataclass(frozen=True)
class Item:
    """A rule or a profile, as its install commands need it."""

    folder: str   # RULES or PROFILES
    id: str

    @property
    def file(self) -> str:
        """The release file, and the file name of a Claude Code rule-file install."""
        return asset_name(self.folder, self.id)

    @property
    def noun(self) -> str:
        return "profile" if self.folder == PROFILES else "rule"


def marker_lines(item: Item) -> str:
    begin, end = markers(item.folder, item.id)
    return f"  begin='{begin}'\n  end='{end}'"


def installed_check(item: Item) -> str:
    return INSTALLED_CHECK.replace("{noun}", item.noun)


def rule_file_command(url: str, dest_line: str) -> str:
    return f"""(
  url='{url}'
{dest_line}
{DOWNLOAD_OPEN}
    if [ -e "$dest" ]; then
      if cmp -s "$tmp" "$dest"; then
        echo "Already installed: $dest"
      else
        echo "Kept your version: $dest differs from this release (your edits, or an older version) and was not changed."
      fi
    else
      mkdir -p "$(dirname "$dest")" && cat "$tmp" > "$dest" && echo "Installed: $dest" || rc=1
    fi
{DOWNLOAD_CLOSE}"""


def claude_md_project_command(url: str, item: Item) -> str:
    return f"""(
  url='{url}'
  dest='./CLAUDE.md'
{marker_lines(item)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
{installed_check(item)}
    else
      import=''
      if [ ! -e "$dest" ] && [ ! -e .claude/CLAUDE.md ] && [ ! -e CLAUDE.local.md ] && [ -f AGENTS.md ]; then
        import='@AGENTS.md'
        printf '%s\\n' "$import" > "$dest" || rc=1
      fi
      if [ "$rc" = 0 ]; then
{indent(APPEND_BLOCK, 2)}
      fi
      if [ "$rc" = 0 ] && [ -n "$import" ]; then
        echo "Started $dest with @AGENTS.md: Claude Code stops reading AGENTS.md once a CLAUDE.md exists, and the import keeps it loaded."
      fi
    fi
{DOWNLOAD_CLOSE}"""


def claude_md_user_command(url: str, item: Item) -> str:
    return f"""(
  url='{url}'
  config="${{CLAUDE_CONFIG_DIR:-$HOME/.claude}}"
  dest="$config/CLAUDE.md"
{marker_lines(item)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
{installed_check(item)}
    else
      mkdir -p "$config" || rc=1
      if [ "$rc" = 0 ]; then
{indent(APPEND_BLOCK, 2)}
      fi
    fi
{DOWNLOAD_CLOSE}"""


def codex_project_command(url: str, item: Item) -> str:
    return f"""(
  url='{url}'
  dest='AGENTS.md'
  if [ -s AGENTS.override.md ]; then dest='AGENTS.override.md'; fi
{marker_lines(item)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
{installed_check(item)}
    else
{APPEND_BLOCK}
    fi
{DOWNLOAD_CLOSE}"""


def codex_user_command(url: str, item: Item) -> str:
    return f"""(
  url='{url}'
  home="${{CODEX_HOME:-$HOME/.codex}}"
  dest="$home/AGENTS.md"
  if [ -s "$home/AGENTS.override.md" ]; then dest="$home/AGENTS.override.md"; fi
{marker_lines(item)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
{installed_check(item)}
    else
      mkdir -p "$home" || rc=1
      if [ "$rc" = 0 ]; then
{indent(APPEND_BLOCK, 2)}
      fi
    fi
{DOWNLOAD_CLOSE}"""


@dataclass(frozen=True)
class Destination:
    """One place a rule or profile can be installed. The identifiers are the JSON keys of an install; the
    label and writes text are the page's wording only. `{file}` stands for the item's release file name."""

    host: str        # "claude-code" or "codex"
    scope: str       # "project" (run in the project root) or "user" (all the user's projects)
    target: str      # "rule-file", "claude-md" or "agents-md": what kind of file is written
    run_in: str      # "project-root" or "any-folder": where the command must be run
    destination: str  # the file written in the default case (no CLAUDE_CONFIG_DIR or CODEX_HOME), `~` for home
    label: str       # the page: the command's heading
    writes: str      # the page: what the command writes, in Markdown
    collapsed: bool  # the page: listed under "Other destinations"
    command: Callable[[str, Item], str]  # (download URL, item) -> the shell command


RUN_IN_TEXT = {"project-root": "your project's root folder", "any-folder": "any folder"}

# Every destination, in page order. Both outputs list the installs of every rule in this order.
DESTINATIONS = (
    Destination(
        "claude-code", "project", "rule-file", "project-root", ".claude/rules/{file}",
        "Claude Code, this project, rule file", "`.claude/rules/{file}`", False,
        lambda url, item: rule_file_command(url, f"  dest='.claude/rules/{item.file}'")),
    Destination(
        "codex", "project", "agents-md", "project-root", "AGENTS.md",
        "Codex, this project",
        "the end of `AGENTS.md`, or of `AGENTS.override.md` when that file is not empty", False,
        codex_project_command),
    Destination(
        "claude-code", "user", "rule-file", "any-folder", "~/.claude/rules/{file}",
        "Claude Code, all your projects, rule file",
        "`$CLAUDE_CONFIG_DIR/rules/{file}` (default `~/.claude/rules/{file}`)", True,
        lambda url, item: rule_file_command(url, f'  dest="${{CLAUDE_CONFIG_DIR:-$HOME/.claude}}/rules/{item.file}"')),
    Destination(
        "claude-code", "project", "claude-md", "project-root", "./CLAUDE.md",
        "Claude Code, this project, CLAUDE.md",
        "the end of `./CLAUDE.md`. A new `CLAUDE.md` starts with `@AGENTS.md` when the folder has an "
        "`AGENTS.md` and no `.claude/CLAUDE.md` or `CLAUDE.local.md`", True,
        claude_md_project_command),
    Destination(
        "claude-code", "user", "claude-md", "any-folder", "~/.claude/CLAUDE.md",
        "Claude Code, all your projects, CLAUDE.md",
        "the end of `$CLAUDE_CONFIG_DIR/CLAUDE.md` (default `~/.claude/CLAUDE.md`)", True,
        claude_md_user_command),
    Destination(
        "codex", "user", "agents-md", "any-folder", "~/.codex/AGENTS.md",
        "Codex, all your projects",
        "the end of `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), or of `AGENTS.override.md` "
        "in that folder when it is not empty", True,
        codex_user_command),
)


@dataclass(frozen=True)
class Install:
    destination: Destination
    command: str


def repository_slug() -> str:
    try:
        manifest = read_json(ROOT / "plugin.json")
    except (OSError, InvalidJSON) as exc:
        sys.exit(f"plugin.json: cannot read the repository URL ({exc})")
    if not isinstance(manifest, dict):
        sys.exit("plugin.json: top level must be an object")
    match = re.fullmatch(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?", str(manifest.get("repository", "")))
    if not match:
        sys.exit("plugin.json: `repository` must be https://github.com/<owner>/<repo>")
    return match.group(1)


def rule_titles() -> dict[str, str]:
    readme = (ROOT / "rules" / "README.md").read_text(encoding="utf-8")
    titles = {slug: title for title, slug in re.findall(r"^### \[(.+?)\]\(([a-z0-9-]+)\.md\)$", readme, re.M)}
    slugs = sorted(p.stem for p in (ROOT / "rules").glob("*.md") if p.name != "README.md")
    missing = [s for s in slugs if s not in titles]
    if missing:
        sys.exit(f"rules/README.md has no '### [Title](<slug>.md)' entry for: {', '.join(missing)}")
    return {s: titles[s] for s in slugs}


def item_url(repo: str, item: Item) -> str:
    """The item's file in the release GitHub marks as Latest when the command runs.
    https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases"""
    return f"https://github.com/{repo}/releases/latest/download/{item.file}"


def installs(repo: str, item: Item) -> list[Install]:
    """The item's install commands, one per destination: the single source of both outputs."""
    url = item_url(repo, item)
    return [Install(d, d.command(url, item)) for d in DESTINATIONS]


def destination_markdown(install: Install, item: Item) -> str:
    d = install.destination
    return (f"**{d.label}.** Run in: {RUN_IN_TEXT[d.run_in]}. Writes: {d.writes.format(file=item.file)}.\n\n"
            f"```sh\n{install.command}\n```\n")


def other_destinations(item_installs: list[Install], item: Item) -> str:
    others = "\n".join(destination_markdown(i, item) for i in item_installs if i.destination.collapsed)
    return ("<details>\n<summary>Other destinations: all your projects, or CLAUDE.md</summary>\n\n"
            f"{others}\n</details>\n")


def rule_section(repo: str, slug: str, title: str) -> str:
    item = Item(RULES, slug)
    rule_installs = installs(repo, item)
    parts = [f'<a id="{slug}"></a>\n\n### {title}\n', f"Rule file: [`rules/{slug}.md`](../rules/{slug}.md)\n"]
    if slug in DEPENDENCIES:
        parts.append(f"> **Dependency.** {DEPENDENCIES[slug]}\n")
    parts.extend(destination_markdown(i, item) for i in rule_installs if not i.destination.collapsed)
    parts.append(other_destinations(rule_installs, item))
    return "\n".join(parts)


def installable_profiles() -> dict[str, tuple[str, list[str]]]:
    """id -> (title, rule ids in load order) of every profile that can be installed alone."""
    catalog = Catalog(ROOT)
    errors = catalog.validate()
    if errors:
        sys.exit("profiles are invalid; run python scripts/build_profile_assets.py --check:\n  " + "\n  ".join(errors))
    return {pid: (p["title"], catalog.resolve(pid)) for pid, p in sorted(catalog.profiles.items()) if p["installable"]}


def profile_anchor(pid: str) -> str:
    return f"profile-{pid}"


def profile_section(repo: str, pid: str, title: str, rules: list[str]) -> str:
    item = Item(PROFILES, pid)
    profile_installs = installs(repo, item)
    order = ", ".join(f"[{r}](#{r})" for r in rules)
    parts = [f'<a id="{profile_anchor(pid)}"></a>\n\n### {title}\n',
             f"Profile: [`profiles/{pid}.md`](../profiles/{pid}.md). Release file: "
             f"[`{item.file}`]({item_url(repo, item)}), its rules in this order: {order}.\n"]
    parts.extend(destination_markdown(i, item) for i in profile_installs if not i.destination.collapsed)
    parts.append(other_destinations(profile_installs, item))
    return "\n".join(parts)


PROFILES_INTRO = """\
## Profiles

A profile command installs every rule of the profile at once, from one file: `<profile>.profile.md` of the same release, which holds the profile's rules in their load order, each between its own rule markers. It works like a rule command, with the same guarantees for your files:

- **Rule file** (Claude Code `.claude/rules/`): it creates `<profile>.profile.md` there, one file, so the rules keep their order. Claude Code does not document the order in which it loads separate files in `.claude/rules/`.
- **CLAUDE.md and AGENTS.md:** it appends the profile between `<!-- BEGIN library profile: <profile> -->` and `<!-- END library profile: <profile> -->`, with the same checks as for a rule.
- **One profile per destination.** Nothing checks what else is installed there. A second profile, or a rule you installed on its own before, adds its text again: remove what you no longer want ([Installation › Profiles](installation.md#profiles)). A rule installed on its own into a `CLAUDE.md` or `AGENTS.md` that already holds the profile prints `Already installed`, because the profile file keeps each rule's markers.

"""


HEADER = """\
# Rule install commands

<!-- Generated by scripts/build_rule_install_commands.py. Do not edit by hand. -->

Each command installs one rule from [`rules/`](../rules/README.md), or one [profile](#profiles) with all its rules, for Claude Code or Codex. Copy it, paste it into a terminal (macOS, Linux or WSL, with `curl`) in the folder it names, and run it. Then start a new session: both hosts read their instructions when a session starts.

What every command does:

- It downloads only that rule, `<rule>.md`, from the [latest release](https://github.com/{repo}/releases/latest) of {repo}, into a temporary file. If the download fails or is empty, it changes nothing and prints `Download failed: nothing was changed.`
- **Rule file** (Claude Code `.claude/rules/`): it creates the file. It never replaces an existing file. An identical file prints `Already installed`; a different one, edited by you or from an older release, is kept and reported as `Kept your version: … differs from this release (your edits, or an older version) and was not changed.`
- **CLAUDE.md and AGENTS.md:** it appends the rule between `<!-- BEGIN library instruction: <rule> -->` and `<!-- END library instruction: <rule> -->`, creating the file if needed and keeping everything already in it. If the rule's BEGIN marker is already there with an END marker after it, it adds nothing and compares the text between them with the release: the same text prints `Already installed`, different text, edited by you or from an older release, is kept and reported as `Kept your version: … has this rule with different text (your edits, or an older version) and was not changed.` Line endings (CRLF or LF) are not compared. A BEGIN marker without an END marker after it is reported as `Incomplete install`, the file is left unchanged and the command fails. These are the markers the Andy Agent Lab website uses, so a rule installed from the website is recognized here, and the reverse.
- **Claude Code, all your projects:** the commands write into `$CLAUDE_CONFIG_DIR` when that variable is set and not empty in the shell that runs them, and into `~/.claude` otherwise, the folders Claude Code reads user instructions from ([memory](https://code.claude.com/docs/en/memory)). If you set `CLAUDE_CONFIG_DIR` only in a Claude Code settings file, set it in the shell too before you run the command.
- **Codex:** when `AGENTS.override.md` in the target folder is not empty, Codex reads it instead of `AGENTS.md`, so the command appends there. The all-projects command uses `$CODEX_HOME` when it is set.

How to choose a destination, check that a rule loaded, and update or remove it: [Installation › Rules](installation.md#rules).

"""


def render() -> str:
    repo = repository_slug()
    titles = rule_titles()
    toc = "\n".join(f"- [{title}](#{slug})" for slug, title in titles.items())
    body = "\n".join(rule_section(repo, slug, title) for slug, title in titles.items())
    profiles = installable_profiles()
    profile_toc = "\n".join(f"- [{title}](#{profile_anchor(pid)})" for pid, (title, _) in profiles.items())
    profile_body = "\n".join(profile_section(repo, pid, title, rules) for pid, (title, rules) in profiles.items())
    return (HEADER.format(repo=repo) + "## Rules\n\n" + toc + "\n\n" + body + "\n" + PROFILES_INTRO
            + profile_toc + "\n\n" + profile_body)


def install_entries(repo: str, item: Item) -> list[dict]:
    return [
        {
            "host": i.destination.host,
            "scope": i.destination.scope,
            "target": i.destination.target,
            "run_in": i.destination.run_in,
            "destination": i.destination.destination.format(file=item.file),
            "command": i.command,
        }
        for i in installs(repo, item)
    ]


def render_json() -> str:
    repo = repository_slug()
    rules = []
    for slug in rule_titles():
        item = Item(RULES, slug)
        rules.append({
            "id": slug,
            "source": f"rules/{slug}.md",
            "url": item_url(repo, item),
            "installs": install_entries(repo, item),
        })
    profiles = []
    for pid, (title, rule_ids) in installable_profiles().items():
        item = Item(PROFILES, pid)
        profiles.append({
            "id": pid,
            "title": title,
            "source": f"profiles/{pid}.json",
            "rules": rule_ids,
            "url": item_url(repo, item),
            "installs": install_entries(repo, item),
        })
    document = {
        "format": JSON_FORMAT,
        "format_version": JSON_FORMAT_VERSION,
        "generated_by": "scripts/build_rule_install_commands.py",
        "repository": repo,
        "rules": rules,
        "profiles": profiles,
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    outputs = ((OUTPUT, render()), (JSON_OUTPUT, render_json()))
    if "--check" in sys.argv[1:]:
        stale = [path for path, content in outputs
                 if not path.exists() or path.read_text(encoding="utf-8") != content]
        for path in stale:
            print(f"{path.relative_to(ROOT)} is out of date: run python scripts/build_rule_install_commands.py")
        if stale:
            return 1
        for path, _ in outputs:
            print(f"{path.relative_to(ROOT)} is up to date")
        return 0
    for path, content in outputs:
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
