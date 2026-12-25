#!/usr/bin/env python3
"""Inventory a code change: changed files, hunks, changed top-level symbols and textual references to them.

Single source: tools/change_inventory.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.9 or later.

Usage:
    python3 change_inventory.py git REPO [--base REF | --staged | --merge-base REF] [--no-untracked]
                                [--output CHANGE.json] [--max-references N] [--json]
    python3 change_inventory.py diff DIFF_FILE [--root DIR] [--output CHANGE.json] [--max-references N] [--json]
    python3 change_inventory.py refs ROOT --file PATH [--file PATH ...] [--symbol NAME ...]
                                [--output REFS.json] [--max-references N] [--json]

git    Reads the change from a Git working tree with read-only commands only (`git diff`, `git ls-files`,
       `git show`, `git merge-base`, `git rev-parse`; any other subcommand is refused before it runs).
       Default: the working tree, staged and unstaged, against HEAD, plus untracked files that are not
       ignored (listed as added). --base REF compares the working tree with REF; --merge-base REF with
       the merge base of REF and HEAD (the current branch's changes); --staged compares the index with
       HEAD. External diff drivers and text conversion are switched off, and GIT_OPTIONAL_LOCKS=0 keeps
       Git from refreshing the index. The reviewed repository is not trusted: commands its own
       configuration names (core.fsmonitor, hooks, and clean/smudge/process filters set in the
       repository's .git/config or files it includes) are switched off for every Git call; a repository
       filter whose name contains `=` cannot be switched off with `git -c`, so the inventory stops (exit 3)
       before any other Git command runs. Filters from your global or system configuration, such as Git
       LFS, still run. A submodule is compared by the
       commit the superproject records: changes inside its working tree are not listed, and Git runs
       nothing inside it. In a partial clone, objects that are not present locally are not fetched
       (GIT_NO_LAZY_FETCH); the command stops with Git's error instead. Git versions that do not know
       GIT_NO_LAZY_FETCH still fetch them.
diff   Reads a unified diff file (from `git diff`, `diff -u` or a pull-request patch). With --root, the
       tree there is used for symbol line ranges only for files whose content is shown to match one
       side of the diff, and for the reference search.
refs   Before a change exists (for example when planning a refactor): lists the top-level symbols of
       each --file under ROOT, and the textual references to them (or only to the --symbol names)
       in the other files under ROOT. Reads files only; runs no Git command.

Output (JSON, deterministic: sorted, no timestamps):
  files       path, old_path, status (A added, M modified, D deleted, R renamed, C copied, T type
              change), whether untracked or binary, every hunk with its old and new line ranges, the
              added and removed line numbers, and for Python and JavaScript/TypeScript files the
              top-level symbols (def, class, top-level assignment; function, class, const/let/var,
              interface, type, enum, with `exported` for JS/TS) that were added, removed or changed.
  references  for each changed symbol, every word-boundary occurrence of its name in other text files
              of the tree (git: tracked and untracked, not ignored; diff: the --root folder), with
              file:line, outside the symbol's own definition.
  limits      what the inventory cannot show.

What this proves: which lines and declarations the diff touches, and where the same names occur as
text. References are textual, not semantic: a match can be an unrelated name, a comment or a string,
and a call through an alias, attribute access, dynamic dispatch, reflection or a generated name is
missed. Symbol detection for JS/TS is a line-based heuristic (declarations at the start of a line).
Exit status: 0 inventory written, 2 usage, 3 the repository, diff, a --file or a Git command could not be read.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

FORMAT = "andy-agent-skills/change-inventory"
READ_ONLY_GIT = frozenset({"diff", "ls-files", "show", "merge-base", "rev-parse"})
PYTHON_EXT = {".py", ".pyi"}
JS_EXT = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache",
             ".pytest_cache", "dist", "build", ".next", "coverage"}
MAX_FILE_BYTES = 2_000_000
HUNK = re.compile(r"^@@ -(?P<os>\d+)(?:,(?P<oc>\d+))? \+(?P<ns>\d+)(?:,(?P<nc>\d+))? @@ ?(?P<header>.*)$")
JS_DECL = re.compile(
    r"^(?P<export>export\s+(?:default\s+)?)?(?:declare\s+)?(?:async\s+)?(?:abstract\s+)?"
    r"(?P<kind>function\*?|class|const|let|var|interface|type|enum)\s+(?P<name>[A-Za-z_$][\w$]*)")
PY_DECL = re.compile(r"^(?:async\s+def|def|class)\s+(?P<name>[A-Za-z_]\w*)|^(?P<assign>[A-Za-z_]\w*)\s*(?::[^=]+)?=(?!=)")
LIMITS = [
    "References are word-boundary text matches, not semantic references: they include unrelated names, "
    "comments and strings, and miss aliases, attribute access, dynamic dispatch, reflection and generated code.",
    "JS/TS symbols are found by a line-based heuristic (declarations starting at column 0); nested or "
    "indented declarations and `export { a as b }` lists are not reported as symbols.",
    "Python symbols are top-level def, class and assignment statements; methods are reported through their class.",
    "Only Python and JavaScript/TypeScript files get symbol detection; other files list hunks only.",
    f"Files larger than {MAX_FILE_BYTES} bytes, binary files and the folders {', '.join(sorted(SKIP_DIRS))} "
    "are not searched for references.",
]


class InventoryError(Exception):
    """An input could not be read; the inventory was not made."""


# ---------------------------------------------------------------- Git (read-only)

# GIT_NO_LAZY_FETCH: in a partial clone, an object that is not present locally is not fetched from the
# promisor remote (a network access and a write to .git/objects); the Git call fails instead.
GIT_ENV = {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "LC_ALL": "C",
           "GIT_NO_LAZY_FETCH": "1"}
# Settings that make Git run a program named by configuration, switched off on every call. A `-c`
# option takes precedence over every configuration file, including files the repository includes.
NO_CONFIGURED_COMMANDS = ("-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}",
                          "-c", "log.showSignature=false")
TRUSTED_SCOPES = {"global", "system", "command"}
_repository_filters: dict[str, tuple[str, ...]] = {}


def repository_filter_overrides(repo: Path) -> tuple[str, ...]:
    """`-c` options that switch off the clean, smudge and process filters defined by the repository's
    own configuration (scope local or worktree, includes followed). A filter runs a program on file
    contents during `git diff` and `git ls-files`; a received repository must not run one."""
    key = str(repo)
    if key not in _repository_filters:
        env = {**os.environ, **GIT_ENV}
        # -z: each key ends at a newline and each entry at NUL, so a filter name with spaces is read whole.
        base = ["git", "-C", key, *NO_CONFIGURED_COMMANDS, "config", "--includes", "-z"]
        pattern = r"^filter\..+\.(clean|smudge|process)$"
        try:
            listed = subprocess.run([*base, "--show-scope", "--get-regexp", pattern], capture_output=True, env=env, timeout=60)
            scoped = listed.returncode in (0, 1)
            if not scoped:  # Git older than 2.26 has no --show-scope: switch off every configured filter
                listed = subprocess.run([*base, "--get-regexp", pattern], capture_output=True, env=env, timeout=60)
        except FileNotFoundError as exc:
            raise InventoryError(f"git is not available: {exc}") from None
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InventoryError(f"could not read the repository's Git configuration: {exc}") from None
        if listed.returncode not in (0, 1):  # 1: no filter is configured
            raise InventoryError("could not read the repository's Git configuration: "
                                 + listed.stderr.decode("utf-8", "replace").strip())
        # With --show-scope an entry is `scope NUL key LF value NUL`, else `key LF value NUL`. Names are kept as
        # the bytes Git printed (surrogateescape), so the `-c` option names the same filter.
        fields = listed.stdout.decode("utf-8", "surrogateescape").split("\0")[:-1]
        entries = zip(fields[0::2], fields[1::2]) if scoped else (("", f) for f in fields)
        names = set()
        for scope, entry in entries:
            if scoped and scope in TRUSTED_SCOPES:
                continue
            name_key = entry.split("\n", 1)[0]
            name = name_key[len("filter."):name_key.rindex(".")]
            if "=" in name:
                # `git -c` splits its argument at the first `=`, so no override can name this filter.
                raise InventoryError(f"the repository's configuration defines the filter {name!r}, whose name contains "
                                     "`=`; its command cannot be switched off, so no Git command was run")
            names.add(name)
        overrides: list[str] = []
        for name in sorted(names):
            for variable, value in (("clean", ""), ("smudge", ""), ("process", ""), ("required", "false")):
                overrides += ["-c", f"filter.{name}.{variable}={value}"]
        _repository_filters[key] = tuple(overrides)
    return _repository_filters[key]


def git(repo: Path, *args: str, check: bool = True) -> str:
    """Run a read-only Git subcommand and return stdout. Any other subcommand is refused. Programs the
    repository's own configuration names are not run (NO_CONFIGURED_COMMANDS, repository filters)."""
    if not args or args[0] not in READ_ONLY_GIT:
        raise ValueError(f"refused: `git {args[0] if args else ''}` is not a read-only command of this tool")
    env = {**os.environ, **GIT_ENV}
    overrides = repository_filter_overrides(repo)
    command = ["git", "-C", str(repo), "-c", "core.quotepath=off", *NO_CONFIGURED_COMMANDS, *overrides, *args]
    try:
        completed = subprocess.run(command, capture_output=True, env=env, timeout=300)
    except FileNotFoundError as exc:
        raise InventoryError(f"git is not available: {exc}") from None
    if check and completed.returncode != 0:
        raise InventoryError(f"`git {' '.join(args)}` failed: {completed.stderr.decode('utf-8', 'replace').strip()}")
    return completed.stdout.decode("utf-8", errors="replace")


