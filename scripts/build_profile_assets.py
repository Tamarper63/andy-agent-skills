#!/usr/bin/env python3
"""Check the profiles and generate the parts of their pages that come from the profile data.

Usage:
    python scripts/build_profile_assets.py           # write the generated sections
    python scripts/build_profile_assets.py --check   # exit 1 if a profile is invalid or a section is out of date
    python scripts/build_profile_assets.py --root DIR [--check]   # another checkout (used by the tests)

Sources (edited by hand, only read here):
    profiles/<id>.json                 one profile each (format andy-agent-skills/profile)
    policies/evidence-policies.json    each rule's kind, evidence boundary, requirements and conflicts
    rules/<slug>.md                    the rule texts; rules/README.md gives each rule's title
    skills/<id>/SKILL.md               only whether a skill named in compatible_skills exists

Generated (the section between the GENERATED markers; the rest of each page is hand-written):
    profiles/<id>.md   for every profile that can be applied alone (`installable`): the components in load
                       order, how to apply them by hand in Claude Code, Codex and chat, what not to combine
                       them with, known issues and related skills
    profiles/README.md the table of all profiles

A profile is applied by hand: each rule is installed with its own command (docs/rule-install-commands.md),
in the profile's order. Nothing here installs, records or enforces anything.

Checks (every run; any error means exit 1 and nothing written):
    - the JSON files are strict JSON, in their format, with exactly the known fields;
    - every component is known, its rule file exists, and every rule has a title in rules/README.md;
    - `extends` names a known profile without a cycle, and no component is listed twice after resolution;
    - a profile that can be applied alone has exactly one evidence policy (rules/instruction-hierarchy-
      and-evidence-boundary.md, rule 3), equal to its `evidence_policy`, no two components that conflict,
      at most one evidence boundary, every `requires` component loaded earlier, and exactly one component
      of each `requires_one_of`;
    - conflicts_with is symmetric, and every skill in compatible_skills exists.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from strict_json import InvalidJSON, read_json  # noqa: E402  (same folder; not a package)

BEGIN = "<!-- BEGIN GENERATED: {name} (scripts/build_profile_assets.py) -->"
END = "<!-- END GENERATED: {name} -->"
PROFILE_FORMAT = "andy-agent-skills/profile"
POLICIES_FORMAT = "andy-agent-skills/evidence-policies"
PROFILE_FIELDS = {"format", "format_version", "id", "title", "installable", "extends", "components",
                  "evidence_policy", "compatible_skills", "known_issues"}
COMPONENT_FIELDS = {"id", "rule_file", "kind", "evidence_boundary", "requires", "requires_one_of", "conflicts_with"}
KINDS = ("evidence-policy", "confidence", "layer")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
INSTALL = "../docs/rule-install-commands.md"


class Catalog:
    """The profiles, the rule metadata of evidence-policies.json and the rule titles, read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.errors: list[str] = []
        policies = self._read(root / "policies" / "evidence-policies.json", POLICIES_FORMAT)
        self.boundaries = set((policies or {}).get("evidence_boundaries") or {})
        self.components: dict[str, dict] = {}
        for item in (policies or {}).get("components", []):
            cid = item.get("id")
            if cid in self.components:
                self.errors.append(f"evidence-policies.json: component {cid} is listed twice")
            self.components[cid] = item
        self.profiles: dict[str, dict] = {}
        for path in sorted((root / "profiles").glob("*.json")):
            data = self._read(path, PROFILE_FORMAT)
            if data is None:
                continue
            if data.get("id") != path.stem:
                self.errors.append(f"profiles/{path.name}: id {data.get('id')!r} does not match the file name")
                continue
            self.profiles[path.stem] = data
        readme = root / "rules" / "README.md"
        text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
        self.titles = dict((slug, title) for title, slug in re.findall(r"^### \[(.+?)\]\(([a-z0-9-]+)\.md\)$", text, re.M))

    def _read(self, path: Path, form: str) -> dict | None:
        where = path.relative_to(self.root)
        try:
            data = read_json(path)
        except (OSError, InvalidJSON) as exc:
            self.errors.append(f"{where}: {exc}")
            return None
        if not isinstance(data, dict) or data.get("format") != form or data.get("format_version") != 1:
            self.errors.append(f"{where}: not {form} format_version 1")
            return None
        return data

    def resolve(self, pid: str, seen: tuple = ()) -> list[str]:
        """Component ids in load order: the base's components, then the profile's own."""
        if pid in seen:
            raise ValueError(f"profile {pid}: `extends` forms a cycle")
        if pid not in self.profiles:
            raise ValueError(f"profile {seen[-1] if seen else pid}: extends unknown profile {pid}")
        profile = self.profiles[pid]
        base = profile.get("extends")
        components = (self.resolve(base, seen + (pid,)) if base else []) + list(profile.get("components", []))
        duplicates = sorted({c for c in components if components.count(c) > 1})
        if duplicates:
            raise ValueError(f"profile {pid}: component listed twice: {', '.join(duplicates)}")
        return components

    def origin(self, pid: str) -> dict[str, str]:
        """component id -> the profile that adds it."""
        profile = self.profiles[pid]
        result = self.origin(profile["extends"]) if profile.get("extends") else {}
        result.update({c: pid for c in profile.get("components", [])})
        return result

    def validate(self) -> list[str]:
        errors = list(self.errors)
        for cid, item in self.components.items():
            unknown = sorted(set(item) - COMPONENT_FIELDS)
            if unknown:
                errors.append(f"component {cid}: unknown fields {', '.join(unknown)}")
            if item.get("kind") not in KINDS:
                errors.append(f"component {cid}: kind must be {', '.join(KINDS)}")
            if item.get("evidence_boundary") not in (None, *self.boundaries):
                errors.append(f"component {cid}: unknown evidence_boundary {item.get('evidence_boundary')!r}")
            if not (self.root / str(item.get("rule_file"))).is_file():
                errors.append(f"component {cid}: rule file {item.get('rule_file')} not found")
            elif Path(str(item["rule_file"])).stem not in self.titles:
                errors.append(f"component {cid}: rules/README.md has no '### [Title]({cid}.md)' entry")
            for other in item.get("conflicts_with", []) + item.get("requires", []) + item.get("requires_one_of", []):
                if other not in self.components:
                    errors.append(f"component {cid}: names unknown component {other}")
            for other in item.get("conflicts_with", []):
                if cid not in self.components.get(other, {}).get("conflicts_with", []):
                    errors.append(f"component {cid}: conflicts_with {other}, but {other} does not list {cid}")
        for pid, profile in sorted(self.profiles.items()):
            missing = sorted(PROFILE_FIELDS - set(profile))
            unknown = sorted(set(profile) - PROFILE_FIELDS)
            if missing:
                errors.append(f"profile {pid}: missing fields {', '.join(missing)}")
            if unknown:
                errors.append(f"profile {pid}: unknown fields {', '.join(unknown)}")
            if not ID.fullmatch(pid):
                errors.append(f"profile {pid}: id must be lowercase a-z, 0-9 and single hyphens")
            for skill in profile.get("compatible_skills", []):
                if not (self.root / "skills" / str(skill.get("skill")) / "SKILL.md").is_file():
                    errors.append(f"profile {pid}: compatible skill {skill.get('skill')} not found in skills/")
            try:
                components = self.resolve(pid)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            unknown = [c for c in components if c not in self.components]
            if unknown:
                errors.append(f"profile {pid}: unknown components {', '.join(unknown)}")
                continue
            if not profile.get("installable"):
                continue
            policies = [c for c in components if self.components[c]["kind"] == "evidence-policy"]
            if len(policies) != 1:
                errors.append(f"profile {pid}: needs exactly one evidence policy; found {', '.join(policies) or 'none'}")
            elif profile.get("evidence_policy") != policies[0]:
                errors.append(f"profile {pid}: evidence_policy is {profile.get('evidence_policy')!r}, "
                              f"components give {policies[0]!r}")
            for i, a in enumerate(components):
                for b in components[i + 1:]:
                    if b in self.components[a].get("conflicts_with", []):
                        errors.append(f"profile {pid}: {a} conflicts with {b}")
            boundaries = sorted({self.components[c]["evidence_boundary"] for c in components
                                 if self.components[c].get("evidence_boundary")})
            if len(boundaries) > 1:
                errors.append(f"profile {pid}: more than one evidence boundary would be active ({', '.join(boundaries)}); "
                              "rules/instruction-hierarchy-and-evidence-boundary.md, rule 3, allows exactly one")
            for c in components:
                for needed in self.components[c].get("requires", []):
                    if needed not in components:
                        errors.append(f"profile {pid}: {c} requires {needed}")
                    elif components.index(needed) > components.index(c):
                        errors.append(f"profile {pid}: {needed} must load before {c}")
                one_of = self.components[c].get("requires_one_of", [])
                if one_of and len([x for x in one_of if x in components]) != 1:
                    errors.append(f"profile {pid}: {c} requires exactly one of {', '.join(one_of)}")
        return errors


