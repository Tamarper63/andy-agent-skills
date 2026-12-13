"""Checks of the behavioral evaluation cases in evals/. They read files only and run no model.

- Every skill has at least three cases, and every case folder belongs to an existing skill.
- Each case has a prompt, names itself after its folder, and has graders of the types
  `claude plugin eval` knows.
- Every skill has a case that checks that the agent selects it, and no prompt names its skill: the
  selection must come from a natural request.
- A fixture script exists exactly when case.yaml names one, and is valid Bash.

Needs PyYAML (scripts/requirements.txt). Running the cases: evals/README.md.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
SKILLS = sorted(path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md"))
GRADER_TYPES = {"regex", "tool_used", "tool_order", "file_exists", "llm", "baseline"}
MINIMUM_CASES = 3


def document(path: Path) -> tuple[dict, str]:
    """(frontmatter, body) of a case or grader file."""
    _, frontmatter, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(frontmatter), body.strip()


def cases() -> list[Path]:
    return sorted(path.parent for path in EVALS.glob("*/*/prompt.md") if path.parts[-3] != "results")


class EvalCasesTest(unittest.TestCase):
    def test_every_skill_has_cases_and_every_case_a_skill(self) -> None:
        folders = [case.parent.name for case in cases()]
        self.assertEqual(sorted(set(folders)), SKILLS)
        for skill in SKILLS:
            with self.subTest(skill=skill):
                self.assertGreaterEqual(folders.count(skill), MINIMUM_CASES)

    def test_cases_are_complete(self) -> None:
        for case in cases():
            with self.subTest(case=str(case.relative_to(EVALS))):
                fields, prompt = document(case / "prompt.md")
                self.assertEqual(fields["name"], f"{case.parent.name}/{case.name}")
                self.assertTrue(fields["description"])
                self.assertTrue(prompt)
                self.assertNotIn(case.parent.name, prompt)
                graders = sorted((case / "graders").glob("*.md"))
                self.assertTrue(graders)
                for grader in graders:
                    options, body = document(grader)
                    self.assertIn(options["type"], GRADER_TYPES, grader.name)
                    if options["type"] == "llm":
                        self.assertRegex(body, r"(?s)PASS if .*FAIL ", grader.name)

    def test_every_skill_has_a_selection_check(self) -> None:
        for skill in SKILLS:
            with self.subTest(skill=skill):
                checks = [document(path)[0] for path in (EVALS / skill).glob("*/graders/skill-used.md")]
                self.assertTrue(checks)
                for check in checks:
                    self.assertEqual((check["type"], check["tool"]), ("tool_used", "Skill"))
                    self.assertIn(skill, check["input_match"])

    def test_fixture_scripts(self) -> None:
        bash = shutil.which("bash")
        for case in cases():
            with self.subTest(case=str(case.relative_to(EVALS))):
                config, script = case / "case.yaml", case / "fixture.sh"
                self.assertEqual(config.exists(), script.exists())
                if not config.exists():
                    continue
                data = yaml.safe_load(config.read_text(encoding="utf-8"))
                self.assertEqual(data["name"], f"{case.parent.name}/{case.name}")
                self.assertEqual(data["context"]["scaffold_script"], script.name)
                if bash:
                    result = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
