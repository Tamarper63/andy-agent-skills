"""Tests of tools/run_and_record.py: what a run receipt keeps, who can read it, and when it says pass.

Every case runs the tool as a subprocess with its own receipts folder in a temporary directory. The
synthetic "secret" printed by the commands is assembled from parts, so this file holds no value a
secret scanner would report.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "run_and_record.py"
SECRET = "sk_test_" + "SYNTHETIC_0001"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import run_and_record  # noqa: E402


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


class RunAndRecord(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.receipts = self.tmp / "receipts"
        self.project = self.tmp / "project"
        self.project.mkdir()

    def run_tool(self, *args, umask: int = 0o022, receipts: Path | None = None) -> subprocess.CompletedProcess:
        env = {**os.environ, "ANDY_RECEIPTS_DIR": str(receipts or self.receipts)}
        return subprocess.run([sys.executable, "-B", str(TOOL), "--cwd", str(self.project), *map(str, args)],
                              capture_output=True, text=True, env=env, timeout=60,
                              preexec_fn=lambda: os.umask(umask))

    def receipt(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    # ---------------------------------------------------------------- G5 / P2-02 / P5-04: privacy

    def test_F11_a_receipt_path_that_cannot_be_written_stops_the_command_before_it_runs(self) -> None:
        marker = self.tmp / "ran"
        command = ["--", sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"]
        folder = self.tmp / "a folder"
        folder.mkdir()
        not_a_folder = self.tmp / "file.txt"
        not_a_folder.write_text("x\n", encoding="utf-8")
        for target, message in ((folder, "is a folder"), (not_a_folder / "run.json", "is not a folder")):
            with self.subTest(target=str(target)):
                result = self.run_tool("--receipt-out", target, *command)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(message, result.stderr)
                self.assertFalse(marker.exists())
        # A valid destination still records the run.
        result = self.run_tool("--receipt-out", self.tmp / "run.json", *command)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())
        self.assertEqual(self.receipt(self.tmp / "run.json")["facts"]["exit_code"], 0)

    def test_F05_the_display_is_one_line_a_shell_reads_back_as_the_same_arguments(self) -> None:
        args = ["a b", "x\ny", "tab\there", "\x01ctl", "\x7f9", "$HOME", "it's", "\u00e9", "\\n"]
        display = run_and_record.display_command(["printf", "%s|", *args])
        self.assertNotIn("\n", display)
        for shell in ("bash", "zsh", "ksh"):
            path = shutil.which(shell)
            if not path:
                continue
            with self.subTest(shell=shell):
                out = subprocess.run([path, "-c", display], capture_output=True, timeout=30).stdout
                self.assertEqual(out, ("|".join(args) + "|").encode())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes into a read-only folder")
    def test_F11_a_receipt_that_fails_after_the_run_says_the_command_ran(self) -> None:
        marker = self.tmp / "ran"
        locked = self.tmp / "locked"
        locked.mkdir()
        locked.chmod(0o500)
        self.addCleanup(locked.chmod, 0o700)
        result = self.run_tool("--receipt-out", locked / "run.json", "--", sys.executable, "-c",
                               f"open({str(marker)!r}, 'w').close(); raise SystemExit(4)")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertTrue(marker.exists())
        self.assertIn("The command ran (", result.stderr)
        self.assertIn("-> exit 4), but its receipt", result.stderr)
        self.assertNotIn("Run:", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_receipts_are_private_whatever_the_umask(self) -> None:
        out = self.tmp / "out" / "run.json"
        result = self.run_tool("--receipt-out", out, "--", sys.executable, "-c", "print(1)")
        self.assertEqual(result.returncode, 0, result.stderr)
        shared = list(self.receipts.glob("run-*.json"))
        self.assertEqual(len(shared), 1)
        self.assertEqual((mode(self.receipts), mode(out.parent)), (0o700, 0o700))
        self.assertEqual((mode(shared[0]), mode(out)), (0o600, 0o600))

    def test_an_existing_receipts_folder_of_this_user_is_made_private(self) -> None:
        self.receipts.mkdir(mode=0o755)
        os.chmod(self.receipts, 0o755)
        result = self.run_tool("--", sys.executable, "-c", "pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(mode(self.receipts), 0o700)

    @unittest.skipUnless(hasattr(os, "getuid"), "POSIX ownership")
    def test_a_receipts_folder_of_another_user_is_refused_before_the_command_runs(self) -> None:
        self.receipts.mkdir()
        marker = self.project / "ran"
        argv = ["--cwd", str(self.project), "--", sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"]
        with mock.patch.dict(os.environ, {"ANDY_RECEIPTS_DIR": str(self.receipts)}), \
                mock.patch.object(os, "getuid", return_value=os.getuid() + 1), \
                mock.patch("sys.stderr"), self.assertRaises(SystemExit) as stopped:
            run_and_record.main(argv)
        self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(marker.exists())
        self.assertEqual(list(self.receipts.iterdir()), [])

    def test_no_output_is_stored_but_its_hashes_and_the_command_line_are(self) -> None:
        script = self.project / "leak.py"
        script.write_text(f"import sys\nprint({SECRET[:8]!r} + {SECRET[8:]!r})\n"
                          f"print('person@' + 'example.test', file=sys.stderr)\n", encoding="utf-8")
        out = self.tmp / "run.json"
        result = self.run_tool("--receipt-out", out, "--", sys.executable, "leak.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in [out, *self.receipts.glob("run-*.json")]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(SECRET, text)
            self.assertNotIn("person@example.test", text)
        facts = self.receipt(out)["facts"]
        self.assertFalse({"command", "stdout_tail", "stderr_tail"} & set(facts))
        self.assertEqual(facts["stdout_sha256"], hashlib.sha256((SECRET + "\n").encode()).hexdigest())
        self.assertEqual(facts["command_display"], f"{sys.executable} leak.py")  # quoted by the Run: line
        self.assertIn(facts["command_display"], result.stdout)

    # ---------------------------------------------------------------- G2 / P3-06 / P2-03: inputs during the run

    def test_an_input_changed_while_the_command_ran_fails_the_receipt(self) -> None:
        test_file = self.project / "test_input.py"
        test_file.write_text("assert 1 == 1\n", encoding="utf-8")
        before = hashlib.sha256(test_file.read_bytes()).hexdigest()
        out = self.tmp / "changed.json"
        result = self.run_tool("--receipt-out", out, "--input", test_file, "--", sys.executable, "-c",
                               "open('test_input.py', 'w').write('assert 1 == 2\\n')")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("changed while the command ran", result.stdout)
        receipt = self.receipt(out)
        self.assertEqual(receipt["result"], "fail")
        self.assertEqual(receipt["facts"]["inputs_changed_during_run"], [str(test_file)])
        self.assertEqual(receipt["inputs"][0]["sha256"], before)  # the bytes the command was given

    def test_an_input_the_command_only_reads_gives_a_passing_receipt(self) -> None:
        test_file = self.project / "test_input.py"
        test_file.write_text("assert 1 == 1\n", encoding="utf-8")
        out = self.tmp / "read.json"
        result = self.run_tool("--receipt-out", out, "--input", test_file, "--", sys.executable, "test_input.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        receipt = self.receipt(out)
        self.assertEqual((receipt["result"], receipt["errors"]), ("pass", []))
        self.assertNotIn("inputs_changed_during_run", receipt["facts"])
        self.assertEqual(receipt["inputs"][0]["sha256"], hashlib.sha256(test_file.read_bytes()).hexdigest())

    # ---------------------------------------------------------------- P2-18: pass only for exit 0

    def test_a_non_zero_exit_is_recorded_as_a_completed_run_that_did_not_pass(self) -> None:
        out = self.tmp / "exit5.json"
        result = self.run_tool("--receipt-out", out, "--", sys.executable, "-c", "import sys; sys.exit(5)")
        self.assertEqual(result.returncode, 1)
        self.assertIn("-> exit 5", result.stdout)
        receipt = self.receipt(out)
        self.assertEqual((receipt["result"], receipt["facts"]["outcome"], receipt["facts"]["exit_code"]),
                         ("fail", "completed", 5))
        self.assertEqual(receipt["errors"], ["the command exited 5"])

    def test_outcome_of_a_command_that_cannot_start_or_times_out(self) -> None:
        out = self.tmp / "missing.json"
        missing = self.run_tool("--receipt-out", out, "--", "definitely-not-a-command-xyz")
        self.assertEqual(missing.returncode, 3)
        self.assertIn("No exit code: definitely-not-a-command-xyz (not-started)", missing.stdout)
        self.assertNotIn("Run:", missing.stdout)
        self.assertEqual((self.receipt(out)["result"], self.receipt(out)["facts"]["outcome"]), ("fail", "not-started"))
        out = self.tmp / "slow.json"
        result = self.run_tool("--receipt-out", out, "--timeout", "0.5", "--", sys.executable, "-c", "import time; time.sleep(5)")
        self.assertEqual(result.returncode, 1)
        facts = self.receipt(out)["facts"]
        self.assertEqual((self.receipt(out)["result"], facts["outcome"], facts["exit_code"]), ("fail", "timed-out", None))


if __name__ == "__main__":
    unittest.main()
