"""E10 / P6-11: an exact version pin without a lock file is declared, not resolved (tools/detect_versions.py).

checking-implementation-against-docs accepts a version for a finding only from a record with a non-null
`resolved` value, and its finds-documented-mismatches eval expects NOT VERIFIED for that reason.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import detect_versions  # noqa: E402


class ExactPinWithoutLockFile(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        (self.project / "package.json").write_text(json.dumps({"name": "store", "dependencies": {"paylink": "3.2.0"}}),
                                                   encoding="utf-8")

    def records(self) -> list[dict]:
        return [r for r in detect_versions.detect(self.project, [])["records"] if r.get("package") == "paylink"]

    def test_exact_pin_alone_stays_unresolved(self) -> None:
        self.assertEqual([(r["declared"], r["resolved"]) for r in self.records()], [("3.2.0", None)])

    def test_a_lock_file_resolves_it(self) -> None:
        lock = {"name": "store", "lockfileVersion": 3, "packages": {"": {"dependencies": {"paylink": "3.2.0"}},
                                                                    "node_modules/paylink": {"version": "3.2.0"}}}
        (self.project / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        self.assertIn("3.2.0", [r["resolved"] for r in self.records()])


if __name__ == "__main__":
    unittest.main()
