"""Regression tests for scripts/check_distribution.py.

CodexMarketplaceManifestTest runs the whole checker in a temporary copy of the files Git would
publish, so it needs Git. ManifestFilesTest checks the manifest and marketplace rules on temporary
copies of those files and needs no Git. The working repository is never modified.

The plugin.json schema checks need the jsonschema package from the `dev` dependency group in pyproject.toml; without it
the checker reports a failure, and so do these tests.

Run: python -m unittest discover tests
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODEX_MARKETPLACE = ".agents/plugins/marketplace.json"
# The official Agent Plugins 1.0.0 schema as retrieved; see scripts/schemas/agent-plugins/README.md.
AGENT_PLUGINS_SCHEMA_SHA256 = "0a4aad95ce337878ad38802ebf0daa3fde76abe3f65400c86bcbb1ec0b3ab883"


def copy_published_tree(destination: Path) -> None:
    """Copy tracked files and untracked files that are not ignored, then make the copy a Git repository."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout.decode().split("\0")
    for relative in filter(None, listed):
        source = ROOT / relative
        if source.is_file():
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    subprocess.run(["git", "init", "-q"], cwd=destination, check=True)


class CodexMarketplaceManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        copy_published_tree(self.repo)

    def run_checker(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "scripts/check_distribution.py"],
            cwd=self.repo, capture_output=True, text=True,
        )

    def test_empty_object_is_rejected(self) -> None:
        (self.repo / CODEX_MARKETPLACE).write_text("{}\n", encoding="utf-8")
        result = self.run_checker()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        failures = [line for line in result.stdout.splitlines() if line.startswith(f"FAIL {CODEX_MARKETPLACE}:")]
        self.assertTrue(any("marketplace name" in line for line in failures), result.stdout)
        self.assertTrue(any("`plugins`" in line for line in failures), result.stdout)

    def test_current_manifest_passes(self) -> None:
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_schema_violation_fails_with_a_passing_claude_report(self) -> None:
        # The reported defect: a numeric description passed both the Claude Code report check and the checker.
        path = self.repo / "plugin.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["description"] = 123
        path.write_text(json.dumps(data), encoding="utf-8")
        skills = sorted(p.parent.name for p in (self.repo / "skills").glob("*/SKILL.md"))
        report = Path(self._tmp.name) / "claude-validate.json"
        report.write_text(json.dumps({"success": True, "provides": {"skills": [f"andy-agent-skills:{s}" for s in skills]}}),
                          encoding="utf-8")
        result = subprocess.run([sys.executable, "scripts/check_distribution.py", "--claude-validate-json", str(report)],
                                cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL plugin.json: description: 123 is not of type 'string'", result.stdout)


def load_checker():
    spec = importlib.util.spec_from_file_location("check_distribution", ROOT / "scripts" / "check_distribution.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProfileDistributionTest(unittest.TestCase):
    """Every profile that can be applied alone has a release file and install commands; needs no Git."""

    KEYS = {("claude-code", "project", "rule-file"), ("claude-code", "user", "rule-file"),
            ("claude-code", "project", "claude-md"), ("claude-code", "user", "claude-md"),
            ("codex", "project", "agents-md"), ("codex", "user", "agents-md")}

    def setUp(self) -> None:
        self.checker = load_checker()

    def test_current_repository_passes(self) -> None:
        errors: list[str] = []
        self.checker.check_profiles(errors)
        self.assertEqual(errors, [])

    def test_profile_without_release_file_or_commands_fails(self) -> None:
        errors = self.checker.profile_errors({"a": True}, set(), {})
        self.assertEqual(len(errors), 2, errors)
        self.assertIn("no release file a.profile.md", errors[0])
        self.assertIn("needs one install command for each of 6 destinations", errors[1])

    def test_missing_destination_fails(self) -> None:
        errors = self.checker.profile_errors({"a": True}, {"a.profile.md"}, {"a": self.KEYS - {("codex", "user", "agents-md")}})
        self.assertEqual(len(errors), 1, errors)

    def test_base_profile_must_not_be_released(self) -> None:
        self.assertEqual(self.checker.profile_errors({"base": False}, set(), {}), [])
        errors = self.checker.profile_errors({"base": False}, {"base.profile.md"}, {})
        self.assertIn("cannot be applied alone", errors[0])

    def test_commands_for_an_unknown_profile_fail(self) -> None:
        errors = self.checker.profile_errors({}, set(), {"ghost": self.KEYS})
        self.assertIn("unknown profile ghost", errors[0])


class ManifestFilesTest(unittest.TestCase):
    """Checks the manifest and marketplace rules on copies of those files only; needs no Git."""

    MANIFEST_FILES = ("plugin.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                      CODEX_MARKETPLACE)

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name)
        for relative in self.MANIFEST_FILES:
            (self.repo / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, self.repo / relative)
        self.checker = load_checker()
        self.checker.ROOT = self.repo

    def errors(self) -> list[str]:
        errors: list[str] = []
        self.checker.check_manifests(errors)
        self.checker.check_marketplaces(errors)
        return errors

    def test_current_files_pass(self) -> None:
        self.assertEqual(self.errors(), [])

    def test_empty_objects_are_rejected(self) -> None:
        for relative in self.MANIFEST_FILES:
            with self.subTest(file=relative):
                original = (self.repo / relative).read_text(encoding="utf-8")
                (self.repo / relative).write_text("{}\n", encoding="utf-8")
                errors = self.errors()
                (self.repo / relative).write_text(original, encoding="utf-8")
                self.assertTrue(any(error.startswith(f"{relative}:") for error in errors), errors)

    def test_json_that_other_readers_refuse_is_rejected(self) -> None:
        for relative in self.MANIFEST_FILES:
            original = (self.repo / relative).read_bytes()
            cases = {
                "duplicate key name": original.replace(b'"name":', b'"name": "x", "name":', 1),
                "NaN is not a JSON value": original.replace(b"{", b'{"x": [NaN],', 1),
                "invalid JSON": original + b"}",
                "not valid UTF-8": original.replace(b'"name": "', b'"name": "\xff', 1),
                "top level must be an object": b"[]",
            }
            for message, content in cases.items():
                with self.subTest(file=relative, message=message):
                    self.assertNotEqual(content, original)
                    (self.repo / relative).write_bytes(content)
                    self.assertTrue(any(error.startswith(f"{relative}: {message}") for error in self.errors()), self.errors())
            (self.repo / relative).write_bytes(original)
        self.assertEqual(self.errors(), [])

    def test_claude_source_other_than_the_release_tag_is_rejected(self) -> None:
        path = self.repo / ".claude-plugin" / "marketplace.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        current = data["plugins"][0]["source"]
        for source in ("./", "./plugins/andy-agent-skills", {**current, "ref": "main"}, {**current, "ref": "v9.9.9"},
                       {k: v for k, v in current.items() if k != "ref"}, {**current, "repo": "other/repo"}, None):
            with self.subTest(source=source):
                data["plugins"][0]["source"] = source
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertTrue(any(error.startswith(".claude-plugin/marketplace.json: source must be") for error in self.errors()))

    def test_marketplaces_must_follow_a_new_plugin_version(self) -> None:
        for relative in ("plugin.json", ".claude-plugin/plugin.json"):
            data = json.loads((self.repo / relative).read_text(encoding="utf-8"))
            data["version"] = "9.9.9"
            (self.repo / relative).write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual([error.split(":")[0] for error in self.errors()], [".claude-plugin/marketplace.json", CODEX_MARKETPLACE])
        for relative in (".claude-plugin/marketplace.json", CODEX_MARKETPLACE):
            data = json.loads((self.repo / relative).read_text(encoding="utf-8"))
            data["plugins"][0]["source"]["ref"] = "v9.9.9"
            (self.repo / relative).write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.errors(), [])

    def test_non_object_policy_is_reported_not_raised(self) -> None:
        path = self.repo / CODEX_MARKETPLACE
        data = json.loads(path.read_text(encoding="utf-8"))
        data["plugins"][0]["policy"] = "AVAILABLE"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(any("policy.installation" in error for error in self.errors()))

    def codex_errors(self, change) -> list[str]:
        """Apply change(data) to the Codex marketplace file and return the marketplace errors."""
        path = self.repo / CODEX_MARKETPLACE
        data = json.loads((ROOT / CODEX_MARKETPLACE).read_text(encoding="utf-8"))  # each case starts from the real file
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")
        errors: list[str] = []
        self.checker.check_marketplaces(errors)
        return [error for error in errors if error.startswith(f"{CODEX_MARKETPLACE}:")]

    def assert_codex_rejected(self, change, fragment: str) -> None:
        errors = self.codex_errors(change)
        self.assertTrue(any(fragment in error for error in errors), errors)

    def test_codex_current_marketplace_passes(self) -> None:
        self.assertEqual(self.codex_errors(lambda data: None), [])

    def test_codex_documented_policy_values_pass(self) -> None:
        for installation in ("AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"):
            for authentication in ("ON_INSTALL", "ON_USE"):
                with self.subTest(installation=installation, authentication=authentication):
                    self.assertEqual(self.codex_errors(lambda d: d["plugins"][0]["policy"].update(
                        installation=installation, authentication=authentication)), [])
        self.assertEqual(self.codex_errors(lambda d: d.pop("interface")), [])

    def test_codex_missing_fields(self) -> None:
        for field, fragment in (("policy", "`policy` must be an object"), ("category", "category must be"),
                                ("source", "source must be")):
            with self.subTest(field=field):
                self.assert_codex_rejected(lambda d: d["plugins"][0].pop(field), fragment)
        for key in ("installation", "authentication"):
            with self.subTest(policy=key):
                self.assert_codex_rejected(lambda d: d["plugins"][0]["policy"].pop(key), f"policy.{key} must be one of")
        self.assert_codex_rejected(lambda d: d.pop("plugins"), "`plugins` must be a list")
        self.assert_codex_rejected(lambda d: d.pop("name"), "marketplace name must be")

    def test_codex_empty_objects(self) -> None:
        self.assert_codex_rejected(lambda d: d["plugins"][0].update(policy={}), "policy.installation must be one of")
        self.assert_codex_rejected(lambda d: d["plugins"][0].update(source={}), "source must be")
        self.assert_codex_rejected(lambda d: d.update(plugins=[{}]), "must list exactly one plugin")

    def test_codex_invalid_types(self) -> None:
        cases = [
            (lambda d: d["plugins"][0]["policy"].update(installation=["AVAILABLE"]), "policy.installation must be one of"),
            (lambda d: d["plugins"][0]["policy"].update(authentication=["ON_INSTALL"]), "policy.authentication must be one of"),
            (lambda d: d["plugins"][0].update(policy="AVAILABLE"), "`policy` must be an object"),
            (lambda d: d["plugins"][0].update(category=["Productivity"]), "category must be a non-empty string"),
            (lambda d: d["plugins"][0].update(category=""), "category must be a non-empty string"),
            (lambda d: d.update(plugins={"andy-agent-skills": {}}), "`plugins` must be a list"),
            (lambda d: d.update(plugins=["andy-agent-skills"]), "every entry in `plugins` must be an object"),
            (lambda d: d.update(interface="Andy Agent Lab"), "`interface` must be an object"),
            (lambda d: d["interface"].update(displayName=""), "interface.displayName must be a non-empty string"),
        ]
        for change, fragment in cases:
            with self.subTest(fragment=fragment):
                self.assert_codex_rejected(change, fragment)

    def test_codex_unsupported_policy_values(self) -> None:
        self.assert_codex_rejected(lambda d: d["plugins"][0]["policy"].update(installation="available"),
                                   "policy.installation must be one of")
        self.assert_codex_rejected(lambda d: d["plugins"][0]["policy"].update(authentication="ALWAYS"),
                                   "policy.authentication must be one of")

    def test_codex_invalid_sources_and_paths(self) -> None:
        current = json.loads((ROOT / CODEX_MARKETPLACE).read_text(encoding="utf-8"))["plugins"][0]["source"]
        for source in ("./", {"source": "local", "path": "./"}, {**current, "ref": "main"}, {**current, "ref": "v9.9.9"},
                       {k: v for k, v in current.items() if k != "ref"}, {**current, "url": "https://github.com/other/repo.git"},
                       {"source": "local", "path": "./plugins/andy-agent-skills"}, {"source": "local", "path": "."},
                       {"source": "url", "path": "./"}, {"source": "local"}, "./plugins/andy-agent-skills",
                       "/abs/path", 42):
            with self.subTest(source=source):
                self.assert_codex_rejected(lambda d: d["plugins"][0].update(source=source), "source must be")

    def test_codex_duplicate_plugin_entries(self) -> None:
        self.assert_codex_rejected(lambda d: d["plugins"].append(dict(d["plugins"][0])),
                                   "must list exactly one plugin, 'andy-agent-skills' (found 2 entries)")

    # Agent Plugins schema for plugin.json
    def portable_errors(self, change) -> list[str]:
        """Apply change(data) to a copy of the real plugin.json and return the errors reported for it."""
        data = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        change(data)
        (self.repo / "plugin.json").write_text(json.dumps(data), encoding="utf-8")
        return [error for error in self.errors() if error.startswith("plugin.json:")]

    def assert_portable_rejected(self, change, *fragments: str) -> None:
        errors = self.portable_errors(change)
        for fragment in fragments:
            self.assertTrue(any(fragment in error for error in errors), errors)

    def test_numeric_description_is_rejected(self) -> None:
        self.assertEqual(self.portable_errors(lambda d: d.update(description=123)),
                         ["plugin.json: description: 123 is not of type 'string' (Agent Plugins 1.0.0 schema, `type`)"])

    def test_invalid_field_types_are_rejected(self) -> None:
        cases = [
            ({"author": "Andy Agent Lab"}, "author: 'Andy Agent Lab' is not of type 'object'"),
            ({"author": {"name": 1}}, "author/name: 1 is not of type 'string'"),
            ({"keywords": "agent-skills"}, "keywords: 'agent-skills' is not of type 'array'"),
            ({"keywords": ["ok", 2]}, "keywords/1: 2 is not of type 'string'"),
            ({"version": 1}, "version: 1 is not of type 'string'"),
            ({"license": 2}, "license: 2 is not of type 'string'"),
            ({"homepage": {}}, "homepage: {} is not of type 'string'"),
            ({"repository": None}, "repository: None is not of type 'string'"),
            ({"extensions": []}, "extensions: [] is not of type 'object'"),
            ({"extensions": {"com.example.client": True}}, "extensions/com.example.client: True is not of type 'object'"),
        ]
        for change, fragment in cases:
            with self.subTest(change=change):
                self.assert_portable_rejected(lambda d: d.update(change), f"plugin.json: {fragment}")

    def test_missing_required_fields_are_rejected(self) -> None:
        for field in ("$schema", "name"):
            with self.subTest(field=field):
                self.assert_portable_rejected(lambda d: d.pop(field), f"'{field}' is a required property")

    def test_other_schema_identifier_is_rejected(self) -> None:
        self.assert_portable_rejected(
            lambda d: d.update({"$schema": "https://agent-plugins.org/schemas/2.0.0/plugin.schema.json"}),
            "plugin.json: $schema: 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json' was expected")

    def test_unknown_fields_are_rejected(self) -> None:
        self.assert_portable_rejected(lambda d: d.update(skills="./skills"), "('skills' was unexpected)")
        self.assert_portable_rejected(lambda d: d["author"].update(twitter="@x"), "author: Additional properties")

    def test_invalid_names_are_rejected_by_the_schema(self) -> None:
        for name, keyword in (("Andy_Skills", "pattern"), ("andy--skills", "pattern"), ("-andy", "pattern"),
                              ("a" * 65, "maxLength"), ("", "minLength"), (7, "type")):
            with self.subTest(name=name):
                self.assert_portable_rejected(lambda d: d.update(name=name), f"`{keyword}`)",
                                              "name must be 'andy-agent-skills'")

    def test_every_violation_is_reported(self) -> None:
        errors = self.portable_errors(lambda d: d.update(description=123, keywords=[1], author="x"))
        self.assertEqual([e.split(":")[1].strip() for e in errors], ["author", "description", "keywords/0"])

    def test_optional_fields_allowed_by_the_schema_pass(self) -> None:
        def add_optional(d: dict) -> None:
            d["author"].update(email="team@example.com", url="https://example.com")
            d["extensions"] = {"com.example.client": {"setting": True}}
        self.assertEqual(self.portable_errors(add_optional), [])
        minimal = lambda d: [d.pop(k) for k in ("description", "author", "homepage", "repository", "license", "keywords")]
        self.assertEqual(self.portable_errors(minimal), [])

    def test_vendored_schema_is_the_official_file(self) -> None:
        from jsonschema import Draft202012Validator
        raw = self.checker.AGENT_PLUGINS_SCHEMA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), AGENT_PLUGINS_SCHEMA_SHA256)
        schema = json.loads(raw)
        self.assertEqual(schema["$id"], self.checker.AGENT_PLUGINS_SCHEMA)
        Draft202012Validator.check_schema(schema)

    def test_missing_jsonschema_fails_closed(self) -> None:
        from unittest import mock
        with mock.patch.dict(sys.modules, {"jsonschema": None}):
            self.assertTrue(any("the jsonschema package is not installed" in error for error in self.errors()))

    def test_version_mismatch_is_rejected(self) -> None:
        path = self.repo / "plugin.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = "9.9.9"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(any(error.startswith("version mismatch") for error in self.errors()))


if __name__ == "__main__":
    unittest.main()
