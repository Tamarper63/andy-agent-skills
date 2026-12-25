#!/usr/bin/env python3
"""Read declared and resolved dependency versions from a project's manifests and lock files.

Single source: tools/detect_versions.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.11 or later reads TOML files (pyproject.toml, poetry.lock, uv.lock,
Cargo.lock); before Python 3.11 they are reported as not read.

Usage:
    python3 detect_versions.py PROJECT_DIR [--output VERSIONS.json] [--package NAME ...] [--json]

Reads, when present at PROJECT_DIR (not below it; pass a sub-project folder to read its files):
  npm      package.json (declared, engines), package-lock.json (resolved, lockfileVersion 2 or 3)
  Python   pyproject.toml ([project] dependencies, requires-python, Poetry), requirements*.txt (pins),
           poetry.lock, uv.lock
  Go       go.mod (go and toolchain directives, require, replace, exclude)
  Rust     Cargo.lock
  Ruby     Gemfile.lock
  Runtime  .nvmrc, .node-version, .python-version, .tool-versions

Each record names the file and line it came from, so a report can cite it. A declared range is not a
resolved version: the two are separate fields, and a record without a resolved version means the
installed version is not established by these files. Files that exist but could not be parsed are
listed under `not_read` with the reason. --package keeps only the named packages (case-insensitive).
Exit status: 0 when the folder was read (even with nothing found), 2 usage, 3 the folder is missing.

Record fields: ecosystem, package, declared, resolved, file (relative to PROJECT_DIR), line. Optional
fields, present only when they apply:
  workspace  npm: the folder, relative to the lock file's folder, whose dependency the lock entry
             resolves (an entry `packages/a/node_modules/x` belongs to `packages/a`). Absent for the
             lock's root project.
  condition  requirements*.txt: the PEP 508 environment marker of the line. The pin then holds only
             where the marker is true, so `resolved` is null; the pin stays in `declared`.
  replace    go.mod: the replace directive applied to this requirement, as
             {"path", "version", "line"}; version is null for a local directory.
  note       why `resolved` is null or what qualifies a value (go.mod exclude, local replace, toolchain).

Source rules:
  npm      Without package-lock.json in PROJECT_DIR (an npm workspace), the nearest package-lock.json
           in a parent folder is read when its `packages` object lists PROJECT_DIR; `file` is then a
           relative path such as ../../package-lock.json. A workspace's dependency resolves to its own
           `<workspace>/node_modules/<name>` entry, else to the nearest one in a parent folder
           (`node_modules/<name>` at the lock's root), as Node.js looks up node_modules folders.
  Python   A requirements*.txt line is resolved only by one exact `==` version (not a `==X.*` prefix
           match) or an `===` arbitrary-equality string (PEP 440), and only without an environment
           marker. That is the version pip installs from the file, not proof of an environment.
  Go       Only require lines are dependencies. A require line states a minimum version (Go Modules
           Reference, require directive); minimal version selection can select a higher one, so
           `resolved` from go.mod assumes a tidy go.mod and is not the build list (`go list -m all`).
           A replace by a module version makes that version `resolved`; a replace by a local directory
           leaves `resolved` null. A require whose version an exclude directive names is ignored by
           Go 1.16 and later, so `resolved` is null. The toolchain directive is reported as a runtime
           record for `go` with a note: it is a suggested toolchain, not the minimum version.
"""

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

try:
    import tomllib
except ModuleNotFoundError:  # before Python 3.11
    tomllib = None

FORMAT = "andy-agent-skills/dependency-versions"
TOML_NEEDS = "Python 3.11 or later is needed to read TOML"


def record(records, ecosystem, package, file, *, declared=None, resolved=None, line=None, **optional):
    """Append one record; optional fields are added only when they have a value."""
    entry = {"ecosystem": ecosystem, "package": package, "declared": declared, "resolved": resolved,
             "file": file, "line": line}
    entry.update({key: value for key, value in optional.items() if value is not None})
    records.append(entry)


