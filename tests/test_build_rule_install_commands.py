"""Regression tests for scripts/build_rule_install_commands.py and its two outputs.

- The committed outputs, docs/rule-install-commands.md and docs/rule-install-commands.json, are
  current, and both list the same command for every rule and destination.
- The JSON identifies every install by host, scope and target, once each.
- The commands keep their safeguards. Each command is run with `sh` in a temporary project and home
  folder, downloading the rule with curl from a local file:// URL instead of GitHub, so no network
  access is needed.

Needs a POSIX shell and curl. Uses no Git. Run: python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "scripts" / "build_rule_install_commands.py"
PAGE = ROOT / "docs" / "rule-install-commands.md"
JSON_FILE = ROOT / "docs" / "rule-install-commands.json"
KEYS = {
    ("claude-code", "project", "rule-file"), ("claude-code", "user", "rule-file"),
    ("claude-code", "project", "claude-md"), ("claude-code", "user", "claude-md"),
    ("codex", "project", "agents-md"), ("codex", "user", "agents-md"),
}


def load_json() -> dict:
    return json.loads(JSON_FILE.read_text(encoding="utf-8"))


class OutputsTest(unittest.TestCase):
    def test_outputs_are_current(self) -> None:
        result = subprocess.run([sys.executable, str(GENERATOR), "--check"], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_json_header(self) -> None:
        data = load_json()
        self.assertEqual(data["format"], "andy-agent-skills/rule-install-commands")
        self.assertEqual(data["format_version"], 1)
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(f"https://github.com/{data['repository']}", manifest["repository"])

    def test_every_rule_has_one_command_per_destination(self) -> None:
        data = load_json()
        slugs = sorted(p.stem for p in (ROOT / "rules").glob("*.md") if p.name != "README.md")
        self.assertEqual([r["id"] for r in data["rules"]], slugs)
        for rule in data["rules"]:
            with self.subTest(rule=rule["id"]):
                self.assertEqual(rule["source"], f"rules/{rule['id']}.md")
                self.assertEqual(rule["url"], f"https://github.com/{data['repository']}/releases/latest/download/{rule['id']}.md")
                keys = [(i["host"], i["scope"], i["target"]) for i in rule["installs"]]
                self.assertEqual(len(keys), len(set(keys)), "duplicate destination")
                self.assertEqual(set(keys), KEYS)
                for install in rule["installs"]:
                    self.assertIn(install["run_in"], {"project-root", "any-folder"})
                    self.assertEqual(install["run_in"] == "project-root", install["scope"] == "project")
                    self.assertNotIn("{", install["destination"])
                    self.assertIn(f"url='{rule['url']}'", install["command"])
                    self.assertTrue(install["command"].startswith("(\n") and install["command"].endswith("\n)"))

    def test_every_download_is_a_file_the_release_has(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            built = Path(tmp) / "release"
            subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "package_skills.py"), "build", "--output",
                            str(built)], check=True, capture_output=True)
            for rule in load_json()["rules"]:
                with self.subTest(rule=rule["id"]):
                    self.assertEqual((built / rule["url"].rsplit("/", 1)[1]).read_bytes(),
                                     (ROOT / rule["source"]).read_bytes())

    def test_nothing_is_downloaded_from_a_branch(self) -> None:
        for path in (PAGE, JSON_FILE):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("raw.githubusercontent.com", text)
            self.assertEqual(len(re.findall(r"url='", text)), len(re.findall(r"url='https://github\.com/[^/]+/[^/]+/releases/latest/download/", text)))

    def test_page_and_json_list_the_same_commands(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        sections = dict(re.findall(r'<a id="([a-z0-9-]+)"></a>\n(.*?)(?=<a id="|\Z)', page, re.S))
        for rule in load_json()["rules"]:
            with self.subTest(rule=rule["id"]):
                blocks = re.findall(r"^```sh\n(.*?)\n```$", sections[rule["id"]], re.S | re.M)
                self.assertEqual(blocks, [i["command"] for i in rule["installs"]])


@unittest.skipUnless(shutil.which("sh") and shutil.which("curl"), "needs sh and curl")
class CommandBehaviorTest(unittest.TestCase):
    """Runs the generated commands against a local copy of a rule."""

    SLUG = "preserve-task-scope"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.project, self.home = base / "project", base / "home"
        self.project.mkdir()
        self.home.mkdir()
        self.rule = (ROOT / "rules" / f"{self.SLUG}.md").read_bytes()
        self.source = base / "rule.md"
        self.source.write_bytes(self.rule)
        rule = next(r for r in load_json()["rules"] if r["id"] == self.SLUG)
        self.url = rule["url"]
        self.installs = {(i["host"], i["scope"], i["target"]): i["command"] for i in rule["installs"]}

    def run_command(self, key: tuple[str, str, str], source: Path | None = None,
                    env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        command = self.installs[key].replace(f"url='{self.url}'", f"url='{(source or self.source).as_uri()}'", 1)
        self.assertNotIn(self.url, command)
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home), **(env or {})}
        return subprocess.run(["sh", "-c", command], cwd=self.project, env=environment,
                              capture_output=True, text=True)

    def block(self) -> bytes:
        return (f"<!-- BEGIN library instruction: {self.SLUG} -->\n".encode() + self.rule +
                f"<!-- END library instruction: {self.SLUG} -->\n".encode())

    def test_rule_file_is_installed_once_and_never_replaced(self) -> None:
        key = ("claude-code", "project", "rule-file")
        dest = self.project / ".claude" / "rules" / f"{self.SLUG}.md"
        first = self.run_command(key)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn(f"Installed: .claude/rules/{self.SLUG}.md", first.stdout)
        self.assertEqual(dest.read_bytes(), self.rule)
        self.assertIn("Already installed", self.run_command(key).stdout)
        dest.write_text("my edits\n", encoding="utf-8")
        kept = self.run_command(key)
        self.assertEqual(kept.returncode, 0)
        self.assertIn("Kept your version", kept.stdout)
        self.assertEqual(dest.read_text(encoding="utf-8"), "my edits\n")

    def test_user_rule_file_goes_to_the_home_folder(self) -> None:
        result = self.run_command(("claude-code", "user", "rule-file"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".claude" / "rules" / f"{self.SLUG}.md").read_bytes(), self.rule)

    def test_failed_download_changes_nothing(self) -> None:
        missing = self.source.with_name("missing.md")
        for key in self.installs:
            with self.subTest(key=key):
                result = self.run_command(key, source=missing, env={"CODEX_HOME": str(self.home / "codex")})
                self.assertEqual(result.returncode, 1)
                self.assertIn("Download failed: nothing was changed.", result.stderr)
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertEqual(list(self.home.iterdir()), [])

    def test_empty_download_changes_nothing(self) -> None:
        empty = self.source.with_name("empty.md")
        empty.write_bytes(b"")
        result = self.run_command(("codex", "project", "agents-md"), source=empty)
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_claude_md_keeps_existing_text_and_adds_the_block_once(self) -> None:
        dest = self.project / "CLAUDE.md"
        dest.write_bytes(b"# My project\nno trailing newline")
        key = ("claude-code", "project", "claude-md")
        self.assertEqual(self.run_command(key).returncode, 0)
        self.assertEqual(dest.read_bytes(), b"# My project\nno trailing newline\n\n" + self.block())
        again = self.run_command(key)
        self.assertIn("Already installed: ./CLAUDE.md", again.stdout)
        self.assertEqual(dest.read_bytes(), b"# My project\nno trailing newline\n\n" + self.block())

    def test_new_project_claude_md_imports_existing_agents_md(self) -> None:
        (self.project / "AGENTS.md").write_text("codex notes\n", encoding="utf-8")
        result = self.run_command(("claude-code", "project", "claude-md"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Started ./CLAUDE.md with @AGENTS.md", result.stdout)
        self.assertEqual((self.project / "CLAUDE.md").read_bytes(), b"@AGENTS.md\n\n" + self.block())
        self.assertEqual((self.project / "AGENTS.md").read_text(encoding="utf-8"), "codex notes\n")

    def test_no_import_when_another_claude_file_exists(self) -> None:
        (self.project / "AGENTS.md").write_text("codex notes\n", encoding="utf-8")
        (self.project / "CLAUDE.local.md").write_text("local\n", encoding="utf-8")
        self.run_command(("claude-code", "project", "claude-md"))
        self.assertEqual((self.project / "CLAUDE.md").read_bytes(), self.block())

    def test_block_installed_by_the_website_is_recognized(self) -> None:
        dest = self.project / "AGENTS.md"
        earlier = b"<!-- BEGIN library instruction: " + self.SLUG.encode() + b" -->\nolder text\n" \
                  b"<!-- END library instruction: " + self.SLUG.encode() + b" -->\n"
        dest.write_bytes(earlier)
        result = self.run_command(("codex", "project", "agents-md"))
        self.assertIn("Already installed: AGENTS.md", result.stdout)
        self.assertEqual(dest.read_bytes(), earlier)

    def test_codex_project_uses_a_non_empty_override(self) -> None:
        (self.project / "AGENTS.override.md").write_text("override\n", encoding="utf-8")
        self.run_command(("codex", "project", "agents-md"))
        self.assertEqual((self.project / "AGENTS.override.md").read_bytes(), b"override\n\n" + self.block())
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_codex_project_ignores_an_empty_override(self) -> None:
        (self.project / "AGENTS.override.md").write_bytes(b"")
        self.run_command(("codex", "project", "agents-md"))
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), self.block())

    def test_codex_user_honours_codex_home(self) -> None:
        codex_home = self.home / "custom-codex"
        result = self.run_command(("codex", "user", "agents-md"), env={"CODEX_HOME": str(codex_home)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((codex_home / "AGENTS.md").read_bytes(), self.block())
        self.assertFalse((self.home / ".codex").exists())

    def test_codex_user_defaults_to_dot_codex_and_its_override(self) -> None:
        default = self.home / ".codex"
        default.mkdir()
        (default / "AGENTS.override.md").write_text("mine\n", encoding="utf-8")
        self.run_command(("codex", "user", "agents-md"))
        self.assertEqual((default / "AGENTS.override.md").read_bytes(), b"mine\n\n" + self.block())

    def test_user_claude_md_is_created_in_the_home_folder(self) -> None:
        result = self.run_command(("claude-code", "user", "claude-md"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".claude" / "CLAUDE.md").read_bytes(), self.block())


if __name__ == "__main__":
    unittest.main()
