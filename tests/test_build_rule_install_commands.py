"""Regression tests for scripts/build_rule_install_commands.py and its two outputs.

- The committed outputs, docs/rule-install-commands.md and docs/rule-install-commands.json, are
  current, and both list the same command for every rule and destination.
- The JSON identifies every install by host, scope and target, once each.
- The commands keep their safeguards. Each command is run with `sh` in a temporary project and home
  folder, downloading the rule with curl from a local file:// URL instead of GitHub, so no network
  access is needed.
- Every profile that can be applied alone has the same six commands, which install the profile's one
  release file under its own name and markers. That file is built here with scripts/package_skills.py
  and compared with the rules installed one by one.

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


def profile_rules(pid: str) -> list[str]:
    """A profile's rules in load order, read from profiles/*.json here, independently of the scripts."""
    data = json.loads((ROOT / "profiles" / f"{pid}.json").read_text(encoding="utf-8"))
    return (profile_rules(data["extends"]) if data["extends"] else []) + data["components"]


def installable_profiles() -> list[str]:
    return sorted(p.stem for p in (ROOT / "profiles").glob("*.json")
                  if json.loads(p.read_text(encoding="utf-8"))["installable"])


def build_release(target: Path) -> Path:
    built = target / "release"
    subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "package_skills.py"), "build", "--output", str(built)],
                   check=True, capture_output=True)
    return built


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
            built = build_release(Path(tmp))
            for rule in load_json()["rules"]:
                with self.subTest(rule=rule["id"]):
                    self.assertEqual((built / rule["url"].rsplit("/", 1)[1]).read_bytes(),
                                     (ROOT / rule["source"]).read_bytes())
            for profile in load_json()["profiles"]:
                with self.subTest(profile=profile["id"]):
                    self.assertTrue((built / profile["url"].rsplit("/", 1)[1]).is_file())

    def test_every_installable_profile_has_one_command_per_destination(self) -> None:
        data = load_json()
        self.assertEqual([p["id"] for p in data["profiles"]], installable_profiles())
        for profile in data["profiles"]:
            pid = profile["id"]
            with self.subTest(profile=pid):
                self.assertEqual(profile["source"], f"profiles/{pid}.json")
                self.assertEqual(profile["rules"], profile_rules(pid))
                self.assertEqual(profile["url"],
                                 f"https://github.com/{data['repository']}/releases/latest/download/{pid}.profile.md")
                self.assertEqual({(i["host"], i["scope"], i["target"]) for i in profile["installs"]}, KEYS)
                self.assertEqual(len(profile["installs"]), len(KEYS))
                for install in profile["installs"]:
                    command = install["command"]
                    self.assertIn(f"url='{profile['url']}'", command)
                    self.assertNotIn("library instruction", command)
                    if install["target"] == "rule-file":
                        self.assertTrue(install["destination"].endswith(f"/rules/{pid}.profile.md"))
                        self.assertIn(f"/rules/{pid}.profile.md", command)
                    else:
                        self.assertIn(f"begin='<!-- BEGIN library profile: {pid} -->'", command)
                        self.assertIn(f"end='<!-- END library profile: {pid} -->'", command)

    def test_rule_part_of_the_json_has_no_profile_fields(self) -> None:
        self.assertEqual(set(load_json()), {"format", "format_version", "generated_by", "repository", "rules", "profiles"})
        for rule in load_json()["rules"]:
            self.assertEqual(set(rule), {"id", "source", "url", "installs"})

    def test_nothing_is_downloaded_from_a_branch(self) -> None:
        for path in (PAGE, JSON_FILE):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("raw.githubusercontent.com", text)
            self.assertEqual(len(re.findall(r"url='", text)), len(re.findall(r"url='https://github\.com/[^/]+/[^/]+/releases/latest/download/", text)))

    def test_page_and_json_list_the_same_commands(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        sections = dict(re.findall(r'<a id="([a-z0-9-]+)"></a>\n(.*?)(?=<a id="|\Z)', page, re.S))
        data = load_json()
        items = [(r["id"], r) for r in data["rules"]] + [(f"profile-{p['id']}", p) for p in data["profiles"]]
        for anchor, item in items:
            with self.subTest(item=anchor):
                blocks = re.findall(r"^```sh\n(.*?)\n```$", sections[anchor], re.S | re.M)
                self.assertEqual(blocks, [i["command"] for i in item["installs"]])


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

    def test_reinstalling_after_removing_the_block_keeps_one_blank_line(self) -> None:
        dest = self.project / "AGENTS.md"
        dest.write_bytes(b"# Notes\n")
        key = ("codex", "project", "agents-md")
        for _ in range(3):
            self.assertEqual(self.run_command(key).returncode, 0)
            self.assertEqual(dest.read_bytes(), b"# Notes\n\n" + self.block())
            dest.write_bytes(dest.read_bytes().replace(self.block(), b""))  # the documented removal
        self.assertEqual(dest.read_bytes(), b"# Notes\n\n")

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

    def test_F12_a_begin_marker_without_its_end_is_not_reported_installed(self) -> None:
        begin = f"<!-- BEGIN library instruction: {self.SLUG} -->\n".encode()
        end = f"<!-- END library instruction: {self.SLUG} -->\n".encode()
        config, codex = self.home / ".claude", self.home / ".codex"
        destinations = {("claude-code", "project", "claude-md"): self.project / "CLAUDE.md",
                        ("claude-code", "user", "claude-md"): config / "CLAUDE.md",
                        ("codex", "project", "agents-md"): self.project / "AGENTS.md",
                        ("codex", "user", "agents-md"): codex / "AGENTS.md"}
        for key, dest in destinations.items():
            with self.subTest(destination=key):
                dest.parent.mkdir(parents=True, exist_ok=True)
                for partial in (b"mine\n" + begin + b"half a rule\n", end + b"mine\n" + begin):
                    dest.write_bytes(partial)
                    result = self.run_command(key)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn("Already installed", result.stdout)
                    self.assertIn("Incomplete install", result.stderr)
                    self.assertEqual(dest.read_bytes(), partial)
                # A complete block with other text, edited or from an older release, is reported and left alone.
                complete = b"mine\n" + begin + b"older text\n" + end
                dest.write_bytes(complete)
                result = self.run_command(key)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Kept your version", result.stdout)
                self.assertNotIn("Already installed", result.stdout)
                self.assertEqual(dest.read_bytes(), complete)
                dest.unlink()
                self.assertEqual(self.run_command(key).returncode, 0)
                once = dest.read_bytes()
                self.assertIn("Already installed", self.run_command(key).stdout)
                self.assertEqual(dest.read_bytes(), once)
                self.assertEqual(once.count(begin), 1)

    def test_block_installed_by_the_website_is_recognized(self) -> None:
        dest = self.project / "AGENTS.md"
        for text, message in ((self.rule, "Already installed: AGENTS.md"),
                              (b"older text\n", "Kept your version: AGENTS.md has this rule with different text")):
            with self.subTest(message=message):
                earlier = b"<!-- BEGIN library instruction: " + self.SLUG.encode() + b" -->\n" + text + \
                          b"<!-- END library instruction: " + self.SLUG.encode() + b" -->\n"
                dest.write_bytes(earlier)
                result = self.run_command(("codex", "project", "agents-md"))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(message, result.stdout)
                self.assertEqual(dest.read_bytes(), earlier)

    def test_rerun_compares_the_block_with_the_release(self) -> None:
        """The text between the markers decides: equal, line endings aside, is installed; else it is kept."""
        begin = f"<!-- BEGIN library instruction: {self.SLUG} -->\n".encode()
        end = f"<!-- END library instruction: {self.SLUG} -->\n".encode()
        lines = self.rule.splitlines(keepends=True)
        cases = {
            "the release text": (b"notes\n\n" + self.block() + b"more notes\n", "Already installed"),
            "CRLF line endings": ((b"notes\n\n" + self.block()).replace(b"\n", b"\r\n"), "Already installed"),
            "no newline after the END marker": (self.block().rstrip(b"\n"), "Already installed"),
            "other bytes than UTF-8 around it": (b"caf\xe9\n" + self.block() + b"\xff\n", "Already installed"),
            "an earlier BEGIN line without END": (begin + b"partial\n" + self.block(), "Already installed"),
            "one line changed": (begin + b"".join(lines[:-1]) + b"my line\n" + end, "Kept your version"),
            "one line removed": (begin + b"".join(lines[1:]) + end, "Kept your version"),
            "an empty line added": (begin + self.rule + b"\n" + end, "Kept your version"),
            "an empty block": (begin + end, "Kept your version"),
        }
        for key in (("claude-code", "project", "claude-md"), ("codex", "project", "agents-md")):
            dest = self.project / ("CLAUDE.md" if key[0] == "claude-code" else "AGENTS.md")
            for name, (content, message) in cases.items():
                with self.subTest(destination=key, case=name):
                    dest.write_bytes(content)
                    result = self.run_command(key)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(message, result.stdout)
                    self.assertEqual(result.stdout.count("\n"), 1, result.stdout)
                    self.assertEqual(dest.read_bytes(), content)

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

    # Claude Code reads user instructions from $CLAUDE_CONFIG_DIR when it is set
    # (https://code.claude.com/docs/en/memory), so the all-projects commands write there.

    def test_claude_user_commands_honour_claude_config_dir(self) -> None:
        config = self.home / "my claude config"   # a path with spaces
        env = {"CLAUDE_CONFIG_DIR": str(config)}
        rule_file = self.run_command(("claude-code", "user", "rule-file"), env=env)
        self.assertEqual(rule_file.returncode, 0, rule_file.stderr)
        self.assertIn(f"Installed: {config}/rules/{self.SLUG}.md", rule_file.stdout)
        claude_md = self.run_command(("claude-code", "user", "claude-md"), env=env)
        self.assertEqual(claude_md.returncode, 0, claude_md.stderr)
        self.assertEqual((config / "rules" / f"{self.SLUG}.md").read_bytes(), self.rule)
        self.assertEqual((config / "CLAUDE.md").read_bytes(), self.block())
        self.assertFalse((self.home / ".claude").exists())
        # A repeated run changes nothing.
        self.assertIn("Already installed", self.run_command(("claude-code", "user", "rule-file"), env=env).stdout)
        self.assertIn("Already installed", self.run_command(("claude-code", "user", "claude-md"), env=env).stdout)
        self.assertEqual((config / "CLAUDE.md").read_bytes(), self.block())

    def test_empty_claude_config_dir_means_the_default(self) -> None:
        for key in (("claude-code", "user", "rule-file"), ("claude-code", "user", "claude-md")):
            with self.subTest(key=key):
                result = self.run_command(key, env={"CLAUDE_CONFIG_DIR": ""})
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".claude" / "rules" / f"{self.SLUG}.md").read_bytes(), self.rule)
        self.assertEqual((self.home / ".claude" / "CLAUDE.md").read_bytes(), self.block())

    def test_failed_download_with_claude_config_dir_creates_nothing(self) -> None:
        missing = self.source.with_name("missing.md")
        config = self.home / "my claude config"
        for key in (("claude-code", "user", "rule-file"), ("claude-code", "user", "claude-md")):
            with self.subTest(key=key):
                result = self.run_command(key, source=missing, env={"CLAUDE_CONFIG_DIR": str(config)})
                self.assertEqual(result.returncode, 1)
                self.assertIn("Download failed: nothing was changed.", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])


