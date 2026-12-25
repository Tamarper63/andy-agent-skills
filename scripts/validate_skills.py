"""Validate every Skill under skills/.

Checks, per skill directory:
  1. Agent Skills specification checks (scripts/skill_spec.py): SKILL.md and its YAML
     frontmatter, the fields and their types, name format, name matching the directory,
     length limits.
  2. Repository checks:
     - every relative Markdown link in SKILL.md resolves to a file inside the skill;
     - every file in the skill other than SKILL.md and agents/ is linked from
       SKILL.md, because an agent learns of a supporting file only through SKILL.md;
     - SKILL.md has no `compatibility` field (optional in the specification). What a skill
       needs in order to run belongs in its instructions, and the access people need to know
       about is documented once, in catalog/skills.json;
     - `description` has at most 200 characters: a repository convention that keeps descriptions short
       (the specification and Claude.ai both allow 1,024).
  3. Output and enforcement checks:
     - scripts/answer-contract.json, when present, is a valid answer contract for this skill: strict
       JSON, the documented fields and values, regular expressions that compile, and for a workflow,
       `specialists` naming skills of this repository. hooks/completion_gate.py and tools/check_answer.py
       read it;
     - SKILL.md and references/*.md spell the output markers exactly as policies/output-conventions.json
       defines them (NOT_VERIFIED or Insufficient-Evidence fail), so skills and checks use one vocabulary;
     - the shared tools a skill links (scripts/<tool> where tools/<tool> exists) are current copies of
       their single source (tools/sync_skill_tools.py).

Usage (after `python -m pip install --group dev`):
  python scripts/validate_skills.py                  # every skill under skills/
  python scripts/validate_skills.py skills/<name>    # selected skills

Exit status: 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_spec import SkillError, frontmatter_errors, read_frontmatter  # noqa: E402  (same folder; not a package)

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
import andy_common  # noqa: E402  (the shared tools' single source)
import check_answer  # noqa: E402
import sync_skill_tools  # noqa: E402

SKILLS_DIR = REPO_ROOT / "skills"
LINK_PATTERN = re.compile(r"\]\(([^)\s]+)\)")
NOT_LINKED_DIRS = {"agents"}  # host metadata such as agents/openai.yaml, read by the host, not via SKILL.md
IGNORED_FILES = {"SKILL.md", ".DS_Store"}
# Repository convention, stricter than the 1,024 characters that the specification (scripts/skill_spec.py)
# and Claude.ai (https://support.claude.com/en/articles/12512198-how-to-create-custom-skills, checked
# 2026-12-19) allow: a short description keeps skill selection readable when many skills are installed.
DESCRIPTION_LENGTH_CONVENTION = 200


def relative_links(skill_md: Path) -> list[str]:
    links = LINK_PATTERN.findall(skill_md.read_text(encoding="utf-8", errors="replace"))
    return [
        link.split("#", 1)[0]
        for link in links
        if "://" not in link and not link.startswith(("#", "mailto:"))
    ]


def skill_errors(skill_dir: Path) -> list[str]:
    try:
        frontmatter = read_frontmatter(skill_dir)
        spec = frontmatter_errors(frontmatter, skill_dir.name)
    except SkillError as exc:
        frontmatter, spec = {}, [str(exc)]
    return [f"spec: {message}" for message in spec] + \
           [f"repo: {message}" for message in repository_errors(skill_dir, frontmatter)] + \
           [f"checks: {message}" for message in enforcement_errors(skill_dir, frontmatter)]


def repository_errors(skill_dir: Path, frontmatter: dict) -> list[str]:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return []  # the specification check reports a missing SKILL.md
    root = skill_dir.resolve()
    errors: list[str] = []
    if "compatibility" in frontmatter:
        errors.append("remove `compatibility` from SKILL.md: document access in catalog/skills.json")
    description = frontmatter.get("description")
    if isinstance(description, str) and len(description) > DESCRIPTION_LENGTH_CONVENTION:
        errors.append(f"`description` has {len(description)} characters; this repository's convention is at most "
                      f"{DESCRIPTION_LENGTH_CONVENTION} (the specification allows 1,024)")
    linked: set[Path] = set()
    for link in relative_links(skill_md):
        target = (skill_dir / link).resolve()
        if not target.is_relative_to(root):
            errors.append(f"link leaves the skill directory: {link}")
        elif not target.is_file():
            errors.append(f"broken link: {link}")
        else:
            linked.add(target)
    for path in sorted(skill_dir.rglob("*")):
        relative = path.relative_to(skill_dir)
        if not path.is_file() or path.name in IGNORED_FILES or relative.parts[0] in NOT_LINKED_DIRS:
            continue
        if path.resolve() not in linked:
            errors.append(f"supporting file not linked from SKILL.md: {relative.as_posix()}")
    return errors


CONTRACT_FIELDS = {"format", "format_version", "skill", "role", "specialists", "confidence", "stop_allowed", "severity",
                   "locators", "result_check", "require", "forbid", "answer"}
CONTRACT_VALUES = {"role": ("skill", "workflow"), "confidence": ("required", "optional", "forbidden"),
                   "locators": ("verify", "strict", "off"), "answer": ("report", "text")}


def contract_errors(skill_dir: Path, frontmatter: dict) -> list[str]:
    path = skill_dir / "scripts" / "answer-contract.json"
    if not path.is_file():
        return []
    try:
        contract = andy_common.read_json(path)
    except (OSError, andy_common.InvalidJSON) as exc:
        return [f"scripts/answer-contract.json: {exc}"]
    errors = []
    if not isinstance(contract, dict):
        return ["scripts/answer-contract.json must be a JSON object"]
    if contract.get("format") != check_answer.CONTRACT_FORMAT or contract.get("format_version") != 1:
        errors.append(f"answer contract: format must be {check_answer.CONTRACT_FORMAT!r}, format_version 1")
    unknown = sorted(set(contract) - CONTRACT_FIELDS)
    if unknown:
        errors.append(f"answer contract: unknown fields {', '.join(unknown)}")
    if contract.get("skill") != skill_dir.name:
        errors.append(f"answer contract: skill {contract.get('skill')!r} is not {skill_dir.name!r}")
    for field, allowed in CONTRACT_VALUES.items():
        if field in contract and contract[field] not in allowed:
            errors.append(f"answer contract: {field} must be one of {', '.join(allowed)}")
    for field in ("stop_allowed", "severity"):
        if field in contract and not isinstance(contract[field], bool):
            errors.append(f"answer contract: {field} must be true or false")
    if "specialists" in contract:
        # Read by hooks/completion_gate.py: a workflow's contract replaces those of the skills named here.
        names = contract["specialists"]
        if contract.get("role") != "workflow":
            errors.append("answer contract: only a workflow contract names `specialists`")
        elif not isinstance(names, list) or not names or len(set(map(str, names))) != len(names) \
                or any(not isinstance(n, str) or not (skill_dir.parent / n / "SKILL.md").is_file() for n in names):
            errors.append("answer contract: `specialists` must list, once each, skills of this repository")
    if contract.get("result_check") is not None and not re.fullmatch(r"[a-z_]+", str(contract["result_check"])):
        errors.append("answer contract: result_check must be a check name (a-z and _) or null")
    for field in ("require", "forbid"):
        for rule in contract.get(field, []):
            if not isinstance(rule, dict) or not isinstance(rule.get("pattern"), str) or not isinstance(rule.get("message"), str):
                errors.append(f"answer contract: every {field} rule needs `pattern` and `message` strings")
                continue
            try:
                re.compile(rule["pattern"])
            except re.error as exc:
                errors.append(f"answer contract: {field} pattern {rule['pattern']!r} does not compile: {exc}")
    return errors


def vocabulary_errors(skill_dir: Path) -> list[str]:
    conventions = andy_common.read_json(REPO_ROOT / "policies" / "output-conventions.json")
    errors = []
    for path in [skill_dir / "SKILL.md", *sorted((skill_dir / "references").glob("*.md"))]:
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            errors += [f"{path.relative_to(skill_dir).as_posix()}: {e}" for e in check_answer.misspelt_markers(text, conventions)]
    return errors


def enforcement_errors(skill_dir: Path, frontmatter: dict) -> list[str]:
    if not (skill_dir / "SKILL.md").is_file():
        return []
    return contract_errors(skill_dir, frontmatter) + vocabulary_errors(skill_dir) + sync_skill_tools.skill_problems(skill_dir)


def display_name(skill_dir: Path) -> str:
    return str(skill_dir.relative_to(REPO_ROOT)) if skill_dir.is_relative_to(REPO_ROOT) else str(skill_dir)


def main(arguments: list[str]) -> int:
    if arguments:
        skill_dirs = [Path(argument).resolve() for argument in arguments]
    else:
        skill_dirs = sorted(path for path in SKILLS_DIR.iterdir() if path.is_dir())
    if not skill_dirs:
        print(f"No skill directories found in {SKILLS_DIR}")
        return 1

    failed = 0
    for skill_dir in skill_dirs:
        errors = skill_errors(skill_dir)
        if errors:
            failed += 1
            print(f"FAIL {display_name(skill_dir)}")
            for message in errors:
                print(f"  - {message}")
        else:
            print(f"ok   {display_name(skill_dir)}")

    print(f"\n{len(skill_dirs) - failed} of {len(skill_dirs)} skills passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