def git_show(repo: Path, spec: str) -> str | None:
    try:
        return git(repo, "show", "--no-textconv", spec)
    except InventoryError:
        return None


# ---------------------------------------------------------------- unified diff parsing

def unquote(path: str) -> str:
    """A path as Git writes it in a diff header: maybe C-quoted, maybe followed by a tab."""
    path = path.split("\t", 1)[0].rstrip("\n")
    if len(path) >= 2 and path.startswith('"') and path.endswith('"'):
        raw = path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
        path = raw.encode("latin-1", "replace").decode("utf-8", "replace")
    return path


def strip_prefix(path: str | None, prefix: str) -> str | None:
    if path is None or path == "/dev/null":
        return None
    return path[len(prefix):] if path.startswith(prefix) else path


def parse_unified_diff(text: str) -> list[dict]:
    """Every file section of a unified diff, with hunks and the exact added and removed lines."""
    files: list[dict] = []
    current: dict | None = None
    lines = text.splitlines()
    index = 0

    def start(git_header: bool) -> dict:
        record = {"old_path": None, "new_path": None, "status": None, "binary": False, "hunks": [],
                  "git_header": git_header, "_minus": None, "_plus": None}
        files.append(record)
        return record

    while index < len(lines):
        line = lines[index]
        if line.startswith("diff --git "):
            current = start(True)
            match = re.match(r'^diff --git (?P<a>"[^"]*"|\S+) (?P<b>"[^"]*"|\S+)$', line)
            if match:
                current["_minus"], current["_plus"] = unquote(match.group("a")), unquote(match.group("b"))
        elif line.startswith("--- ") and index + 1 < len(lines) and lines[index + 1].startswith("+++ "):
            if current is None or current["hunks"] or current.get("_seen_paths"):
                current = start(False)
            current["_minus"], current["_plus"] = unquote(line[4:]), unquote(lines[index + 1][4:])
            current["_seen_paths"] = True
            index += 1
        elif current is not None and line.startswith("new file mode"):
            current["status"] = "A"
        elif current is not None and line.startswith("deleted file mode"):
            current["status"] = "D"
        elif current is not None and line.startswith("rename from "):
            current["status"], current["old_path"] = "R", unquote(line[len("rename from "):])
        elif current is not None and line.startswith("rename to "):
            current["new_path"] = unquote(line[len("rename to "):])
        elif current is not None and line.startswith("copy from "):
            current["status"], current["old_path"] = "C", unquote(line[len("copy from "):])
        elif current is not None and line.startswith("copy to "):
            current["new_path"] = unquote(line[len("copy to "):])
        elif current is not None and line.startswith("old mode") and current["status"] is None:
            current["status"] = "T"
        elif current is not None and (line.startswith("Binary files ") or line == "GIT binary patch"):
            current["binary"] = True
        elif current is not None and (match := HUNK.match(line)):
            old_start, new_start = int(match.group("os")), int(match.group("ns"))
            old_count = int(match.group("oc")) if match.group("oc") is not None else 1
            new_count = int(match.group("nc")) if match.group("nc") is not None else 1
            hunk = {"old_start": old_start, "old_lines": old_count, "new_start": new_start, "new_lines": new_count,
                    "header": match.group("header").strip(), "added": [], "removed": []}
            old_line, new_line = old_start, new_start
            remaining_old, remaining_new = old_count, new_count
            index += 1
            while index < len(lines) and (remaining_old > 0 or remaining_new > 0):
                body = lines[index]
                if body.startswith("\\"):
                    index += 1
                    continue
                if body.startswith("-"):
                    hunk["removed"].append([old_line, body[1:]])
                    old_line, remaining_old = old_line + 1, remaining_old - 1
                elif body.startswith("+"):
                    hunk["added"].append([new_line, body[1:]])
                    new_line, remaining_new = new_line + 1, remaining_new - 1
                else:  # context line (a blank line in a damaged diff counts as context)
                    old_line, new_line = old_line + 1, new_line + 1
                    remaining_old, remaining_new = remaining_old - 1, remaining_new - 1
                index += 1
            current["hunks"].append(hunk)
            continue
        index += 1

    for record in files:
        prefixed = record["git_header"] or (str(record["_minus"] or "").startswith("a/") and str(record["_plus"] or "").startswith("b/"))
        minus = strip_prefix(record["_minus"], "a/" if prefixed else "")
        plus = strip_prefix(record["_plus"], "b/" if prefixed else "")
        if record["status"] == "A" or (record["_minus"] == "/dev/null"):
            record["status"], minus = "A", None
        if record["status"] == "D" or (record["_plus"] == "/dev/null"):
            record["status"], plus = "D", None
        record["old_path"] = record["old_path"] or minus
        record["new_path"] = record["new_path"] or plus
        if record["status"] is None:
            record["status"] = "M"
        for key in ("_minus", "_plus", "_seen_paths", "git_header"):
            record.pop(key, None)
    return [r for r in files if r["old_path"] or r["new_path"]]


