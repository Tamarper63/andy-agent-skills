"""Tests for scripts/build_profile_assets.py: the profile checks and the generated profile page sections.

- The repository's profiles are valid and their pages current, in a checkout that has only the folders the
  builder reads (no installer or other skill code).
- All six profiles that can be applied alone, both Objective Technical variants on the shared base, the
  published Evidence-Gated Academic Mode order, exactly one evidence policy each.
- Invalid definitions are refused with a message naming the cause; --check never writes.
- Every relative link in the profile pages, generated or hand-written, resolves (the playbooks' checker).

The repository is only read; every changing test works on a temporary copy. Run:
python -m unittest tests.test_build_profile_assets
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "scripts" / "build_profile_assets.py"
SELECTABLE = ["artifacts-only-analysis", "deep-research", "engineering", "evidence-gated-academic-mode",
              "objective-technical-artifacts", "objective-technical-cited"]
BASE = ["instruction-hierarchy-and-evidence-boundary", "no-simulation-no-fabrication", "objective-technical-register"]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sys.dont_write_bytecode = True
builder = load("build_profile_assets_for_tests", BUILDER)
playbook_tests = load("test_playbooks_for_profiles", ROOT / "tests" / "test_playbooks.py")


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class RepositoryProfilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = builder.Catalog(ROOT)

    def test_profiles_are_valid(self) -> None:
        self.assertEqual(self.catalog.validate(), [])

    def test_the_six_selections_and_the_shared_base(self) -> None:
        selectable = sorted(p for p, d in self.catalog.profiles.items() if d["installable"])
        self.assertEqual(selectable, SELECTABLE)
        self.assertFalse(self.catalog.profiles["objective-technical-base"]["installable"])
        self.assertEqual(self.catalog.resolve("objective-technical-artifacts"), BASE + ["facts-only-artifacts-only"])
        self.assertEqual(self.catalog.resolve("objective-technical-cited"), BASE + ["cited-authoritative-sources"])
        self.assertEqual(self.catalog.resolve("engineering"),
                         BASE + ["cited-authoritative-sources", "preserve-task-scope",
                                 "read-all-provided-artifacts-first", "analyze-before-answering"])

    def test_published_academic_mode_keeps_its_components_and_order(self) -> None:
        self.assertEqual(self.catalog.resolve("evidence-gated-academic-mode"),
                         ["cited-authoritative-sources", "evidence-gated-academic-mode"])

    def test_one_evidence_policy_each(self) -> None:
        for pid in SELECTABLE:
            with self.subTest(profile=pid):
                policies = [c for c in self.catalog.resolve(pid)
                            if self.catalog.components[c]["kind"] == "evidence-policy"]
                self.assertEqual(policies, [self.catalog.profiles[pid]["evidence_policy"]])

    def test_every_rule_is_described_in_evidence_policies(self) -> None:
        rules = {p.stem for p in (ROOT / "rules").glob("*.md") if p.name != "README.md"}
        self.assertEqual(set(self.catalog.components), rules)

    def test_profile_pages_links_resolve(self) -> None:
        pages = sorted((ROOT / "profiles").glob("*.md"))
        problems = [p for page in pages for p in playbook_tests.link_problems(page)]
        self.assertEqual(problems, [], "broken relative links:\n" + "\n".join(problems))

    def test_install_links_the_profile_commands(self) -> None:
        commands = (ROOT / "docs" / "rule-install-commands.md").read_text(encoding="utf-8")
        for pid in SELECTABLE:
            with self.subTest(profile=pid):
                page = (ROOT / "profiles" / f"{pid}.md").read_text(encoding="utf-8")
                self.assertNotIn("Apply by hand", page)
                block = page.split("**Install.**", 1)[1].split("**Known issues:**", 1)[0]
                self.assertIn(f"(../docs/rule-install-commands.md#profile-{pid})", block)
                self.assertIn(f"`{pid}.profile.md`", block)
                self.assertIn(f'<a id="profile-{pid}"></a>', commands)


class BuilderCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        watched = [ROOT / "profiles", ROOT / "rules", ROOT / "policies"]
        before = {str(f): snapshot(f) for f in watched}
        self.addCleanup(lambda: self.assertEqual({str(f): snapshot(f) for f in watched}, before,
                                                 "a builder test changed the repository"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("profiles", "policies", "rules"):
            shutil.copytree(ROOT / name, self.root / name)
        for skill in (ROOT / "skills").glob("*/SKILL.md"):  # compatible_skills must exist; nothing else is read
            (self.root / "skills" / skill.parent.name).mkdir(parents=True)
            shutil.copy(skill, self.root / "skills" / skill.parent.name / "SKILL.md")

    def run_builder(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-B", str(BUILDER), *args, "--root", str(self.root)],
                              capture_output=True, text=True, timeout=60)

    def edit_json(self, relative: str, change) -> None:
        path = self.root / relative
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def assert_refused(self, *messages: str) -> None:
        before = snapshot(self.root / "profiles")
        for args in (("--check",), ()):
            result = self.run_builder(*args)
            self.assertEqual(result.returncode, 1, result.stdout)
            for message in messages:
                self.assertIn(message, result.stdout)
        self.assertEqual(snapshot(self.root / "profiles"), before, "a refused run wrote files")

    def test_current_copy_passes_without_any_installer(self) -> None:
        result = self.run_builder("--check")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("profiles are valid and their pages are current", result.stdout)

    def test_a_rule_text_change_needs_no_profile_version(self) -> None:
        rule = self.root / "rules" / "deep-search.md"
        rule.write_text(rule.read_text(encoding="utf-8") + "- One more line.\n", encoding="utf-8")
        result = self.run_builder("--check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_edited_generated_section_is_reported_and_rewritten(self) -> None:
        page = self.root / "profiles" / "engineering.md"
        page.write_text(page.read_text(encoding="utf-8").replace("| 7 | [analyze", "| 8 | [analyze"), encoding="utf-8")
        edited = page.read_bytes()
        result = self.run_builder("--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("profiles/engineering.md is out of date", result.stdout)
        self.assertEqual(page.read_bytes(), edited, "--check wrote a file")
        self.assertEqual(self.run_builder().returncode, 0)
        self.assertEqual(self.run_builder("--check").returncode, 0)

    def test_conflicting_components_are_refused(self) -> None:
        self.edit_json("profiles/objective-technical-artifacts.json", lambda d: d["components"].append("deep-search"))
        self.assert_refused("facts-only-artifacts-only conflicts with deep-search", "more than one evidence boundary")

    def test_requirement_loaded_later_is_refused(self) -> None:
        self.edit_json("profiles/evidence-gated-academic-mode.json", lambda d: d["components"].reverse())
        self.assert_refused("cited-authoritative-sources must load before evidence-gated-academic-mode")

    def test_base_alone_is_refused(self) -> None:
        self.edit_json("profiles/objective-technical-base.json", lambda d: d.update(installable=True))
        self.assert_refused("objective-technical-base: needs exactly one evidence policy; found none",
                            "requires exactly one of facts-only-artifacts-only, cited-authoritative-sources")

    def test_missing_compatible_skill_is_refused(self) -> None:
        self.edit_json("profiles/deep-research.json",
                       lambda d: d["compatible_skills"].append({"skill": "no-such-skill", "note": "x"}))
        self.assert_refused("compatible skill no-such-skill not found")

    def test_fields_of_profile_management_are_refused(self) -> None:
        self.edit_json("profiles/engineering.json", lambda d: d.update(version="1.0.0", settings={}))
        self.assert_refused("profile engineering: unknown fields settings, version")

    def test_missing_rule_file_is_refused(self) -> None:
        (self.root / "rules" / "deep-search.md").unlink()
        self.assert_refused("rule file rules/deep-search.md not found")


if __name__ == "__main__":
    unittest.main()