def replace_section(text: str, name: str, content: str, where: str) -> str:
    begin, end = BEGIN.format(name=name), END.format(name=name)
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError(f"{where}: needs exactly one pair of markers\n  {begin}\n  {end}")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{begin}\n{content.rstrip()}\n{end}{tail}"


def apply_by_hand(catalog: Catalog, pid: str, components: list[str]) -> list[str]:
    """The manual procedure: each rule's install command, in load order, to one destination."""
    lines = ["**Apply by hand.** Install every rule below to the same destination, in this order, with the command for "
             f"your host and scope from [Rule install commands]({INSTALL}). A rule that is already installed there "
             "prints `Already installed` and is not written twice.", ""]
    lines += [f"{i}. [{catalog.titles[c]}]({INSTALL}#{c})" for i, c in enumerate(components, 1)]
    lines += [
        "",
        "- **Claude Code:** the rule-file commands write each rule to `.claude/rules/` (this project) or to "
        "`$CLAUDE_CONFIG_DIR/rules/`, default `~/.claude/rules/` (all your projects). The CLAUDE.md commands append "
        "to one `CLAUDE.md` in the order you run them; use them when the order must be kept in one file. Claude Code "
        "does not document the order in which it loads the files in `.claude/rules/`; no rule text here refers to "
        "another rule's position.",
        "- **Codex:** the commands append to the same `AGENTS.md`, or to `AGENTS.override.md` when that file is not "
        "empty, in the order you run them (this project, or `$CODEX_HOME`, default `~/.codex`, for all your projects).",
        "- **Chat assistants:** paste the rule texts in this order into the project or custom instructions, or at the "
        "start of the conversation.",
        "",
        "Start a new session, then check that every rule loaded: [Installation › Rules](../docs/installation.md#rules).",
    ]
    return lines