# ---------------------------------------------------------------- symbols

def language_of(path: str | None) -> str | None:
    suffix = Path(path or "").suffix.lower()
    if suffix in PYTHON_EXT:
        return "python"
    if suffix in JS_EXT:
        return "javascript" if suffix in {".js", ".jsx", ".mjs", ".cjs"} else "typescript"
    return None


def python_symbols(text: str) -> tuple[list[dict], str]:
    """Top-level symbols with line ranges. Falls back to line patterns when the file does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return line_symbols(text, "python"), "regex"
    symbols = []
    for node in tree.body:
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        end = getattr(node, "end_lineno", None) or node.lineno
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append({"name": node.name, "kind": "function", "start": start, "end": end, "exported": None})
        elif isinstance(node, ast.ClassDef):
            symbols.append({"name": node.name, "kind": "class", "start": start, "end": end, "exported": None})
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for name in ([target] if isinstance(target, ast.Name) else
                             [e for e in getattr(target, "elts", []) if isinstance(e, ast.Name)]):
                    symbols.append({"name": name.id, "kind": "variable", "start": start, "end": end, "exported": None})
    return symbols, "ast"


def line_symbols(text: str, language: str) -> list[dict]:
    """Declarations that start at column 0; each runs to the line before the next one (heuristic)."""
    starts = []
    for number, line in enumerate(text.splitlines(), 1):
        if language == "python":
            match = PY_DECL.match(line)
            if match:
                name = match.group("name") or match.group("assign")
                kind = "class" if line.startswith("class") else ("variable" if match.group("assign") else "function")
                starts.append({"name": name, "kind": kind, "start": number, "exported": None})
        else:
            match = JS_DECL.match(line)
            if match:
                kind = match.group("kind").rstrip("*")
                kind = {"let": "variable", "var": "variable", "const": "variable"}.get(kind, kind)
                starts.append({"name": match.group("name"), "kind": kind, "start": number,
                               "exported": bool(match.group("export"))})
    total = len(text.splitlines())
    for position, symbol in enumerate(starts):
        following = starts[position + 1]["start"] - 1 if position + 1 < len(starts) else total
        symbol["end"] = max(symbol["start"], following)
    return starts


def symbols_of(text: str | None, language: str) -> tuple[list[dict] | None, str | None]:
    if text is None:
        return None, None
    if language == "python":
        return python_symbols(text)
    return line_symbols(text, language), "regex"


def declared_in(lines: list[list], language: str) -> dict[str, dict]:
    """Declarations that appear in added or removed diff lines: name -> {kind, line}."""
    found: dict[str, dict] = {}
    for number, content in lines:
        if language == "python":
            match = PY_DECL.match(content)
            if match:
                name = match.group("name") or match.group("assign")
                found.setdefault(name, {"line": number, "exported": None})
        else:
            match = JS_DECL.match(content)
            if match:
                found.setdefault(match.group("name"), {"line": number, "exported": bool(match.group("export"))})
    return found


def overlaps(symbol: dict, numbers: set[int]) -> bool:
    return any(symbol["start"] <= n <= symbol["end"] for n in numbers)


def classify_symbols(language: str, old_text: str | None, new_text: str | None, hunks: list[dict]) -> dict:
    """Added, removed and changed top-level symbols, from the parsed sides that are available."""
    added_lines = {n for h in hunks for n, _ in h["added"]}
    removed_lines = {n for h in hunks for n, _ in h["removed"]}
    old_symbols, old_parser = symbols_of(old_text, language)
    new_symbols, new_parser = symbols_of(new_text, language)
    old_by = {s["name"]: s for s in old_symbols or []}
    new_by = {s["name"]: s for s in new_symbols or []}
    result: dict[str, dict] = {}

    def put(name: str, status: str, basis: str, old: dict | None, new: dict | None, exported=None) -> None:
        source = new or old or {}
        result[name] = {"name": name, "kind": source.get("kind"), "status": status, "basis": basis,
                        "old_lines": [old["start"], old["end"]] if old else None,
                        "new_lines": [new["start"], new["end"]] if new else None,
                        "exported": source.get("exported", exported)}

    if old_symbols is not None and new_symbols is not None:
        basis = f"parsed both sides ({old_parser}/{new_parser})"
        for name, symbol in new_by.items():
            if name not in old_by:
                put(name, "added", basis, None, symbol)
            elif overlaps(symbol, added_lines) or overlaps(old_by[name], removed_lines):
                put(name, "changed", basis, old_by[name], symbol)
        for name, symbol in old_by.items():
            if name not in new_by:
                put(name, "removed", basis, symbol, None)
    else:
        declared_added = declared_in([l for h in hunks for l in h["added"]], language)
        declared_removed = declared_in([l for h in hunks for l in h["removed"]], language)
        if new_symbols is not None or old_symbols is not None:
            side_symbols, side_lines = (new_symbols, added_lines) if new_symbols is not None else (old_symbols, removed_lines)
            side = "new" if new_symbols is not None else "old"
            parser = new_parser if new_symbols is not None else old_parser
            basis = f"parsed {side} side only ({parser}) and diff lines"
            names = {s["name"] for s in side_symbols}
            for symbol in side_symbols:
                if not overlaps(symbol, side_lines):
                    continue
                if side == "new":
                    status = "added" if symbol["name"] in declared_added and symbol["name"] not in declared_removed else "changed"
                    put(symbol["name"], status, basis, None, symbol)
                else:
                    status = "removed" if symbol["name"] in declared_removed and symbol["name"] not in declared_added else "changed"
                    put(symbol["name"], status, basis, symbol, None)
            other = declared_removed if side == "new" else declared_added
            for name, info in other.items():
                if name not in names and name not in result:
                    status = "removed" if side == "new" else "added"
                    put(name, status, basis + " (declaration in diff lines)", None, None, info["exported"])
        else:
            basis = "diff lines only (no file content)"
            for name, info in declared_added.items():
                put(name, "changed" if name in declared_removed else "added", basis, None, None, info["exported"])
            for name, info in declared_removed.items():
                if name not in declared_added:
                    put(name, "removed", basis, None, None, info["exported"])
            for hunk in hunks:
                match = (PY_DECL if language == "python" else JS_DECL).match(hunk["header"])
                name = match and (match.groupdict().get("name") or match.groupdict().get("assign"))
                if name and name not in result:
                    put(name, "changed", "hunk header only (enclosing declaration named by the diff)", None, None)
    return {"symbols": [result[k] for k in sorted(result)],
            "parsers": {"old": old_parser, "new": new_parser}}


# ---------------------------------------------------------------- references

def is_text(data: bytes) -> bool:
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def tree_files(root: Path, listed: list[str] | None) -> tuple[list[str], list[dict]]:
    """Relative paths of the files to search, and the ones skipped with a reason."""
    skipped: list[dict] = []
    if listed is None:
        listed = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in filenames:
                listed.append((Path(dirpath) / name).relative_to(root).as_posix())
    chosen = []
    for relative in sorted(set(listed)):
        if any(part in SKIP_DIRS for part in Path(relative).parts[:-1]):
            continue
        path = root / relative
        if not path.is_file() or path.is_symlink():
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            skipped.append({"file": relative, "reason": f"larger than {MAX_FILE_BYTES} bytes"})
            continue
        chosen.append(relative)
    return chosen, skipped


def find_references(root: Path, files: list[str], targets: list[dict], limit: int) -> tuple[dict, list[dict]]:
    """Word-boundary occurrences of each target name in each file, outside the target's own definition."""
    patterns = {t["key"]: re.compile(r"(?<![\w$])" + re.escape(t["name"]) + r"(?![\w$])") for t in targets}
    found: dict[str, dict] = {t["key"]: {"symbol": t["name"], "defined_in": t["file"], "status": t["status"],
                                         "kind": "textual", "matches": [], "truncated": False} for t in targets}
    skipped: list[dict] = []
    for relative in files:
        data = (root / relative).read_bytes()
        if not is_text(data):
            skipped.append({"file": relative, "reason": "binary or not UTF-8"})
            continue
        lines = data.decode("utf-8").splitlines()
        for target in targets:
            entry = found[target["key"]]
            pattern = patterns[target["key"]]
            own = target["file"] == relative and target.get("lines")
            for number, line in enumerate(lines, 1):
                if not pattern.search(line):
                    continue
                if own and own[0] <= number <= own[1]:
                    continue
                if len(entry["matches"]) >= limit:
                    entry["truncated"] = True
                    break
                entry["matches"].append({"file": relative, "line": number, "text": line.strip()[:200]})
    return found, skipped


