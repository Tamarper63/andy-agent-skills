#!/usr/bin/env python3
"""List candidate security sinks and untrusted sources in source code, by pattern rules.

Part of the reviewing-code-security skill. Standard library only; Python 3.9 or later.
Uses scan_common.py from the same folder. The rules are references/sink-rules.json (the single source).

Usage:
    python3 find_security_sinks.py scan ROOT [--changes CHANGE.json] [--exclude GLOB ...] [--rules FILE]
                                   [--output SINKS.json]
    python3 find_security_sinks.py rules-doc [--rules FILE] [--check]

scan       Applies every rule to each line of each text file under ROOT whose extension belongs to one of the
           rule's languages. With --changes (the output of change_inventory.py), only the files of that change
           are scanned and each hit says whether its line was added by the change. Third-party, generated and
           build folders, binary files and files over 2 MB are skipped and listed. Lines that are comments
           as a whole are not matched. Writes JSON (to stdout without --output).
rules-doc  Generates references/sink-rules.md from the rules file. With --check, exit 1 when it is out of date.

Output: format andy-agent-skills/security-sinks. Each hit has an id (`sink:<rule>@<file>:<line>` or
`source:<rule>@<file>:<line>`), the rule, its kind (`sink`: a candidate to review; `source`: untrusted
input, a starting point for tracing), language, CWE id, ASVS ID, file, line, the matched line (trimmed
to 240 characters), whether the file looks like a test, and with --changes whether the line is added.

What a hit shows: a line matches a pattern. It does not show that the line is reachable, that untrusted
data reaches it, or that it is exploitable; a line that matches no rule is not shown to be safe.
Exit status: 0 scan written, 1 rules-doc out of date or invalid rules, 2 usage, 3 an input could not be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_common  # noqa: E402  (same folder; not a package)

FORMAT = "andy-agent-skills/security-sinks"
RULES_FORMAT = "andy-agent-skills/security-sink-rules"
SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RULES = SKILL_DIR / "references" / "sink-rules.json"
MAX_TEXT = 240
KINDS = ("sink", "source")
LIMITS = [
    "Pattern rules read one line at a time: a call split over several lines, a value passed through variables, "
    "aliases, wrappers and framework conventions not named in a rule are missed.",
    "A hit is a candidate. Constant arguments, sanitized values and unreachable code also match and must be "
    "dismissed with a reason.",
    "Comment detection is per line (whole-line comments only); code inside strings or block comments can match.",
    "Languages covered: Python, JavaScript/TypeScript (including Vue and Svelte files), Java, Go, PHP, HTML-like "
    "templates and configuration files. Other languages (for example C, C++, C#, Ruby, Rust, Kotlin) are not scanned.",
    "Authorization, authentication, business-logic and design weaknesses have no reliable line pattern and are "
    "not found by this scan.",
]


def load_rules(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise scan_common.ScanError(f"{path}: cannot be read: {exc}") from None
    if not isinstance(data, dict) or data.get("format") != RULES_FORMAT:
        raise scan_common.ScanError(f"{path}: not a sink rules file ({RULES_FORMAT})")
    return data


def rules_errors(data: dict) -> list[str]:
    errors = []
    languages = data.get("languages") or {}
    ids = [r.get("id") for r in data.get("rules", [])]
    if not ids or len(ids) != len(set(ids)):
        errors.append("rule ids must be present and unique")
    for rule in data.get("rules", []):
        where = f"rule {rule.get('id')}"
        for field in ("id", "title", "pattern", "asvs", "precision", "limits"):
            if not str(rule.get(field) or "").strip():
                errors.append(f"{where}: `{field}` is empty")
        if rule.get("kind") not in KINDS:
            errors.append(f"{where}: kind must be sink or source")
        if rule.get("kind") == "sink" and not re.fullmatch(r"CWE-\d+", str(rule.get("cwe"))):
            errors.append(f"{where}: a sink needs a CWE id")
        if not re.fullmatch(r"V\d+(?:\.\d+){0,2}", str(rule.get("asvs"))):
            errors.append(f"{where}: asvs must be an ASVS ID such as V1.2.4")
        for language in rule.get("languages") or []:
            if language not in languages:
                errors.append(f"{where}: unknown language {language!r}")
        if not rule.get("languages"):
            errors.append(f"{where}: name at least one language")
        try:
            pattern = re.compile(rule.get("pattern") or "")
        except re.error as exc:
            errors.append(f"{where}: pattern does not compile: {exc}")
            continue
        examples = rule.get("examples") or {}
        if not examples.get("match"):
            errors.append(f"{where}: give at least one `match` example")
        for sample in examples.get("match", []):
            if not pattern.search(sample):
                errors.append(f"{where}: does not match its example {sample!r}")
        for sample in examples.get("no_match", []):
            if pattern.search(sample):
                errors.append(f"{where}: matches its counter-example {sample!r}")
    return errors


def languages_of(name: str, languages: dict) -> list[str]:
    lowered = name.lower()
    found = []
    for language, suffixes in languages.items():
        for suffix in suffixes:
            if lowered.endswith(suffix) or (suffix == ".env" and (lowered == ".env" or lowered.startswith(".env."))):
                found.append(language)
                break
    return found


def is_comment(stripped: str, prefixes: list[str]) -> bool:
    return any(stripped.startswith(p) for p in prefixes)


def scan_text(relative: str, text: str, rules: list[dict], data: dict, added: list[int] | None) -> list[dict]:
    langs = languages_of(relative.rsplit("/", 1)[-1], data["languages"])
    if not langs:
        return []
    applicable = [(r, re.compile(r["pattern"])) for r in rules if set(r["languages"]) & set(langs)]
    if not applicable:
        return []
    prefixes = sorted({p for lang in langs for p in data["comment_prefixes"].get(lang, [])})
    test_path = scan_common.is_test_path(relative)
    added_set = set(added) if added is not None else None
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or is_comment(stripped, prefixes):
            continue
        for rule, pattern in applicable:
            if not pattern.search(line):
                continue
            language = next(l for l in langs if l in rule["languages"])
            hit = {"id": f"{rule['kind']}:{rule['id']}@{relative}:{number}", "rule": rule["id"], "kind": rule["kind"],
                   "language": language, "cwe": rule.get("cwe"), "asvs": rule["asvs"], "file": relative,
                   "line": number, "text": stripped[:MAX_TEXT], "test_path": test_path}
            if added_set is not None:
                hit["added_line"] = number in added_set
            hits.append(hit)
    return hits


def scan(root: Path, excludes: list[str], changes_file: Path | None, rules_path: Path,
         read: list[Path] | None = None) -> dict:
    """Sink and source hits under root. The rules, the change inventory and every file it reads are added
    to `read`, when given."""
    read = [] if read is None else read
    read += [Path(rules_path)] + ([Path(changes_file)] if changes_file else [])
    data = load_rules(rules_path)
    problems = rules_errors(data)
    if problems:
        raise scan_common.ScanError(f"{rules_path}: invalid rules: " + "; ".join(problems))
    changes = scan_common.load_changes(changes_file) if changes_file else None
    files, skipped = scan_common.select_files(root, excludes, changes)
    hits: list[dict] = []
    scanned = 0
    for relative, path in files:
        if not languages_of(path.name, data["languages"]):
            continue
        read.append(path)
        text, reason = scan_common.read_text(path)
        if text is None:
            skipped.append({"path": relative, "reason": reason})
            continue
        scanned += 1
        hits += scan_text(relative, text, data["rules"], data, None if changes is None else changes.get(relative, []))
    hits.sort(key=lambda h: (h["file"], h["line"], h["kind"], h["rule"]))
    by_rule: dict[str, int] = {}
    for hit in hits:
        by_rule[hit["rule"]] = by_rule.get(hit["rule"], 0) + 1
    return {
        "format": FORMAT, "format_version": 1, "rules_version": data["version"],
        "root": str(root.resolve()),
        "scope": {"mode": "changes" if changes is not None else "tree",
                  "change_inventory": str(Path(changes_file).resolve()) if changes_file else None,
                  "exclude": excludes},
        "summary": {"files_scanned": scanned, "sinks": sum(1 for h in hits if h["kind"] == "sink"),
                    "sources": sum(1 for h in hits if h["kind"] == "source"), "by_rule": dict(sorted(by_rule.items())),
                    "skipped": len(skipped)},
        "hits": hits,
        "skipped": sorted(skipped, key=lambda s: s["path"]),
        "limits": LIMITS,
    }


def rules_markdown(data: dict) -> str:
    out = ["# Sink and source rules", "",
           "<!-- Generated from sink-rules.json by `scripts/find_security_sinks.py rules-doc`. Edit sink-rules.json, then regenerate. -->",
           "",
           f"Rules version {data['version']}. A hit is a line to inspect, not a vulnerability: trace the path from an "
           "untrusted source to the sink, then record a finding or dismiss the candidate with its reason. `sink` rules "
           "produce candidates that the ledger must account for; `source` rules mark untrusted input as starting points "
           "for tracing. Precision is a judgment of how often a hit is a real candidate: high (few constant or safe "
           "matches), medium, low (many matches to dismiss).",
           "",
           "| Rule | Kind | Languages | CWE | ASVS | Precision | Matches | Known misses and false matches |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for rule in data["rules"]:
        cells = [f"`{rule['id']}`", rule["kind"], ", ".join(rule["languages"]), rule.get("cwe") or "-", rule["asvs"],
                 rule["precision"], rule["title"], rule["limits"]]
        out.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    out += ["", "## File types", "", "| Language | Extensions |", "| --- | --- |"]
    for language, suffixes in data["languages"].items():
        out.append(f"| {language} | {', '.join(suffixes)} |")
    out += ["", "## Limits of every rule", ""]
    out += [f"- {limit}" for limit in LIMITS]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan")
    s.add_argument("root", type=Path)
    s.add_argument("--changes", type=Path, help="change inventory JSON from change_inventory.py")
    s.add_argument("--exclude", action="append", default=[])
    s.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    s.add_argument("--output", type=Path)
    d = sub.add_parser("rules-doc")
    d.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    d.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "rules-doc":
            data = load_rules(args.rules)
            problems = rules_errors(data)
            if problems:
                for message in problems:
                    print(f"  error: {message}")
                print(f"FAIL rules-doc {args.rules}")
                return 1
            target = args.rules.with_name("sink-rules.md")
            problem = scan_common.output_problem(target, [args.rules], "the rules document")
            if problem:
                print(f"usage error: {problem}", file=sys.stderr)
                return 2
            content = rules_markdown(data)
            current = target.read_text(encoding="utf-8") if target.is_file() else None
            if current == content:
                print("PASS rules-doc" if args.check else "sink rules document current")
                return 0
            if args.check:
                print(f"FAIL rules-doc\n  error: {target.name} is out of date; run rules-doc")
                return 1
            target.write_text(content, encoding="utf-8")
            print(f"wrote {target}")
            return 0
        read: list[Path] = []
        result = scan(args.root, args.exclude, args.changes, args.rules, read)
        problem = scan_common.output_problem(args.output, read)
        if problem:
            print(f"usage error: {problem}", file=sys.stderr)
            return 2
        scan_common.write_output(result, args.output)
        if args.output:
            summary = result["summary"]
            print(f"{summary['sinks']} sink candidates and {summary['sources']} source hits in "
                  f"{summary['files_scanned']} files ({summary['skipped']} paths skipped) -> {args.output}")
        return 0
    except scan_common.ScanError as exc:
        print(f"the scan did not run: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
