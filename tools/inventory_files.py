#!/usr/bin/env python3
"""List every file in the supplied material, then check that a coverage ledger accounts for each one.

Single source: tools/inventory_files.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.9 or later.

Usage:
    python3 inventory_files.py build PATH [PATH ...] --output INVENTORY.json [--exclude GLOB ...] [--json]
    python3 inventory_files.py init-ledger --inventory INVENTORY.json --output LEDGER.json
    python3 inventory_files.py check --inventory INVENTORY.json --ledger LEDGER.json [--receipt-out FILE] [--json]

build        Walks each PATH (a file, a folder or a .zip archive, read without extracting) and records,
             per file: path, size, SHA-256, kind (text or binary, by content) and line count for text.
             VCS folders (.git, .hg, .svn) and --exclude globs are left out and listed in the inventory
             under `excluded`, so what was not inventoried is visible. Symbolic links are listed, not followed.
init-ledger  Writes a ledger with one entry per inventoried file, status `unread`, for the agent to fill.
             It refuses an existing --output, so a filled ledger is never reset.
check        The ledger must account for every inventoried file exactly once and name no other file.
             Each entry's status is one of read, partially-read, not-readable or out-of-scope; anything
             but `read` needs a `reason`, and partially-read also needs `unread_parts`. The inventory
             must still match the files on disk: a changed or deleted file, or a file added under a
             folder or ZIP root (outside the stored --exclude globs), makes it stale. The receipt records
             the inventory, the ledger, every file and every ZIP archive as a whole. It is never written
             over an inventoried file, the inventory, the ledger or another file under a root (a file
             added after the inventory is reported, not replaced); an earlier receipt of this check is
             replaced.

What this proves: which files existed and that the ledger claims a status for each. It does not prove
that a file marked `read` was read or understood. Exit status: 0 pass, 1 fail, 2 usage, 3 unreadable input.
"""

from __future__ import annotations

import argparse
import fnmatch
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

CHECK = "inventory_files"
FORMAT = "andy-agent-skills/file-inventory"
LEDGER_FORMAT = "andy-agent-skills/coverage-ledger"
VCS = {".git", ".hg", ".svn"}
STATUSES = ("read", "partially-read", "not-readable", "out-of-scope")


def kind_of(data: bytes) -> tuple[str, int | None]:
    if b"\0" in data[:8192]:
        return "binary", None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "binary", None
    return "text", text.count("\n") + (0 if text.endswith("\n") or not text else 1)


def entry(display: str, data: bytes) -> dict:
    kind, lines = kind_of(data)
    return {"path": display, "size": len(data), "sha256": common.sha256_bytes(data), "kind": kind, "lines": lines}


def excluded(relative: str, patterns: list[str]) -> bool:
    parts = relative.split("/")
    return any(p in VCS for p in parts) or any(fnmatch.fnmatch(relative, g) for g in patterns)


def is_zip(root: Path) -> bool:
    return root.is_file() and root.suffix.lower() == ".zip"


def listing(root: Path, patterns: list[str]) -> tuple[list[tuple[str, object]], list[str]]:
    """The files `build` inventories under `root`, without reading them: (display path, ZIP member info or
    file path) pairs, and the skipped paths. `check` lists the roots again with the same rules."""
    included, skipped = [], []
    if is_zip(root):
        with zipfile.ZipFile(root) as archive:
            for info in sorted(archive.infolist(), key=lambda i: i.filename):
                if info.is_dir():
                    continue
                display = f"{root.as_posix()}!/{info.filename}"
                (skipped.append(display) if excluded(info.filename, patterns) else included.append((display, info)))
        return included, skipped
    if root.is_file():
        return [(root.as_posix(), root)], []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        display = (root / relative).as_posix()
        if excluded(relative, patterns):
            if path.is_file() or path.is_symlink():
                skipped.append(display)
            continue
        if path.is_symlink():
            skipped.append(f"{display} (symbolic link, not followed)")
        elif path.is_file():
            included.append((display, path))
    return included, skipped


