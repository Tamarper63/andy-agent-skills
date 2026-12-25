"""File selection shared by the scanners of the reviewing-code-security skill.

Part of the reviewing-code-security skill. Standard library only; Python 3.9 or later.
Used by find_security_sinks.py, scan_secrets.py and list_dependencies.py in the same folder.

A scan covers either every text file under a root, or the files a change inventory lists
(tools/change_inventory.py output, copied here as change_inventory.py). Folders that hold
third-party, generated or build output are skipped and listed, so what was not scanned is visible.
A scan output never replaces a file the scan read (output_problem); uses andy_common.py from the same folder.
"""

from __future__ import annotations

import fnmatch
import json
import os
import tempfile
from pathlib import Path

import andy_common as common  # same folder; the scanners put it on sys.path

SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", "bower_components", "jspm_packages", "__pycache__", ".venv", "venv",
    ".tox", ".nox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages", ".eggs", "dist", "build",
    ".next", ".nuxt", ".svelte-kit", "coverage", "htmlcov", "target", ".gradle", "vendor", "third_party",
    "Pods", ".terraform",
})
SKIP_SUFFIXES = (".min.js", ".min.css", ".map")
MAX_FILE_BYTES = 2_000_000
TEST_PARTS = frozenset({"test", "tests", "__tests__", "spec", "specs", "testdata", "fixtures", "e2e"})


class ScanError(Exception):
    """An input could not be read; the scan did not run."""


def is_test_path(relative: str) -> bool:
    parts = relative.split("/")
    name = parts[-1]
    return (any(p in TEST_PARTS for p in parts[:-1]) or name.startswith("test_") or
            any(name.endswith(s) for s in ("_test.py", "_test.go", ".test.js", ".test.ts", ".spec.js", ".spec.ts",
                                           ".test.jsx", ".test.tsx", ".spec.jsx", ".spec.tsx", "Test.java")))


def read_text(path: Path) -> tuple[str | None, str | None]:
    """(text, None) for a UTF-8 text file, else (None, reason)."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        return None, f"cannot be read: {exc.strerror or exc}"
    if size > MAX_FILE_BYTES:
        return None, f"larger than {MAX_FILE_BYTES} bytes"
    try:
        data = path.read_bytes()
    except OSError as exc:
        return None, f"cannot be read: {exc.strerror or exc}"
    if b"\0" in data[:8192]:
        return None, "binary"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "not UTF-8 text"


def load_changes(change_file: Path) -> dict[str, list[int]]:
    """Files of a change inventory that exist after the change, with their added line numbers."""
    try:
        data = json.loads(Path(change_file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ScanError(f"{change_file}: cannot be read as a change inventory: {exc}") from None
    if not isinstance(data, dict) or data.get("format") != "andy-agent-skills/change-inventory":
        raise ScanError(f"{change_file}: not a change inventory (andy-agent-skills/change-inventory)")
    changed = {}
    for entry in data.get("files", []):
        if entry.get("status") == "D" or entry.get("binary"):
            continue
        changed[entry["path"]] = sorted(entry.get("added_lines") or [])
    return changed


def outside_root(root: Path, relative: str) -> str | None:
    """Why `relative` must not be read under `root`, or None. A change inventory and a scan output name files by
    a path that comes from the reviewed material, so neither may lead out of the root: an absolute path or a `..`
    part is refused, and so is a symbolic link anywhere on the path, as the tree scan never follows one."""
    parts = Path(relative).parts
    if not parts or Path(relative).is_absolute() or ".." in parts:
        return "outside the root (an absolute path or a `..` part), not read"
    current = Path(root)
    for part in parts:
        current = current / part
        if current.is_symlink():
            return "symbolic link, not followed"
    try:
        current.resolve().relative_to(Path(root).resolve())
    except ValueError:
        return "outside the root, not read"
    return None


def select_files(root: Path, excludes: list[str], changes: dict[str, list[int]] | None
                 ) -> tuple[list[tuple[str, Path]], list[dict]]:
    """(relative path, path) of every file to scan, and every skipped path with its reason."""
    root = root.resolve()
    if not root.is_dir():
        raise ScanError(f"not a folder: {root}")
    chosen: list[tuple[str, Path]] = []
    skipped: list[dict] = []
    if changes is not None:
        for relative in sorted(changes):
            path = root / relative
            refused = outside_root(root, relative)
            if refused:
                skipped.append({"path": relative, "reason": refused})
            elif any(fnmatch.fnmatch(relative, g) for g in excludes):
                skipped.append({"path": relative, "reason": "excluded by --exclude"})
            elif not path.is_file():
                skipped.append({"path": relative, "reason": "listed in the change inventory but not found under the root"})
            else:
                chosen.append((relative, path))
        return chosen, skipped
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            children = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            skipped.append({"path": folder.relative_to(root).as_posix() or ".", "reason": f"cannot be listed: {exc}"})
            continue
        for path in children:
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                skipped.append({"path": relative, "reason": "symbolic link, not followed"})
            elif path.is_dir():
                if path.name in SKIP_DIRS:
                    skipped.append({"path": relative + "/", "reason": "third-party, generated or build folder"})
                elif any(fnmatch.fnmatch(relative, g) or fnmatch.fnmatch(relative + "/", g) for g in excludes):
                    skipped.append({"path": relative + "/", "reason": "excluded by --exclude"})
                else:
                    stack.append(path)
            elif path.is_file():
                if any(fnmatch.fnmatch(relative, g) for g in excludes):
                    skipped.append({"path": relative, "reason": "excluded by --exclude"})
                elif path.name.endswith(SKIP_SUFFIXES):
                    skipped.append({"path": relative, "reason": "minified or source-map file"})
                else:
                    chosen.append((relative, path))
    chosen.sort()
    skipped.sort(key=lambda s: s["path"])
    return chosen, skipped


def output_problem(output: Path | None, read, what: str = "--output") -> str | None:
    """Why `output` must not be written: it is one of the files the scan read (`read`: the scanned files,
    the change inventory, the rules). None when it is not, or when there is no output file. A new file,
    even under the scanned root, is not a file the scan read."""
    if output is None:
        return None
    return common.unsafe_output(Path(output), read, what)


def write_output(result: dict, output: Path | None) -> None:
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if output is None:
        print(text, end="")
        return
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # A temporary file of its own in the same folder: an existing `<output>.tmp` is never replaced and two
    # runs never share one; os.replace() then swaps it in whole.
    fd, tmp = tempfile.mkstemp(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        mask = os.umask(0)  # mkstemp creates 0600; give the file the mode a plain write would give
        os.umask(mask)
        os.chmod(tmp, 0o666 & ~mask)
        os.replace(tmp, output)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