def read_text(path: Path, label: str, not_read: list) -> str | None:
    """The file's UTF-8 text, or None after listing it under not_read."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        not_read.append({"file": label, "reason": str(exc)})
        return None


# --- JSON: the line of each object key --------------------------------------------------------------

_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)
_JSON_SPACE = re.compile(r"[ \t\r\n]*")
_JSON_SCALAR = re.compile(r"[^,\]}\s]*")


def json_key_lines(text: str) -> dict:
    """Map the path of every object key, as a tuple of keys and array indexes, to its 1-based line.

    Expects text that json.loads accepted. A later duplicate key wins, as in json.loads. Returns {}
    if the text cannot be scanned, so callers report no line rather than a wrong one."""
    newlines = [m.start() for m in re.finditer("\n", text)]
    found: dict = {}

    def skip(i: int) -> int:
        return _JSON_SPACE.match(text, i).end()

    def value(i: int, path: tuple) -> int:
        i = skip(i)
        char = text[i]
        if char == "{":
            i = skip(i + 1)
            if text[i] == "}":
                return i + 1
            while True:
                end = _JSON_STRING.match(text, i).end()
                key = json.loads(text[i:end])
                found[path + (key,)] = bisect.bisect_left(newlines, i) + 1
                i = skip(value(skip(end) + 1, path + (key,)))  # skip(end) is the colon
                if text[i] != ",":
                    return i + 1
                i = skip(i + 1)
        if char == "[":
            i = skip(i + 1)
            if text[i] == "]":
                return i + 1
            index = 0
            while True:
                i = skip(value(i, path + (index,)))
                index += 1
                if text[i] != ",":
                    return i + 1
                i += 1
        if char == '"':
            return _JSON_STRING.match(text, i).end()
        return _JSON_SCALAR.match(text, i).end()

    try:
        value(0, ())
    except (IndexError, AttributeError, ValueError, RecursionError):
        return {}
    return found


# --- TOML: tables, keys and [[package]] stanzas, located by line -------------------------------------

_TOML_KEY_PART = r'(?:[A-Za-z0-9_-]+|"(?:[^"\\]|\\.)*"|\'[^\']*\')'
_TOML_DOTTED = re.compile(rf"\s*{_TOML_KEY_PART}(?:\s*\.\s*{_TOML_KEY_PART})*\s*")
_TOML_PART = re.compile(r'[A-Za-z0-9_-]+|"((?:[^"\\]|\\.)*)"|\'([^\']*)\'')
_TOML_HEADER = re.compile(r"^\s*(\[\[?)(.*?)(\]\]?)\s*(?:#.*)?$")
_TOML_STANZA_KEY = re.compile(r'^\s*(name|version)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|\'([^\']*)\')')


def toml_header(line: str):
    """(table key tuple, is an array-of-tables header) for a table header line, else None."""
    match = _TOML_HEADER.match(line)
    if not match or len(match.group(1)) != len(match.group(3)) or not _TOML_DOTTED.fullmatch(match.group(2)):
        return None
    parts = []
    for part in _TOML_PART.finditer(match.group(2)):
        parts.append(part.group(1) if part.group(1) is not None else
                     part.group(2) if part.group(2) is not None else part.group(0))
    return tuple(parts), len(match.group(1)) == 2


def toml_regions(lines: list) -> list:
    """[(table, is_array, first body index, end index)] for the root table and each header, in order.
    A region ends at the next header, so a [[package]] region holds only the stanza's own keys."""
    regions, table, array, start = [], (), False, 0
    for index, line in enumerate(lines):
        header = toml_header(line)
        if header is not None:
            regions.append((table, array, start, index))
            (table, array), start = header, index + 1
    regions.append((table, array, start, len(lines)))
    return regions


