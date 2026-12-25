"""B1: tools/inventory_files.py `check` sees files added, removed or edited in a folder or a ZIP, and its
receipt pins each ZIP archive."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
import andy_common as common  # noqa: E402
import inventory_files  # noqa: E402

SCRIPT = TOOLS / "inventory_files.py"


class InventoryChangesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        material = self.dir / "m"
        (material / "sub").mkdir(parents=True)
        (material / "node_modules").mkdir()
        (material / "a.txt").write_text("a\n", encoding="utf-8")
        (material / "sub" / "b.md").write_text("b\n", encoding="utf-8")
        (material / "node_modules" / "x.js").write_text("x\n", encoding="utf-8")
        with zipfile.ZipFile(self.dir / "pack.zip", "w") as archive:
            archive.writestr("one.txt", "1\n")
            archive.writestr("node_modules/y.js", "y\n")
        (self.dir / "w").mkdir()
        self.assertEqual(self.cli("build", "m", "pack.zip", "--exclude", "node_modules/*",
                                  "--output", "w/inventory.json").returncode, 0)
        self.assertEqual(self.cli("init-ledger", "--inventory", "w/inventory.json", "--output", "w/ledger.json").returncode, 0)
        ledger = json.loads((self.dir / "w" / "ledger.json").read_text(encoding="utf-8"))
        for row in ledger["entries"]:
            row["status"] = "read"
        (self.dir / "w" / "ledger.json").write_text(json.dumps(ledger), encoding="utf-8")

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "ANDY_RECEIPTS_DIR": str(self.dir / "receipts")}
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True,
                              cwd=self.dir, env=env, timeout=60)

    def check(self) -> subprocess.CompletedProcess:
        return self.cli("check", "--inventory", "w/inventory.json", "--ledger", "w/ledger.json")

    def rewrite_zip(self, drop: str | None = None, edit: str | None = None, add: str | None = None) -> None:
        with zipfile.ZipFile(self.dir / "pack.zip") as archive:
            members = [(i.filename, archive.read(i)) for i in archive.infolist()]
        with zipfile.ZipFile(self.dir / "pack.zip", "w") as archive:
            for name, data in members:
                if name != drop:
                    archive.writestr(name, b"changed\n" if name == edit else data)
            if add:
                archive.writestr(add, "new\n")

    def assert_stale(self, message: str) -> None:
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(message, result.stdout)

    def test_unchanged_material_passes(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_added_folder_file_is_stale_unless_excluded(self):
        (self.dir / "m" / "node_modules" / "z.js").write_text("z\n", encoding="utf-8")
        self.assertEqual(self.check().returncode, 0)
        (self.dir / "m" / "sub" / "new.txt").write_text("new\n", encoding="utf-8")
        self.assert_stale("m/sub/new.txt is not in the inventory")

    def test_added_zip_member_is_stale_unless_excluded(self):
        self.rewrite_zip(add="node_modules/w.js")
        self.assertEqual(self.check().returncode, 0)
        self.rewrite_zip(add="two.txt")
        self.assert_stale("pack.zip!/two.txt is not in the inventory")

    def test_removed_and_edited_files_and_members_stay_stale(self):
        (self.dir / "m" / "a.txt").write_text("edited\n", encoding="utf-8")
        self.rewrite_zip(drop="one.txt")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("m/a.txt changed after the inventory was built", result.stdout)
        self.assertIn("pack.zip!/one.txt no longer exists", result.stdout)

    def test_working_files_inside_the_material_are_not_new_files(self):
        material = self.dir / "m"
        inventory = inventory_files.build([material], [])
        common.write_json(material / "inventory.json", inventory)
        ledger = {"format": inventory_files.LEDGER_FORMAT,
                  "entries": [{"path": f["path"], "status": "read"} for f in inventory["files"]]}
        ignore = [material / "inventory.json", material / "ledger.json", material / "ledger.json.receipt.json"]
        for path in ignore[1:]:
            path.write_text("{}", encoding="utf-8")
        self.assertEqual(inventory_files.check(inventory, ledger, ignore=ignore)[0], [])
        self.assertTrue(inventory_files.check(inventory, ledger)[0])

    def test_receipt_pins_the_zip_archive(self):
        self.cli("check", "--inventory", "w/inventory.json", "--ledger", "w/ledger.json",
                 "--receipt-out", "w/receipt.json")
        receipt = json.loads((self.dir / "w" / "receipt.json").read_text(encoding="utf-8"))
        self.assertIn(("archive", str((self.dir / "pack.zip").resolve())),
                      {(i["role"], i["path"]) for i in receipt["inputs"]})
        self.assertEqual(common.verify_receipt(receipt, check="inventory_files"), [])
        self.rewrite_zip(add="two.txt")
        problems = common.verify_receipt(receipt, check="inventory_files")
        self.assertTrue(any("archive" in p and "pack.zip" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
