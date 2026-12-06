#!/usr/bin/env python3
"""Generate docs/rule-install-commands.md: one copy-ready shell command per rule and destination.

Usage:
    python scripts/build_rule_install_commands.py          # write the page
    python scripts/build_rule_install_commands.py --check  # exit 1 if the page is out of date

Inputs (read-only):
    plugin.json        `repository` gives the GitHub owner/repo the commands download from.
    rules/*.md         every rule file except README.md gets a section.
    rules/README.md    `### [Title](<slug>.md)` headings give each rule's display title.

Each command downloads only rules/<slug>.md from the default branch, into a temporary file, and
changes nothing when the download fails or is empty. The commands mirror the install behavior of
the Andy Agent Lab website Library, including its marker comments, so a rule installed from either
place is recognized by the other.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "rule-install-commands.md"
BRANCH = "main"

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
          if [ -n "$(tail -c 1 "$dest")" ]; then echo; fi
          echo
        fi
        printf '%s\\n' "$begin"
        cat "$tmp"
        if [ -n "$(tail -c 1 "$tmp")" ]; then echo; fi
        printf '%s\\n' "$end"
      } >> "$dest" && echo "Installed in: $dest" || rc=1"""


def indent(text: str, levels: int) -> str:
    pad = "  " * levels
    return "\n".join(pad + line if line else line for line in text.splitlines())


def markers(slug: str) -> str:
    return (
        f"  begin='<!-- BEGIN library instruction: {slug} -->'\n"
        f"  end='<!-- END library instruction: {slug} -->'"
    )


def rule_file_command(url: str, dest_line: str) -> str:
    return f"""(
  url='{url}'
{dest_line}
{DOWNLOAD_OPEN}
    if [ -e "$dest" ]; then
      if cmp -s "$tmp" "$dest"; then
        echo "Already installed: $dest"
      else
        echo "Kept your version: $dest differs from the download and was not changed."
      fi
    else
      mkdir -p "$(dirname "$dest")" && cat "$tmp" > "$dest" && echo "Installed: $dest" || rc=1
    fi
{DOWNLOAD_CLOSE}"""


