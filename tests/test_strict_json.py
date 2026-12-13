"""Regression tests for scripts/strict_json.py, the reader of the repository's published JSON files.

The website reads the same files with another parser, so text that parsers treat differently must be
refused here, before a release. Uses the standard library only, and no Git.

Run: python -m unittest tests.test_strict_json
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from strict_json import InvalidJSON, read_json  # noqa: E402

PUBLISHED = ("plugin.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
             ".agents/plugins/marketplace.json", "catalog/skills.json", "docs/rule-install-commands.json")


class StrictJSONTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="strict-json-test-")
        self.addCleanup(temporary.cleanup)
        self.file = Path(temporary.name) / "data.json"

    def read(self, content: bytes) -> object:
        self.file.write_bytes(content)
        return read_json(self.file)

    def test_valid_documents(self) -> None:
        cases = {
            b'{"a": [1, -0.5, 1e3, true, false, null], "b": {"a": 1}}':
                {"a": [1, -0.5, 1000.0, True, False, None], "b": {"a": 1}},
            '{"é": "\\u00e9 \\ud83d\\ude00 \\"NaN\\""}'.encode("utf-8"): {"é": 'é 😀 "NaN"'},
            b'[{"a": 1}, {"a": 2}]': [{"a": 1}, {"a": 2}],
            b"{}": {}, b' "text"\n': "text",
        }
        for content, expected in cases.items():
            with self.subTest(content):
                self.assertEqual(self.read(content), expected)

    def test_refused_documents(self) -> None:
        cases = {
            b'{"version": "9.9.9", "version": "0.1.0"}': "duplicate key version",
            b'{"a": 1, "a": 1}': "duplicate key a",
            b'{"a": 1, "\\u0061": 2}': "duplicate key a",
            b'[{"x": {"y": [{"a": 1, "b": 2, "a": 3}]}}]': "duplicate key a",
            b'{"a": NaN}': "NaN is not a JSON value",
            b'{"a": [Infinity]}': "Infinity is not a JSON value",
            b'{"a": {"b": -Infinity}}': "-Infinity is not a JSON value",
            b"": "invalid JSON", b"{": "invalid JSON", b'{"a": 1,}': "invalid JSON", b"{'a': 1}": "invalid JSON",
            b'{"a": 1} {"a": 1}': "invalid JSON", b'{"a": 1} // note': "invalid JSON", b'{"a": 01}': "invalid JSON",
            b'{"a": "x\ny"}': "invalid JSON", b'\xef\xbb\xbf{"a": 1}': "invalid JSON",
            b'{"a": ' + b"9" * 5000 + b"}": "invalid JSON",
            b'{"a": "caf\xe9"}': "not valid UTF-8", '{"a": 1}'.encode("utf-16"): "not valid UTF-8",
            b'{"a": "\\ud800"}': "unpaired surrogate", b'{"\\udc00": 1}': "unpaired surrogate",
            b"[" * 200000: "nested too deeply",
        }
        for content, message in cases.items():
            with self.subTest(content[:60]):
                with self.assertRaises(InvalidJSON) as raised:
                    self.read(content)
                self.assertIn(message, str(raised.exception))

    def test_a_missing_file_is_not_invalid_json(self) -> None:
        with self.assertRaises(FileNotFoundError):
            read_json(self.file)

    def test_published_files_are_strict_json(self) -> None:
        for relative in PUBLISHED:
            with self.subTest(relative):
                self.assertIsInstance(read_json(ROOT / relative), dict)

    def test_the_reader_needs_no_installed_package(self) -> None:
        code = f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import strict_json"
        result = subprocess.run([sys.executable, "-B", "-I", "-S", "-c", code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