def toml_key_line(lines: list, regions: list, table: tuple, key: str, needle: str | None = None) -> int | None:
    """Line of `key = ...` directly in `table`; with a needle, the first line from that key to the end
    of the table that holds the needle as a quoted string (or, failing that, as text)."""
    escaped = re.escape(key)
    pattern = re.compile(rf"""^\s*(?:{escaped}|"{escaped}"|'{escaped}')\s*[=.]""")
    for name, _array, start, end in regions:
        if name != table:
            continue
        for index in range(start, end):
            if not pattern.match(lines[index]):
                continue
            if needle is None:
                return index + 1
            for candidates in ((f'"{needle}"', f"'{needle}'"), (needle,)):
                for at in range(index, end):
                    if any(c in lines[at] for c in candidates):
                        return at + 1
            return None
    return None


def toml_header_line(regions: list, table: tuple) -> int | None:
    for name, _array, start, _end in regions:
        if name == table and start > 0:
            return start  # the header is the line before the body: 1-based, that is `start`
    return None


def toml_package_lines(lines: list, regions: list, packages: list) -> list:
    """For each parsed [[package]] entry, the line of its own stanza's `name =` key, matched by name and
    version, so two versions of one package get their own lines. None when no stanza matches."""
    stanzas = []
    for table, array, start, end in regions:
        if table != ("package",) or not array:
            continue
        values: dict = {}
        for index in range(start, end):
            match = _TOML_STANZA_KEY.match(lines[index])
            if match and match.group(1) not in values:
                text = match.group(2) if match.group(2) is not None else match.group(3)
                values[match.group(1)] = (text, index + 1)
        if "name" in values:
            stanzas.append([values["name"][0], values.get("version", (None,))[0], values["name"][1]])
    result = []
    for package in packages:
        wanted = (package.get("name"), package.get("version"))
        line = None
        for stanza in stanzas:
            if stanza[2] is not None and (stanza[0], stanza[1]) == wanted:
                line, stanza[2] = stanza[2], None  # each stanza is used once
                break
        result.append(line)
    return result


# --- npm ----------------------------------------------------------------------------------------------

def split_lock_key(key: str):
    """(folder, name) for a lock key `[folder/]node_modules/<name>` whose folder is not itself inside a
    node_modules folder (that would be a nested dependency); (None, None) otherwise."""
    folder, sep, name = key.rpartition("node_modules/")
    if not sep or (folder and not folder.endswith("/")):
        return None, None
    folder = folder.rstrip("/")
    if "node_modules" in folder.split("/") or not re.fullmatch(r"(?:@[^/]+/)?[^/@][^/]*", name):
        return None, None
    return folder, name


def ancestor_lock(root: Path) -> Path | None:
    for parent in root.resolve().parents:
        candidate = parent / "package-lock.json"
        if candidate.is_file():
            return candidate
    return None