def claude_md_project_command(url: str, slug: str) -> str:
    return f"""(
  url='{url}'
  dest='./CLAUDE.md'
{markers(slug)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
      echo "Already installed: $dest"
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


def claude_md_user_command(url: str, slug: str) -> str:
    return f"""(
  url='{url}'
  dest="$HOME/.claude/CLAUDE.md"
{markers(slug)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
      echo "Already installed: $dest"
    else
      mkdir -p "$HOME/.claude" || rc=1
      if [ "$rc" = 0 ]; then
{indent(APPEND_BLOCK, 2)}
      fi
    fi
{DOWNLOAD_CLOSE}"""


def codex_project_command(url: str, slug: str) -> str:
    return f"""(
  url='{url}'
  dest='AGENTS.md'
  if [ -s AGENTS.override.md ]; then dest='AGENTS.override.md'; fi
{markers(slug)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
      echo "Already installed: $dest"
    else
{APPEND_BLOCK}
    fi
{DOWNLOAD_CLOSE}"""


def codex_user_command(url: str, slug: str) -> str:
    return f"""(
  url='{url}'
  home="${{CODEX_HOME:-$HOME/.codex}}"
  dest="$home/AGENTS.md"
  if [ -s "$home/AGENTS.override.md" ]; then dest="$home/AGENTS.override.md"; fi
{markers(slug)}
{DOWNLOAD_OPEN}
    if [ -f "$dest" ] && grep -qF -- "$begin" "$dest"; then
      echo "Already installed: $dest"
    else
      mkdir -p "$home" || rc=1
      if [ "$rc" = 0 ]; then
{indent(APPEND_BLOCK, 2)}
      fi
    fi
{DOWNLOAD_CLOSE}"""


def repository_slug() -> str:
    try:
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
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


def destination(label: str, run_in: str, writes: str, command: str) -> str:
    return f"**{label}.** Run in: {run_in}. Writes: {writes}.\n\n```sh\n{command}\n```\n"


def rule_section(repo: str, slug: str, title: str) -> str:
    url = f"https://raw.githubusercontent.com/{repo}/{BRANCH}/rules/{slug}.md"
    parts = [f'<a id="{slug}"></a>\n\n### {title}\n', f"Rule file: [`rules/{slug}.md`](../rules/{slug}.md)\n"]
    if slug in DEPENDENCIES:
        parts.append(f"> **Dependency.** {DEPENDENCIES[slug]}\n")
    parts.append(destination(
        "Claude Code, this project, rule file", "your project's root folder",
        f"`.claude/rules/{slug}.md`",
        rule_file_command(url, f"  dest='.claude/rules/{slug}.md'")))
    parts.append(destination(
        "Codex, this project", "your project's root folder",
        "the end of `AGENTS.md`, or of `AGENTS.override.md` when that file is not empty",
        codex_project_command(url, slug)))
    others = "\n".join([
        destination(
            "Claude Code, all your projects, rule file", "any folder",
            f"`~/.claude/rules/{slug}.md`",
            rule_file_command(url, f'  dest="$HOME/.claude/rules/{slug}.md"')),
        destination(
            "Claude Code, this project, CLAUDE.md", "your project's root folder",
            "the end of `./CLAUDE.md`. A new `CLAUDE.md` starts with `@AGENTS.md` when the folder has an "
            "`AGENTS.md` and no `.claude/CLAUDE.md` or `CLAUDE.local.md`",
            claude_md_project_command(url, slug)),
        destination(
            "Claude Code, all your projects, CLAUDE.md", "any folder",
            "the end of `~/.claude/CLAUDE.md`",
            claude_md_user_command(url, slug)),
        destination(
            "Codex, all your projects", "any folder",
            "the end of `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), or of `AGENTS.override.md` "
            "in that folder when it is not empty",
            codex_user_command(url, slug)),
    ])
    parts.append(
        "<details>\n<summary>Other destinations: all your projects, or CLAUDE.md</summary>\n\n"
        f"{others}\n</details>\n"
    )
    return "\n".join(parts)


HEADER = """\
# Rule install commands

<!-- Generated by scripts/build_rule_install_commands.py. Do not edit by hand. -->

Each command installs one rule from [`rules/`](../rules/README.md) for Claude Code or Codex. Copy it, paste it into a terminal (macOS, Linux or WSL, with `curl`) in the folder it names, and run it. Then start a new session: both hosts read their instructions when a session starts.

What every command does:

- It downloads only `rules/<rule>.md` from the `{branch}` branch of [{repo}](https://github.com/{repo}), into a temporary file. If the download fails or is empty, it changes nothing and prints `Download failed: nothing was changed.`
- **Rule file** (Claude Code `.claude/rules/`): it creates the file. It never replaces an existing file. An identical file prints `Already installed`; a different one is kept and reported as `Kept your version: … differs from the download and was not changed.`
- **CLAUDE.md and AGENTS.md:** it appends the rule between `<!-- BEGIN library instruction: <rule> -->` and `<!-- END library instruction: <rule> -->`, creating the file if needed and keeping everything already in it. If the BEGIN marker is already present, it prints `Already installed` and adds nothing. These are the markers the Andy Agent Lab website uses, so a rule installed from the website is recognized here, and the reverse.
- **Codex:** when `AGENTS.override.md` in the target folder is not empty, Codex reads it instead of `AGENTS.md`, so the command appends there. The all-projects command uses `$CODEX_HOME` when it is set.

How to choose a destination, check that a rule loaded, and update or remove it: [Installation › Rules](installation.md#rules).

"""


def render() -> str:
    repo = repository_slug()
    titles = rule_titles()
    toc = "\n".join(f"- [{title}](#{slug})" for slug, title in titles.items())
    body = "\n".join(rule_section(repo, slug, title) for slug, title in titles.items())
    return HEADER.format(branch=BRANCH, repo=repo) + "## Rules\n\n" + toc + "\n\n" + body


def main() -> int:
    content = render()
    if "--check" in sys.argv[1:]:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != content:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date: run python scripts/build_rule_install_commands.py")
            return 1
        print(f"{OUTPUT.relative_to(ROOT)} is up to date")
        return 0
    OUTPUT.write_text(content, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
