#!/usr/bin/env python3
"""List the third-party packages a project pins, and optionally look them up in the OSV database.

Part of the reviewing-code-security skill. Standard library only; Python 3.9 or later.
Uses scan_common.py from the same folder.

Usage:
    python3 list_dependencies.py ROOT [--exclude GLOB ...] [--output DEPS.json]
                                 [--osv [--osv-timeout SECONDS] [--osv-endpoint URL]]

Parses, anywhere under ROOT outside third-party and build folders:
  requirements*.txt   PyPI, `name==version` lines (other lines are listed as unpinned, version null)
  Pipfile.lock        PyPI, the default and develop sections
  poetry.lock         PyPI, every [[package]]
  package-lock.json   npm, lockfileVersion 2 and 3 (`packages`); version 1 files are listed as not parsed
  yarn.lock           npm, Yarn 1 format; Yarn 2+ (berry) files are listed as not parsed
  go.sum              Go, module versions (the `/go.mod` lines are not separate packages)

Each package: ecosystem, name, version, file, line, and a status.

--osv  Off by default. Sends the name, ecosystem and version of every pinned package to
       https://api.osv.dev/v1/querybatch (the OSV API) and records the ids of the vulnerability records
       returned. This discloses the project's dependency list to an external service: use it only when the
       user allows it. Without --osv every package has status `not-queried`.

Status values: `not-queried` (no --osv, or no exact version), `osv-records` (OSV returned at least one
record id), `no-osv-record` (OSV returned none for this version), `UNAVAILABLE` (the query failed: a network
error, a timeout, an HTTP error or an unexpected response). A failed query never reads as an empty result.

What this shows: which versions are pinned, and which record ids OSV returned on the day of the query. It
does not show that a vulnerable function is reachable, and a package without a record is not shown to be
free of vulnerabilities (records can be missing, late, or filed under another name).
Exit status: 0 list written (also when OSV was unavailable; see the statuses), 2 usage, 3 an input could not be read.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_common  # noqa: E402  (same folder; not a package)

FORMAT = "andy-agent-skills/dependency-list"
OSV_ENDPOINT = "https://api.osv.dev/v1/querybatch"
OSV_BATCH = 1000  # the OSV API's maximum number of queries per batch
STATUSES = ("not-queried", "osv-records", "no-osv-record", "UNAVAILABLE")
LIMITS = [
    "Only lock files and pinned requirement lines are read; versions resolved at install time from ranges "
    "(package.json, pyproject.toml, setup.py, go.mod without go.sum) are not listed.",
    "OSV results are record ids as returned on the day of the query; severity, affected functions and fixed "
    "versions must be read from each record. A package with no record is not shown to be free of vulnerabilities.",
    "Package names are sent as written in the lock file; OSV may file a package under another name.",
    "Other ecosystems (Maven, Gradle, NuGet, Cargo, Composer, RubyGems) are not parsed.",
]
REQUIREMENT = re.compile(r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?P<op>===|==|~=|>=|<=|!=|>|<)?\s*(?P<version>[^\s;#,]+)?")


def line_of(lines: list[str], needle: str, start: int = 0) -> int | None:
    for index in range(start, len(lines)):
        if needle in lines[index]:
            return index + 1
    return None


def package(ecosystem: str, name: str, version: str | None, file: str, line: int | None, **extra) -> dict:
    entry = {"ecosystem": ecosystem, "name": name, "version": version, "file": file, "line": line,
             "status": "not-queried", "vulns": []}
    entry.update(extra)
    return entry


def parse_requirements(text: str, file: str) -> tuple[list[dict], list[str]]:
    packages = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "-", "git+", "http:", "https:", "file:", ".")):
            continue
        match = REQUIREMENT.match(line)
        if not match:
            continue
        if match.group("op") in ("==", "===") and match.group("version") and "*" not in match.group("version"):
            packages.append(package("PyPI", match.group("name"), match.group("version"), file, number))
        else:
            packages.append(package("PyPI", match.group("name"), None, file, number, note="not pinned to one version"))
    return packages, []


def parse_pipfile_lock(text: str, file: str) -> tuple[list[dict], list[str]]:
    data = json.loads(text)
    lines = text.splitlines()
    packages = []
    for section in ("default", "develop"):
        for name, spec in sorted((data.get(section) or {}).items()):
            version = spec.get("version", "") if isinstance(spec, dict) else ""
            line = line_of(lines, f'"{name}"')
            if version.startswith("=="):
                packages.append(package("PyPI", name, version[2:], file, line, section=section))
            else:
                packages.append(package("PyPI", name, None, file, line, section=section, note="no pinned version"))
    return packages, []


def parse_poetry_lock(text: str, file: str) -> tuple[list[dict], list[str]]:
    packages = []
    block: dict | None = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("["):
            if block and block.get("name") and block.get("version"):
                packages.append(package("PyPI", block["name"], block["version"], file, block["line"]))
            block = {"line": number} if stripped == "[[package]]" else None
            continue
        if block is not None:
            match = re.match(r'^(name|version)\s*=\s*"([^"]+)"', stripped)
            if match and match.group(1) not in block:
                block[match.group(1)] = match.group(2)
    if block and block.get("name") and block.get("version"):
        packages.append(package("PyPI", block["name"], block["version"], file, block["line"]))
    return packages, []


def parse_package_lock(text: str, file: str) -> tuple[list[dict], list[str]]:
    data = json.loads(text)
    if "packages" not in data:
        return [], [f"{file}: lockfileVersion {data.get('lockfileVersion')} without `packages` is not parsed"]
    lines = text.splitlines()
    packages = []
    for key, spec in sorted(data["packages"].items()):
        if not key or not isinstance(spec, dict) or spec.get("link"):
            continue
        name = spec.get("name") or key.rsplit("node_modules/", 1)[-1]
        version = spec.get("version")
        if not version:
            continue
        packages.append(package("npm", name, version, file, line_of(lines, f'"{key}"'),
                                **({"dev": True} if spec.get("dev") else {})))
    return packages, []


def yarn_name(spec: str) -> str:
    spec = spec.strip().strip('"')
    at = spec.rfind("@")
    return spec[:at] if at > 0 else spec


def parse_yarn_lock(text: str, file: str) -> tuple[list[dict], list[str]]:
    if re.search(r"^__metadata:", text, re.M):
        return [], [f"{file}: Yarn 2+ (berry) lock files are not parsed"]
    packages = []
    current: tuple[list[str], int] | None = None
    for number, line in enumerate(text.splitlines(), 1):
        if line and not line.startswith((" ", "#")) and line.rstrip().endswith(":"):
            specs = [s for s in line.rstrip()[:-1].split(",") if s.strip()]
            current = ([yarn_name(s) for s in specs], number)
            continue
        match = re.match(r'^\s+version\s+"?([^"\s]+)"?', line)
        if match and current:
            for name in sorted(set(current[0])):
                packages.append(package("npm", name, match.group(1), file, current[1]))
            current = None
    return packages, []


def parse_go_sum(text: str, file: str) -> tuple[list[dict], list[str]]:
    packages, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if len(parts) < 2 or parts[1].endswith("/go.mod"):
            continue
        key = (parts[0], parts[1])
        if key not in seen:
            seen.add(key)
            packages.append(package("Go", parts[0], parts[1], file, number))
    return packages, []


PARSERS = [
    ("requirements*.txt", parse_requirements),
    ("Pipfile.lock", parse_pipfile_lock),
    ("poetry.lock", parse_poetry_lock),
    ("package-lock.json", parse_package_lock),
    ("yarn.lock", parse_yarn_lock),
    ("go.sum", parse_go_sum),
]


def parser_for(name: str):
    return next((parse for pattern, parse in PARSERS if fnmatch.fnmatch(name, pattern)), None)


def query_osv(packages: list[dict], endpoint: str, timeout: float) -> dict:
    """Attach OSV record ids to the pinned packages. Returns the run record; never raises on network failure."""
    pinned = [p for p in packages if p["version"]]
    run = {"queried": True, "endpoint": endpoint, "packages_sent": len(pinned), "status": "ok", "error": None}
    for start in range(0, len(pinned), OSV_BATCH):
        batch = pinned[start:start + OSV_BATCH]
        body = json.dumps({"queries": [{"package": {"name": p["name"], "ecosystem": p["ecosystem"]},
                                        "version": p["version"]} for p in batch]}).encode("utf-8")
        request = urllib.request.Request(endpoint, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https endpoint)
                payload = json.loads(response.read().decode("utf-8"))
            results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(results, list) or len(results) != len(batch):
                raise ValueError("the response does not have one result per query")
        except (urllib.error.URLError, socket.timeout, TimeoutError, ValueError, OSError) as exc:
            reason = getattr(exc, "reason", None) or exc
            for item in batch:
                item["status"] = "UNAVAILABLE"
                item["vulns"] = []
            run["status"] = "UNAVAILABLE"
            run["error"] = f"{type(exc).__name__}: {reason}"
            continue
        for item, result in zip(batch, results):
            vulns = (result or {}).get("vulns") or []
            item["vulns"] = sorted(v["id"] for v in vulns if isinstance(v, dict) and v.get("id"))
            item["status"] = "osv-records" if item["vulns"] else "no-osv-record"
            if (result or {}).get("next_page_token"):
                item["more_records"] = True
    return run


def scan(root: Path, excludes: list[str], osv: bool, endpoint: str, timeout: float,
         read: list[Path] | None = None) -> dict:
    """The pinned dependencies under root. Every manifest it reads is added to `read`, when given."""
    read = [] if read is None else read
    files, skipped = scan_common.select_files(root, excludes, None)
    packages: list[dict] = []
    parsed, notes = [], []
    for relative, path in files:
        parse = parser_for(path.name)
        if parse is None:
            continue
        read.append(path)
        text, reason = scan_common.read_text(path)
        if text is None:
            notes.append(f"{relative}: {reason}")
            continue
        try:
            found, more = parse(text, relative)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            notes.append(f"{relative}: could not be parsed: {exc}")
            continue
        parsed.append(relative)
        packages += found
        notes += more
    for item in packages:
        item["id"] = f"dep:{item['ecosystem']}:{item['name']}@{item['version'] or 'unpinned'}"
    run = {"queried": False, "endpoint": None, "packages_sent": 0, "status": "not-run", "error": None}
    if osv and packages:
        run = query_osv(packages, endpoint, timeout)
    counts = {status: sum(1 for p in packages if p["status"] == status) for status in STATUSES}
    return {
        "format": FORMAT, "format_version": 1, "root": str(root.resolve()),
        "files_parsed": parsed, "notes": notes,
        "summary": {"packages": len(packages), "pinned": sum(1 for p in packages if p["version"]), **counts},
        "osv": run,
        "packages": packages,
        "skipped": [s for s in skipped if s["reason"] != "minified or source-map file"],
        "limits": LIMITS,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--osv", action="store_true", help="query api.osv.dev (sends package names and versions)")
    parser.add_argument("--osv-timeout", type=float, default=20.0)
    parser.add_argument("--osv-endpoint", default=OSV_ENDPOINT)
    args = parser.parse_args(argv)
    if args.osv and not args.osv_endpoint.startswith("https://"):
        print("usage error: --osv-endpoint must be an https URL", file=sys.stderr)
        return 2
    read: list[Path] = []
    try:
        result = scan(args.root, args.exclude, args.osv, args.osv_endpoint, args.osv_timeout, read)
    except scan_common.ScanError as exc:
        print(f"the scan did not run: {exc}", file=sys.stderr)
        return 3
    problem = scan_common.output_problem(args.output, read)
    if problem:
        print(f"usage error: {problem}", file=sys.stderr)
        return 2
    scan_common.write_output(result, args.output)
    if args.output:
        summary, run = result["summary"], result["osv"]
        print(f"{summary['packages']} packages ({summary['pinned']} pinned) from {len(result['files_parsed'])} files; "
              f"OSV: {run['status']}" + (f" ({run['error']})" if run["error"] else "") + f" -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