def npm(root: Path, records: list, not_read: list) -> None:
    declared_names: list = []
    manifest = root / "package.json"
    if manifest.is_file():
        text = read_text(manifest, "package.json", not_read)
        data: dict = {}
        if text is not None:
            try:
                data = json.loads(text)
            except ValueError as exc:
                not_read.append({"file": "package.json", "reason": str(exc)})
        if not isinstance(data, dict):
            not_read.append({"file": "package.json", "reason": "the top level is not a JSON object"})
            data = {}
        lines = json_key_lines(text) if data else {}
        for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name, spec in (data.get(section) or {}).items():
                record(records, "npm", name, "package.json", declared=spec, line=lines.get((section, name)))
                declared_names.append(name)
        for name, spec in (data.get("engines") or {}).items():
            record(records, "runtime", name, "package.json", declared=spec, line=lines.get(("engines", name)))
    lock = root / "package-lock.json"
    label, workspace = "package-lock.json", None
    if not lock.is_file():
        if not manifest.is_file():
            return
        lock = ancestor_lock(root)
        if lock is None:
            return
        label = Path(os.path.relpath(lock, root.resolve())).as_posix()
        workspace = root.resolve().relative_to(lock.parent.resolve()).as_posix()
    text = read_text(lock, label, not_read)
    if text is None:
        return
    try:
        data = json.loads(text)
    except ValueError as exc:
        not_read.append({"file": label, "reason": str(exc)})
        return
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        version = data.get("lockfileVersion") if isinstance(data, dict) else None
        not_read.append({"file": label, "reason": f"lockfileVersion {version} has no `packages`"})
        return
    if workspace is not None and workspace not in packages:
        not_read.append({"file": label, "reason": f"its `packages` has no `{workspace}` entry, so it does not lock this folder"})
        return
    lines = json_key_lines(text)

    def add(name: str, key: str, owner: str | None) -> None:
        record(records, "npm", name, label, resolved=packages[key].get("version"),
               line=lines.get(("packages", key)), workspace=owner or None)

    if workspace is None:
        for key, info in packages.items():
            folder, name = split_lock_key(key)
            if name is not None and isinstance(info, dict):
                add(name, key, folder)
        return
    local = {}
    for key, info in packages.items():
        folder, name = split_lock_key(key)
        if name is not None and folder == workspace and isinstance(info, dict):
            local[name] = key
    parts = workspace.split("/")
    for name in list(local) + [n for n in dict.fromkeys(declared_names) if n not in local]:
        key = local.get(name)
        for depth in range(len(parts) - 1, -1, -1):
            if key is not None:
                break
            prefix = "/".join(parts[:depth])
            candidate = f"{prefix}/node_modules/{name}" if prefix else f"node_modules/{name}"
            if isinstance(packages.get(candidate), dict):
                key = candidate
        if key is not None:
            add(name, key, workspace)


# --- Python -------------------------------------------------------------------------------------------

def requirement_name(spec: str) -> str:
    return re.split(r"[\s<>=!~;\[(@]", spec.strip(), maxsplit=1)[0]


def requirement_pin(spec: str):
    """(resolved version or None, environment marker or None) for one requirements-file requirement.

    PEP 440: `==V` names one version unless V ends in `.*` (prefix matching); `===V` is arbitrary
    equality, compared as a string; clauses joined by commas must all match. A version is returned
    only when exactly one exact value remains and the line has no environment marker."""
    requirement = re.split(r"\s+--[A-Za-z]|\s*\\$", spec, maxsplit=1)[0]  # per-requirement options
    requirement, _, marker = requirement.partition(";")
    marker = marker.strip() or None
    rest = requirement.strip()[len(requirement_name(requirement)):].strip()
    if rest.startswith("["):
        rest = rest[rest.find("]") + 1:].strip()
    if rest.startswith("@"):
        return None, marker
    if rest.startswith("(") and rest.endswith(")"):
        rest = rest[1:-1]
    exact = set()
    for clause in rest.split(","):
        match = re.fullmatch(r"\s*(===|==)\s*(\S+)\s*", clause)
        if not match:
            continue
        if match.group(1) == "==" and match.group(2).endswith(".*"):
            return None, marker
        exact.add(match.group(2))
    version = next(iter(exact)) if len(exact) == 1 else None
    return (None if marker else version), marker