def components_section(catalog: Catalog, pid: str) -> str:
    profile = catalog.profiles[pid]
    components = catalog.resolve(pid)
    origin = catalog.origin(pid)
    rows = ["| Order | Rule | Kind | Evidence boundary | Added by |", "|---|---|---|---|---|"]
    for i, c in enumerate(components, 1):
        item = catalog.components[c]
        added = "this profile" if origin[c] == pid else f"[{origin[c]}]({origin[c]}.json)"
        rows.append(f"| {i} | [{c}](../{item['rule_file']}) | {item['kind']} | "
                    f"{item.get('evidence_boundary') or '-'} | {added} |")
    lines = [
        f"Profile `{pid}`, defined in [{pid}.json]({pid}.json)"
        + (f", extends [{profile['extends']}]({profile['extends']}.json)." if profile.get("extends") else "."),
        "",
        f"**Evidence policy:** [{profile['evidence_policy']}](../rules/{profile['evidence_policy']}.md) "
        f"(exactly one, as rules/instruction-hierarchy-and-evidence-boundary.md requires).",
        "",
        "**Components, in load order:**",
        "",
        *rows,
        "",
        *apply_by_hand(catalog, pid, components),
    ]
    if profile.get("known_issues"):
        lines += ["", "**Known issues:**", ""] + [f"- {item}" for item in profile["known_issues"]]
    if profile.get("compatible_skills"):
        lines += ["", "**Skills:**", ""] + [f"- [{s['skill']}](../skills/{s['skill']}/SKILL.md): {s['note']}"
                                            for s in profile["compatible_skills"]]
    return "\n".join(lines)


def readme_section(catalog: Catalog) -> str:
    rows = ["| Profile | Extends | Evidence policy | Components in load order |", "|---|---|---|---|"]
    for pid, p in sorted(catalog.profiles.items(), key=lambda kv: (kv[1]["installable"], kv[0])):
        name = (f"[{p['title']}]({pid}.md)" if p["installable"]
                else f"{p['title']} ([`{pid}`]({pid}.json), not applied alone)")
        rows.append(f"| {name} | {p.get('extends') or '-'} | {p.get('evidence_policy') or '-'} | "
                    + ", ".join(catalog.resolve(pid)) + " |")
    return "\n".join(rows)


def build(root: Path) -> tuple[dict[Path, bytes], list[str]]:
    """(wanted contents of the generated files, errors). Reads only."""
    catalog = Catalog(root)
    errors = catalog.validate()
    if errors:
        return {}, errors
    wanted: dict[Path, bytes] = {}
    pages = [(root / "profiles" / f"{pid}.md", "profile-components", components_section(catalog, pid))
             for pid, profile in sorted(catalog.profiles.items()) if profile["installable"]]
    pages.append((root / "profiles" / "README.md", "profiles-table", readme_section(catalog)))
    for path, name, content in pages:
        where = str(path.relative_to(root))
        if not path.is_file():
            errors.append(f"{where}: missing; every profile that can be applied alone needs a hand-written page "
                          "with the generated markers")
            continue
        try:
            wanted[path] = replace_section(path.read_text(encoding="utf-8"), name, content, where).encode("utf-8")
        except ValueError as exc:
            errors.append(str(exc))
    return wanted, errors


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check the profiles and generate the page sections derived from them.")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a section is out of date")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="repository root (default: this script's repository)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        wanted, errors = build(root)
    except (OSError, ValueError) as exc:
        wanted, errors = {}, [str(exc)]
    if errors:
        for message in errors:
            print(f"error: {message}")
        return 1
    stale = [path for path, content in sorted(wanted.items()) if path.read_bytes() != content]
    if args.check:
        for path in stale:
            print(f"error: {path.relative_to(root)} is out of date; run python scripts/build_profile_assets.py")
        print("profiles are valid and their pages are current" if not stale else f"{len(stale)} pages out of date")
        return 1 if stale else 0
    for path in stale:
        path.write_bytes(wanted[path])
    print(f"profiles are valid; {len(stale)} pages written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
