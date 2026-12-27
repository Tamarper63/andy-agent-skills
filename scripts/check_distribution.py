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
  Claude Code) are strict JSON (scripts/strict_json.py), name the same plugin and carry the same version. Each host reads only its own
  file, so a mismatch gives the two hosts different versions. plugin.json must also conform to the
  official Agent Plugins 1.0.0 schema, kept unmodified in scripts/schemas/ (needs the pinned jsonschema
  package from the `dev` dependency group in pyproject.toml). .claude-plugin/plugin.json is validated by Claude Code's own
  `claude plugin validate --strict`, which the validation workflow runs.
- Marketplaces: .claude-plugin/marketplace.json and .agents/plugins/marketplace.json each list the
  plugin exactly once, from this repository at the tag v<version> of plugin.json. A host adds the
  marketplace from the default branch; without the tag, it would install the plugin from there too,
  with changes that are not released.
- Generated files: docs/rule-install-commands.md and docs/rule-install-commands.json match
  scripts/build_rule_install_commands.py, and catalog/skills.json is valid and the skill entries of
  skills/README.md match it (scripts/build_skill_catalog.py).
- Profiles: every profile that can be applied alone (`installable` in profiles/<id>.json) has a release
  file, <id>.profile.md, that scripts/package_skills.py builds, and one install command per destination in
  docs/rule-install-commands.json; a profile that cannot be applied alone has neither.
- Hooks and commands: hooks/hooks.json registers the completion gate for UserPromptSubmit, PostToolUse
  and Stop through ${CLAUDE_PLUGIN_ROOT}, and every command names a published file. Generated copies
  (shared tools in skills, profile pages) are current.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_skills import PackagingError, discover  # noqa: E402  (same folder; not a package)
from strict_json import InvalidJSON, read_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "andy-agent-skills"
MARKETPLACE_NAME = "andy-agent-lab"
AGENT_PLUGINS_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
# The official schema identified by AGENT_PLUGINS_SCHEMA. It belongs to this tool, not to the checked tree,
# so it is located next to the script rather than under ROOT. Provenance: scripts/schemas/agent-plugins/README.md.
AGENT_PLUGINS_SCHEMA_FILE = Path(__file__).resolve().parent / "schemas" / "agent-plugins" / "1.0.0" / "plugin.schema.json"
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
FORBIDDEN_PREFIXES = ("library.old/", "dist/", ".claude/", ".codex-plugin/")
# Codex marketplace policy values. OpenAI's plugin build guide lists AVAILABLE, INSTALLED_BY_DEFAULT and
# NOT_AVAILABLE for policy.installation, and says policy.authentication chooses "on install or first use";
# Codex CLI 0.171.0 accepts exactly these values (ON_INSTALL, ON_USE). Category is a free-form string.
CODEX_INSTALLATION_POLICIES = ("AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE")
CODEX_AUTHENTICATION_POLICIES = ("ON_INSTALL", "ON_USE")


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
        data = read_json(ROOT / path)
    except FileNotFoundError:
        errors.append(f"{path}: missing")
        return None
    except InvalidJSON as exc:
        errors.append(f"{path}: {exc}")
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
    if portable is not None:
        check_agent_plugins_schema("plugin.json", portable, errors)
    for path, manifest in (("plugin.json", portable), (".claude-plugin/plugin.json", claude)):
        if manifest is None:
            continue
        if manifest.get("name") != PLUGIN_NAME:
            errors.append(f"{path}: name must be {PLUGIN_NAME!r}")
        if not SEMVER.match(str(manifest.get("version", ""))):
            errors.append(f"{path}: version must be MAJOR.MINOR.PATCH")
        if "skills" in manifest:
            errors.append(f"{path}: remove `skills`; both hosts discover the root skills/ directory")
    if portable is not None and claude is not None and portable.get("version") != claude.get("version"):
        errors.append(
            f"version mismatch: plugin.json {portable.get('version')!r} vs "
            f".claude-plugin/plugin.json {claude.get('version')!r}"
        )