def walk(root: Path, patterns: list[str]) -> tuple[list[dict], list[str]]:
    included, skipped = listing(root, patterns)
    if not is_zip(root):
        return [entry(display, path.read_bytes()) for display, path in included], skipped
    files, total = [], 0
    with zipfile.ZipFile(root) as archive:
        for display, info in included:
            data = common.read_zip_member(archive, info)
            total += len(data)
            if total > common.ARCHIVE_TOTAL_MAX_BYTES:
                raise common.InputTooLarge(f"{root} decompresses to more than {common.ARCHIVE_TOTAL_MAX_BYTES} bytes; "
                                           "extract it and inventory the folder")
            files.append(entry(display, data))
    return files, skipped


def build(paths: list[Path], patterns: list[str]) -> dict:
    files, skipped = [], []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"not found: {path}")
        found, left = walk(path, patterns)
        files += found
        skipped += left
    return {"format": FORMAT, "format_version": 1, "toolkit_version": common.TOOLKIT_VERSION,
            "roots": [p.as_posix() for p in paths], "exclude": patterns, "files": files, "excluded": skipped}


def current_bytes(display: str) -> bytes | None:
    if "!/" in display:
        archive, member = display.split("!/", 1)
        try:
            with zipfile.ZipFile(archive) as handle:
                return common.read_zip_member(handle, member)
        except (OSError, KeyError, zipfile.BadZipFile):
            return None
    path = Path(display)
    return path.read_bytes() if path.is_file() else None


def check(inventory: dict, ledger: dict, ignore=()) -> tuple[list[str], list[str]]:
    """`ignore`: this run's own working files (inventory, ledger, receipt) when they lie inside a root."""
    errors, warnings = [], []
    if inventory.get("format") != FORMAT:
        return [f"not a file inventory ({FORMAT})"], []
    if ledger.get("format") != LEDGER_FORMAT:
        return [f"not a coverage ledger ({LEDGER_FORMAT})"], []
    for item in inventory["files"]:
        data = current_bytes(item["path"])
        if data is None:
            errors.append(f"stale inventory: {item['path']} no longer exists")
        elif common.sha256_bytes(data) != item["sha256"]:
            errors.append(f"stale inventory: {item['path']} changed after the inventory was built")
    known = {item["path"] for item in inventory["files"]}
    own = {Path(p).resolve() for p in ignore}
    for root in inventory.get("roots", []):
        try:
            included, _ = listing(Path(root), inventory.get("exclude", []))
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"stale inventory: {root} cannot be listed again ({exc})")
            continue
        for display, _ in included:
            if display not in known and Path(display).resolve() not in own:
                errors.append(f"stale inventory: {display} is not in the inventory (added after it was built)")
    seen: dict[str, int] = {}
    for index, row in enumerate(ledger.get("entries", [])):
        path, status = row.get("path"), row.get("status")
        seen[path] = seen.get(path, 0) + 1
        where = f"ledger entry {index + 1} ({path})"
        if path not in known:
            errors.append(f"{where}: not in the inventory")
        if status not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}; found {status!r}")
        if status != "read" and not str(row.get("reason", "")).strip():
            errors.append(f"{where}: status {status!r} needs a reason")
        if status == "partially-read" and not str(row.get("unread_parts", "")).strip():
            errors.append(f"{where}: partially-read needs `unread_parts`")
    for path, count in seen.items():
        if count > 1:
            errors.append(f"{path}: listed {count} times in the ledger")
    for path in sorted(known - set(seen)):
        errors.append(f"{path}: in the inventory but not accounted for in the ledger")
    if inventory.get("excluded"):
        warnings.append(f"{len(inventory['excluded'])} paths were excluded from the inventory; report them as not reviewed")
    return errors, warnings