# ---------------------------------------------------------------- inventory

def finish(records: list[dict], root: Path | None, search_files: list[str] | None, side_text,
           limit: int, source: dict, not_read: list[dict], read: list[Path] | None = None) -> dict:
    files = []
    targets = []
    for record in sorted(records, key=lambda r: (r["new_path"] or r["old_path"], r["old_path"] or "")):
        path = record["new_path"] or record["old_path"]
        language = language_of(path)
        entry = {
            "path": path, "old_path": record["old_path"] if record["old_path"] != record["new_path"] else None,
            "status": record["status"], "untracked": record.get("untracked", False), "binary": record["binary"],
            "language": language,
            "hunks": [{k: h[k] for k in ("old_start", "old_lines", "new_start", "new_lines", "header")} for h in record["hunks"]],
            "added_lines": sorted(n for h in record["hunks"] for n, _ in h["added"]),
            "removed_lines": sorted(n for h in record["hunks"] for n, _ in h["removed"]),
            "symbols": None, "symbol_note": None,
        }
        if record["binary"]:
            entry["symbol_note"] = "binary file"
        elif language is None:
            entry["symbol_note"] = "no symbol detection for this file type"
        else:
            old_text, new_text, note, tree_side = side_text(record)
            classified = classify_symbols("python" if language == "python" else "js", old_text, new_text, record["hunks"])
            entry["symbols"] = classified["symbols"]
            entry["symbol_note"] = note
            for symbol in classified["symbols"]:
                # The definition is skipped in the search only where its lines are known in the searched tree.
                if tree_side == "new":
                    own_file, own_lines = path, symbol["new_lines"]
                elif tree_side == "old":
                    own_file, own_lines = record["old_path"] or path, symbol["old_lines"]
                else:
                    own_file, own_lines = path, None
                targets.append({"key": f"{path}::{symbol['name']}", "name": symbol["name"], "file": own_file,
                                "lines": own_lines, "status": symbol["status"]})
        files.append(entry)
    references: dict = {}
    skipped: list[dict] = []
    if root is not None and targets:
        chosen, skipped = tree_files(root, search_files)
        if read is not None:
            read += [root / relative for relative in chosen]
        references, unreadable = find_references(root, chosen, targets, limit)
        skipped += unreadable
    elif targets:
        not_read.append({"item": "references", "reason": "no tree to search (give --root with a diff file)"})
    return {
        "format": FORMAT, "format_version": 1, "toolkit_version": common.TOOLKIT_VERSION,
        "source": source,
        "summary": {"files": len(files), "hunks": sum(len(f["hunks"]) for f in files),
                    "added_lines": sum(len(f["added_lines"]) for f in files),
                    "removed_lines": sum(len(f["removed_lines"]) for f in files),
                    "symbols": {status: sum(1 for f in files for s in f["symbols"] or [] if s["status"] == status)
                                for status in ("added", "changed", "removed")}},
        "files": files,
        "references": {k: references[k] for k in sorted(references)},
        "reference_search_skipped": sorted(skipped, key=lambda s: s["file"]),
        "not_read": not_read,
        "limits": LIMITS,
    }