def python(root: Path, records: list, not_read: list) -> None:
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        text = read_text(pyproject, "pyproject.toml", not_read)
        if text is None:
            pass
        elif tomllib is None:
            not_read.append({"file": "pyproject.toml", "reason": TOML_NEEDS})
        else:
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                not_read.append({"file": "pyproject.toml", "reason": str(exc)})
                data = {}
            lines = text.splitlines()
            regions = toml_regions(lines)
            project = data.get("project") or {}
            if project.get("requires-python"):
                record(records, "runtime", "python", "pyproject.toml", declared=project["requires-python"],
                       line=toml_key_line(lines, regions, ("project",), "requires-python"))
            for spec in project.get("dependencies") or []:
                record(records, "pypi", requirement_name(spec), "pyproject.toml", declared=spec,
                       line=toml_key_line(lines, regions, ("project",), "dependencies", spec))
            for group, specs in (data.get("dependency-groups") or {}).items():
                for spec in specs:
                    if isinstance(spec, str):
                        record(records, "pypi", requirement_name(spec), "pyproject.toml", declared=spec,
                               line=toml_key_line(lines, regions, ("dependency-groups",), group, spec))
            table = ("tool", "poetry", "dependencies")
            poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            for name, spec in poetry.items():
                line = toml_key_line(lines, regions, table, name) or toml_header_line(regions, table + (name,))
                record(records, "pypi" if name != "python" else "runtime", name, "pyproject.toml",
                       declared=spec if isinstance(spec, str) else json.dumps(spec), line=line)
    for path in sorted(root.glob("requirements*.txt")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            not_read.append({"file": path.name, "reason": str(exc)})
            continue
        for number, line in enumerate(text.splitlines(), 1):
            spec = line.split("#", 1)[0].strip()
            if not spec or spec.startswith("-"):
                continue
            resolved, condition = requirement_pin(spec)
            record(records, "pypi", requirement_name(spec), path.name, declared=spec, resolved=resolved,
                   line=number, condition=condition)
    for lockname in ("poetry.lock", "uv.lock"):
        lock = root / lockname
        if not lock.is_file():
            continue
        if tomllib is None:
            not_read.append({"file": lockname, "reason": TOML_NEEDS})
            continue
        text = read_text(lock, lockname, not_read)
        if text is None:
            continue
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            not_read.append({"file": lockname, "reason": str(exc)})
            continue
        toml_lock_records(records, "pypi", lockname, text, data.get("package") or [])


def toml_lock_records(records: list, ecosystem: str, file: str, text: str, packages: list) -> None:
    lines = text.splitlines()
    for package, line in zip(packages, toml_package_lines(lines, toml_regions(lines), packages)):
        record(records, ecosystem, package.get("name"), file, resolved=package.get("version"), line=line)


# --- Go -----------------------------------------------------------------------------------------------

_GO_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|`[^`]*`|//.*|=>|[()]|[^\s"`()]+')


def go_tokens(line: str) -> list:
    tokens = []
    for token in _GO_TOKEN.findall(line):
        if token.startswith("//"):
            break
        if token.startswith("`"):
            token = token[1:-1]
        elif token.startswith('"'):
            try:
                token = json.loads(token)
            except ValueError:
                token = token[1:-1]
        tokens.append(token)
    return tokens


def go_directives(text: str) -> list:
    """[(verb, arguments, line)], with factored blocks `verb ( ... )` expanded line by line."""
    directives, block = [], None
    for number, line in enumerate(text.splitlines(), 1):
        tokens = go_tokens(line)
        if not tokens:
            continue
        if block is not None:
            if tokens[0] == ")":
                block = None
            else:
                directives.append((block, tokens, number))
        elif len(tokens) == 2 and tokens[1] == "(":
            block = tokens[0]
        else:
            directives.append((tokens[0], tokens[1:], number))
    return directives


def go(root: Path, records: list, not_read: list) -> None:
    gomod = root / "go.mod"
    if not gomod.is_file():
        return
    text = read_text(gomod, "go.mod", not_read)
    if text is None:
        return
    requires, replaces, excludes = [], {}, {}
    for verb, args, number in go_directives(text):
        if verb == "go" and args:
            record(records, "runtime", "go", "go.mod", declared=args[0], line=number)
        elif verb == "toolchain" and args:
            record(records, "runtime", "go", "go.mod", declared=args[0], line=number,
                   note="toolchain directive: a suggested toolchain, used only when the default toolchain is older; the go directive is the minimum version")
        elif verb == "require" and len(args) >= 2:
            requires.append((args[0], args[1], number))
        elif verb == "exclude" and len(args) >= 2:
            excludes[(args[0], args[1])] = number
        elif verb == "replace" and "=>" in args:
            arrow = args.index("=>")
            left, right = args[:arrow], args[arrow + 1:]
            if left and right:
                replaces[(left[0], left[1] if len(left) > 1 else None)] = {
                    "path": right[0], "version": right[1] if len(right) > 1 else None, "line": number}
    for path, version, number in requires:
        resolved, note, replace = version, None, None
        if (path, version) in excludes:
            resolved = None
            note = f"excluded at go.mod:{excludes[(path, version)]}; Go 1.16 and later ignore this requirement"
        else:
            replace = replaces.get((path, version)) or replaces.get((path, None))
            if replace is not None:
                resolved = replace["version"]
                if resolved is None:
                    note = "replaced by a local directory; go.mod does not establish its version"
        record(records, "go", path, "go.mod", declared=version, resolved=resolved, line=number,
               replace=replace, note=note)