@unittest.skipUnless(shutil.which("sh") and shutil.which("curl"), "needs sh and curl")
class ProfileCommandBehaviorTest(unittest.TestCase):
    """Runs the profile commands against the profile's release file, built locally."""

    PROFILE = "evidence-gated-academic-mode"   # also a rule id: the two must not meet

    @classmethod
    def setUpClass(cls) -> None:
        cls._release = tempfile.TemporaryDirectory()
        cls.built = build_release(Path(cls._release.name))
        data = load_json()
        cls.profile = next(p for p in data["profiles"] if p["id"] == cls.PROFILE)
        cls.rules = {r["id"]: r for r in data["rules"]}

    @classmethod
    def tearDownClass(cls) -> None:
        cls._release.cleanup()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.project, self.home = base / "project", base / "home"
        self.project.mkdir()
        self.home.mkdir()
        self.file = (self.built / f"{self.PROFILE}.profile.md").read_bytes()

    def run_install(self, item: dict, key: tuple[str, str, str], project: Path | None = None) -> subprocess.CompletedProcess[str]:
        command = next(i["command"] for i in item["installs"] if (i["host"], i["scope"], i["target"]) == key)
        local = (self.built / item["url"].rsplit("/", 1)[1]).as_uri()
        command = command.replace(f"url='{item['url']}'", f"url='{local}'", 1)
        self.assertNotIn(item["url"], command)
        return subprocess.run(["sh", "-c", command], cwd=project or self.project,
                              env={"PATH": os.environ["PATH"], "HOME": str(self.home)}, capture_output=True, text=True)

    def block(self) -> bytes:
        return (f"<!-- BEGIN library profile: {self.PROFILE} -->\n".encode() + self.file
                + f"<!-- END library profile: {self.PROFILE} -->\n".encode())

    def test_profile_file_holds_its_rules_as_installed_one_by_one(self) -> None:
        key = ("codex", "project", "agents-md")
        for rule_id in self.profile["rules"]:
            self.assertEqual(self.run_install(self.rules[rule_id], key).returncode, 0)
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), self.file)

    def test_rule_file_sits_beside_the_rule_with_the_same_id(self) -> None:
        key = ("claude-code", "project", "rule-file")
        rules = self.project / ".claude" / "rules"
        self.assertEqual(self.run_install(self.rules[self.PROFILE], key).returncode, 0)
        first = self.run_install(self.profile, key)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn(f"Installed: .claude/rules/{self.PROFILE}.profile.md", first.stdout)
        self.assertEqual((rules / f"{self.PROFILE}.profile.md").read_bytes(), self.file)
        self.assertEqual((rules / f"{self.PROFILE}.md").read_bytes(), (ROOT / "rules" / f"{self.PROFILE}.md").read_bytes())
        self.assertIn("Already installed", self.run_install(self.profile, key).stdout)

    def test_claude_md_keeps_existing_text_and_adds_the_profile_once(self) -> None:
        key = ("claude-code", "project", "claude-md")
        claude_md = self.project / "CLAUDE.md"
        claude_md.write_bytes(b"# My notes\nno final newline")
        result = self.run_install(self.profile, key)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(claude_md.read_bytes(), b"# My notes\nno final newline\n\n" + self.block())
        again = self.run_install(self.profile, key)
        self.assertIn("Already installed", again.stdout)
        self.assertEqual(claude_md.read_bytes(), b"# My notes\nno final newline\n\n" + self.block())

    def test_a_rule_of_the_profile_installed_afterwards_is_recognized(self) -> None:
        key = ("codex", "project", "agents-md")
        self.assertEqual(self.run_install(self.profile, key).returncode, 0)
        before = (self.project / "AGENTS.md").read_bytes()
        result = self.run_install(self.rules[self.profile["rules"][0]], key)
        self.assertIn("Already installed", result.stdout)
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), before)

    def test_rerun_reports_a_profile_or_rule_that_differs_from_the_release(self) -> None:
        key = ("codex", "project", "agents-md")
        agents = self.project / "AGENTS.md"
        self.assertEqual(self.run_install(self.profile, key).returncode, 0)
        first_rule = self.profile["rules"][0]
        rule_text = (ROOT / "rules" / f"{first_rule}.md").read_bytes()
        older = agents.read_bytes().replace(rule_text, rule_text + b"A line of an older release.\n", 1)
        self.assertNotEqual(older, agents.read_bytes())
        agents.write_bytes(older)
        for item, noun in ((self.profile, "profile"), (self.rules[first_rule], "rule")):
            with self.subTest(item=item["id"], noun=noun):
                result = self.run_install(item, key)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"Kept your version: AGENTS.md has this {noun} with different text", result.stdout)
                self.assertEqual(agents.read_bytes(), older)
        other_rule = self.rules[self.profile["rules"][1]]
        self.assertIn("Already installed", self.run_install(other_rule, key).stdout)

    def test_begin_marker_of_the_profile_without_its_end_changes_nothing(self) -> None:
        agents = self.project / "AGENTS.md"
        agents.write_bytes(f"<!-- BEGIN library profile: {self.PROFILE} -->\npartial\n".encode())
        result = self.run_install(self.profile, ("codex", "project", "agents-md"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Incomplete install: AGENTS.md has the BEGIN marker of this profile", result.stderr)
        self.assertEqual(agents.read_bytes(), f"<!-- BEGIN library profile: {self.PROFILE} -->\npartial\n".encode())


if __name__ == "__main__":
    unittest.main()