def from_git(repo: Path, base: str | None, staged: bool, merge_base: str | None, untracked: bool, limit: int,
             read: list[Path] | None = None) -> dict:
    """The change of a Git working tree. Every working-tree file it reads is added to `read`, when given."""
    read = [] if read is None else read
    if not repo.is_dir():
        raise InventoryError(f"not a folder: {repo}")
    top = Path(git(repo, "rev-parse", "--show-toplevel").strip())
    head = git(top, "rev-parse", "--verify", "--quiet", "HEAD", check=False).strip() or None
    if merge_base:
        if head is None:
            raise InventoryError("the repository has no commit, so there is no merge base")
        base_ref = git(top, "merge-base", merge_base, "HEAD").strip()
    else:
        base_ref = base or ("HEAD" if head else None)
    if base_ref is None:
        raise InventoryError("the repository has no commit to compare with; commit once or pass a diff file")
    base_commit = git(top, "rev-parse", "--verify", f"{base_ref}^{{commit}}").strip()
    # --ignore-submodules=dirty: a submodule is compared by the commit the superproject records, so Git does not run
    # a status inside it, where the submodule's own configuration could name a filter program.
    common_args = ["--no-ext-diff", "--no-textconv", "--no-color", "--no-relative", "--ignore-submodules=dirty", "-M"]
    if staged:
        common_args.append("--cached")
    records = parse_unified_diff(git(top, "diff", *common_args, "--src-prefix=a/", "--dst-prefix=b/", "-U0", base_commit, "--"))
    # --name-status is the authoritative list of changed paths; it also covers entries the patch text
    # cannot name unambiguously (for example an empty new file whose name contains a space).
    fields = git(top, "diff", *common_args, "--name-status", "-z", base_commit, "--").split("\0")
    named, index = [], 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        if status[0] in "RC":
            named.append((status[0], fields[index + 1], fields[index + 2]))
            index += 3
        else:
            named.append((status[0], fields[index + 1], fields[index + 1]))
            index += 2
    known = {(r["new_path"] or r["old_path"]) for r in records}
    for status, old_path, new_path in named:
        path = None if status == "D" else new_path
        if (path or old_path) not in known:
            records.append({"old_path": None if status == "A" else old_path, "new_path": path, "status": status,
                            "binary": False, "hunks": []})
        else:
            for record in records:
                if (record["new_path"] or record["old_path"]) == (path or old_path):
                    record["status"] = status
    not_read: list[dict] = []
    if untracked and not staged:
        for relative in sorted(filter(None, git(top, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))):
            path = top / relative
            data = path.read_bytes() if path.is_file() else b""
            read.append(path)
            record = {"old_path": None, "new_path": relative, "status": "A", "binary": not is_text(data),
                      "untracked": True, "hunks": []}
            if not record["binary"] and data:
                lines = data.decode("utf-8").splitlines()
                record["hunks"] = [{"old_start": 0, "old_lines": 0, "new_start": 1, "new_lines": len(lines),
                                    "header": "", "added": [[i, l] for i, l in enumerate(lines, 1)], "removed": []}]
            records.append(record)

    def side_text(record: dict) -> tuple[str | None, str | None, str, str | None]:
        old = git_show(top, f"{base_commit}:{record['old_path']}") if record["old_path"] else None
        if record["new_path"] is None:
            new = None
        elif staged:
            new = git_show(top, f":{record['new_path']}")
        else:
            path = top / record["new_path"]
            new = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
            read.append(path)
        return old, new, ("old side from " + base_commit[:12] + ", new side from " + ("the index" if staged else "the working tree")), "new"

    listed = None
    if staged:
        search_note = "working-tree files listed in the index"
        listed = [p for p in git(top, "ls-files", "-z").split("\0") if p]
    else:
        search_note = "tracked and untracked (not ignored) working-tree files"
        listed = [p for p in git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if p]
    source = {"mode": "git", "repository": str(top), "base": base_ref if not merge_base else f"merge-base({merge_base}, HEAD)",
              "base_commit": base_commit, "compared": "index" if staged else "working tree",
              "untracked_included": bool(untracked and not staged), "reference_search": search_note}
    return finish(records, top, listed, side_text, limit, source, not_read, read)


