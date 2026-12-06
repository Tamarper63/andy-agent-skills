"""Regression tests for scripts/check_distribution.py.

Each test runs the checker in a temporary copy of the files Git would publish, so the working
repository is never modified.

Run: python -m unittest discover tests
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODEX_MARKETPLACE = ".agents/plugins/marketplace.json"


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


if __name__ == "__main__":
    unittest.main()
