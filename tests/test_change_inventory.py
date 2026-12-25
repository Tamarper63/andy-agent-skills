"""Tests of tools/change_inventory.py: Git working trees (temporary repositories only) and diff files."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import change_inventory as ci  # noqa: E402

GIT = shutil.which("git")
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}

PRICES_OLD = 'def get_price(sku, table):\n    """Return the price, or None."""\n    return table.get(sku)\n\n\ndef unused():\n    return 1\n'
PRICES_NEW = 'def get_price(sku, table):\n    """Return the price."""\n    return table[sku]\n\n\ndef added_helper():\n    return 2\n'
CHECKOUT = "from prices import get_price\n\n\ndef line_total(sku, q, table):\n    return get_price(sku, table) * q\n"
UTIL_TS_OLD = "export function format(x: number) {\n  return String(x);\n}\n\nexport const RATE = 1;\n"
UTIL_TS_NEW = "export function format(x: number) {\n  return x.toFixed(2);\n}\n\nexport const RATE = 1;\n"
VIEW_TS = "import { format } from './util';\nconsole.log(format(1));\n"


def tree_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(folder)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def run_main(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = ci.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


@unittest.skipUnless(GIT, "git is not installed")
class GitModeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        self.repo.mkdir()
        self.git_setup("init", "-q")
        self.write("prices.py", PRICES_OLD)
        self.write("checkout.py", CHECKOUT)
        self.write("util.ts", UTIL_TS_OLD)
        self.write("view.ts", VIEW_TS)
        self.write("gone.py", "def old():\n    return 0\n")
        self.write(".gitignore", "ignored.py\n")
        self.git_setup("add", "-A")
        self.git_setup("commit", "-qm", "initial")

    def git_setup(self, *args: str) -> None:
        # Test fixtures only: commands that write run inside the temporary repository.
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, env=GIT_ENV, capture_output=True)

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def change_tree(self) -> None:
        self.write("prices.py", PRICES_NEW)
        self.write("util.ts", UTIL_TS_NEW)
        (self.repo / "gone.py").unlink()
        self.write("new_module.py", "def fresh():\n    return get_price\n")
        self.write("ignored.py", "def hidden():\n    pass\n")

    def files(self, result: dict) -> dict:
        return {f["path"]: f for f in result["files"]}

    def symbols(self, entry: dict) -> dict:
        return {s["name"]: s["status"] for s in entry["symbols"]}

    def test_working_tree_against_head(self) -> None:
        self.change_tree()
        result = ci.from_git(self.repo, None, False, None, True, 200)
        files = self.files(result)
        self.assertEqual(sorted(files), ["gone.py", "new_module.py", "prices.py", "util.ts"])
        self.assertEqual(files["prices.py"]["status"], "M")
        self.assertEqual(files["gone.py"]["status"], "D")
        self.assertEqual((files["new_module.py"]["status"], files["new_module.py"]["untracked"]), ("A", True))
        self.assertEqual(self.symbols(files["prices.py"]),
                         {"get_price": "changed", "unused": "removed", "added_helper": "added"})
        self.assertEqual(self.symbols(files["util.ts"]), {"format": "changed"})
        self.assertTrue(next(s for s in files["util.ts"]["symbols"] if s["name"] == "format")["exported"])
        self.assertEqual(self.symbols(files["gone.py"]), {"old": "removed"})
        self.assertEqual(files["prices.py"]["added_lines"], [2, 3, 6, 7])
        self.assertNotIn("ignored.py", files)

    def test_references_are_textual_and_skip_the_definition(self) -> None:
        self.change_tree()
        result = ci.from_git(self.repo, None, False, None, True, 200)
        matches = result["references"]["prices.py::get_price"]["matches"]
        self.assertEqual(result["references"]["prices.py::get_price"]["kind"], "textual")
        locations = {(m["file"], m["line"]) for m in matches}
        self.assertIn(("checkout.py", 1), locations)
        self.assertIn(("checkout.py", 5), locations)
        self.assertIn(("new_module.py", 2), locations)  # untracked files are searched
        self.assertNotIn(("prices.py", 1), locations)  # the definition itself
        format_refs = {(m["file"], m["line"]) for m in result["references"]["util.ts::format"]["matches"]}
        self.assertEqual(format_refs, {("view.ts", 1), ("view.ts", 2)})

    def test_staged_and_base_modes(self) -> None:
        self.write("prices.py", PRICES_NEW)
        self.git_setup("add", "prices.py")
        self.write("util.ts", UTIL_TS_NEW)  # unstaged
        staged = self.files(ci.from_git(self.repo, None, True, None, True, 200))
        self.assertEqual(sorted(staged), ["prices.py"])
        working = self.files(ci.from_git(self.repo, "HEAD", False, None, False, 200))
        self.assertEqual(sorted(working), ["prices.py", "util.ts"])

    def test_merge_base_mode(self) -> None:
        default = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "--abbrev-ref", "HEAD"],
                                 capture_output=True, text=True, env=GIT_ENV, check=True).stdout.strip()
        self.git_setup("checkout", "-qb", "feature")
        self.write("prices.py", PRICES_NEW)
        self.git_setup("commit", "-qam", "change")
        result = ci.from_git(self.repo, None, False, default, True, 200)
        self.assertEqual([f["path"] for f in result["files"]], ["prices.py"])
        self.assertTrue(result["source"]["base"].startswith("merge-base("))

    def test_rename_is_reported(self) -> None:
        self.git_setup("mv", "checkout.py", "billing.py")
        result = ci.from_git(self.repo, None, True, None, True, 200)
        files = self.files(result)
        self.assertEqual((files["billing.py"]["status"], files["billing.py"]["old_path"]), ("R", "checkout.py"))

    def test_git_is_only_used_read_only(self) -> None:
        self.change_tree()
        before = tree_digest(self.repo / ".git")
        seen: list[list[str]] = []
        real_run = subprocess.run

        def spy(command, *args, **kwargs):
            seen.append(list(command))
            return real_run(command, *args, **kwargs)

        with mock.patch.object(ci.subprocess, "run", side_effect=spy):
            ci.from_git(self.repo, None, False, None, True, 200)
        def subcommand(command: list[str]) -> list[str]:
            rest = command[3:]  # git -C REPO
            while rest and rest[0] == "-c":
                rest = rest[2:]
            return rest

        self.assertTrue(all(c[0] == "git" and c[1] == "-C" for c in seen))
        for command in seen:
            rest = subcommand(command)
            if rest[0] == "config":  # reading the repository's filters, never writing
                self.assertIn("--get-regexp", rest, command)
            else:
                self.assertIn(rest[0], ci.READ_ONLY_GIT, command)
                self.assertIn("core.fsmonitor=false", command)
        self.assertEqual(tree_digest(self.repo / ".git"), before)

    def test_B2_commands_named_by_the_repository_configuration_do_not_run(self) -> None:
        outside = self.repo.parent
        marker = outside / "ran"
        self.write(".gitattributes", "*.py filter=local\n*.ts filter=included\n")
        self.git_setup("add", "-A")
        self.git_setup("commit", "-qm", "attributes")
        self.change_tree()
        (self.repo / "prices.py").touch()
        run = f"touch '{marker}'; cat"
        self.git_setup("config", "core.fsmonitor", f"touch '{marker}'; false")
        self.git_setup("config", "filter.local.clean", run)
        self.git_setup("config", "filter.local.process", f"touch '{marker}'; false")
        self.git_setup("config", "filter.local.required", "true")
        included = outside / "included.cfg"
        included.write_text(f'[filter "included"]\n\tclean = {run}\n\tsmudge = {run}\n', encoding="utf-8")
        self.git_setup("config", "include.path", str(included))
        trusted = outside / "global.cfg"
        trusted.write_text('[filter "lfs"]\n\tclean = git-lfs clean -- %f\n', encoding="utf-8")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(trusted), "GIT_CONFIG_NOSYSTEM": "1"}):
            result = ci.from_git(self.repo, None, False, None, True, 200)
            overrides = ci.repository_filter_overrides(self.repo)
        self.assertFalse(marker.exists(), "a command from the repository configuration ran")
        self.assertIn("prices.py", {f["path"] for f in result["files"]})
        self.assertIn("filter.local.clean=", overrides)
        self.assertIn("filter.included.clean=", overrides)
        self.assertIn("filter.local.required=false", overrides)
        self.assertFalse(any("filter.lfs." in o for o in overrides), overrides)  # the user's own filters are kept

    def test_a_filter_with_an_equals_sign_in_its_name_stops_the_inventory(self) -> None:
        # `.gitattributes` selects the filter "x=y" (an attribute value runs to the next blank), but `git -c`
        # splits its argument at the first `=`, so no override can switch that filter off: the inventory must
        # stop before Git runs it.
        outside = self.repo.parent
        marker = outside / "ran"
        self.write(".gitattributes", "*.py filter=x=y\n")
        self.git_setup("add", "-A")
        self.git_setup("commit", "-qm", "attributes")
        self.change_tree()
        (self.repo / "prices.py").touch()
        self.git_setup("config", "filter.x=y.clean", f"touch '{marker}'; cat")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
            ci._repository_filters.clear()
            self.addCleanup(ci._repository_filters.clear)
            with self.assertRaisesRegex(ci.InventoryError, "contains `=`"):
                ci.from_git(self.repo, None, False, None, True, 200)
        self.assertFalse(marker.exists(), "the filter named 'x=y' ran")

    def test_a_filter_named_by_a_submodule_does_not_run(self) -> None:
        outside = self.repo.parent
        marker = outside / "ran"
        source = outside / "subsrc"
        source.mkdir()
        setup = ["git", "-C", str(source)]
        subprocess.run([*setup, "init", "-q"], check=True, env=GIT_ENV, capture_output=True)
        (source / "lib.py").write_text("x = 1\n", encoding="utf-8")
        (source / ".gitattributes").write_text("*.py filter=mark\n", encoding="utf-8")
        subprocess.run([*setup, "add", "-A"], check=True, env=GIT_ENV, capture_output=True)
        subprocess.run([*setup, "commit", "-qm", "sub"], check=True, env=GIT_ENV, capture_output=True)
        self.git_setup("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "sub")
        self.git_setup("commit", "-qm", "submodule")
        sub = ["git", "-C", str(self.repo / "sub")]
        subprocess.run([*sub, "config", "filter.mark.clean", f"touch '{marker}'; cat"], check=True, env=GIT_ENV)
        (self.repo / "sub" / "lib.py").write_text("x = 2\n", encoding="utf-8")  # the submodule's work tree changes
        self.change_tree()
        result = ci.from_git(self.repo, None, False, None, True, 200)
        self.assertFalse(marker.exists(), "a filter from the submodule's configuration ran")
        self.assertIn("prices.py", {f["path"] for f in result["files"]})
        self.assertNotIn("sub", {f["path"] for f in result["files"]})  # compared by its recorded commit only

    def test_a_partial_clone_fetches_nothing(self) -> None:
        self.change_tree()
        self.git_setup("add", "-A")
        self.git_setup("commit", "-qm", "second")
        self.git_setup("config", "uploadpack.allowFilter", "true")
        self.git_setup("config", "uploadpack.allowAnySHA1InWant", "true")
        clone = self.repo.parent / "partial"
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", self.repo.as_uri(), str(clone)],
                       check=True, env=GIT_ENV, capture_output=True)
        base_blob = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD~1:prices.py"], check=True, env=GIT_ENV,
                                   capture_output=True, text=True).stdout.strip()

        def present() -> bool:
            return subprocess.run(["git", "-C", str(clone), "cat-file", "-e", base_blob], capture_output=True,
                                  env={**GIT_ENV, "GIT_NO_LAZY_FETCH": "1"}).returncode == 0

        self.assertFalse(present())  # the old version of prices.py is only on the promisor remote
        (clone / "prices.py").write_text(PRICES_OLD, encoding="utf-8")
        with self.assertRaises(ci.InventoryError) as raised:
            ci.from_git(clone, "HEAD~1", False, None, True, 200)
        self.assertIn("promisor remote", str(raised.exception))
        self.assertFalse(present(), "the missing object was fetched")

    def test_a_writing_subcommand_is_refused_before_it_runs(self) -> None:
        with mock.patch.object(ci.subprocess, "run") as run:
            for sub in ("commit", "checkout", "add", "stash", "reset", ""):
                with self.assertRaises(ValueError):
                    ci.git(self.repo, *([sub] if sub else []))
            run.assert_not_called()

    def test_deterministic_output(self) -> None:
        self.change_tree()
        first = json.dumps(ci.from_git(self.repo, None, False, None, True, 200), sort_keys=True)
        second = json.dumps(ci.from_git(self.repo, None, False, None, True, 200), sort_keys=True)
        self.assertEqual(first, second)

    def test_reference_limit_truncates(self) -> None:
        self.change_tree()
        result = ci.from_git(self.repo, None, False, None, True, 1)
        entry = result["references"]["prices.py::get_price"]
        self.assertEqual(len(entry["matches"]), 1)
        self.assertTrue(entry["truncated"])

    def test_repository_without_commit_is_unavailable(self) -> None:
        empty = self.repo.parent / "empty"
        empty.mkdir()
        subprocess.run(["git", "-C", str(empty), "init", "-q"], check=True, env=GIT_ENV)
        with self.assertRaisesRegex(ci.InventoryError, "no commit"):
            ci.from_git(empty, None, False, None, True, 200)
        code, _, err = run_main(["git", str(empty)])
        self.assertEqual(code, 3)
        self.assertIn("unavailable", err)

    def test_cli_writes_output_file(self) -> None:
        self.change_tree()
        out = self.repo.parent / "change.json"
        code, stdout, _ = run_main(["git", str(self.repo), "--output", str(out)])
        self.assertEqual(code, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], ci.FORMAT)
        self.assertIn("4 files", stdout)

    def test_output_never_replaces_a_file_of_the_tree(self) -> None:
        self.change_tree()
        before = tree_digest(self.repo)
        code, stdout, err = run_main(["git", str(self.repo), "--output", str(self.repo / "checkout.py")])
        self.assertEqual(code, 2)
        self.assertIn("usage error: --output", err)
        self.assertEqual(stdout, "")
        self.assertEqual(tree_digest(self.repo), before)
        # A new file under the tree is not one of the inputs, so it is allowed.
        code, _, _ = run_main(["git", str(self.repo), "--output", str(self.repo / "fresh" / "change.json")])
        self.assertEqual(code, 0)


class FilterListingTests(unittest.TestCase):
    """How the repository's filter listing is read. The bytes are Git 2.56's own `config -z --show-scope
    --get-regexp` output; no repository is created."""

    LISTING = (b"local\0filter.x y.clean\nrun-1\0local\0filter.plain.smudge\nrun-2\0"
               b"global\0filter.lfs.process\ngit-lfs filter-process\0")

    def overrides(self, stdout: bytes) -> tuple[str, ...]:
        ci._repository_filters.clear()
        self.addCleanup(ci._repository_filters.clear)
        listed = subprocess.CompletedProcess([], 0, stdout, b"")
        with mock.patch.object(ci.subprocess, "run", return_value=listed):
            return ci.repository_filter_overrides(Path("/nonexistent/repo"))

    def test_a_name_with_spaces_is_switched_off_whole_and_the_users_filters_are_kept(self) -> None:
        overrides = self.overrides(self.LISTING)
        self.assertIn("filter.x y.clean=", overrides)
        self.assertIn("filter.x y.required=false", overrides)
        self.assertIn("filter.plain.smudge=", overrides)
        self.assertFalse(any("filter.lfs." in o for o in overrides), overrides)
        self.assertFalse(any(o.startswith("filter.x.") or o.startswith("filter..") for o in overrides), overrides)

    def test_a_name_with_an_equals_sign_stops_the_inventory(self) -> None:
        with self.assertRaisesRegex(ci.InventoryError, "contains `=`"):
            self.overrides(b"local\0filter.x=y.clean\nrun\0")


class DiffModeTests(unittest.TestCase):
    DIFF = (
        "diff --git a/prices.py b/prices.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/prices.py\n"
        "+++ b/prices.py\n"
        "@@ -2,2 +2,2 @@ def get_price(sku, table):\n"
        '-    """Return the price, or None."""\n'
        "-    return table.get(sku)\n"
        '+    """Return the price."""\n'
        "+    return table[sku]\n"
        "@@ -6,2 +6,2 @@\n"
        "-def unused():\n"
        "-    return 1\n"
        "+def added_helper():\n"
        "+    return 2\n"
        "diff --git a/old name.py b/new name.py\n"
        "similarity index 100%\n"
        "rename from old name.py\n"
        "rename to new name.py\n"
        "diff --git a/logo.png b/logo.png\n"
        "Binary files a/logo.png and b/logo.png differ\n"
        "diff --git a/gone.js b/gone.js\n"
        "deleted file mode 100644\n"
        "--- a/gone.js\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "-export function legacy() {}\n"
        "--- not a header, a removed line\n"
    )

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.diff = self.folder / "change.diff"
        self.diff.write_text(self.DIFF, encoding="utf-8")

    def files(self, result: dict) -> dict:
        return {f["path"]: f for f in result["files"]}

    def test_parse_headers_and_counts(self) -> None:
        records = {r["new_path"] or r["old_path"]: r for r in ci.parse_unified_diff(self.DIFF)}
        self.assertEqual(records["new name.py"]["status"], "R")
        self.assertEqual(records["new name.py"]["old_path"], "old name.py")
        self.assertTrue(records["logo.png"]["binary"])
        self.assertEqual(records["gone.js"]["status"], "D")
        # A removed line that looks like a header is still a removed line, counted by the hunk.
        self.assertEqual([text for _, text in records["gone.js"]["hunks"][0]["removed"]],
                         ["export function legacy() {}", "-- not a header, a removed line"])

    def test_without_tree_symbols_come_from_diff_lines(self) -> None:
        result = ci.from_diff(self.diff, None, 200)
        files = self.files(result)
        statuses = {s["name"]: (s["status"], s["basis"].split(" (")[0]) for s in files["prices.py"]["symbols"]}
        self.assertEqual(statuses["added_helper"][0], "added")
        self.assertEqual(statuses["unused"][0], "removed")
        self.assertEqual(statuses["get_price"], ("changed", "hunk header only"))
        self.assertEqual({s["name"]: s["status"] for s in files["gone.js"]["symbols"]}, {"legacy": "removed"})
        self.assertEqual(result["references"], {})
        self.assertEqual(result["not_read"][0]["item"], "references")

    def test_tree_matching_new_side_gives_ranges_and_references(self) -> None:
        (self.folder / "prices.py").write_text(PRICES_NEW, encoding="utf-8")
        (self.folder / "checkout.py").write_text(CHECKOUT, encoding="utf-8")
        result = ci.from_diff(self.diff, self.folder, 200)
        prices = self.files(result)["prices.py"]
        self.assertEqual(prices["symbol_note"], "the file under --root matches the new side")
        symbol = next(s for s in prices["symbols"] if s["name"] == "get_price")
        self.assertEqual(symbol["new_lines"], [1, 3])
        refs = {(m["file"], m["line"]) for m in result["references"]["prices.py::get_price"]["matches"]}
        self.assertEqual(refs, {("checkout.py", 1), ("checkout.py", 5)})

    def test_tree_matching_neither_side_is_not_used_for_ranges(self) -> None:
        (self.folder / "prices.py").write_text("something else\n", encoding="utf-8")
        result = ci.from_diff(self.diff, self.folder, 200)
        self.assertIn("no file under --root matches", self.files(result)["prices.py"]["symbol_note"])

    def test_plain_unified_diff_and_quoted_path(self) -> None:
        text = ('--- "a/caf\\303\\251.py"\t\n+++ "b/caf\\303\\251.py"\t\n@@ -1 +1 @@\n-x = 1\n+x = 2\n'
                "--- old/app.ts\t2024-01-01\n+++ new/app.ts\t2024-01-02\n@@ -1,0 +2,1 @@\n+export const y = 2;\n")
        records = ci.parse_unified_diff(text)
        self.assertEqual(records[0]["new_path"], "café.py")
        self.assertEqual(records[1]["new_path"], "new/app.ts")
        self.assertEqual(records[1]["hunks"][0]["added"], [[2, "export const y = 2;"]])

    def test_deterministic(self) -> None:
        first = ci.from_diff(self.diff, None, 200)
        second = ci.from_diff(self.diff, None, 200)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_missing_inputs_and_usage(self) -> None:
        code, _, err = run_main(["diff", str(self.folder / "missing.diff")])
        self.assertEqual(code, 3)
        code, _, _ = run_main(["diff", str(self.diff), "--root", str(self.folder / "nope")])
        self.assertEqual(code, 3)
        code, _, _ = run_main(["diff", str(self.diff), "--max-references", "0"])
        self.assertEqual(code, 2)
        code, _, _ = run_main([])
        self.assertEqual(code, 2)

    def test_output_never_replaces_the_diff_or_a_file_of_the_root(self) -> None:
        (self.folder / "prices.py").write_text(PRICES_NEW, encoding="utf-8")
        (self.folder / "checkout.py").write_text(CHECKOUT, encoding="utf-8")
        before = tree_digest(self.folder)
        for argv in (["diff", str(self.diff), "--output", str(self.diff)],
                     ["diff", str(self.diff), "--root", str(self.folder), "--output", str(self.folder / "checkout.py")]):
            with self.subTest(argv=argv[-1]):
                code, stdout, err = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn("usage error: --output", err)
                self.assertIn("a file this command reads or writes", err)
                self.assertEqual(stdout, "")
                self.assertEqual(tree_digest(self.folder), before)
        # A new file under the root is not one of its inputs.
        code, _, _ = run_main(["diff", str(self.diff), "--root", str(self.folder), "--output", str(self.folder / "out.json")])
        self.assertEqual(code, 0)


class RefsModeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "prices.py").write_text(PRICES_OLD, encoding="utf-8")
        (self.root / "checkout.py").write_text(CHECKOUT, encoding="utf-8")
        (self.root / "util.ts").write_text(UTIL_TS_OLD, encoding="utf-8")
        (self.root / "view.ts").write_text(VIEW_TS, encoding="utf-8")
        (self.root / "notes.txt").write_text("call get_price here\n", encoding="utf-8")

    def test_symbols_and_references_without_a_diff(self) -> None:
        result = ci.from_files(self.root, ["prices.py", "util.ts"], [], 200)
        files = {f["path"]: f for f in result["files"]}
        self.assertEqual([s["name"] for s in files["prices.py"]["symbols"]], ["get_price", "unused"])
        self.assertEqual({s["name"]: s["exported"] for s in files["util.ts"]["symbols"]}, {"format": True, "RATE": True})
        refs = {(m["file"], m["line"]) for m in result["references"]["prices.py::get_price"]["matches"]}
        self.assertEqual(refs, {("checkout.py", 1), ("checkout.py", 5), ("notes.txt", 1)})
        self.assertEqual(result["references"]["prices.py::unused"]["matches"], [])

    def test_symbol_filter_and_unknown_symbol(self) -> None:
        result = ci.from_files(self.root, ["prices.py"], ["get_price", "nope"], 200)
        self.assertEqual(sorted(result["references"]), ["prices.py::get_price"])
        self.assertEqual(result["not_read"], [{"item": "nope", "reason": "--symbol names no top-level symbol of the given files"}])

    def test_missing_file_and_root(self) -> None:
        with self.assertRaises(ci.InventoryError):
            ci.from_files(self.root, ["missing.py"], [], 200)
        with self.assertRaises(ci.InventoryError):
            ci.from_files(self.root, ["../outside.py"], [], 200)
        code, _, _ = run_main(["refs", str(self.root / "nope"), "--file", "a.py"])
        self.assertEqual(code, 3)
        code, _, _ = run_main(["refs", str(self.root)])
        self.assertEqual(code, 2)

    def test_output_never_replaces_a_file_of_the_root(self) -> None:
        before = tree_digest(self.root)
        for target in ("prices.py", "notes.txt"):  # the --file, and a file read by the reference search
            with self.subTest(target=target):
                code, stdout, err = run_main(["refs", str(self.root), "--file", "prices.py",
                                              "--output", str(self.root / target)])
                self.assertEqual(code, 2)
                self.assertIn("usage error: --output", err)
                self.assertEqual(stdout, "")
                self.assertEqual(tree_digest(self.root), before)

    def test_runs_no_git_command(self) -> None:
        with mock.patch.object(ci.subprocess, "run") as run:
            ci.from_files(self.root, ["prices.py"], [], 200)
            run.assert_not_called()


class SymbolTests(unittest.TestCase):
    def test_python_parse_error_falls_back_to_line_patterns(self) -> None:
        symbols, parser = ci.python_symbols("def ok():\n    pass\nclass Broken(:\n")
        self.assertEqual(parser, "regex")
        self.assertEqual([s["name"] for s in symbols], ["ok", "Broken"])

    def test_python_assignments_and_decorators(self) -> None:
        symbols, parser = ci.python_symbols("import x\n\n@dec\ndef f():\n    pass\nLIMIT: int = 3\na, b = 1, 2\n")
        self.assertEqual(parser, "ast")
        by = {s["name"]: s for s in symbols}
        self.assertEqual((by["f"]["start"], by["f"]["end"]), (3, 5))
        self.assertEqual(sorted(by), ["LIMIT", "a", "b", "f"])

    def test_js_declarations(self) -> None:
        text = ("export default class Store {}\nexport async function load() {}\nconst local = 1;\n"
                "export interface Shape {}\n  function nested() {}\nexport type Id = string;\n")
        by = {s["name"]: s for s in ci.line_symbols(text, "js")}
        self.assertEqual(sorted(by), ["Id", "Shape", "Store", "load", "local"])
        self.assertFalse(by["local"]["exported"])
        self.assertTrue(by["Store"]["exported"])


if __name__ == "__main__":
    unittest.main()
