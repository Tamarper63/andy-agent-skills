"""Read a SKILL.md's frontmatter and check it against the Agent Skills specification.

Specification: https://agentskills.io/specification. Used by scripts/validate_skills.py and
scripts/build_skill_catalog.py; needs PyYAML (pyproject.toml, `dev` group). scripts/package_skills.py
does not use it: packaging runs on the standard library alone.

    read_frontmatter(skill_dir)            the frontmatter as a dict; SkillError when there is none
    frontmatter_errors(frontmatter, folder)  every rule the frontmatter breaks; empty when valid

The specification leaves three points open. This repository decides them as follows:
- Field names: only the fields the specification defines; other properties belong in `metadata`.
- `name`: ASCII a-z and 0-9, the characters the specification lists. Release archives and website
  URLs are built from the name.
- YAML: values keep the type YAML gives them, so `version: 1.0` is a number and is refused where the
  specification asks for a string. Repeated keys, anchors, aliases and tags are refused, because
  readers differ in how they treat them.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

SKILL_FILE = "SKILL.md"
# From the first line, `---`, to the next line that is exactly `---`; a `---` inside a line is text.
FRONTMATTER = re.compile(r"---\n(.*?)^---(?:\n|\Z)", re.DOTALL | re.MULTILINE)
FIELDS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


class SkillError(Exception):
    """The skill has no SKILL.md, or its frontmatter cannot be read."""


class FrontmatterLoader(yaml.SafeLoader):
    """PyYAML's safe loader, which also refuses what the module description lists."""

    def compose_node(self, parent, index):
        event = self.peek_event()
        if getattr(event, "anchor", None) or getattr(event, "tag", None):
            raise yaml.composer.ComposerError(None, None, "anchors, aliases and tags are not allowed", event.start_mark)
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = set()
        for key, _ in node.value:
            if key.tag != "tag:yaml.org,2002:str":
                raise yaml.constructor.ConstructorError(None, None, "a key is not a string", key.start_mark)
            if key.value in keys:
                raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key.value!r}", key.start_mark)
            keys.add(key.value)
        return super().construct_mapping(node, deep)


def read_frontmatter(skill_dir: Path) -> dict:
    if not skill_dir.is_dir():
        raise SkillError(f"not a directory: {skill_dir}")
    # Compared by name, because a case-insensitive file system would also open skill.md.
    skill_md = next((path for path in skill_dir.iterdir() if path.name == SKILL_FILE), None)
    if skill_md is None or not skill_md.is_file():
        raise SkillError(f"missing {SKILL_FILE}")
    try:
        content = skill_md.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SkillError(f"{SKILL_FILE} is not valid UTF-8 ({exc.reason} at byte {exc.start})") from None
    match = FRONTMATTER.match(content)
    if not match:
        raise SkillError(f"{SKILL_FILE} must start with YAML frontmatter between two `---` lines")
    try:
        frontmatter = yaml.load(match.group(1), Loader=FrontmatterLoader)
    except (yaml.YAMLError, ValueError) as exc:  # ValueError: a value such as 2026-99-99, read as a date
        raise SkillError(f"invalid YAML frontmatter: {yaml_problem(exc)}") from None
    if not isinstance(frontmatter, dict):
        raise SkillError("the frontmatter must be a YAML mapping")
    return frontmatter


def yaml_problem(exc: Exception) -> str:
    """The parser's message on one line, with the line of SKILL.md it refers to."""
    mark = getattr(exc, "problem_mark", None)
    problem = getattr(exc, "problem", None) or " ".join(str(exc).split())
    return f"{problem} (line {mark.line + 2})" if mark else problem  # + 2: counted from 0, after the first ---


def frontmatter_errors(frontmatter: dict, folder: str) -> list[str]:
    errors = []
    unknown = sorted(set(frontmatter) - set(FIELDS))
    if unknown:
        errors.append(f"unexpected fields: {', '.join(unknown)} (the specification defines {', '.join(FIELDS)})")

    name = frontmatter.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name) or len(name) > MAX_NAME_LENGTH:
        errors.append(f"`name` must be 1-{MAX_NAME_LENGTH} characters: lowercase a-z, 0-9 and single hyphens, not at "
                      f"the start or end; found {name!r}")
    elif name != folder:
        errors.append(f"`name` {name!r} does not match its folder {folder!r}")

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append(f"`description` must be a non-empty string; found {description!r}")
    elif len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(f"`description` has {len(description)} characters; the limit is {MAX_DESCRIPTION_LENGTH}")

    for field in ("license", "allowed-tools"):
        if field in frontmatter and not isinstance(frontmatter[field], str):
            errors.append(f"`{field}` must be a string; found {frontmatter[field]!r}")

    if "metadata" in frontmatter:
        metadata = frontmatter["metadata"]
        if not isinstance(metadata, dict):
            errors.append(f"`metadata` must be a mapping; found {metadata!r}")
        else:
            errors += [f"`metadata.{key}` must be a string (quote numbers and dates); found {value!r}"
                       for key, value in metadata.items() if not isinstance(value, str)]
    return errors