def check_agent_plugins_schema(path: str, manifest: dict, errors: list[str]) -> None:
    """Report every violation of the Agent Plugins 1.0.0 plugin.json schema, one line per field."""
    try:
        from jsonschema import Draft202012Validator  # imported here: publish_release.py loads this module too
    except ImportError:
        errors.append(f"{path}: cannot validate against the Agent Plugins schema: the jsonschema package is "
                      "not installed (run `python -m pip install --group dev`)")
        return
    try:
        schema = json.loads(AGENT_PLUGINS_SCHEMA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{AGENT_PLUGINS_SCHEMA_FILE}: cannot read the Agent Plugins schema ({exc})")
        return
    if schema.get("$id") != AGENT_PLUGINS_SCHEMA:
        errors.append(f"{AGENT_PLUGINS_SCHEMA_FILE}: $id is {schema.get('$id')!r}, expected {AGENT_PLUGINS_SCHEMA}")
        return
    validator = Draft202012Validator(schema)
    for error in sorted(validator.iter_errors(manifest), key=lambda e: [str(p) for p in e.absolute_path]):
        field = "/".join(str(p) for p in error.absolute_path) or "(top level)"
        errors.append(f"{path}: {field}: {error.message} (Agent Plugins 1.0.0 schema, `{error.validator}`)")


def single_entry(path: str, data: dict, errors: list[str]) -> dict:
    if data.get("name") != MARKETPLACE_NAME:
        errors.append(f"{path}: marketplace name must be {MARKETPLACE_NAME!r}")
    plugins = data.get("plugins")
    if not isinstance(plugins, list):
        errors.append(f"{path}: `plugins` must be a list")
        return {}
    if not all(isinstance(p, dict) for p in plugins):
        errors.append(f"{path}: every entry in `plugins` must be an object")
    entries = [p for p in plugins if isinstance(p, dict) and p.get("name") == PLUGIN_NAME]
    if len(entries) != 1 or len(plugins) != 1:
        errors.append(f"{path}: must list exactly one plugin, {PLUGIN_NAME!r} (found {len(plugins)} entries)")
        return entries[0] if entries else {}
    return entries[0]


def check_marketplaces(errors: list[str]) -> None:
    path = ".claude-plugin/marketplace.json"
    data = load_json(path, errors)
    if data is not None:
        entry = single_entry(path, data, errors)
        if entry:
            check_source(path, entry, "github", errors)
        if entry and "version" in entry:
            errors.append(f"{path}: set the version in .claude-plugin/plugin.json only")
        if not isinstance(data.get("owner"), dict) or not data["owner"].get("name"):
            errors.append(f"{path}: owner.name is required")

    path = ".agents/plugins/marketplace.json"
    data = load_json(path, errors)
    if data is not None:
        interface = data.get("interface")
        if interface is not None and not isinstance(interface, dict):
            errors.append(f"{path}: `interface` must be an object")
        elif isinstance(interface, dict) and "displayName" in interface and not (
                isinstance(interface["displayName"], str) and interface["displayName"].strip()):
            errors.append(f"{path}: interface.displayName must be a non-empty string")
        entry = single_entry(path, data, errors)
        if entry:
            check_codex_entry(path, entry, errors)


def check_source(path: str, entry: dict, kind: str, errors: list[str]) -> None:
    """The entry must install the repository of plugin.json at the release tag of its version.

    kind is the host's form of a Git source: "github" (Claude Code,
    https://code.claude.com/docs/en/plugins/marketplace-reference) or "url" (Codex,
    https://developers.openai.com/codex/plugins/build).
    """
    manifest = load_json("plugin.json", [])  # check_manifests reports its problems
    repository = str((manifest or {}).get("repository", ""))
    location = {"repo": repository.removeprefix("https://github.com/")} if kind == "github" else {"url": f"{repository}.git"}
    expected = {"source": kind, **location, "ref": f"v{(manifest or {}).get('version')}"}
    if entry.get("source") != expected:
        errors.append(f"{path}: source must be {json.dumps(expected)} (this repository at the release tag of "
                      f"plugin.json), found {json.dumps(entry.get('source'))}")


def check_codex_entry(path: str, entry: dict, errors: list[str]) -> None:
    check_source(path, entry, "url", errors)
    policy = entry.get("policy")
    if not isinstance(policy, dict):
        errors.append(f"{path}: `policy` must be an object with installation and authentication "
                      "(policy.installation, policy.authentication and category are required)")
    else:
        for key, allowed in (("installation", CODEX_INSTALLATION_POLICIES),
                             ("authentication", CODEX_AUTHENTICATION_POLICIES)):
            if policy.get(key) not in allowed:
                errors.append(f"{path}: policy.{key} must be one of {', '.join(allowed)}, found {policy.get(key)!r}")
    category = entry.get("category")
    if not (isinstance(category, str) and category.strip()):
        errors.append(f"{path}: category must be a non-empty string, found {category!r}")


GENERATORS = (  # each one's --check exits 1 when its generated files are out of date
    ROOT / "scripts" / "build_rule_install_commands.py",
    ROOT / "scripts" / "build_skill_catalog.py",
    ROOT / "scripts" / "build_profile_assets.py",
    ROOT / "tools" / "sync_skill_tools.py",
)
HOOK_EVENTS = {"UserPromptSubmit", "PostToolUse", "Stop"}
PLUGIN_ROOT_VARIABLE = "${CLAUDE_PLUGIN_ROOT}/"


def check_generated(errors: list[str]) -> None:
    for generator in GENERATORS:
        if not generator.is_file():
            errors.append(f"{generator.relative_to(ROOT)}: missing generator")
            continue
        result = subprocess.run([sys.executable, "-B", str(generator), "--check"], cwd=ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            errors.append((result.stdout + result.stderr).strip())


INSTALL_KEYS = {
    ("claude-code", "project", "rule-file"), ("claude-code", "user", "rule-file"),
    ("claude-code", "project", "claude-md"), ("claude-code", "user", "claude-md"),
    ("codex", "project", "agents-md"), ("codex", "user", "agents-md"),
}


def profile_errors(installable: dict[str, bool], assets: set[str], commands: dict[str, set]) -> list[str]:
    """installable: profile id -> its `installable`; assets: release file names the packager builds;
    commands: profile id -> the (host, scope, target) of each of its install commands."""
    errors = []
    for pid, alone in sorted(installable.items()):
        if alone and f"{pid}.profile.md" not in assets:
            errors.append(f"profiles/{pid}.json: no release file {pid}.profile.md (scripts/package_skills.py)")
        if alone and commands.get(pid) != INSTALL_KEYS:
            errors.append(f"profiles/{pid}.json: docs/rule-install-commands.json needs one install command for each "
                          f"of {len(INSTALL_KEYS)} destinations, found {sorted(commands.get(pid, set()))}")
        if not alone and (f"{pid}.profile.md" in assets or pid in commands):
            errors.append(f"profiles/{pid}.json: cannot be applied alone but has a release file or install commands")
    for pid in sorted(set(commands) - set(installable)):
        errors.append(f"docs/rule-install-commands.json: install commands for unknown profile {pid}")
    return errors


def check_profiles(errors: list[str]) -> None:
    installable = {}
    for path in sorted((ROOT / "profiles").glob("*.json")):
        data = load_json(str(path.relative_to(ROOT)), errors)
        if data is not None:
            installable[path.stem] = data.get("installable") is True
    try:
        assets = set(discover(ROOT).assets)
    except PackagingError as exc:
        errors += [f"release files: {message}" for message in exc.messages]
        return
    data = load_json("docs/rule-install-commands.json", errors)
    if data is None:
        return
    entries = data.get("profiles")
    if not isinstance(entries, list):
        errors.append("docs/rule-install-commands.json: `profiles` must be a list")
        return
    commands = {e.get("id"): {(i.get("host"), i.get("scope"), i.get("target")) for i in e.get("installs", [])}
                for e in entries if isinstance(e, dict)}
    errors += profile_errors(installable, assets, commands)


def check_hooks_and_commands(files: list[str], errors: list[str]) -> None:
    """hooks/hooks.json registers only commands that ship with the plugin.

    Both hosts read hooks/hooks.json at the plugin root (Claude Code: plugins reference, Hooks; Codex: hooks,
    Plugin-provided hooks) and set CLAUDE_PLUGIN_ROOT for the command, so a hook command must name a published
    file through that variable.
    """
    hooks = load_json("hooks/hooks.json", errors)
    if hooks is not None:
        events = hooks.get("hooks")
        if not isinstance(events, dict) or set(events) != HOOK_EVENTS:
            errors.append(f"hooks/hooks.json: `hooks` must register exactly {', '.join(sorted(HOOK_EVENTS))}")
            events = events if isinstance(events, dict) else {}
        for event, groups in events.items():
            for group in groups if isinstance(groups, list) else []:
                for hook in group.get("hooks", []) if isinstance(group, dict) else []:
                    command = hook.get("command", "") if isinstance(hook, dict) else ""
                    targets = re.findall(r'\$\{CLAUDE_PLUGIN_ROOT\}/([^"\s]+)', command)
                    if hook.get("type") != "command" or not targets:
                        errors.append(f"hooks/hooks.json: {event}: each hook must be a command that runs a plugin file "
                                      f"through {PLUGIN_ROOT_VARIABLE}")
                    for target in targets:
                        if target not in files:
                            errors.append(f"hooks/hooks.json: {event}: {target} is not published with the plugin")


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
    files = published_files()
    skills = check_inventory(files, errors)
    check_manifests(errors)
    check_marketplaces(errors)
    check_generated(errors)
    check_profiles(errors)
    check_hooks_and_commands(files, errors)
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
