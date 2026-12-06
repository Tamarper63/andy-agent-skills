#!/usr/bin/env python3
"""Check that the repository is packaged as one plugin whose skills come only from skills/.

Usage:
    python scripts/check_distribution.py [--claude-validate-json FILE]

Checks the files Git would publish (tracked, plus untracked files that are not ignored):

- Inventory: the skills are the directories skills/<name>/ that contain SKILL.md. No other SKILL.md
  exists in the published tree: `gh skill install` also discovers skills/*/SKILL.md under other
  folders, so a second copy (such as a legacy export) would be installed twice.
- No second distribution tree: nothing is published under library.old/, dist/, .claude/ or
  .codex-plugin/.
- Manifests: plugin.json (Agent Plugins 1.0, read by Codex) and .claude-plugin/plugin.json (read by
  Claude Code) parse, name the same plugin and carry the same version. Each host reads only its own
  file, so a mismatch gives the two hosts different versions.
- Marketplaces: .claude-plugin/marketplace.json and .agents/plugins/marketplace.json each list the
  plugin exactly once, at the repository root ("./").
- Generated pages: docs/rule-install-commands.md matches scripts/build_rule_install_commands.py.
- Optional: with --claude-validate-json, the output of `claude plugin validate . --json` must report
  success and exactly one `<plugin>:<skill>` entry per skill in the inventory.

Exit status: 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "andy-agent-skills"
MARKETPLACE_NAME = "andy-agent-lab"
AGENT_PLUGINS_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_PLUGINS_FIELDS = {"$schema", "name", "version", "description", "author", "homepage",
                        "repository", "license", "keywords", "extensions"}
AGENT_PLUGINS_NAME = re.compile(r"^(?!.*(--|\.\.))[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
FORBIDDEN_PREFIXES = ("library.old/", "dist/", ".claude/", ".codex-plugin/")


def published_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True,
    )
    return sorted(p for p in result.stdout.decode().split("\0") if p and (ROOT / p).is_file())


def load_json(path: str, errors: list[str]) -> dict | None:
    """Return the file's top-level object, or None after recording why it could not be loaded.

    An empty object is returned as {}, so callers can validate its missing fields.
    """
    try:
        data = json.loads((ROOT / path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"{path}: missing")
        return None
    except json.JSONDecodeError as exc:
        errors.append(f"{path}: invalid JSON ({exc})")
        return None
    if not isinstance(data, dict):
        errors.append(f"{path}: top level must be an object")
        return None
    return data


def check_inventory(files: list[str], errors: list[str]) -> list[str]:
    skills = sorted(f.split("/")[1] for f in files if re.fullmatch(r"skills/[^/]+/SKILL\.md", f))
    if not skills:
        errors.append("skills/: no skills/<name>/SKILL.md found")
    for f in files:
        if f.endswith("SKILL.md") and not re.fullmatch(r"skills/[^/]+/SKILL\.md", f):
            errors.append(f"{f}: SKILL.md outside skills/<name>/ would be published as a second copy")
        if f.startswith(FORBIDDEN_PREFIXES):
            errors.append(f"{f}: published under a path reserved for local or legacy content")
    return skills


def check_manifests(errors: list[str]) -> None:
    portable = load_json("plugin.json", errors)
    claude = load_json(".claude-plugin/plugin.json", errors)
    if portable:
        if portable.get("$schema") != AGENT_PLUGINS_SCHEMA:
            errors.append(f"plugin.json: $schema must be {AGENT_PLUGINS_SCHEMA}")
        unknown = sorted(set(portable) - AGENT_PLUGINS_FIELDS)
        if unknown:
            errors.append(f"plugin.json: fields not in Agent Plugins 1.0: {', '.join(unknown)}")
        if not AGENT_PLUGINS_NAME.match(str(portable.get("name", ""))):
            errors.append("plugin.json: name does not meet the Agent Plugins name rules")
    for path, manifest in (("plugin.json", portable), (".claude-plugin/plugin.json", claude)):
        if not manifest:
            continue
        if manifest.get("name") != PLUGIN_NAME:
            errors.append(f"{path}: name must be {PLUGIN_NAME!r}")
        if not SEMVER.match(str(manifest.get("version", ""))):
            errors.append(f"{path}: version must be MAJOR.MINOR.PATCH")
        if "skills" in manifest:
            errors.append(f"{path}: remove `skills`; both hosts discover the root skills/ directory")
    if portable and claude and portable.get("version") != claude.get("version"):
        errors.append(
            f"version mismatch: plugin.json {portable.get('version')!r} vs "
            f".claude-plugin/plugin.json {claude.get('version')!r}"
        )


def single_entry(path: str, data: dict, errors: list[str]) -> dict:
    if data.get("name") != MARKETPLACE_NAME:
        errors.append(f"{path}: marketplace name must be {MARKETPLACE_NAME!r}")
    plugins = data.get("plugins")
    if not isinstance(plugins, list):
        errors.append(f"{path}: `plugins` must be a list")
        return {}
    entries = [p for p in plugins if isinstance(p, dict) and p.get("name") == PLUGIN_NAME]
    if len(entries) != 1 or len(plugins) != 1:
        errors.append(f"{path}: must list exactly one plugin, {PLUGIN_NAME!r} (found {len(plugins)} entries)")
        return entries[0] if entries else {}
    return entries[0]


def check_marketplaces(errors: list[str]) -> None:
    path = ".claude-plugin/marketplace.json"
    data = load_json(path, errors)
    if data:
        entry = single_entry(path, data, errors)
        if entry and entry.get("source") != "./":
            errors.append(f'{path}: source must be "./" (the repository root)')
        if entry and "version" in entry:
            errors.append(f"{path}: set the version in .claude-plugin/plugin.json only")
        if not isinstance(data.get("owner"), dict) or not data["owner"].get("name"):
            errors.append(f"{path}: owner.name is required")

    path = ".agents/plugins/marketplace.json"
    data = load_json(path, errors)
    if data is not None:
        entry = single_entry(path, data, errors)
        source = entry.get("source") if entry else None
        if entry and source not in ("./", {"source": "local", "path": "./"}):
            errors.append(f'{path}: source must be {{"source": "local", "path": "./"}}')
        policy = entry.get("policy", {}) if entry else {}
        if entry and not (policy.get("installation") and policy.get("authentication") and entry.get("category")):
            errors.append(f"{path}: policy.installation, policy.authentication and category are required")


def check_generated(errors: list[str]) -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_rule_install_commands.py"), "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        errors.append((result.stdout + result.stderr).strip())


def check_claude_validate(report_path: str, skills: list[str], errors: list[str]) -> None:
    try:
        report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{report_path}: cannot read `claude plugin validate --json` output ({exc})")
        return
    if report.get("success") is not True:
        errors.append("claude plugin validate: validation did not pass")
    provided = (report.get("provides") or {}).get("skills") or []
    expected = [f"{PLUGIN_NAME}:{s}" for s in skills]
    duplicates = sorted({s for s in provided if provided.count(s) > 1})
    if duplicates:
        errors.append(f"claude plugin validate: skills provided more than once: {', '.join(duplicates)}")
    if sorted(set(provided)) != expected:
        missing = sorted(set(expected) - set(provided))
        extra = sorted(set(provided) - set(expected))
        errors.append(f"claude plugin validate: skills differ from skills/ (missing {missing}, extra {extra})")


def main(arguments: list[str]) -> int:
    errors: list[str] = []
    skills = check_inventory(published_files(), errors)
    check_manifests(errors)
    check_marketplaces(errors)
    check_generated(errors)
    if "--claude-validate-json" in arguments:
        index = arguments.index("--claude-validate-json")
        if index + 1 >= len(arguments):
            errors.append("--claude-validate-json needs a file path")
        else:
            check_claude_validate(arguments[index + 1], skills, errors)
    for error in errors:
        print(f"FAIL {error}")
    print(f"{len(skills)} skills in skills/; {'FAILED' if errors else 'all distribution checks passed'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