def matches_side(text: str, pairs: list[list]) -> bool:
    lines = text.splitlines()
    return bool(pairs) and all(0 < n <= len(lines) and lines[n - 1] == content for n, content in pairs)


def from_diff(diff_file: Path, root: Path | None, limit: int, read: list[Path] | None = None) -> dict:
    """The change of a diff file. The diff and every file under `root` it reads are added to `read`, when given."""
    read = [] if read is None else read
    read.append(diff_file)
    try:
        data = diff_file.read_bytes()
    except OSError as exc:
        raise InventoryError(f"cannot read {diff_file}: {exc}") from None
    if root is not None and not root.is_dir():
        raise InventoryError(f"not a folder: {root}")
    records = parse_unified_diff(data.decode("utf-8", errors="replace"))

    def side_text(record: dict) -> tuple[str | None, str | None, str, str | None]:
        if root is None:
            return None, None, "no tree given; symbols from diff lines and hunk headers only", None
        added = [p for h in record["hunks"] for p in h["added"]]
        removed = [p for h in record["hunks"] for p in h["removed"]]
        for name, pairs, side in ((record["new_path"], added, "new"), (record["old_path"], removed, "old")):
            path = root / name if name else None
            if path and path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                read.append(path)
                if matches_side(text, pairs):
                    return (None, text, "the file under --root matches the new side", "new") if side == "new" else \
                           (text, None, "the file under --root matches the old side", "old")
        return None, None, "no file under --root matches a side of the diff; symbols from diff lines and hunk headers only", None

    source = {"mode": "diff", "diff_file": str(diff_file.resolve()), "diff_sha256": common.sha256_bytes(data),
              "root": str(root.resolve()) if root else None,
              "reference_search": "files under --root, except the diff file" if root else None}
    listed = None
    if root is not None:
        # The diff file itself repeats every changed name; keep it out of the reference search.
        listed, _ = tree_files(root.resolve(), None)
        if diff_file.resolve().is_relative_to(root.resolve()):
            own = diff_file.resolve().relative_to(root.resolve()).as_posix()
            listed = [p for p in listed if p != own]
    return finish(records, root.resolve() if root else None, listed, side_text, limit, source, [], read)


