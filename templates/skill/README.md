# Skill template

**Status: Planned — not implemented.**

This directory is reserved for a starting template for new skills in `skills/`. It contains no template yet.

Until it is added, the requirements for a skill are:

- the [Agent Skills specification](https://agentskills.io/specification), which `scripts/validate_skills.py` checks;
- the classification criteria for skills in [Content Types](../../docs/content-types.md);
- the existing skills in [`skills/`](../../skills/README.md) as examples of structure and supporting files;
- the steps in [Architecture: Adding a skill](../../docs/architecture.md#adding-a-skill): shared tools linked from `SKILL.md` and synced with `tools/sync_skill_tools.py`, an answer contract only when the skill's answer has something of its own to check, and the output vocabulary of [`policies/output-conventions.json`](../../policies/output-conventions.json).

The template will not be a discoverable skill: `scripts/check_distribution.py` rejects any `SKILL.md` outside `skills/<name>/`, so that a second copy cannot be published as a skill. The template's file layout and naming remain TBD.
