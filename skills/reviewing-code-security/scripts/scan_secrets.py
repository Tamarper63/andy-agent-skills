#!/usr/bin/env python3
"""Find likely hard-coded secrets in a source tree without ever writing a secret value.

Part of the reviewing-code-security skill. Standard library only; Python 3.9 or later.
Uses scan_common.py from the same folder.

Usage:
    python3 scan_secrets.py ROOT [--changes CHANGE.json] [--exclude GLOB ...] [--output SECRETS.json]

Scans every text file under ROOT (or only the files of a change inventory) for:
  known key formats    AWS access key ids and secret keys, GitHub, GitLab, Slack and Stripe tokens, Google API
                       keys, JSON Web Tokens, private key blocks (the first line of the key body is the value)
  credentials in URLs  scheme://user:password@host
  assignments          a name such as password, secret, token, api_key or private_key assigned a literal value,
                       in code (quoted) and in configuration files (quoted or not)
  high entropy         long random-looking values assigned in configuration files (not lock files)

Output (format andy-agent-skills/secret-scan, version 2): per hit the id `secret:<kind>@<file>:<line>`,
kind, file, line, the line and columns of the value (value_line, column_start, column_end; 0-based, end
exclusive), length and a `hmac-sha256:<hex>` fingerprint of the value. The value itself, and any part of
it, is never printed or written. The fingerprint is keyed with a random key made for each scan and kept
only in the scan output (`fingerprint_key`), which, like the ledger that embeds it, stays in the private
working folder: the fingerprint shown in a shared report identifies the hit, but without the key nobody
can test a guessed password against it. Fingerprints of two scans therefore differ for the same value.
check_security_review.py re-reads each value from its file, with the key, to make sure no ledger or
report contains it and to detect a value that changed.

What a hit shows: a string has the shape of a secret. It does not show that the value is real, valid or
in use; test fixtures and examples also match and must be dismissed with a reason. A secret with an
unknown format, split over lines, encoded, or built at run time is missed.
Exit status: 0 scan written, 2 usage, 3 an input could not be read.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import math
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_common  # noqa: E402  (same folder; not a package)

FORMAT = "andy-agent-skills/secret-scan"
FORMAT_VERSION = 2  # 2: keyed fingerprints, no preview of the value
SECRET_WORD = r"(?:passw(?:or)?d|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|credentials?|auth[_-]?key)"
NOT_SECRET_SUFFIX = re.compile(
    r"(?i)(?:url|uri|endpoint|path|file|filename|name|type|length|len|field|header|prefix|label|regex|pattern|format|"
    r"min|max|policy|hint|placeholder|id|env|var|expires?|expiry|ttl|timeout|count|limit|class|kind|mode)$")
KNOWN = [
    ("aws-access-key-id", re.compile(r"(?<![A-Z0-9])(?P<value>(?:AKIA|ASIA)[0-9A-Z]{16})(?![A-Z0-9])")),
    ("aws-secret-access-key", re.compile(
        r"(?i)aws_?secret_?access_?key[\"']?\s*[:=]\s*[\"']?(?P<value>[A-Za-z0-9/+=]{40})(?![A-Za-z0-9/+=])")),
    ("github-token", re.compile(r"(?<![\w])(?P<value>gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})")),
    ("gitlab-token", re.compile(r"(?<![\w-])(?P<value>glpat-[A-Za-z0-9_-]{20,})")),
    ("slack-token", re.compile(r"(?<![\w-])(?P<value>xox[baprs]-[A-Za-z0-9-]{10,})")),
    ("stripe-secret-key", re.compile(r"(?<![\w])(?P<value>(?:sk|rk)_live_[A-Za-z0-9]{16,})")),
    ("google-api-key", re.compile(r"(?<![\w-])(?P<value>AIza[0-9A-Za-z_-]{35})(?![\w-])")),
    ("json-web-token", re.compile(r"(?<![\w-])(?P<value>eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})")),
    ("url-credentials", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^/\s:@\"'<>]+:(?P<value>[^@\s\"'/<>]{3,})@")),
]
PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----")
KEY_BODY = re.compile(r"(?:\\n|\\r|\s)*(?P<value>[A-Za-z0-9+/=]{16,})")
# A key is a whole identifier of at most KEY_SPAN characters on each side of its secret word: the bounds and the
# leading boundary keep the scan linear on long lines such as embedded base64 or hex data.
KEY_SPAN = 64
KEY_CHARS = r"[A-Za-z0-9_.-]"
QUOTED_ASSIGNMENT = re.compile(
    rf"(?i)(?<!{KEY_CHARS})(?P<key>{KEY_CHARS}{{0,{KEY_SPAN}}}" + SECRET_WORD + rf"{KEY_CHARS}{{0,{KEY_SPAN}}})[\"']?\s*(?:=|:|=>|:=)\s*[rbuf]?"
    r"(?P<q>[\"'])(?P<value>(?:(?!(?P=q)).){4,}?)(?P=q)")
CONFIG_ASSIGNMENT = re.compile(
    rf"(?i)^\s*(?:export\s+)?(?P<key>{KEY_CHARS}{{0,{KEY_SPAN}}}" + SECRET_WORD + rf"{KEY_CHARS}{{0,{KEY_SPAN}}})\s*[:=]\s*"
    r"(?P<value>[^\s\"'#{}\[\]$<>,]{4,})\s*(?:[#;].*)?$")
ENTROPY_ASSIGNMENT = re.compile(
    rf"(?<!{KEY_CHARS})(?P<key>{KEY_CHARS}{{1,{KEY_SPAN}}})[\"']?\s*[:=]\s*[\"']?(?P<value>[A-Za-z0-9+/=_-]{{20,}})[\"']?\s*,?\s*$")
SECRET_WORD_ANYWHERE = re.compile("(?i)" + SECRET_WORD)  # a line without a secret word has no keyed assignment
ENTROPY_SKIP_KEY = re.compile(r"(?i)(?:integrity|sha\d*|hash|checksum|digest|etag|version|resolved|commit|uuid|guid|id)$")
CONFIG_SUFFIXES = (".env", ".ini", ".cfg", ".conf", ".properties", ".yaml", ".yml", ".toml", ".json", ".xml")
LOCK_FILES = {"package-lock.json", "yarn.lock", "poetry.lock", "Pipfile.lock", "go.sum", "pnpm-lock.yaml",
              "composer.lock", "Cargo.lock", "Gemfile.lock"}
PLACEHOLDER_WORDS = {"password", "passwd", "secret", "token", "none", "null", "nil", "true", "false", "example",
                     "placeholder", "redacted", "undefined", "required", "optional", "string", "empty"}
LIMITS = [
    "Formats not listed above, secrets split over several lines or strings, encoded or encrypted values, and "
    "values built at run time are missed.",
    "Assignments are recognised by the variable or key name; a secret held in a variable with a neutral name is "
    "found only when it has a known format or (in configuration files) high entropy. A key name longer than 64 "
    "characters on either side of its secret word is not recognised.",
    "Placeholders such as ${VAR}, {{var}}, <value>, xxxx and words such as example are skipped; a real secret "
    "that looks like a placeholder is missed, and a fake value in a test or example file is reported.",
    "Git history is not scanned: a secret removed from the current files can still be in earlier commits.",
]


def new_key() -> str:
    return os.urandom(32).hex()


def fingerprint(value: str, key: str) -> str:
    """A handle of the value that only the holder of the scan's key can recompute: an unkeyed hash of a
    weak password could be confirmed offline by anyone who reads the report."""
    return "hmac-sha256:" + hmac.new(bytes.fromhex(key), value.encode("utf-8"), hashlib.sha256).hexdigest()


def entropy(value: str) -> float:
    counts: dict[str, int] = {}
    for char in value:
        counts[char] = counts.get(char, 0) + 1
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def is_placeholder(value: str, key: str = "") -> bool:
    lowered = value.lower()
    if lowered in PLACEHOLDER_WORDS or (key and lowered == key.lower()):
        return True
    if value.startswith(("${", "{{", "<", "%(", "$(", "{", "os.environ", "process.env", "env(")):
        return True
    if re.search(r"(?i)x{4,}|\*{3,}|\.{3,}|^your[_-]|^my[_-]|change[_-]?me|replace[_-]?me|^<.*>$", value):
        return True
    if len(set(value)) <= 2:
        return True
    if re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", value) and "_" in value:
        return True  # an environment variable name, not a value
    if " " in value or value.startswith(("http://", "https://", "/", "./")):
        return True
    return False


def is_config(name: str) -> bool:
    lowered = name.lower()
    return lowered.endswith(CONFIG_SUFFIXES) or lowered == ".env" or lowered.startswith(".env.")


def candidates(lines: list[str], name: str) -> list[dict]:
    """Every secret-like value: kind, line, value_line, start, end, key. Values stay in memory only."""
    found = []
    config = is_config(name)
    lock = name in LOCK_FILES
    for index, line in enumerate(lines):
        number = index + 1
        match = PRIVATE_KEY.search(line)
        if match:
            body = KEY_BODY.match(line, match.end())
            if body:
                found.append({"kind": "private-key", "line": number, "value_line": number,
                              "start": body.start("value"), "end": body.end("value"), "key": ""})
            else:
                following = next(((i, l) for i, l in enumerate(lines[index + 1:index + 3], index + 1) if l.strip()), None)
                inner = KEY_BODY.search(following[1]) if following else None
                if inner:
                    found.append({"kind": "private-key", "line": number, "value_line": following[0] + 1,
                                  "start": inner.start("value"), "end": inner.end("value"), "key": ""})
                else:
                    found.append({"kind": "private-key", "line": number, "value_line": number,
                                  "start": match.start(), "end": match.end(), "key": ""})
        for kind, pattern in KNOWN:
            for hit in pattern.finditer(line):
                found.append({"kind": kind, "line": number, "value_line": number,
                              "start": hit.start("value"), "end": hit.end("value"), "key": ""})
        if lock:
            continue
        keyed = SECRET_WORD_ANYWHERE.search(line) is not None
        for hit in (QUOTED_ASSIGNMENT.finditer(line) if keyed else ()):
            key, value = hit.group("key"), hit.group("value")
            if NOT_SECRET_SUFFIX.search(key.rstrip("_-.")) or is_placeholder(value, key):
                continue
            found.append({"kind": "assigned-secret", "line": number, "value_line": number,
                          "start": hit.start("value"), "end": hit.end("value"), "key": key})
        if config:
            hit = CONFIG_ASSIGNMENT.match(line) if keyed else None
            if hit and not NOT_SECRET_SUFFIX.search(hit.group("key").rstrip("_-.")) and \
                    not is_placeholder(hit.group("value"), hit.group("key")):
                found.append({"kind": "assigned-secret", "line": number, "value_line": number,
                              "start": hit.start("value"), "end": hit.end("value"), "key": hit.group("key")})
            hit = ENTROPY_ASSIGNMENT.search(line)
            if hit and not ENTROPY_SKIP_KEY.search(hit.group("key")) and not is_placeholder(hit.group("value")):
                value = hit.group("value")
                is_hex = re.fullmatch(r"[0-9a-fA-F]+", value) is not None
                if (is_hex and len(value) >= 32 and entropy(value) >= 3.0) or (not is_hex and entropy(value) >= 4.0):
                    found.append({"kind": "high-entropy-value", "line": number, "value_line": number,
                                  "start": hit.start("value"), "end": hit.end("value"), "key": hit.group("key")})
    # One hit per value: the first (most specific) kind wins over a later overlapping one.
    kept: list[dict] = []
    for item in found:
        overlap = any(k["value_line"] == item["value_line"] and k["start"] < item["end"] and item["start"] < k["end"]
                      for k in kept)
        if not overlap:
            kept.append(item)
    kept.sort(key=lambda k: (k["line"], k["start"]))
    return kept


def scan(root: Path, excludes: list[str], changes_file: Path | None, read: list[Path] | None = None) -> dict:
    """Secret candidates under root. The change inventory and every file it reads are added to `read`, when given."""
    read = [] if read is None else read
    key = new_key()
    if changes_file:
        read.append(Path(changes_file))
    changes = scan_common.load_changes(changes_file) if changes_file else None
    files, skipped = scan_common.select_files(root, excludes, changes)
    hits: list[dict] = []
    scanned = 0
    for relative, path in files:
        read.append(path)
        text, reason = scan_common.read_text(path)
        if text is None:
            skipped.append({"path": relative, "reason": reason})
            continue
        scanned += 1
        lines = text.splitlines()
        seen: dict[str, int] = {}
        for item in candidates(lines, path.name):
            value = lines[item["value_line"] - 1][item["start"]:item["end"]]
            base = f"secret:{item['kind']}@{relative}:{item['line']}"
            seen[base] = seen.get(base, 0) + 1
            hit = {"id": base if seen[base] == 1 else f"{base}#{seen[base]}", "kind": item["kind"], "file": relative,
                   "line": item["line"], "value_line": item["value_line"], "column_start": item["start"],
                   "column_end": item["end"], "length": len(value),
                   "fingerprint": fingerprint(value, key), "key": item["key"],
                   "test_path": scan_common.is_test_path(relative)}
            hits.append(hit)
    by_kind: dict[str, int] = {}
    for hit in hits:
        by_kind[hit["kind"]] = by_kind.get(hit["kind"], 0) + 1
    return {
        "format": FORMAT, "format_version": FORMAT_VERSION, "root": str(root.resolve()),
        "fingerprint_key": key,
        "scope": {"mode": "changes" if changes is not None else "tree",
                  "change_inventory": str(Path(changes_file).resolve()) if changes_file else None, "exclude": excludes},
        "summary": {"files_scanned": scanned, "hits": len(hits), "by_kind": dict(sorted(by_kind.items())),
                    "skipped": len(skipped)},
        "hits": hits,
        "skipped": sorted(skipped, key=lambda s: s["path"]),
        "limits": LIMITS,
    }


def read_value(root: Path, hit: dict, key: str) -> str | None:
    """The current value of a hit, or None when the file or the line no longer holds the fingerprinted value.
    `key` is the scan's `fingerprint_key`. A file outside the root (scan_common.outside_root) is never read."""
    if not isinstance(hit.get("file"), str) or scan_common.outside_root(Path(root), hit["file"]):
        return None
    text, _ = scan_common.read_text(Path(root) / hit["file"])
    if text is None:
        return None
    lines = text.splitlines()
    if not 1 <= hit["value_line"] <= len(lines):
        return None
    value = lines[hit["value_line"] - 1][hit["column_start"]:hit["column_end"]]
    return value if hmac.compare_digest(fingerprint(value, key), str(hit.get("fingerprint"))) else None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("--changes", type=Path, help="change inventory JSON from change_inventory.py")
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    read: list[Path] = []
    try:
        result = scan(args.root, args.exclude, args.changes, read)
    except scan_common.ScanError as exc:
        print(f"the scan did not run: {exc}", file=sys.stderr)
        return 3
    problem = scan_common.output_problem(args.output, read)
    if problem:
        print(f"usage error: {problem}", file=sys.stderr)
        return 2
    scan_common.write_output(result, args.output)
    if args.output:
        summary = result["summary"]
        print(f"{summary['hits']} secret candidates in {summary['files_scanned']} files "
              f"({summary['skipped']} paths skipped) -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