def from_files(root: Path, paths: list[str], names: list[str], limit: int, read: list[Path] | None = None) -> dict:
    """Top-level symbols of the given files and textual references to them; no diff involved. Every file
    it reads is added to `read`, when given."""
    read = [] if read is None else read
    if not root.is_dir():
        raise InventoryError(f"not a folder: {root}")
    root = root.resolve()
    files, targets, not_read = [], [], []
    for name in paths:
        path = (root / name).resolve()
        relative = path.relative_to(root).as_posix() if path.is_relative_to(root) else None
        if relative is None or not path.is_file():
            raise InventoryError(f"--file {name} is not a file under {root}")
        language = language_of(relative)
        read.append(path)
        entry = {"path": relative, "language": language, "symbols": None, "symbol_note": None}
        if language is None:
            entry["symbol_note"] = "no symbol detection for this file type"
            not_read.append({"item": relative, "reason": entry["symbol_note"]})
        else:
            symbols, parser = symbols_of(path.read_text(encoding="utf-8", errors="replace"),
                                         "python" if language == "python" else "js")
            entry["symbol_note"] = f"parsed with {parser}"
            entry["symbols"] = [{"name": s["name"], "kind": s["kind"], "lines": [s["start"], s["end"]],
                                 "exported": s["exported"]} for s in sorted(symbols, key=lambda s: (s["start"], s["name"]))]
            for symbol in entry["symbols"]:
                if not names or symbol["name"] in names:
                    targets.append({"key": f"{relative}::{symbol['name']}", "name": symbol["name"], "file": relative,
                                    "lines": symbol["lines"], "status": "existing"})
        files.append(entry)
    missing = sorted(set(names) - {t["name"] for t in targets})
    for name in missing:
        not_read.append({"item": name, "reason": "--symbol names no top-level symbol of the given files"})
    chosen, skipped = tree_files(root, None)
    if targets:
        read += [root / relative for relative in chosen]
    references, unreadable = find_references(root, chosen, targets, limit) if targets else ({}, [])
    return {"format": FORMAT, "format_version": 1, "toolkit_version": common.TOOLKIT_VERSION,
            "source": {"mode": "refs", "root": str(root), "files": sorted(paths), "symbols": sorted(names),
                       "reference_search": "files under ROOT"},
            "summary": {"files": len(files), "symbols": sum(len(f["symbols"] or []) for f in files),
                        "searched_symbols": len(targets)},
            "files": files, "references": {k: references[k] for k in sorted(references)},
            "reference_search_skipped": sorted(skipped + unreadable, key=lambda s: s["file"]),
            "not_read": not_read, "limits": LIMITS}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    g = sub.add_parser("git", help="read the change from a Git working tree (read-only)")
    g.add_argument("repo", type=Path)
    which = g.add_mutually_exclusive_group()
    which.add_argument("--base", help="compare the working tree with this ref (default HEAD)")
    which.add_argument("--staged", action="store_true", help="compare the index with HEAD")
    which.add_argument("--merge-base", help="compare the working tree with the merge base of this ref and HEAD")
    g.add_argument("--no-untracked", action="store_true", help="leave untracked files out")
    d = sub.add_parser("diff", help="read a unified diff file")
    d.add_argument("diff_file", type=Path)
    d.add_argument("--root", type=Path, help="the tree the diff belongs to, for symbol ranges and references")
    r = sub.add_parser("refs", help="symbols of files and textual references to them, without a diff")
    r.add_argument("root", type=Path)
    r.add_argument("--file", action="append", required=True, help="file under ROOT whose symbols to list")
    r.add_argument("--symbol", action="append", default=[], help="search references only for these names")
    for p in (g, d, r):
        p.add_argument("--output", type=Path)
        p.add_argument("--max-references", type=int, default=200, help="per symbol (default 200)")
        p.add_argument("--json", action="store_true", help="print the JSON even when --output is given")
    args = parser.parse_args(argv)
    if args.max_references < 1:
        common.fail_usage("--max-references must be at least 1")
    read: list[Path] = []
    try:
        if args.mode == "git":
            result = from_git(args.repo, args.base, args.staged, args.merge_base, not args.no_untracked,
                              args.max_references, read)
        elif args.mode == "diff":
            result = from_diff(args.diff_file, args.root, args.max_references, read)
        else:
            result = from_files(args.root, args.file, args.symbol, args.max_references, read)
    except InventoryError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return common.EXIT_UNAVAILABLE
    if args.output:
        # The inventory must never replace the diff or a file of the tree it read; a new file is fine.
        common.guard_output(args.output, read, "--output")
        common.write_json(args.output, result)
    if args.json or not args.output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        s = result["summary"]
        if args.mode == "refs":
            print(f"{s['files']} files, {s['symbols']} symbols, references for {s['searched_symbols']} -> {args.output}")
        else:
            print(f"{s['files']} files, {s['hunks']} hunks, symbols {s['symbols']} -> {args.output}")
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
