"""Regression tests for scripts/build_skill_catalog.py, catalog/skills.json and skills/README.md.

- The committed catalog is valid, lists every skill once, and the README's skill entries are current.
- Each README entry shows the catalog's text and the SKILL.md description exactly.
- Invalid catalogs are refused with a message naming the problem. Each case runs the generator on a
  copy of the repository's catalog, skills, rules and prompt templates in a temporary folder, so
  the real files are never changed.
- Plain text stays plain text in the README, whatever Markdown it resembles.
- Generation is deterministic, keeps the hand-written parts of the README, and one catalog edit
  changes the README entry.

Needs PyYAML (the `dev` dependency group in pyproject.toml). Uses no Git. Run: python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = Path("scripts") / "build_skill_catalog.py"
COPIED = ("scripts", "skills", "catalog", "rules", "prompt-templates", "plugin.json")

sys.path.insert(0, str(ROOT / "scripts"))
from build_skill_catalog import markdown  # noqa: E402
from skill_spec import read_frontmatter  # noqa: E402


def run(root: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(root / GENERATOR), *arguments], cwd=root,
                          capture_output=True, text=True)


class CommittedCatalogTest(unittest.TestCase):
    def test_catalog_is_valid_and_readme_current(self) -> None:
        result = run(ROOT, "--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_every_skill_is_listed_once_in_readme_order(self) -> None:
        data = json.loads((ROOT / "catalog" / "skills.json").read_text(encoding="utf-8"))
        ids = [skill["id"] for group in data["groups"] for skill in group["skills"]]
        self.assertEqual(sorted(ids), sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")))
        self.assertEqual(len(ids), len(set(ids)))

    def test_readme_shows_catalog_text_and_skill_description_exactly(self) -> None:
        readme = (ROOT / "skills" / "README.md").read_text(encoding="utf-8")
        data = json.loads((ROOT / "catalog" / "skills.json").read_text(encoding="utf-8"))
        for group in data["groups"]:
            for skill in group["skills"]:
                with self.subTest(skill=skill["id"]):
                    description = read_frontmatter(ROOT / "skills" / skill["id"])["description"]
                    entry = (f"### [{markdown(skill['title'])}]({skill['id']}/SKILL.md)\n\n{markdown(skill['summary'])}\n\n"
                             f"{markdown(description)}\n\n- **Limits:** {markdown(skill['limits'])}\n")
                    self.assertIn(entry, readme)
                    self.assertIn(f"- **Access:** {markdown(skill['access'])}\n", readme)
                    for item in skill["inputs"]:
                        self.assertIn(f"  - {markdown(item['title'])}: {markdown(item['description'])}\n", readme)

    def test_no_skill_declares_compatibility(self) -> None:
        for skill_dir in sorted(p.parent for p in (ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(skill=skill_dir.name):
                self.assertNotIn("compatibility", read_frontmatter(skill_dir))


class MarkdownTest(unittest.TestCase):
    def test_plain_text_is_displayed_as_written(self) -> None:
        cases = {
            "Website & UX, INSUFFICIENT_EVIDENCE, 2 > 1": "Website & UX, INSUFFICIENT_EVIDENCE, 2 > 1",
            "<script>": r"\<script>", "[a](b)": r"\[a\](b)", "*a* `b`": r"\*a\* \`b\`", "_a_ a_b": r"\_a\_ a_b",
            "~~a~~": r"\~\~a\~\~", "&lt; &#60;": r"\&lt; \&#60;", "a\\b": "a\\\\b",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(markdown(text), expected)

    # The expected Markdown of these cases was rendered with GitHub's parser (cmark-gfm) in every position the
    # README uses, and displayed the text as written.
    def test_text_that_would_start_a_block_stays_text(self) -> None:
        cases = {
            "# heading": r"\# heading", "###### h": r"\###### h", "#": r"\#", "C# code": "C# code",
            "> quote": r"\> quote", "- item": r"\- item", "+ item": r"\+ item", "* item": r"\* item",
            "1. one": r"1\. one", "12) two": r"12\) two", "1.": r"1\.", "1.5 times": "1.5 times",
            "1234567890. x": "1234567890. x", "---": r"\---", "- - -": r"\- - -", "***": r"\*\*\*", "___": r"\_\_\_",
            "===": r"\===", "```py": r"\`\`\`py", "~~~": r"\~\~\~", "[a]: b": r"\[a\]: b", "[x] done": r"\[x\] done",
            "[^1]: note": r"\[^1\]: note", "<!-- note -->": r"\<!-- note -->", "| a | b |": r"\| a | b |",
            ":-- | --:": r"\:-- | --:", "Skills ##": r"Skills \##", "C#": "C#",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(markdown(text), expected)

    def test_images_and_bare_urls_stay_text(self) -> None:
        cases = {"![a](b)": r"!\[a\](b)", "<https://a.b>": r"\<https\://a.b>", "https://a.b/c_d": r"https\://a.b/c_d",
                 "www.a.com": r"www\.a.com", "Note: a/b": "Note: a/b"}
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(markdown(text), expected)

    def test_lines_and_paragraphs_are_kept(self) -> None:
        cases = {
            "a\nb": "a\\\nb", "a\r\nb\rc": "a\\\nb\\\nc", "a\n\n\nb": "a\n\nb", "a  \n \n    code": "a\n\ncode",
            "Use when:\n- one\n2. two": "Use when:\\\n\\- one\\\n2\\. two", "a\n# b": "a\\\n\\# b", "a\n---": "a\\\n\\---",
            "a\n===": "a\\\n\\===", "a | b\n--- | ---": "a | b\\\n\\--- | ---", "a\\\nb": "a\\\\\\\nb",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(markdown(text), expected)


class GeneratorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="skill-catalog-test-"))
        self.addCleanup(shutil.rmtree, self.root)
        for name in COPIED:
            source = ROOT / name
            if source.is_dir():
                shutil.copytree(source, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(source, self.root / name)
        self.catalog_file = self.root / "catalog" / "skills.json"
        self.readme = self.root / "skills" / "README.md"

    def catalog(self) -> dict:
        return json.loads(self.catalog_file.read_text(encoding="utf-8"))

    def write(self, data: dict) -> None:
        self.catalog_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def skill(self, data: dict, skill_id: str) -> dict:
        return next(s for g in data["groups"] for s in g["skills"] if s["id"] == skill_id)

    def assert_refused(self, message: str) -> None:
        before = self.readme.read_bytes()
        for arguments in (("--check",), ()):
            result = run(self.root, *arguments)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(message, result.stdout)
        self.assertEqual(self.readme.read_bytes(), before, "a refused catalog must not change the README")

    def test_invalid_catalogs_are_refused(self) -> None:
        first = "reviewing-code-best-practices"
        cases = {
            "format version 1.0": (lambda d: d.update(format_version=1.0), "version 1.0 is not andy-agent-skills/skill-catalog version 1"),
            "other format": (lambda d: d.update(format="x"), "format 'x'"),
            "no groups": (lambda d: d.update(groups=[]), "groups must be a non-empty list"),
            "group twice": (lambda d: d["groups"].append(dict(d["groups"][0], skills=[])), "is listed twice"),
            "missing skill": (lambda d: d["groups"][0]["skills"].pop(0), f"not in the catalog ['{first}']"),
            "unknown skill": (lambda d: d["groups"][0]["skills"].append(dict(self.skill(d, first), id="absent-skill")),
                              "not in skills/ ['absent-skill']"),
            "skill twice": (lambda d: d["groups"][1]["skills"].append(self.skill(d, first)), f"skill {first} is listed twice"),
            "bad id": (lambda d: self.skill(d, first).update(id="Bad Id"), "a skill without a valid id ('Bad Id')"),
            "blank summary": (lambda d: self.skill(d, first).update(summary="  "), f"skill {first}: summary must be a non-empty string"),
            "padded access": (lambda d: self.skill(d, first).update(access=" Requires x."), f"skill {first}: access must be one line"),
            "carriage return": (lambda d: self.skill(d, first).update(limits="a\r# b"), f"skill {first}: limits must be one line"),
            "multiline limits": (lambda d: self.skill(d, first).update(limits="a\nb"), f"skill {first}: limits must be one line"),
            "missing field": (lambda d: self.skill(d, first).pop("access"), "missing ['access']"),
            "unknown field": (lambda d: self.skill(d, first).update(use_when="x"), "unknown ['use_when']"),
            "compatibility field": (lambda d: self.skill(d, first).update(compatibility="x"), "unknown ['compatibility']"),
            "no inputs": (lambda d: self.skill(d, first).update(inputs=[]), f"skill {first}: inputs must be a non-empty list"),
            "input without description": (lambda d: self.skill(d, first)["inputs"][0].pop("description"),
                                          f"skill {first}: input 1 must have exactly title and description"),
            "bad related": (lambda d: self.skill(d, first)["related"].append("docs/x"), "related item 'docs/x' is not"),
            "related twice": (lambda d: self.skill(d, first)["related"].append(self.skill(d, first)["related"][0]),
                              "related lists an item twice"),
            "related itself": (lambda d: self.skill(d, first)["related"].append(f"skills/{first}"), "related lists the skill itself"),
            "related missing rule": (lambda d: self.skill(d, first)["related"].append("rules/absent-rule"),
                                     "rules/absent-rule.md does not exist"),
            "related missing skill": (lambda d: self.skill(d, first)["related"].append("skills/absent-skill"),
                                      "related item skills/absent-skill: no such skill"),
        }
        original = self.catalog()
        for name, (change, message) in cases.items():
            with self.subTest(case=name):
                data = json.loads(json.dumps(original))
                change(data)
                self.write(data)
                self.assert_refused(message)

    def test_duplicate_keys_and_invalid_json_are_refused(self) -> None:
        self.catalog_file.write_text('{"format": "a", "format": "b"}', encoding="utf-8")
        self.assert_refused("duplicate key format")
        self.catalog_file.write_text("{", encoding="utf-8")
        self.assert_refused("invalid JSON")

    def test_json_that_other_readers_refuse_is_refused(self) -> None:
        original = self.catalog_file.read_text(encoding="utf-8")
        for value, message in (("NaN", "NaN is not a JSON value"), ("[Infinity]", "Infinity is not a JSON value"),
                               ('{"b": -Infinity}', "-Infinity is not a JSON value"),
                               ('[{"b": 1, "b": 1}]', "duplicate key b")):
            with self.subTest(value):
                self.catalog_file.write_text(original.replace("{", f'{{"extra": {value},', 1), encoding="utf-8")
                self.assert_refused(message)
        self.catalog_file.write_bytes(original.encode("utf-8").replace(b'"title": "', b'"title": "\xff', 1))
        self.assert_refused("not valid UTF-8")
        # The same property with a valid value is accepted: the format lets a top-level field be added.
        self.catalog_file.write_text(original.replace("{", '{"extra": 1,', 1), encoding="utf-8")
        self.assertEqual(run(self.root, "--check").returncode, 0)

    def test_a_skill_whose_name_differs_from_its_folder_is_refused(self) -> None:
        skill_md = self.root / "skills" / "humanizing-text" / "SKILL.md"
        skill_md.write_text(skill_md.read_text(encoding="utf-8").replace("name: humanizing-text", "name: other"),
                            encoding="utf-8")
        self.assert_refused("skills/humanizing-text/SKILL.md: `name` 'other' does not match its folder")

    def test_a_skill_with_invalid_frontmatter_is_refused(self) -> None:
        skill_md = self.root / "skills" / "humanizing-text" / "SKILL.md"
        original = skill_md.read_text(encoding="utf-8")
        for text, message in ((original.replace("description:", "descriptions:", 1), "`description` must be a non-empty string"),
                              (original.replace("---\n", "", 1), "must start with YAML frontmatter")):
            with self.subTest(message):
                skill_md.write_text(text, encoding="utf-8")
                self.assert_refused(message)

    def test_readme_without_markers_is_refused(self) -> None:
        text = self.readme.read_text(encoding="utf-8")
        self.readme.write_text(text.replace("<!-- END skill catalog -->", ""), encoding="utf-8")
        self.assert_refused("must contain the BEGIN and END markers once each")

    def test_generation_is_deterministic_and_keeps_hand_written_text(self) -> None:
        text = self.readme.read_text(encoding="utf-8")
        edited = text.replace("# Skills\n", "# Skills\n\nA hand-written line.\n", 1) + "\nAfter the entries.\n"
        self.readme.write_text(edited, encoding="utf-8")
        self.assertEqual(run(self.root).returncode, 0)
        once = self.readme.read_bytes()
        self.assertEqual(run(self.root).returncode, 0)
        self.assertEqual(self.readme.read_bytes(), once)
        self.assertEqual(once.decode("utf-8"), edited, "the committed entries were current, so nothing else changes")

    def test_a_description_that_resembles_markdown_is_shown_as_text(self) -> None:
        skill_md = self.root / "skills" / "humanizing-text" / "SKILL.md"
        original = skill_md.read_text(encoding="utf-8")
        line = next(line for line in original.splitlines() if line.startswith("description: "))
        before = self.readme.read_text(encoding="utf-8")
        shown = markdown(line.removeprefix("description: "))
        self.assertEqual(before.count(shown), 1)
        cases = {'"# heading"': "\\# heading", "|\n  Use when:\n  - one\n\n  # two": "Use when:\\\n\\- one\n\n\\# two",
                 "|\n  a\n  <!-- END skill catalog -->\n  b": "a\\\n\\<!-- END skill catalog -->\\\nb"}
        for description, expected in cases.items():
            with self.subTest(description):
                skill_md.write_text(original.replace(line, f"description: {description}"), encoding="utf-8")
                self.assertEqual(run(self.root).returncode, 0)
                once = self.readme.read_text(encoding="utf-8")
                self.assertEqual(once, before.replace(shown, expected), "only this description changes")
                self.assertEqual(run(self.root).returncode, 0, "the text of a marker is not a marker")
                self.assertEqual(self.readme.read_text(encoding="utf-8"), once)
                self.assertEqual(run(self.root, "--check").returncode, 0)
                self.readme.write_text(before, encoding="utf-8")

    def test_one_catalog_edit_updates_the_readme_entry(self) -> None:
        data = self.catalog()
        self.skill(data, "humanizing-text")["summary"] = "A new summary <with> & \"quotes\"."
        self.write(data)
        self.assertEqual(run(self.root, "--check").returncode, 1, "the README is now out of date")
        self.assertEqual(run(self.root).returncode, 0)
        self.assertIn("\n\nA new summary \\<with> & \"quotes\".\n\n", self.readme.read_text(encoding="utf-8"))
        self.assertEqual(run(self.root, "--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
