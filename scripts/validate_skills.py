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
     - `description` has at most 200 characters, so that the skill's ZIP can be uploaded to Claude.ai.

Usage (after `pip install -r scripts/requirements.txt`):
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
SKILLS_DIR = REPO_ROOT / "skills"
LINK_PATTERN = re.compile(r"\]\(([^)\s]+)\)")
NOT_LINKED_DIRS = {"agents"}  # host metadata such as agents/openai.yaml, read by the host, not via SKILL.md
IGNORED_FILES = {"SKILL.md", ".DS_Store"}
# Claude.ai's limit for an uploaded skill, lower than the specification's 1,024 (scripts/skill_spec.py):
# https://support.claude.com/en/articles/12512198-how-to-create-custom-skills
CLAUDE_AI_DESCRIPTION_LENGTH = 200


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
           [f"repo: {message}" for message in repository_errors(skill_dir, frontmatter)]


def repository_errors(skill_dir: Path, frontmatter: dict) -> list[str]:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return []  # the specification check reports a missing SKILL.md
    root = skill_dir.resolve()
    errors: list[str] = []
    if "compatibility" in frontmatter:
        errors.append("remove `compatibility` from SKILL.md: document access in catalog/skills.json")
    description = frontmatter.get("description")
    if isinstance(description, str) and len(description) > CLAUDE_AI_DESCRIPTION_LENGTH:
        errors.append(f"`description` has {len(description)} characters; Claude.ai accepts at most "
                      f"{CLAUDE_AI_DESCRIPTION_LENGTH}")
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
