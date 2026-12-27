"""Tests for scripts/package_skills.py.

The script runs as a subprocess, as in CI, against items generated in temporary folders and against
the repository's own. Archives are inspected here with zipfile and compared with the source
files listed by os.walk, and prompts with an extraction written here, independently of the script's
own code. No test uses Git, the network or an installed agent.

Fixtures are created at run time rather than committed: a committed skills/<name>/SKILL.md anywhere in
the repository would be discovered by `gh skill install` as an extra skill.

Run: python -m unittest tests.test_package_skills
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "package_skills.py"
SKILLS = ROOT / "skills"
MANIFEST = ".package-skills.json"   # the ownership record the script writes into its output folder


# Every fixture repository has one rule and one prompt template; these are their release files.
RULE = "Rule: keep  spacing \u2013 \u05d0\r\nand line ends"          # no final newline: released byte for byte
PROMPT = "## TASK\nCompare:\n```\ncode\n```\n\n  MATERIALS: \"\"\"x\"\"\"\n"
DOCUMENTS = ["base-item.md", "base-item.prompt.md"]


def template_md(prompt: str = PROMPT, after: str = "\n## Notes\n\nNot part of the prompt.\n") -> str:
    return f"# Template\n\nAbout it.\n\n## Prompt\n\n````text\n{prompt}````\n{after}"


def skill_md(name: str, body: str = "Instructions.\n") -> str:
    return f"---\nname: {name}\ndescription: Test skill {name}.\n---\n\n{body}"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def source_files(skill_dir: Path) -> dict[str, bytes]:
    """Files of a skill as published: every regular file except .DS_Store (Git ignores it here)."""
    files = {}
    for directory, _, names in os.walk(skill_dir):
        for name in names:
            if name != ".DS_Store":
                path = Path(directory) / name
                files[path.relative_to(skill_dir).as_posix()] = path.read_bytes()
    return files


def archive_files(archive: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(archive) as zf:
        return {info.filename: zf.read(info) for info in zf.infolist() if not info.is_dir()}


def tree_digest(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        digest.update(path.relative_to(directory).as_posix().encode())
        if path.is_file():
            digest.update(path.read_bytes())
            digest.update(str(path.stat().st_mode).encode())
    return digest.hexdigest()


class PackagingTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.skills = self.tmp / "skills"
        self.skills.mkdir()
        (self.tmp / "rules").mkdir()
        (self.tmp / "rules" / "base-item.md").write_bytes(RULE.encode())
        write(self.tmp / "rules" / "README.md", "# Rules\n")
        write(self.tmp / "prompt-templates" / "base-item.md", template_md())
        write(self.tmp / "prompt-templates" / "README.md", "# Prompt Templates\n")
        self.output = self.tmp / "dist"

    def run_script(self, *arguments: str, root: Path | None = None) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-I", str(SCRIPT), *arguments, "--root", str(root or self.tmp)]
        return subprocess.run(command, capture_output=True, text=True)

    def build(self, output: Path | None = None, root: Path | None = None) -> subprocess.CompletedProcess[str]:
        return self.run_script("build", "--output", str(output or self.output), root=root)

    def assert_ok(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_fails(self, result: subprocess.CompletedProcess[str], *fragments: str) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for fragment in fragments:
            self.assertIn(fragment, result.stdout)

    def add_skill(self, name: str, folder: str | None = None) -> Path:
        directory = self.skills / (folder or name)
        write(directory / "SKILL.md", skill_md(name))
        return directory


class LayoutTest(PackagingTestCase):
    def test_single_file_skill(self) -> None:
        self.add_skill("solo-skill")
        self.assert_ok(self.build())
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), [MANIFEST, *DOCUMENTS, "solo-skill.zip"])
        with zipfile.ZipFile(self.output / "solo-skill.zip") as zf:
            self.assertEqual(zf.namelist(), ["solo-skill/", "solo-skill/SKILL.md"])
            self.assertEqual(zf.read("solo-skill/SKILL.md"), (self.skills / "solo-skill/SKILL.md").read_bytes())

    def test_multi_file_skill_keeps_paths_contents_and_execute_bit(self) -> None:
        skill = self.add_skill("multi-skill")
        write(skill / "agents" / "openai.yaml", "interface:\n  display_name: Multi\n")
        write(skill / "references" / "guide.md", "# Guide\n")
        write(skill / "references" / "nested" / "deep" / "table.md", "| a |\n")
        (skill / "assets").mkdir()
        (skill / "assets" / "logo.bin").write_bytes(bytes(range(256)))
        script = write(skill / "scripts" / "run.sh", "#!/bin/sh\necho ok\n")
        script.chmod(0o755)
        self.assert_ok(self.build())

        archive = self.output / "multi-skill.zip"
        expected = {f"multi-skill/{path}": data for path, data in source_files(skill).items()}
        self.assertEqual(archive_files(archive), expected)
        with zipfile.ZipFile(archive) as zf:
            self.assertIsNone(zf.testzip())
            self.assertEqual({name.split("/")[0] for name in zf.namelist()}, {"multi-skill"})
            modes = {info.filename: (info.external_attr >> 16) & 0o777 for info in zf.infolist()}
        self.assertEqual(modes["multi-skill/scripts/run.sh"], 0o755)
        self.assertEqual(modes["multi-skill/references/guide.md"], 0o644)
        self.assertIn("multi-skill/agents/openai.yaml", expected)

    def test_extracted_archive_equals_source_folder(self) -> None:
        skill = self.add_skill("extract-skill")
        write(skill / "references" / "a.md", "A\n")
        self.assert_ok(self.build())
        destination = self.tmp / "extracted"
        with zipfile.ZipFile(self.output / "extract-skill.zip") as zf:
            zf.extractall(destination)
        self.assertEqual(sorted(p.name for p in destination.iterdir()), ["extract-skill"])
        self.assertEqual(source_files(destination / "extract-skill"), source_files(skill))

    def test_development_artifacts_are_left_out_and_reported(self) -> None:
        skill = self.add_skill("clean-skill")
        write(skill / "references" / "kept.md", "kept\n")
        for junk in (".DS_Store", "references/.DS_Store", "SKILL.md~", "references/kept.md.swp",
                     "scripts/__pycache__/tool.cpython-312.pyc", "._SKILL.md", "notes.tmp"):
            write(skill / junk, "junk\n")
        result = self.build()
        self.assert_ok(result)
        self.assertEqual(sorted(archive_files(self.output / "clean-skill.zip")),
                         ["clean-skill/SKILL.md", "clean-skill/references/kept.md"])
        self.assertIn("left out skills/clean-skill/SKILL.md~", result.stdout)
        self.assertIn("left out skills/clean-skill/scripts/__pycache__", result.stdout)

    def test_canonical_files_are_not_modified(self) -> None:
        skill = self.add_skill("stable-skill")
        write(skill / "references" / "a.md", "A\n")
        before = tree_digest(self.skills)
        self.assert_ok(self.build())
        self.assertEqual(tree_digest(self.skills), before)
        self.assertFalse(any(path.suffix == ".zip" for path in self.skills.rglob("*")))


class FailureTest(PackagingTestCase):
    def assert_build_fails(self, *fragments: str) -> None:
        self.assert_fails(self.build(), *fragments)
        self.assertFalse(self.output.exists(), "a failed build must not write any archive")

    def test_missing_skill_md(self) -> None:
        self.add_skill("good-skill")
        write(self.skills / "broken-skill" / "references" / "a.md", "A\n")
        self.assert_build_fails("skills/broken-skill: missing SKILL.md")

    def test_skill_md_without_frontmatter(self) -> None:
        write(self.skills / "plain-skill" / "SKILL.md", "# No frontmatter\n")
        self.assert_build_fails("does not start with YAML frontmatter")

    def test_skill_md_without_name(self) -> None:
        write(self.skills / "nameless-skill" / "SKILL.md", "---\ndescription: x\n---\n")
        self.assert_build_fails("has no top-level `name`")

    def test_name_mismatch(self) -> None:
        self.add_skill("declared-name", folder="folder-name")
        self.assert_build_fails("does not match the folder name 'folder-name'")

    def test_invalid_folder_name(self) -> None:
        self.add_skill("Bad_Name")
        self.assert_build_fails("folder name is not a valid skill name")

    def test_one_failing_skill_stops_the_whole_build(self) -> None:
        self.add_skill("good-skill")
        self.add_skill("other-name", folder="bad-skill")
        self.assert_build_fails("skills/bad-skill/SKILL.md")

    def test_unknown_hidden_file(self) -> None:
        skill = self.add_skill("hidden-skill")
        write(skill / ".env", "SECRET=1\n")
        self.assert_build_fails("skills/hidden-skill/.env: hidden file")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_symbolic_links_are_rejected(self) -> None:
        outside = write(self.tmp / "outside.txt", "outside\n")
        skill = self.add_skill("link-skill")
        (skill / "references").mkdir()
        (skill / "references" / "file-link.md").symlink_to(outside)
        (skill / "dir-link").symlink_to(self.tmp, target_is_directory=True)
        self.assert_build_fails("references/file-link.md: symbolic links", "dir-link: symbolic links")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_symlinked_skill_folder_is_rejected(self) -> None:
        real = self.tmp / "elsewhere" / "linked-skill"
        write(real / "SKILL.md", skill_md("linked-skill"))
        (self.skills / "linked-skill").symlink_to(real, target_is_directory=True)
        self.assert_build_fails("skills/linked-skill: symbolic links")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_symlinked_skills_root_is_rejected_before_reading(self) -> None:
        external = self.tmp / "external"
        write(external / "outside-skill" / "SKILL.md", skill_md("outside-skill"))
        self.skills.rmdir()
        self.skills.symlink_to(external, target_is_directory=True)
        result = self.build()
        self.assert_fails(result, "the skills directory is a symbolic link")
        self.assertNotIn("outside-skill", result.stdout)
        self.assertFalse(self.output.exists())
        self.assert_fails(self.run_script("verify", "--output", str(self.output)),
                          "the skills directory is a symbolic link")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_nested_link_to_an_external_folder_is_rejected(self) -> None:
        external = write(self.tmp / "external" / "secret.md", "secret\n").parent
        skill = self.add_skill("nested-skill")
        (skill / "references").mkdir()
        (skill / "references" / "deep").mkdir()
        (skill / "references" / "deep" / "outside").symlink_to(external, target_is_directory=True)
        self.assert_build_fails("references/deep/outside: symbolic links")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_real_skills_folder_reached_through_a_linked_parent_is_accepted(self) -> None:
        # Only the skills directory and its contents must be real; where the user keeps it is their choice
        # (on macOS, temporary folders themselves live behind the /var -> /private/var link).
        self.add_skill("parent-skill")
        linked_parent = self.tmp / "linked-parent"
        linked_parent.symlink_to(self.tmp, target_is_directory=True)
        self.assert_ok(self.build(root=linked_parent))
        self.assertTrue((self.output / "parent-skill.zip").is_file())

    @unittest.skipIf(os.name == "nt", "a backslash cannot appear in a Windows file name")
    def test_backslash_in_file_name(self) -> None:
        skill = self.add_skill("slash-skill")
        write(skill / "bad\\name.md", "x\n")
        self.assert_build_fails("contains a backslash")

    def test_names_differing_only_in_case(self) -> None:
        skill = self.add_skill("case-skill")
        write(skill / "Notes.md", "a\n")
        write(skill / "notes.md", "b\n")
        if len(list(skill.iterdir())) < 3:
            self.skipTest("the file system is case-insensitive, so the conflict cannot be created")
        self.assert_build_fails("conflicts with")

    def test_output_inside_the_skills_folder_is_refused(self) -> None:
        self.add_skill("good-skill")
        result = self.build(output=self.skills / "good-skill" / "dist")
        self.assert_fails(result, "must be outside the skills directory")
        self.assertFalse((self.skills / "good-skill" / "dist").exists())

    def test_output_folder_with_other_files_is_refused_and_kept(self) -> None:
        self.add_skill("good-skill")
        keep = write(self.output / "notes.txt", "mine\n")
        self.assert_fails(self.build(), "was not created by this script", "nothing in it was changed")
        self.assertEqual(keep.read_text(encoding="utf-8"), "mine\n")

    def test_empty_skills_folder(self) -> None:
        self.assert_build_fails("no skills found")


class RepeatabilityTest(PackagingTestCase):
    def test_identical_inputs_give_identical_archives(self) -> None:
        skill = self.add_skill("repeat-skill")
        write(skill / "references" / "a.md", "A\n")
        self.assert_ok(self.build(self.tmp / "first"))
        os.utime(skill / "references" / "a.md", (1_000_000_000, 1_000_000_000))  # different timestamps
        self.assert_ok(self.build(self.tmp / "second"))
        first = (self.tmp / "first" / "repeat-skill.zip").read_bytes()
        self.assertEqual(first, (self.tmp / "second" / "repeat-skill.zip").read_bytes())

    def test_stale_archives_are_removed_by_the_next_build(self) -> None:
        self.add_skill("kept-skill")
        removed = self.add_skill("removed-skill")
        self.assert_ok(self.build())
        for path in removed.iterdir():
            path.unlink()
        removed.rmdir()
        self.assert_ok(self.build())
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), [MANIFEST, *DOCUMENTS, "kept-skill.zip"])

    def test_failed_rebuild_keeps_the_previous_archives_untouched(self) -> None:
        self.add_skill("kept-skill")
        self.assert_ok(self.build())
        before = (self.output / "kept-skill.zip").read_bytes()
        write(self.skills / "broken-skill" / "README.md", "no SKILL.md\n")
        self.assert_fails(self.build(), "missing SKILL.md")
        self.assertEqual((self.output / "kept-skill.zip").read_bytes(), before)
        self.assertFalse(any(p.name.startswith(".dist.") for p in self.tmp.iterdir()), "staging folder left behind")


def load_packager():
    spec = importlib.util.spec_from_file_location("package_skills_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class OutputOwnershipTest(PackagingTestCase):
    """The output folder is replaced only when everything in it was written there by the script."""

    def setUp(self) -> None:
        super().setUp()
        self.add_skill("owned-skill")

    def test_unrelated_zip_in_a_new_output_folder_is_kept(self) -> None:
        user_zip = write(self.output / "my-backup.zip", "user data")
        result = self.build()
        self.assert_fails(result, "was not created by this script", "nothing in it was changed")
        self.assertEqual(user_zip.read_text(encoding="utf-8"), "user data")
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ["my-backup.zip"])

    def test_unrelated_zip_added_to_a_managed_folder_is_kept(self) -> None:
        self.assert_ok(self.build())
        managed = (self.output / "owned-skill.zip").read_bytes()
        user_zip = write(self.output / "my-backup.zip", "user data")
        user_txt = write(self.output / "notes.txt", "notes")
        self.assert_fails(self.build(), "my-backup.zip (not created by this script)", "notes.txt (not created by this script)")
        self.assertEqual((user_zip.read_text(encoding="utf-8"), user_txt.read_text(encoding="utf-8")), ("user data", "notes"))
        self.assertEqual((self.output / "owned-skill.zip").read_bytes(), managed)

    def test_changed_managed_archive_is_not_overwritten(self) -> None:
        self.assert_ok(self.build())
        (self.output / "owned-skill.zip").write_bytes(b"edited by hand")
        self.assert_fails(self.build(), "owned-skill.zip (changed since it was built)")
        self.assertEqual((self.output / "owned-skill.zip").read_bytes(), b"edited by hand")

    def test_foreign_manifest_is_not_trusted(self) -> None:
        write(self.output / MANIFEST, json.dumps({"files": {"x.zip": "0"}}))
        write(self.output / "x.zip", "user data")
        self.assert_fails(self.build(), "not a manifest written by this script")
        self.assertEqual((self.output / "x.zip").read_text(encoding="utf-8"), "user data")

    def test_repeated_packaging_into_the_same_folder(self) -> None:
        self.assert_ok(self.build())
        first = (self.output / "owned-skill.zip").read_bytes()
        self.assert_ok(self.build())
        self.assert_ok(self.build())
        self.assertEqual((self.output / "owned-skill.zip").read_bytes(), first)
        recorded = json.loads((self.output / MANIFEST).read_text(encoding="utf-8"))["files"]
        self.assertEqual(recorded, {
            "owned-skill.zip": hashlib.sha256(first).hexdigest(),
            "base-item.md": hashlib.sha256(RULE.encode()).hexdigest(),
            "base-item.prompt.md": hashlib.sha256(PROMPT.encode()).hexdigest(),
        })

    def test_output_containing_the_skills_folder_is_refused(self) -> None:
        self.assert_fails(self.build(output=self.tmp), "must be outside the skills directory")
        self.assertTrue((self.skills / "owned-skill" / "SKILL.md").is_file())

    def test_failed_replacement_restores_the_previous_output(self) -> None:
        self.assert_ok(self.build())
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        write(self.skills / "owned-skill" / "references" / "new.md", "new\n")
        packager = load_packager()
        real_replace = os.replace

        def failing_replace(source, destination):
            if ".staging-" in str(source):
                raise OSError("simulated failure while moving the new archives into place")
            return real_replace(source, destination)

        packager.os.replace = failing_replace
        try:
            with self.assertRaises(packager.PackagingError) as caught:
                packager.build(self.tmp, self.output)
        finally:
            packager.os.replace = real_replace
        self.assertIn("the previous files were restored", str(caught.exception))
        self.assertEqual({p.name: p.read_bytes() for p in self.output.iterdir()}, before)
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith(".dist.")], [],
                         "staging or backup folder left behind")


class VerifyTest(PackagingTestCase):
    def setUp(self) -> None:
        super().setUp()
        skill = self.add_skill("alpha-skill")
        write(skill / "references" / "a.md", "A\n")
        self.add_skill("beta-skill")
        self.assert_ok(self.build())

    def verify(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return self.run_script("verify", "--output", str(self.output), *extra)

    def rewrite(self, archive: str, entries: list[tuple[str, bytes]]) -> None:
        with zipfile.ZipFile(self.output / archive, "w") as zf:
            for name, data in entries:
                zf.writestr(name, data)

    def test_fresh_build_verifies(self) -> None:
        self.assert_ok(self.verify())

    def test_missing_archive(self) -> None:
        (self.output / "beta-skill.zip").unlink()
        self.assert_fails(self.verify(), "beta-skill.zip: missing release file")

    def test_unexpected_archive(self) -> None:
        write(self.output / "stale-skill.zip", "x")
        self.assert_fails(self.verify(), "stale-skill.zip: unexpected entry")

    def test_changed_content(self) -> None:
        self.rewrite("beta-skill.zip", [("beta-skill/", b""), ("beta-skill/SKILL.md", b"changed")])
        self.assert_fails(self.verify(), "beta-skill.zip: SKILL.md differs from the source file")

    def test_duplicate_entries(self) -> None:
        data = (self.skills / "beta-skill" / "SKILL.md").read_bytes()
        with self.assertWarns(UserWarning):  # zipfile warns when writing a duplicate name
            self.rewrite("beta-skill.zip", [("beta-skill/SKILL.md", data), ("beta-skill/SKILL.md", data)])
        self.assert_fails(self.verify(), "duplicate entries: beta-skill/SKILL.md")

    def test_entry_outside_the_top_level_folder(self) -> None:
        data = (self.skills / "beta-skill" / "SKILL.md").read_bytes()
        self.rewrite("beta-skill.zip", [("beta-skill/SKILL.md", data), ("../evil.md", b"x")])
        self.assert_fails(self.verify(), "entry outside the top-level folder")

    def test_extra_file_in_archive(self) -> None:
        data = (self.skills / "beta-skill" / "SKILL.md").read_bytes()
        self.rewrite("beta-skill.zip", [("beta-skill/SKILL.md", data), ("beta-skill/extra.md", b"x")])
        self.assert_fails(self.verify(), "unexpected files: extra.md")

    def test_independent_file_list(self) -> None:
        listing = self.tmp / "listing"
        files = ["skills/README.md", "skills/alpha-skill/SKILL.md", "skills/alpha-skill/references/a.md",
                 "skills/beta-skill/SKILL.md", "rules/README.md", "rules/base-item.md",
                 "prompt-templates/README.md", "prompt-templates/base-item.md"]
        listing.write_bytes(b"\0".join(f.encode() for f in files) + b"\0")
        self.assert_ok(self.verify("--expected-files", str(listing)))

        listing.write_bytes(b"\0".join(f.encode() for f in files + ["skills/beta-skill/references/b.md"]))
        self.assert_fails(self.verify("--expected-files", str(listing)), "missing files: references/b.md")

        for path, message in {
            "skills/gamma-skill/SKILL.md": "skills/gamma-skill: listed in",
            "rules/other-rule.md": "rules/other-rule: listed in",
            "rules/nested/other.md": "rules/nested/other: listed in",
            "prompt-templates/other-template.md": "prompt-templates/other-template: listed in",
        }.items():
            with self.subTest(listed=path):
                listing.write_bytes(b"\0".join(f.encode() for f in files + [path]))
                self.assert_fails(self.verify("--expected-files", str(listing)), message)
        for path, message in {
            "skills/beta-skill/SKILL.md": "skills/beta-skill: not listed in",
            "rules/base-item.md": "rules/base-item: not listed in",
            "prompt-templates/base-item.md": "prompt-templates/base-item: not listed in",
        }.items():
            with self.subTest(not_listed=path):
                listing.write_bytes(b"\0".join(f.encode() for f in files if f != path))
                self.assert_fails(self.verify("--expected-files", str(listing)), message)

    def test_missing_changed_and_linked_documents(self) -> None:
        for name in DOCUMENTS:
            path = self.output / name
            original = path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(original + b"\n")
                self.assert_fails(self.verify(), f"{name}: differs from the SHA-256", f"{name}: differs from ")
                (self.output / MANIFEST).rename(self.tmp / "manifest")   # as in the release workflow's publish job
                self.assert_fails(self.verify(), f"{name}: differs from ")
                path.unlink()
                self.assert_fails(self.verify(), f"{name}: missing release file")
                path.mkdir()
                self.assert_fails(self.verify(), f"{name}: not a regular file")
                path.rmdir()
                path.write_bytes(original)
                self.assert_ok(self.verify())
                (self.tmp / "manifest").rename(self.output / MANIFEST)


class DocumentTest(PackagingTestCase):
    """Rules and prompt templates as release files."""

    def setUp(self) -> None:
        super().setUp()
        self.add_skill("base-item")   # the same id in all three folders

    def test_one_id_in_every_folder_gives_three_files(self) -> None:
        self.assert_ok(self.build())
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), [MANIFEST, *DOCUMENTS, "base-item.zip"])
        self.assertEqual((self.output / "base-item.md").read_bytes(), RULE.encode())
        self.assertEqual((self.output / "base-item.prompt.md").read_bytes(), PROMPT.encode())

    def test_new_changed_and_removed_items_need_no_other_change(self) -> None:
        self.assert_ok(self.build())
        write(self.tmp / "rules" / "new-rule.md", "New.\n")
        write(self.tmp / "prompt-templates" / "base-item.md", template_md("Changed.\n"))
        self.assert_ok(self.build())
        self.assertEqual((self.output / "new-rule.md").read_bytes(), b"New.\n")
        self.assertEqual((self.output / "base-item.prompt.md").read_bytes(), b"Changed.\n")
        (self.tmp / "rules" / "base-item.md").unlink()
        self.assert_ok(self.build())
        self.assertFalse((self.output / "base-item.md").exists())

    def assert_item_refused(self, folder: str, name: str, content: bytes, fragment: str) -> None:
        path = self.tmp / folder / name
        before = path.read_bytes() if path.exists() else None
        path.write_bytes(content)
        self.assert_fails(self.build(), f"{folder}/{name}: {fragment}")
        self.assertFalse(self.output.exists())
        path.unlink() if before is None else path.write_bytes(before)

    def test_entries_that_are_not_items(self) -> None:
        for folder in ("rules", "prompt-templates"):
            for name in ("Bad_Name.md", "a.prompt.md", "notes.txt", "a--b.md", ".hidden.md"):
                with self.subTest(folder=folder, name=name):
                    self.assert_item_refused(folder, name, template_md().encode(), "not <id>.md")
            (self.tmp / folder / "nested").mkdir()
            self.assert_fails(self.build(), f"{folder}/nested: not <id>.md")
            (self.tmp / folder / "nested").rmdir()
            write(self.tmp / folder / ".DS_Store", "junk")
        self.assert_ok(self.build())

    def test_invalid_rules(self) -> None:
        self.assert_item_refused("rules", "base-item.md", b" \n", "is empty")
        self.assert_item_refused("rules", "base-item.md", b"\xff", "not valid UTF-8")

    def test_invalid_prompt_templates(self) -> None:
        for content, fragment in {
            "# T\n": "needs exactly one \"## Prompt\" section, found 0",
            template_md(after="\n## Prompt\n"): "needs exactly one \"## Prompt\" section, found 2",
            "## Prompt\n\nText.\n": "its \"## Prompt\" section must start with a ```text code block",
            "## Prompt\n": "its \"## Prompt\" section must start with a ```text code block",
            "## Prompt\n\n```\nx\n```\n": "its \"## Prompt\" section must start with a ```text code block",
            "## Prompt\n\n````text\nx\n```\n": "its prompt code block is not closed",
            template_md(" \n"): "its prompt code block is empty",
            template_md(after="More.\n"): "its \"## Prompt\" section has text after the prompt code block",
            template_md().replace("\n", "\r\n"): "needs exactly one \"## Prompt\" section, found 0",
        }.items():
            with self.subTest(fragment=fragment):
                self.assert_item_refused("prompt-templates", "base-item.md", content.encode(), fragment)

    def test_missing_or_empty_folders(self) -> None:
        for folder in ("rules", "prompt-templates"):
            with self.subTest(folder=folder):
                item = self.tmp / folder / "base-item.md"
                content = item.read_bytes()
                item.unlink()
                self.assert_fails(self.build(), f"{folder}: no items found")
                (self.tmp / folder).rename(self.tmp / "away")
                self.assert_fails(self.build(), f"{folder} directory not found")
                (self.tmp / "away").rename(self.tmp / folder)
                item.write_bytes(content)

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_symbolic_links_are_rejected(self) -> None:
        for folder in ("rules", "prompt-templates"):
            with self.subTest(folder=folder):
                link = self.tmp / folder / "linked-item.md"
                link.symlink_to(write(self.tmp / "outside.md", template_md()))
                self.assert_fails(self.build(), f"{folder}/linked-item.md: symbolic links")
                link.unlink()
                (self.tmp / folder).rename(self.tmp / "real")
                (self.tmp / folder).symlink_to(self.tmp / "real", target_is_directory=True)
                self.assert_fails(self.build(), f"the {folder} directory is a symbolic link")
                (self.tmp / folder).unlink()
                (self.tmp / "real").rename(self.tmp / folder)

    def test_output_in_a_source_folder_is_refused(self) -> None:
        for folder in ("rules", "prompt-templates"):
            self.assert_fails(self.build(output=self.tmp / folder / "dist"), f"must be outside the {folder} directory")


def profile_json(pid: str, components: list[str], installable: bool = True, extends: str | None = None,
                 policy: str | None = "base-item") -> str:
    return json.dumps({"format": "andy-agent-skills/profile", "format_version": 1, "id": pid, "title": pid.title(),
                       "installable": installable, "extends": extends, "components": components,
                       "evidence_policy": policy if installable else None, "compatible_skills": [],
                       "known_issues": []})


def component(cid: str, kind: str) -> dict:
    return {"id": cid, "rule_file": f"rules/{cid}.md", "kind": kind, "evidence_boundary": None,
            "requires": [], "requires_one_of": [], "conflicts_with": []}


class ProfileTest(PackagingTestCase):
    """Profiles as release files: their rules, in load order, each between its own markers."""

    def setUp(self) -> None:
        super().setUp()
        self.add_skill("base-item")
        write(self.tmp / "rules" / "second-rule.md", "Second.\n")
        write(self.tmp / "rules" / "README.md", "# Rules\n\n### [Base Item](base-item.md)\n\n### [Second Rule](second-rule.md)\n")
        write(self.tmp / "policies" / "evidence-policies.json", json.dumps({
            "format": "andy-agent-skills/evidence-policies", "format_version": 1, "evidence_boundaries": {},
            "components": [component("base-item", "evidence-policy"), component("second-rule", "layer")]}))
        # The profile has the id of a rule, and extends a base that cannot be applied alone.
        write(self.tmp / "profiles" / "shared-base.json", profile_json("shared-base", ["base-item"], installable=False))
        write(self.tmp / "profiles" / "base-item.json", profile_json("base-item", ["second-rule"], extends="shared-base"))
        write(self.tmp / "profiles" / "README.md", "# Profiles\n")

    def expected(self) -> bytes:
        return (b"<!-- BEGIN library instruction: base-item -->\n" + RULE.encode() + b"\n"   # final newline added
                b"<!-- END library instruction: base-item -->\n\n"
                b"<!-- BEGIN library instruction: second-rule -->\nSecond.\n<!-- END library instruction: second-rule -->\n")

    def test_profile_file_holds_its_rules_in_load_order(self) -> None:
        self.assert_ok(self.build())
        self.assertEqual((self.output / "base-item.profile.md").read_bytes(), self.expected())
        self.assertEqual((self.output / "base-item.md").read_bytes(), RULE.encode())
        self.assertFalse((self.output / "shared-base.profile.md").exists())

    def test_invalid_profile_fails_the_build(self) -> None:
        write(self.tmp / "profiles" / "base-item.json", profile_json("base-item", ["unknown-rule"], extends="shared-base"))
        self.assert_fails(self.build(), "profiles: ")
        self.assertFalse(self.output.exists())

    def test_verify_compares_the_profile_with_its_rules(self) -> None:
        self.assert_ok(self.build())
        write(self.tmp / "rules" / "second-rule.md", "Changed.\n")
        self.assert_fails(self.run_script("verify", "--output", str(self.output)),
                          "base-item.profile.md: differs from the rules of profiles/base-item.json",
                          "second-rule.md: differs from rules/second-rule.md")

    def test_expected_files_need_every_installable_profile(self) -> None:
        self.assert_ok(self.build())
        listing = self.tmp / "listed"
        listed = ["skills/base-item/SKILL.md", "rules/base-item.md", "rules/second-rule.md", "rules/README.md", "prompt-templates/base-item.md",
                  "profiles/shared-base.json", "profiles/README.md"]
        listing.write_bytes("\0".join(listed).encode())
        self.assert_fails(self.run_script("verify", "--output", str(self.output), "--expected-files", str(listing)),
                          f"profiles/base-item: not listed in {listing}")
        listing.write_bytes("\0".join(listed + ["profiles/base-item.json"]).encode())
        self.assert_ok(self.run_script("verify", "--output", str(self.output), "--expected-files", str(listing)))

    def test_a_listed_installable_profile_without_a_file_fails(self) -> None:
        self.assert_ok(self.build())
        write(self.tmp / "profiles" / "extra.json", profile_json("extra", ["second-rule"], extends="shared-base"))
        listing = self.tmp / "listed"
        listing.write_bytes("\0".join(["skills/base-item/SKILL.md", "rules/base-item.md", "rules/second-rule.md",
                                       "prompt-templates/base-item.md",
                                       "profiles/shared-base.json", "profiles/base-item.json",
                                       "profiles/extra.json"]).encode())
        result = self.run_script("verify", "--output", str(self.output), "--expected-files", str(listing))
        self.assert_fails(result, "extra.profile.md: missing release file")


class RepositoryItemsTest(unittest.TestCase):
    """Builds the release files of this repository and checks each against its source."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.output = Path(cls._tmp.name) / "archives"
        cls.result = subprocess.run([sys.executable, "-I", str(SCRIPT), "build", "--output", str(cls.output)],
                                    capture_output=True, text=True)
        cls.skill_dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir())

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_build_succeeds(self) -> None:
        self.assertEqual(self.result.returncode, 0, self.result.stdout + self.result.stderr)

    def test_one_archive_per_skill(self) -> None:
        self.assertTrue(self.skill_dirs)
        self.assertEqual(sorted(p.name for p in self.output.glob("*.zip")),
                         sorted(f"{d.name}.zip" for d in self.skill_dirs))

    def test_one_text_file_per_rule_and_prompt_template(self) -> None:
        expected = {}
        for path in (ROOT / "rules").glob("*.md"):
            expected[f"{path.stem}.md"] = path.read_bytes()
        for path in (ROOT / "prompt-templates").glob("*.md"):
            # Independent of the script: the repository's templates all end with the prompt's code block.
            block = re.search(rb"^## Prompt\n+(`{3,})text\n(.*)^\1\n*\Z", path.read_bytes(), re.M | re.S)
            self.assertTrue(block or path.name == "README.md", path.name)
            expected[f"{path.stem}.prompt.md"] = block and block.group(2)
        del expected["README.md"], expected["README.prompt.md"]
        files = {p.name: p.read_bytes() for p in self.output.iterdir()
                 if p.suffix != ".zip" and p.name != MANIFEST and not p.name.endswith(".profile.md")}
        self.assertEqual(files, expected)

    def test_one_file_per_installable_profile(self) -> None:
        # Independent of the scripts: load order from the JSON files, markers spelled out here.
        def rules(pid: str) -> list[str]:
            data = json.loads((ROOT / "profiles" / f"{pid}.json").read_text(encoding="utf-8"))
            return (rules(data["extends"]) if data["extends"] else []) + data["components"]

        expected = {}
        for path in sorted((ROOT / "profiles").glob("*.json")):
            if not json.loads(path.read_text(encoding="utf-8"))["installable"]:
                continue
            blocks = []
            for rule_id in rules(path.stem):
                text = (ROOT / "rules" / f"{rule_id}.md").read_bytes()
                blocks.append(f"<!-- BEGIN library instruction: {rule_id} -->\n".encode() + text
                              + (b"" if text.endswith(b"\n") else b"\n")
                              + f"<!-- END library instruction: {rule_id} -->\n".encode())
            expected[f"{path.stem}.profile.md"] = b"\n".join(blocks)
        self.assertTrue(expected)
        self.assertEqual({p.name: p.read_bytes() for p in self.output.glob("*.profile.md")}, expected)

    def test_every_archive_matches_its_skill_folder(self) -> None:
        for skill_dir in self.skill_dirs:
            with self.subTest(skill=skill_dir.name):
                expected = {f"{skill_dir.name}/{p}": data for p, data in source_files(skill_dir).items()}
                self.assertEqual(archive_files(self.output / f"{skill_dir.name}.zip"), expected)

    def test_reviewing_website_seo_regression(self) -> None:
        skill_dir = SKILLS / "reviewing-website-seo"
        references = sorted(p.name for p in (skill_dir / "references").iterdir() if p.is_file())
        self.assertTrue(references, "reviewing-website-seo is expected to have reference files")
        self.assertTrue((skill_dir / "agents" / "openai.yaml").is_file())
        names = set(archive_files(self.output / "reviewing-website-seo.zip"))
        self.assertIn("reviewing-website-seo/SKILL.md", names)
        self.assertIn("reviewing-website-seo/agents/openai.yaml", names)
        for reference in references:
            self.assertIn(f"reviewing-website-seo/references/{reference}", names)

    def test_repository_build_is_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            second = Path(tmp) / "archives"
            result = subprocess.run([sys.executable, "-I", str(SCRIPT), "build", "--output", str(second)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            for archive in sorted(self.output.iterdir()):
                with self.subTest(archive=archive.name):
                    self.assertEqual(archive.read_bytes(), (second / archive.name).read_bytes())

    def test_archive_permissions_are_normalized(self) -> None:
        for archive in sorted(self.output.glob("*.zip")):
            with zipfile.ZipFile(archive) as zf:
                for info in zf.infolist():
                    mode = info.external_attr >> 16
                    with self.subTest(entry=info.filename):
                        if info.is_dir():
                            self.assertTrue(stat.S_ISDIR(mode))
                        else:
                            self.assertTrue(stat.S_ISREG(mode))
                            self.assertIn(mode & 0o777, (0o644, 0o755))



class SourceFileListTest(unittest.TestCase):
    """Every `git ls-files` list given to `verify --expected-files` names exactly the packager's source folders."""

    LIST = re.compile(r"git ls-files -z -- ([a-z][a-z -]*?)\s*(?:>|`|\"|$)", re.M)

    def test_every_listing_names_every_source_folder(self) -> None:
        folders = list(load_packager().SOURCE_FOLDERS)
        files = [*sorted((ROOT / ".github" / "workflows").glob("*.yml")), ROOT / "docs" / "installation.md", SCRIPT]
        found = 0
        for path in files:
            for match in self.LIST.finditer(path.read_text(encoding="utf-8")):
                found += 1
                with self.subTest(file=path.relative_to(ROOT).as_posix(), listing=match.group(0)):
                    self.assertEqual(match.group(1).split(), folders)
        self.assertGreaterEqual(found, 4, "the listings in the workflows, the guide and the packager were not found")


if __name__ == "__main__":
    unittest.main()