# --- Other files ---------------------------------------------------------------------------------------

def simple_files(root: Path, records: list, not_read: list) -> None:
    go(root, records, not_read)
    cargo = root / "Cargo.lock"
    if cargo.is_file():
        if tomllib is None:
            not_read.append({"file": "Cargo.lock", "reason": TOML_NEEDS})
        else:
            text = read_text(cargo, "Cargo.lock", not_read)
            if text is not None:
                try:
                    packages = tomllib.loads(text).get("package") or []
                except tomllib.TOMLDecodeError as exc:
                    not_read.append({"file": "Cargo.lock", "reason": str(exc)})
                else:
                    toml_lock_records(records, "cargo", "Cargo.lock", text, packages)
    gemlock = root / "Gemfile.lock"
    if gemlock.is_file():
        text = read_text(gemlock, "Gemfile.lock", not_read)
        for number, line in enumerate((text or "").splitlines(), 1):
            if m := re.match(r"^    ([A-Za-z0-9_.\-]+) \(([^)]+)\)$", line):
                record(records, "rubygems", m.group(1), "Gemfile.lock", resolved=m.group(2), line=number)
    for name, runtime in ((".nvmrc", "node"), (".node-version", "node"), (".python-version", "python")):
        path = root / name
        if path.is_file():
            value = (read_text(path, name, not_read) or "").strip().splitlines()
            if value:
                record(records, "runtime", runtime, name, declared=value[0].strip(), line=1)
    tools = root / ".tool-versions"
    if tools.is_file():
        for number, line in enumerate((read_text(tools, ".tool-versions", not_read) or "").splitlines(), 1):
            parts = line.split("#", 1)[0].split()
            if len(parts) >= 2:
                record(records, "runtime", parts[0], ".tool-versions", declared=parts[1], line=number)


def detect(root: Path, only: list[str]) -> dict:
    records: list[dict] = []
    not_read: list[dict] = []
    npm(root, records, not_read)
    python(root, records, not_read)
    simple_files(root, records, not_read)
    if only:
        wanted = {name.lower() for name in only}
        records = [r for r in records if str(r["package"]).lower() in wanted]
    return {"format": FORMAT, "format_version": 1, "toolkit_version": common.TOOLKIT_VERSION,
            "project": str(root.resolve()), "records": records, "not_read": not_read}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("project", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--package", action="append", default=[])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project.is_dir():
        print(f"not a folder: {args.project}", file=sys.stderr)
        return common.EXIT_UNAVAILABLE
    if args.output:
        # The manifests and locks this tool reads sit directly in the project folder (and a
        # package-lock.json may sit in a parent folder): never write the output over one of them.
        root = args.project.resolve()
        protected = [p for p in root.iterdir() if p.is_file()]
        protected += [d / "package-lock.json" for d in root.parents if (d / "package-lock.json").is_file()]
        common.guard_output(args.output, protected, "--output")
    result = detect(args.project, args.package)
    if args.output:
        common.write_json(args.output, result)
    if args.json or not args.output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{len(result['records'])} version records, {len(result['not_read'])} files not read -> {args.output}")
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