def material_file(path: Path, inventory: dict) -> str | None:
    """The root `path` lies under when it is an existing file of the material that is not a receipt of
    this check (a receipt it wrote before is replaced by the next run); None otherwise."""
    if not path.is_file() or not isinstance(inventory, dict):
        return None
    try:
        own = common.read_json(path, max_bytes=common.RECEIPT_MAX_BYTES)
    except (OSError, common.InvalidJSON):
        own = None
    if isinstance(own, dict) and own.get("format") == common.RECEIPT_FORMAT and own.get("check") == CHECK:
        return None
    resolved = path.resolve()
    for root in inventory.get("roots") or []:
        base = Path(root)
        if is_zip(base):
            continue
        if common.same_file(base, path) or (base.is_dir() and base.resolve() in resolved.parents):
            return root
    return None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("paths", type=Path, nargs="+")
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--exclude", action="append", default=[])
    b.add_argument("--json", action="store_true")
    i = sub.add_parser("init-ledger")
    i.add_argument("--inventory", type=Path, required=True)
    i.add_argument("--output", type=Path, required=True)
    c = sub.add_parser("check")
    c.add_argument("--inventory", type=Path, required=True)
    c.add_argument("--ledger", type=Path, required=True)
    c.add_argument("--receipt-out", type=Path)
    c.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            inventory = build(args.paths, args.exclude)
            # The inventory must never replace a file it lists, an archive it read or a named PATH; a new
            # file under a folder PATH is fine.
            listed = [Path(f["path"].split("!/", 1)[0]) for f in inventory["files"]]
            common.guard_output(args.output, list(args.paths) + listed, "--output")
            common.write_json(args.output, inventory)
            text = sum(1 for f in inventory["files"] if f["kind"] == "text")
            print(f"{len(inventory['files'])} files ({text} text), {len(inventory['excluded'])} excluded -> {args.output}")
            return common.EXIT_PASS
        if args.command == "init-ledger":
            # A new ledger has every entry `unread`: writing it over an existing file would reset a filled
            # ledger (or replace the inventory), so only a fresh file name is accepted.
            if args.output.exists():
                common.fail_usage(f"{args.output} exists; use a fresh ledger file name")
            inventory = common.read_json(args.inventory)
            ledger = {"format": LEDGER_FORMAT, "format_version": 1,
                      "entries": [{"path": f["path"], "status": "unread", "reason": ""} for f in inventory["files"]]}
            common.write_json(args.output, ledger)
            print(f"ledger with {len(ledger['entries'])} entries -> {args.output}")
            return common.EXIT_PASS
        inventory, ledger = common.read_json(args.inventory), common.read_json(args.ledger)
    except (OSError, zipfile.BadZipFile, common.InvalidJSON) as exc:
        common.report({"check": CHECK, "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, getattr(args, "json", False))
        return common.EXIT_UNAVAILABLE
    target = args.receipt_out or common.receipt_path_for(args.ledger)
    clash = material_file(target, inventory)
    if clash:
        # A file under a root that is not this check's own receipt is material: a file added after the
        # inventory must be reported, never hidden by writing the receipt over it.
        common.fail_usage(f"the receipt {target} is a file of the inventoried material {clash}; choose another path")
    errors, warnings = check(inventory, ledger, ignore=[args.inventory, args.ledger, target])
    passed = not errors
    files = [Path(f["path"]) for f in inventory.get("files", []) if "!/" not in f["path"] and Path(f["path"]).is_file()]
    # A ZIP is recorded as a whole, so a member added, removed or edited after the check makes the receipt stale.
    archives = sorted({Path(f["path"].split("!/", 1)[0]) for f in inventory.get("files", []) if "!/" in f["path"]})
    receipt = common.make_receipt(check=CHECK, contract=None,
                                  inputs={"inventory": [args.inventory], "ledger": [args.ledger], "file": files,
                                          "archive": [a for a in archives if a.is_file()]},
                                  passed=passed, errors=errors, warnings=warnings,
                                  facts={"files": len(inventory.get("files", [])), "excluded": len(inventory.get("excluded", []))})
    common.write_receipt(target, receipt, protected=archives)
    common.report({"check": CHECK, "subject": str(args.ledger), "result": "pass" if passed else "fail",
                   "errors": errors, "warnings": warnings, "receipt": str(target)}, args.json)
    return common.EXIT_PASS if passed else common.EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
