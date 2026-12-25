"""Regression tests for scripts/skill_spec.py and scripts/validate_skills.py.

- Specification rules: each accepted and refused SKILL.md, at and around every limit.
- YAML safety: nothing but plain strings and mappings is built from a SKILL.md, and what readers
  treat differently (repeated keys, anchors, aliases, tags) is refused.
- Repository rules and the command's report and exit status, on skills in a temporary folder.
- Every skill of this repository passes.

Needs PyYAML (the `dev` dependency group in pyproject.toml). Uses no Git. Run: python -m unittest discover -s tests
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from skill_spec import SkillError, frontmatter_errors, read_frontmatter  # noqa: E402

VALID = "name: demo\ndescription: Use when testing."


def skill_md(frontmatter: str = VALID, body: str = "# Demo\n") -> str:
    return f"---\n{frontmatter}\n---\n{body}"


class SkillTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="skill-spec-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.count = 0

    def skill(self, content: str | bytes | None, folder: str = "demo", filename: str = "SKILL.md") -> Path:
        self.count += 1
        directory = self.root / str(self.count) / folder
        directory.mkdir(parents=True)
        if content is not None:
            (directory / filename).write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return directory


class SpecificationTest(SkillTest):
    def errors(self, content: str | bytes | None, folder: str = "demo") -> list[str]:
        directory = self.skill(content, folder)
        try:
            return frontmatter_errors(read_frontmatter(directory), folder)
        except SkillError as exc:
            return [str(exc)]

    def test_accepted(self) -> None:
        cases = {
            "required fields only": (skill_md(), "demo"),
            "every other field": (skill_md(VALID + "\nlicense: MIT\nallowed-tools: Read Bash(git:*)\nmetadata:\n"
                                           '  author: A\n  version: "1.0"\n  unquoted: 2.0.1'), "demo"),
            "inline metadata": (skill_md(VALID + "\nmetadata: {author: A}"), "demo"),
            "one-character name": (skill_md("name: a\ndescription: x"), "a"),
            "digits and hyphens": (skill_md("name: a1-2b\ndescription: x"), "a1-2b"),
            "quoted digits": (skill_md('name: "123"\ndescription: x'), "123"),
            "64-character name": (skill_md(f"name: {'a' * 64}\ndescription: x"), "a" * 64),
            "1024-character description": (skill_md(f"name: demo\ndescription: {'é' * 1024}"), "demo"),
            "no text after the frontmatter": (f"---\n{VALID}\n---", "demo"),
            "Windows line endings": (skill_md().replace("\n", "\r\n"), "demo"),
        }
        for label, (content, folder) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.errors(content, folder), [])

    def test_refused(self) -> None:
        name = "`name` must be 1-64 characters"
        cases = {
            "no SKILL.md": (None, "demo", "missing SKILL.md"),
            "empty file": ("", "demo", "must start with YAML frontmatter"),
            "no frontmatter": ("# Demo\n", "demo", "must start with YAML frontmatter"),
            "text before the frontmatter": ("\n" + skill_md(), "demo", "must start with YAML frontmatter"),
            "byte order mark": ("\ufeff" + skill_md(), "demo", "must start with YAML frontmatter"),
            "not closed": (f"---\n{VALID}\n", "demo", "must start with YAML frontmatter"),
            "closed inside a line": (f"---\n{VALID}\n ---\n", "demo", "must start with YAML frontmatter"),
            "empty frontmatter": ("---\n---\n", "demo", "must be a YAML mapping"),
            "opened twice": (f"---\n---\n{VALID}\n---\n", "demo", "must be a YAML mapping"),
            "a list": (skill_md("- name"), "demo", "must be a YAML mapping"),
            "not UTF-8": (b"---\nname: demo\ndescription: \xff\n---\n", "demo", "not valid UTF-8"),
            "invalid YAML": (skill_md("name: demo\ndescription: a: b"), "demo", "mapping values are not allowed here (line 3)"),
            "control character": (skill_md(VALID + "\x01"), "demo", "invalid YAML frontmatter"),
            "no name": (skill_md("description: x"), "demo", f"{name}"),
            "no description": (skill_md("name: demo"), "demo", "`description` must be a non-empty string; found None"),
            "blank description": (skill_md("name: demo\ndescription: '  '"), "demo", "`description` must be a non-empty string"),
            "1025-character description": (skill_md(f"name: demo\ndescription: {'x' * 1025}"), "demo", "has 1025 characters"),
            "65-character name": (skill_md(f"name: {'a' * 65}\ndescription: x"), "a" * 65, name),
            "another folder": (skill_md(), "other", "`name` 'demo' does not match its folder 'other'"),
            "unknown field": (skill_md(VALID + "\nversion: x"), "demo", "unexpected fields: version"),
            "license not a string": (skill_md(VALID + "\nlicense: 2"), "demo", "`license` must be a string"),
            "allowed-tools as a list": (skill_md(VALID + "\nallowed-tools:\n  - Read"), "demo", "`allowed-tools` must be a string"),
            "metadata without values": (skill_md(VALID + "\nmetadata:"), "demo", "`metadata` must be a mapping"),
            "metadata number": (skill_md(VALID + "\nmetadata:\n  version: 1.0"), "demo", "`metadata.version` must be a string"),
            "nested metadata": (skill_md(VALID + "\nmetadata:\n  a:\n    b: c"), "demo", "`metadata.a` must be a string"),
        }
        for value in ("Demo", "-demo", "demo-", "de--mo", "de_mo", "de mo", "café", "../demo"):
            cases[f"name {value}"] = (skill_md(f'name: "{value}"\ndescription: x'), "demo", name)
        for value in ("123", "true", "null", "[demo]"):
            cases[f"name {value}, not a string"] = (skill_md(f"name: {value}\ndescription: x"), "demo", name)
        for label, (content, folder, message) in cases.items():
            with self.subTest(label):
                errors = self.errors(content, folder)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(message, errors[0])

    def test_every_broken_rule_is_reported(self) -> None:
        self.assertEqual(len(self.errors(skill_md("name: Demo\ndescription: ''\nextra: x\nmetadata: x"))), 4)

    def test_file_name_is_case_sensitive(self) -> None:
        with self.assertRaisesRegex(SkillError, "missing SKILL.md"):
            read_frontmatter(self.skill(skill_md(), filename="skill.md"))

    def test_path_that_is_not_a_directory(self) -> None:
        with self.assertRaisesRegex(SkillError, "not a directory"):
            read_frontmatter(self.root / "absent")

    def test_values_are_read_exactly(self) -> None:
        frontmatter = read_frontmatter(self.skill(skill_md(
            'name: demo\ndescription: >-\n  before --- after\n  & <b> "quoted" # text\nmetadata:\n  version: 2.0.1')))
        self.assertEqual(frontmatter, {"name": "demo", "description": 'before --- after & <b> "quoted" # text',
                                       "metadata": {"version": "2.0.1"}})

    def test_ambiguous_or_unsafe_yaml_is_refused(self) -> None:
        marker = self.root / "executed"
        cases = {
            "repeated field": (VALID + "\nname: other", "duplicate key 'name' (line 4)"),
            "repeated metadata key": (VALID + "\nmetadata:\n  a: x\n  a: y", "duplicate key 'a' (line 6)"),
            "key that is not a string": (VALID + "\n1: x", "a key is not a string"),
            "merge key": (VALID + "\n<<: {license: MIT}", "a key is not a string"),
            "anchor and alias": ("name: &n demo\ndescription: *n", "anchors, aliases and tags"),
            "undefined alias": ("name: demo\ndescription: *n", "anchors, aliases and tags"),
            "standard tag": ("name: !!str demo\ndescription: x", "anchors, aliases and tags"),
            "tag that runs code": (f"name: demo\ndescription: !!python/object/apply:pathlib.Path.touch ['{marker}']",
                                   "anchors, aliases and tags"),
            "impossible date": ("name: demo\ndescription: 2026-99-99", "invalid YAML frontmatter"),
            "second document": (VALID + "\n...\nname: other", "invalid YAML frontmatter"),
        }
        for label, (frontmatter, message) in cases.items():
            with self.subTest(label):
                with self.assertRaises(SkillError) as raised:
                    read_frontmatter(self.skill(skill_md(frontmatter)))
                self.assertIn(message, str(raised.exception))
                self.assertNotIn("\n", str(raised.exception))
        self.assertFalse(marker.exists())


class CommandTest(SkillTest):
    def validate(self, *skills: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "validate_skills.py"), *map(str, skills)],
                              capture_output=True, text=True)

    def assert_fails(self, directory: Path, *messages: str) -> None:
        result = self.validate(directory)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        for message in messages:
            self.assertIn(message, result.stdout)

    def test_every_skill_of_the_repository_passes(self) -> None:
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        total = sum(1 for path in (ROOT / "skills").iterdir() if path.is_dir())
        self.assertIn(f"{total} of {total} skills passed", result.stdout)

    def test_valid_skill_with_a_linked_file(self) -> None:
        directory = self.skill(skill_md(body="[Guide](references/guide.md#part) [Site](https://example.com/)\n"))
        (directory / "references").mkdir()
        (directory / "references" / "guide.md").write_text("x", encoding="utf-8")
        (directory / "agents").mkdir()
        (directory / "agents" / "openai.yaml").write_text("x", encoding="utf-8")
        self.assertEqual(self.validate(directory).returncode, 0)

    def test_one_invalid_skill_fails_the_run(self) -> None:
        result = self.validate(self.skill(skill_md()), self.skill(skill_md("name: demo")))
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 of 2 skills passed", result.stdout)

    def test_repository_rules(self) -> None:
        directory = self.skill(skill_md(VALID + "\ncompatibility: Needs a browser.",
                                        "[a](missing.md) [b](../../outside.md)\n"))
        (directory / "unlinked.md").write_text("x", encoding="utf-8")
        self.assert_fails(directory, "repo: remove `compatibility` from SKILL.md", "repo: broken link: missing.md",
                          "repo: link leaves the skill directory: ../../outside.md",
                          "repo: supporting file not linked from SKILL.md: unlinked.md")

    def test_descriptions_fit_the_claude_ai_limit(self) -> None:
        def described(text: str) -> Path:
            return self.skill(skill_md(f"name: demo\ndescription: {text}"))

        self.assertEqual(self.validate(described("é" * 200)).returncode, 0, "characters are counted, not bytes")
        long = described("é" * 201)
        self.assert_fails(long, "repo: `description` has 201 characters; this repository's convention is at most 200")
        self.assertEqual(frontmatter_errors(read_frontmatter(long), "demo"), [], "the specification allows 1,024")
        self.assertNotIn("spec:", self.validate(long).stdout)
        self.assert_fails(described("x" * 1025), "spec: `description` has 1025 characters; the limit is 1024",
                          "repo: `description` has 1025 characters")

    def test_empty_compatibility_is_refused_too(self) -> None:
        self.assert_fails(self.skill(skill_md(VALID + "\ncompatibility:")), "repo: remove `compatibility`")

    def test_links_are_checked_when_the_frontmatter_is_invalid(self) -> None:
        self.assert_fails(self.skill(b"---\nname: demo\ndescription: \xff\n---\n[a](missing.md)\n"),
                          "spec: SKILL.md is not valid UTF-8", "repo: broken link: missing.md")

    def test_folder_without_skill_md(self) -> None:
        self.assert_fails(self.skill(None), "spec: missing SKILL.md")


if __name__ == "__main__":
    unittest.main()


class EnforcementChecksTest(SkillTest):
    """Answer contracts, marker vocabulary and shared tool copies (scripts/validate_skills.py, part 3)."""

    def errors(self, contract: dict | None, body: str = "# Demo\n", version: str = "1.0.0") -> list[str]:
        import json
        sys.path.insert(0, str(ROOT / "scripts"))
        import validate_skills
        directory = self.skill(skill_md(f'name: demo\ndescription: Use when testing.\nmetadata:\n  version: "{version}"', body))
        if contract is not None:
            (directory / "scripts").mkdir()
            (directory / "scripts" / "answer-contract.json").write_text(json.dumps(contract), encoding="utf-8")
        return validate_skills.enforcement_errors(directory, read_frontmatter(directory))

    CONTRACT = {"format": "andy-agent-skills/answer-contract", "format_version": 1, "skill": "demo",
                "role": "skill", "confidence": "optional", "stop_allowed": True, "severity": False, "locators": "verify"}

    def test_valid_contract_and_no_contract_pass(self) -> None:
        self.assertEqual(self.errors(self.CONTRACT), [])
        self.assertEqual(self.errors(None), [])

    def test_workflow_contract_names_existing_specialists(self) -> None:
        workflow = {**self.CONTRACT, "role": "workflow", "specialists": ["demo"]}  # demo is the skill under test
        self.assertEqual(self.errors(workflow), [])
        errors = self.errors({**workflow, "specialists": ["demo", "demo"]})
        self.assertTrue(any("`specialists` must list, once each" in e for e in errors), errors)

    def test_contract_defects(self) -> None:
        cases = {
            "unknown fields version": {**self.CONTRACT, "version": "1.0.0"},
            "is not 'demo'": {**self.CONTRACT, "skill": "other"},
            "confidence must be one of": {**self.CONTRACT, "confidence": "maybe"},
            "does not compile": {**self.CONTRACT, "require": [{"pattern": "(", "message": "x"}]},
            "unknown fields": {**self.CONTRACT, "colour": "red"},
            "must be true or false": {**self.CONTRACT, "severity": "yes"},
            "only a workflow contract names `specialists`": {**self.CONTRACT, "specialists": ["demo"]},
            "`specialists` must list, once each, skills of this repository": {
                **self.CONTRACT, "role": "workflow", "specialists": ["no-such-skill"]},
        }
        for expected, contract in cases.items():
            with self.subTest(expected=expected):
                self.assertTrue(any(expected in e for e in self.errors(contract)), self.errors(contract))

    def test_misspelt_marker_in_skill_text(self) -> None:
        errors = self.errors(None, body="Label the claim NOT_VERIFIED.\n")
        self.assertTrue(any("NOT VERIFIED" in e for e in errors), errors)
        self.assertEqual(self.errors(None, body="Label the claim NOT VERIFIED; it was not verified.\n"), [])

    def test_shared_tool_copy_must_be_current(self) -> None:
        body = "Run [check](scripts/run_and_record.py) with [common](scripts/andy_common.py).\n"
        directory_errors = self.errors(None, body=body)
        self.assertTrue(any("is missing" in e for e in directory_errors), directory_errors)
        self.assertTrue(self.errors(None, body="Run [check](scripts/verify_receipt.py).\n"))  # dependency not linked
