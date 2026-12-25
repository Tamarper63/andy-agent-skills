#!/usr/bin/env python3
"""Create, check and render the ledger of a static code security review.

Part of the reviewing-code-security skill. Standard library only; Python 3.9 or later.
Uses andy_common.py and inventory_files.py (generated copies of tools/) and scan_secrets.py and
scan_common.py from the same folder.

Usage:
    python3 check_security_review.py init --output LEDGER.json --root DIR --target NAME
                                          (--path PATH [--path PATH ...] | --diff TEXT --changes CHANGE.json)
                                          [--evidence PATH ...] [--exclude GLOB ...]
                                          [--sinks SINKS.json] [--secrets SECRETS.json] [--deps DEPS.json]
    python3 check_security_review.py check --ledger LEDGER.json [--root DIR] [--json]
    python3 check_security_review.py render --ledger LEDGER.json --output REPORT.md [--root DIR] [--receipt-out FILE]
    python3 check_security_review.py checks-doc [--check]

init        Writes a ledger skeleton (format andy-agent-skills/code-security-review): the target and scope
            (for --path, also the files found under the paths and the exclusion patterns used), a
            hashed evidence inventory of every file under --evidence (default: --root; third-party and build
            folders left out), one coverage entry per checklist area, and the scanner outputs given. Secret
            values that appear in an embedded sink hit's line are replaced by `<redacted secret>`. The
            ledger embeds the secret scan with its fingerprint key: keep it private, share the report.
            Refuses to overwrite a file.
check       The ledger must be complete and consistent; see validate(). Exit 0 pass, 1 fail, 2 usage,
            3 an input could not be read.
render      Runs the same check and refuses an invalid ledger. Otherwise writes a deterministic Markdown
            report, a receipt (role `rendered` for the report) and ends the report with the result token,
            so check_answer.py can verify that the delivered report is unchanged.
checks-doc  Generates references/checklist.md from references/checklist.json (the single source). With
            --check, exit 1 when it is out of date.

What a pass shows: every finding has a CWE id, an ASVS ID, a severity and a confidence; every quote exists
verbatim at its locator in a recorded file that has not changed; injection-class findings have a source
and a sink step; every scanner candidate is either in a finding or dismissed with quoted evidence; every
checklist area has a coverage status; with --path, no file was added under or removed from the reviewed
paths since init (the exclusion patterns of init apply; a diff scope is fixed by its change list); no
secret value found by the secret scan appears in the ledger or
the report; and no text states an overall verdict. It does not show that a finding is real, that a
dismissal is right, or that the code has no other weaknesses.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)
import inventory_files  # noqa: E402
import scan_common  # noqa: E402
import scan_secrets  # noqa: E402

CHECK = "check_security_review"
FORMAT = "andy-agent-skills/code-security-review"
CHECKLIST_FORMAT = "andy-agent-skills/code-security-checklist"
SKILL_DIR = Path(__file__).resolve().parent.parent
CHECKLIST = SKILL_DIR / "references" / "checklist.json"
CONTRACT = SKILL_DIR / "scripts" / "answer-contract.json"
SCAN_FORMATS = {"sinks": "andy-agent-skills/security-sinks", "secrets": "andy-agent-skills/secret-scan",
                "dependencies": "andy-agent-skills/dependency-list"}
SEVERITIES = ("P0", "P1", "P2")  # the repository's severity tokens (output_conventions.json); levels in checklist.json
CONFIDENCES = ("confirmed", "likely", "possible")
ROLES = ("source", "propagation", "sanitizer", "sink")
COVERAGE = ("reviewed", "not-applicable", "not-assessable")
GAP_RESULTS = ("UNAVAILABLE", "NOT FOUND")
TOP_KEYS = {"format", "format_version", "checklist_version", "target", "scope", "evidence_root", "evidence_inventory",
            "scans", "findings", "dismissed_candidates", "coverage", "scope_limits"}
TARGET_KEYS = {"name", "description"}
SCOPE_KEYS = {"mode", "paths", "diff", "files", "exclude"}
INVENTORY_KEYS = {"path", "sha256", "kind", "lines"}
DIFF_KEYS = {"source", "change_inventory", "files"}
SCAN_KEYS = {"sinks", "secrets", "dependencies"}
FINDING_KEYS = {"id", "title", "cwe", "top10", "asvs", "severity", "confidence", "location", "path", "fix",
                "scan_ref", "secret_fingerprint", "rationale"}
EVIDENCE_KEYS = {"source", "locator", "quote"}
STEP_KEYS = EVIDENCE_KEYS | {"role", "note"}
DISMISSED_KEYS = {"scan_ref", "reason", "evidence"}
COVERAGE_KEYS = {"area", "status", "checked", "reason", "gap"}
GAP_KEYS = {"claim", "checked", "result", "would_establish"}
# Keys that would carry an overall judgment of the code. The review reports findings and coverage only.
OVERALL_KEY = re.compile(r"safe|secur|complian|overall|certif|approv|verdict|go.?live|vuln(?:erab\w*)?.?free|no.?vuln",
                         re.IGNORECASE)
CWE = re.compile(r"^CWE-\d+$")
TOP10 = re.compile(r"^A(?:0[1-9]|10)$")
ASVS = re.compile(r"^V(?P<chapter>\d+)(?:\.\d+){0,2}$")
LOCATOR = re.compile(r"^L?(?P<a>\d+)(?:\s*-\s*L?(?P<b>\d+))?$")
MIN_QUOTE = 8
MIN_SECRET_CHECK = 6  # a shorter secret value is matched as a whole word only, so it is not found inside other words
DEFAULT_EXCLUDES = [g for d in sorted(scan_common.SKIP_DIRS) for g in (f"{d}/*", f"*/{d}/*")]
STATEMENT = ("This report lists the weaknesses found in the scope above, the evidence for each, the scanner candidates "
             "that were dismissed and why, and the review areas that could not be assessed. It is a static review of "
             "source code: it is not a penetration test, not a compliance attestation and not a complete audit. "
             "Pattern scans find candidates, not every weakness, and an area without findings is not shown to be free "
             "of weaknesses. The report gives no overall security verdict; the code owner decides what to fix and when.")


class UsageError(Exception):
    pass


def collapse(value: str) -> str:
    return " ".join(value.split())


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


# ---------------------------------------------------------------- checklist

def load_checklist(path: Path = CHECKLIST) -> dict:
    data = common.read_json(path)
    if not isinstance(data, dict) or data.get("format") != CHECKLIST_FORMAT:
        raise common.InvalidJSON(f"{path}: not a checklist file ({CHECKLIST_FORMAT})")
    return data


def checklist_errors(data: dict) -> list[str]:
    errors = []
    ids = [a.get("id") for a in data.get("areas", [])]
    if not ids or len(ids) != len(set(ids)):
        errors.append("area ids must be present and unique")
    for area in data.get("areas", []):
        where = f"area {area.get('id')}"
        for field in ("id", "title", "question"):
            if not text(area.get(field)):
                errors.append(f"{where}: `{field}` is empty")
        if not area.get("check"):
            errors.append(f"{where}: list what to check")
        for ref in area.get("asvs", []):
            if not ASVS.match(ref):
                errors.append(f"{where}: {ref!r} is not an ASVS ID")
        for ref in area.get("cwes", []):
            if ref not in data.get("cwe", {}):
                errors.append(f"{where}: {ref} is not in the verified CWE list")
        if area.get("needs_scan") not in (None, "secrets", "dependencies-osv"):
            errors.append(f"{where}: needs_scan must be secrets or dependencies-osv")
    for ref, entry in data.get("cwe", {}).items():
        if not CWE.match(ref) or not text(entry.get("name")) or entry.get("verified_by") not in data.get("sources", {}):
            errors.append(f"cwe {ref}: needs a name and a `verified_by` source")
        if entry.get("top10") is not None and entry["top10"] not in data.get("top10", {}):
            errors.append(f"cwe {ref}: unknown Top 10 category {entry['top10']!r}")
    if tuple(data.get("severity") or {}) != SEVERITIES:
        errors.append(f"severity must define exactly {', '.join(SEVERITIES)}, in that order")
    for ref in data.get("path_required_cwes", []):
        if ref not in data.get("cwe", {}):
            errors.append(f"path_required_cwes: {ref} is not in the verified CWE list")
    return errors


def checklist_markdown(data: dict) -> str:
    cwe = data["cwe"]
    top10 = data["top10"]
    out = ["# Review checklist", "",
           "<!-- Generated from checklist.json by `scripts/check_security_review.py checks-doc`. Edit checklist.json, then regenerate. -->",
           "",
           f"Checklist version {data['version']}. Each area gets one coverage status in the ledger: `reviewed`, "
           "`not-applicable` (with the reason) or `not-assessable` (with a gap record). The ASVS IDs name the OWASP ASVS "
           "5.0.0 requirements or sections to look up; the check texts are short paraphrases, not the standard's text. "
           "Top 10 categories come from each CWE's mapping in OWASP Top 10:2025 and are used to group findings only. "
           "Sources and their limits: [sources.md](sources.md).",
           ""]
    for area in data["areas"]:
        categories = sorted({cwe[c]["top10"] for c in area["cwes"] if cwe[c]["top10"]})
        out += [f"## {area['id']}: {area['title']}", "",
                f"- Question: {area['question']}",
                f"- ASVS 5.0.0: {', '.join(area['asvs'])}",
                f"- OWASP Top 10:2025: {', '.join(f'{c} {top10[c]}' for c in categories) or 'no mapped category'}",
                "- CWE: " + "; ".join(c + " " + cwe[c]["name"] for c in area["cwes"]),
                f"- Scanner support: {area.get('scanner_support') or 'none'}"]
        if area.get("needs_scan") == "secrets":
            out.append("- Required scan: `reviewed` needs the secret scan (scan_secrets.py) in the ledger.")
        if area.get("needs_scan") == "dependencies-osv":
            out.append("- Required scan: `reviewed` needs list_dependencies.py run with `--osv` (user permission) and "
                       "every package answered. Without it, the area is `not-assessable` with gap result UNAVAILABLE, "
                       "or `not-applicable` when the dependency scan found no packages.")
        out += ["- Check:"] + [f"  - {item}" for item in area["check"]] + [""]
    out += ["## Severity", "",
            "P0, P1 and P2 are the repository's severity tokens; these are this skill's meanings for them. They are "
            "engineering judgment of impact and reachability, not CVSS scores, and are set independently of the "
            "confidence in exploitability below.", ""]
    out += [f"- `{k}`: {v}" for k, v in data["severity"].items()]
    out += ["", "## Confidence in exploitability", ""]
    out += [f"- `{k}`: {v}" for k, v in data["confidence"].items()]
    out += ["", "## Findings that need a source-to-sink path", "",
            "A finding with one of these CWE ids needs a `path` whose first step is a `source` and whose last step is a "
            "`sink`, each quoted at its file and line: " + ", ".join(data["path_required_cwes"]) + ".", "",
            "## Verified CWE vocabulary", "",
            "Use these ids and names. Another CWE id may be used only after checking it on cwe.mitre.org; the ledger check "
            "warns about ids outside this list.", "",
            "| CWE | Name | Top 10:2025 | Verified by |", "| --- | --- | --- | --- |"]
    for ref, entry in cwe.items():
        out.append(f"| {ref} | {entry['name']} | {entry['top10'] or '-'} | {entry['verified_by']} |")
    out += ["", "## Sources", ""]
    for key, source in data["sources"].items():
        out.append(f"- {key}: [{source['title']}]({source['url']}), {source['version']}. Use: {source['use']}.")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- init

def load_scan(path: Path | None, kind: str, root: Path) -> dict | None:
    if path is None:
        return None
    data = common.read_json(path)
    if not isinstance(data, dict) or data.get("format") != SCAN_FORMATS[kind]:
        raise UsageError(f"{path} is not a {kind} scan ({SCAN_FORMATS[kind]})")
    if Path(data.get("root", "")).resolve() != root:
        raise UsageError(f"{path} scanned {data.get('root')}, not --root {root}; scan the same root")
    if kind == "secrets" and (data.get("format_version") != scan_secrets.FORMAT_VERSION
                              or not isinstance(data.get("fingerprint_key"), str)):
        raise UsageError(f"{path} was written by an older scan_secrets.py (unkeyed fingerprints); run it again")
    return data


def fingerprint_key(secrets: dict | None) -> str:
    """The secret scan's fingerprint key, or "" when it is missing or not hex (then no value reads back)."""
    key = (secrets or {}).get("fingerprint_key")
    try:
        return key if isinstance(key, str) and bytes.fromhex(key) else ""
    except ValueError:
        return ""


def secret_pattern(value: str) -> "re.Pattern[str]":
    """Where a secret value occurs in text: anywhere for a value of MIN_SECRET_CHECK characters or more, and
    as a whole word for a shorter one (`password = "admin"`), so every value the scanner reports is covered."""
    if len(value) >= MIN_SECRET_CHECK:
        return re.compile(re.escape(value))
    return re.compile(rf"(?<![A-Za-z0-9_]){re.escape(value)}(?![A-Za-z0-9_])")


def redact_sink_text(sinks: dict, secrets: dict | None, root: Path) -> None:
    """Replace secret values in the matched lines of sink hits by a marker that shows no part of them."""
    if not secrets:
        return
    values = []
    for hit in secrets.get("hits", []):
        value = scan_secrets.read_value(root, hit, fingerprint_key(secrets))
        if value:
            values.append(value)
    for hit in sinks.get("hits", []):
        for value in values:
            hit["text"] = secret_pattern(value).sub("<redacted secret>", hit.get("text", ""))


def inventory_entries(paths: list[Path], root: Path, patterns: list[str]) -> list[dict]:
    built = inventory_files.build([p.resolve() for p in paths], patterns)
    entries = []
    for item in built["files"]:
        if "!/" in item["path"]:
            raise UsageError(f"{item['path']}: files inside archives are not supported; extract them under --root first")
        resolved = Path(item["path"]).resolve()
        try:
            relative = resolved.relative_to(root).as_posix()
        except ValueError:
            raise UsageError(f"{item['path']} is outside --root {root}") from None
        entries.append({"path": relative, "sha256": item["sha256"], "kind": item["kind"], "lines": item["lines"]})
    return entries


def scope_files(paths: list[str], root: Path, patterns: list[str], ignore=()) -> list[str]:
    """The files under the reviewed paths (relative to root, the exclusions applied), without this run's own
    files: what a ledger of mode `paths` records at init, and what check compares it with."""
    own = {Path(p).resolve() for p in ignore if p is not None}
    entries = inventory_entries([root / p for p in paths], root, patterns)
    return sorted({e["path"] for e in entries if (root / e["path"]).resolve() not in own})


def skeleton(checklist: dict, root: Path, target: str, scope: dict, evidence: list[dict], scans: dict) -> dict:
    return {
        "format": FORMAT, "format_version": 1, "checklist_version": checklist["version"],
        "target": {"name": target, "description": ""},
        "scope": scope,
        "evidence_root": str(root),
        "evidence_inventory": sorted(evidence, key=lambda e: e["path"]),
        "scans": scans,
        "findings": [],
        "dismissed_candidates": [],
        "coverage": [{"area": a["id"], "status": "", "checked": "", "reason": "", "gap": None} for a in checklist["areas"]],
        "scope_limits": [],
    }


# ---------------------------------------------------------------- validation

def unknown_keys(value: dict, allowed: set[str], where: str) -> list[str]:
    errors = []
    for key in sorted(set(value) - allowed):
        if OVERALL_KEY.search(key):
            errors.append(f"{where}: `{key}` would state an overall judgment of the code; the review gives findings and coverage only")
        else:
            errors.append(f"{where}: unknown field `{key}`")
    return errors


def check_quote(item: object, where: str, root: Path, recorded: dict[str, dict], keys: set[str] = EVIDENCE_KEYS) -> list[str]:
    if not isinstance(item, dict):
        return [f"{where}: must be an object with source, locator and quote"]
    errors = unknown_keys(item, keys, where)
    source, locator, quote = text(item.get("source")), text(item.get("locator")), text(item.get("quote"))
    if not source or not locator or not quote:
        return errors + [f"{where}: needs `source`, `locator` and `quote`"]
    if source not in recorded:
        return errors + [f"{where}: {source} is not in the evidence inventory"]
    match = LOCATOR.match(locator)
    if not match:
        return errors + [f"{where}: locator {locator!r} must be a line or line range such as 12 or 12-18"]
    if len(collapse(quote).replace(" ", "")) < MIN_QUOTE:
        return errors + [f"{where}: quote is shorter than {MIN_QUOTE} characters; quote enough to identify the code"]
    try:
        content = (root / source).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return errors + [f"{where}: {source} cannot be read as UTF-8 text: {exc}"]
    lines = content.splitlines()
    first, last = int(match.group("a")), int(match.group("b") or match.group("a"))
    if first < 1 or last < first or last > len(lines):
        return errors + [f"{where}: {source} has {len(lines)} lines; lines {first}-{last} do not exist"]
    if collapse(quote) not in collapse(" ".join(lines[first - 1:last])):
        errors.append(f"{where}: the quote is not found verbatim at {source}:{locator}")
    return errors


def check_gap(gap: object, where: str) -> list[str]:
    if not isinstance(gap, dict):
        return [f"{where}: not-assessable needs a gap record (claim, checked, result, would_establish)"]
    errors = unknown_keys(gap, GAP_KEYS, f"{where} gap")
    for field in ("claim", "checked", "would_establish"):
        if not text(gap.get(field)):
            errors.append(f"{where} gap: `{field}` is empty")
    if gap.get("result") not in GAP_RESULTS:
        errors.append(f"{where} gap: `result` must be one of {', '.join(GAP_RESULTS)}")
    return errors


def stale_evidence(inventory: list[dict], root: Path) -> list[str]:
    errors = []
    for entry in inventory:
        path = root / entry.get("path", "")
        if not path.is_file():
            errors.append(f"stale evidence: {entry.get('path')} no longer exists under {root}")
        elif common.sha256_file(path) != entry.get("sha256"):
            errors.append(f"stale evidence: {entry.get('path')} changed after it was recorded; review it again in a new ledger")
    return errors


def refs(value: object) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def scan_index(scans: dict) -> tuple[dict[str, dict], set[str]]:
    """Every scan item by id, and the ids that must be accounted for (candidates)."""
    items: dict[str, dict] = {}
    required: set[str] = set()
    sinks = scans.get("sinks") or {}
    for hit in sinks.get("hits", []):
        items[hit["id"]] = {"scan": "sinks", **hit}
        if hit.get("kind") == "sink":
            required.add(hit["id"])
    for hit in (scans.get("secrets") or {}).get("hits", []):
        items[hit["id"]] = {"scan": "secrets", **hit}
        required.add(hit["id"])
    for item in (scans.get("dependencies") or {}).get("packages", []):
        items.setdefault(item["id"], {"scan": "dependencies", **item})
        if item.get("status") == "osv-records":
            required.add(item["id"])
    return items, required


def secret_values(scans: dict, root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """(hit id, current value) of every secret hit; errors for hits whose value no longer matches."""
    values, errors = [], []
    key = fingerprint_key(scans.get("secrets"))
    for hit in (scans.get("secrets") or {}).get("hits", []):
        value = scan_secrets.read_value(root, hit, key) if key else None
        if value is None:
            errors.append(f"secret scan {hit['id']}: {hit['file']}:{hit['value_line']} no longer holds the fingerprinted "
                          "value; run scan_secrets.py again and start a new ledger")
        else:
            values.append((hit["id"], value))
    return values, errors


def strings(value: object, where: str = "ledger"):
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from strings(item, f"{where}[{index}]")


# Fields whose value is a file path or a scan id, checked against the evidence inventory or the scans: a secret
# value that also occurs in a file name (`admin` in `admin.py`) must not make them fail the leak check.
IDENTIFIER_FIELD = re.compile(r"\.(?:source|scan_ref)(?:\[\d+\])?$")


def leaks(value: object, secrets: list[tuple[str, str]], where: str) -> list[str]:
    errors = []
    for path, content in strings(value, where):
        if IDENTIFIER_FIELD.search(path):
            continue
        for hit_id, secret in secrets:
            if secret_pattern(secret).search(content):
                errors.append(f"{path}: contains the raw value of {hit_id}; quote the line without the value and refer "
                              "to the secret by its fingerprint")
    return errors


def written_text(ledger: dict) -> dict:
    """The ledger text a secret value could be copied into: everything the agent writes, the reviewed change's
    description it supplied with --diff, and the matched lines of the sink scan. The file lists, paths, hashes
    and scan ids that init records come from the file system and the scanners, not from the reviewed values."""
    scope = ledger.get("scope") if isinstance(ledger.get("scope"), dict) else {}
    diff = scope.get("diff") if isinstance(scope.get("diff"), dict) else {}
    sinks = (ledger.get("scans") or {}).get("sinks") if isinstance(ledger.get("scans"), dict) else None
    hits = sinks.get("hits") if isinstance(sinks, dict) and isinstance(sinks.get("hits"), list) else []
    written = {section: ledger.get(section) for section in ("target", "findings", "dismissed_candidates", "coverage",
                                                            "scope_limits")}
    written["scope"] = {"diff": {"source": diff.get("source")}}
    written["scans"] = {"sinks": {"hits": [{"text": h.get("text")} if isinstance(h, dict) else h for h in hits]}}
    return written


def mask_identifiers(body: str, ledger: dict) -> str:
    """The rendered report without the file paths and scan ids it shows, so that only text is searched for secret
    values. Longer names are removed first, and each is replaced by a separator, never joined to its neighbours."""
    scope = ledger.get("scope") or {}
    names = {e.get("path") for e in ledger.get("evidence_inventory") or [] if isinstance(e, dict)}
    names |= set(scope.get("paths") or []) | set(scope.get("files") or []) | set((scope.get("diff") or {}).get("files") or [])
    names |= set(scan_index(ledger.get("scans") or {})[0])
    for name in sorted((n for n in names if isinstance(n, str) and n), key=len, reverse=True):
        body = body.replace(name, "\0")
    return body


def verdict_rules() -> list[dict]:
    try:
        contract = common.read_json(CONTRACT)
    except (OSError, common.InvalidJSON):
        return []
    return [r for r in contract.get("forbid", []) if isinstance(r, dict) and isinstance(r.get("pattern"), str)]


def verdict_text(ledger: dict) -> list[str]:
    errors = []
    rules = [(re.compile(r["pattern"]), r["message"]) for r in verdict_rules()]
    for section in ("target", "findings", "dismissed_candidates", "coverage", "scope_limits"):
        for path, content in strings(ledger.get(section), section):
            for pattern, message in rules:
                if pattern.search(content):
                    errors.append(f"{path}: {message}")
    return errors


def scope_changes(scope: dict, root: Path, ignore=()) -> list[str]:
    """Why the reviewed paths no longer hold the files init recorded (mode `paths`): a file added or removed
    under them. An edited file is found by the evidence hashes. This run's own files (`ignore`: the ledger,
    the report, the receipt) never count as added."""
    try:
        current = set(scope_files(scope["paths"], root, scope["exclude"]))
    except (UsageError, OSError) as exc:
        return [f"stale scope: the reviewed paths cannot be listed again: {exc}"]
    own = {Path(p).resolve() for p in ignore if p is not None}
    recorded = set(scope["files"])
    added = sorted(p for p in current - recorded if (root / p).resolve() not in own)
    errors = [f"stale scope: {p} was added under the reviewed paths after the ledger was created; review it in a new ledger"
              for p in added]
    errors += [f"stale scope: {p} was removed from the reviewed paths after the ledger was created" for p in sorted(recorded - current)]
    return errors


def validate(ledger: object, checklist: dict, root: Path, ignore=()) -> tuple[list[str], list[str], dict]:
    """Every problem that makes the ledger unacceptable, warnings, and counts. `ignore`: this run's own files
    (the ledger, the report, the receipt), never counted as part of the reviewed paths."""
    if not isinstance(ledger, dict) or ledger.get("format") != FORMAT:
        return [f"not a code security review ledger ({FORMAT})"], [], {}
    errors = unknown_keys(ledger, TOP_KEYS, "ledger")
    warnings: list[str] = []
    if ledger.get("format_version") != 1:
        errors.append("format_version must be 1")
    target = ledger.get("target")
    if not isinstance(target, dict) or not text(target.get("name")):
        errors.append("`target` must be an object with a non-empty `name`")
    else:
        errors += unknown_keys(target, TARGET_KEYS, "target")
    scope = ledger.get("scope")
    if not isinstance(scope, dict) or scope.get("mode") not in ("paths", "diff"):
        errors.append("`scope.mode` must be paths or diff")
    else:
        errors += unknown_keys(scope, SCOPE_KEYS, "scope")
        exclude = scope.get("exclude")
        if not isinstance(exclude, list) or not all(isinstance(x, str) for x in exclude):
            errors.append("scope: `exclude` must list the exclusion patterns init applied")
        elif scope["mode"] == "paths" and not (isinstance(scope.get("paths"), list) and scope["paths"]
                                               and all(isinstance(x, str) and x for x in scope["paths"])):
            errors.append("scope: mode paths needs at least one path")
        elif scope["mode"] == "paths" and not (isinstance(scope.get("files"), list) and all(isinstance(x, str) for x in scope["files"])):
            errors.append("scope: mode paths needs `files`, the files init found under the reviewed paths")
        elif scope["mode"] == "paths":
            errors += scope_changes(scope, root, ignore)
        if scope["mode"] == "diff":
            diff = scope.get("diff")
            if not isinstance(diff, dict) or not text(diff.get("source")) or not isinstance(diff.get("files"), list):
                errors.append("scope: mode diff needs `diff` with `source` and `files`")
            else:
                errors += unknown_keys(diff, DIFF_KEYS, "scope.diff")
    inventory = ledger.get("evidence_inventory")
    if not isinstance(inventory, list) or not inventory:
        errors.append("`evidence_inventory` is empty: a review needs recorded source files")
        inventory = []
    records = []
    for index, entry in enumerate(inventory, 1):
        if not isinstance(entry, dict) or not text(entry.get("path")) or not isinstance(entry.get("sha256"), str):
            errors.append(f"evidence_inventory entry {index}: must be an object with `path` and `sha256`, as init wrote it")
        else:
            errors += unknown_keys(entry, INVENTORY_KEYS, f"evidence_inventory entry {index}")
            records.append(entry)
    recorded = {e["path"]: e for e in records}
    errors += stale_evidence(records, root)

    scans = ledger.get("scans")
    if not isinstance(scans, dict):
        errors.append("`scans` must be an object (sinks, secrets, dependencies; null when not run)")
        scans = {}
    errors += unknown_keys(scans, SCAN_KEYS, "scans")
    for kind, fmt in SCAN_FORMATS.items():
        if scans.get(kind) is not None and (not isinstance(scans[kind], dict) or scans[kind].get("format") != fmt):
            errors.append(f"scans.{kind}: not a {fmt} result")
            scans = {**scans, kind: None}
    if not scans.get("sinks"):
        warnings.append("no sink scan is recorded: candidates were not listed by find_security_sinks.py")
    items, required = scan_index(scans)
    for item_id, item in items.items():
        if item["scan"] in ("sinks", "secrets") and item["file"] not in recorded:
            warnings.append(f"{item_id}: {item['file']} is not in the evidence inventory")
    secrets, secret_errors = secret_values(scans, root)
    errors += secret_errors

    cwe_list = checklist["cwe"]
    path_required = set(checklist["path_required_cwes"])
    used: dict[str, list[str]] = {}
    findings = ledger.get("findings") if isinstance(ledger.get("findings"), list) else None
    if findings is None:
        errors.append("`findings` must be a list")
        findings = []
    seen_ids: set[str] = set()
    severity_count = {s: 0 for s in SEVERITIES}
    for index, finding in enumerate(findings, 1):
        if not isinstance(finding, dict):
            errors.append(f"finding {index}: must be an object")
            continue
        fid = text(finding.get("id")) or f"#{index}"
        where = f"finding {fid}"
        errors += unknown_keys(finding, FINDING_KEYS, where)
        if not text(finding.get("id")):
            errors.append(f"finding {index}: `id` is empty")
        elif fid in seen_ids:
            errors.append(f"{where}: id used twice")
        seen_ids.add(fid)
        for field in ("title", "fix"):
            if not text(finding.get(field)):
                errors.append(f"{where}: `{field}` is empty")
        cwe = text(finding.get("cwe"))
        if not CWE.match(cwe):
            errors.append(f"{where}: `cwe` must be a CWE id such as CWE-89; found {finding.get('cwe')!r}")
        elif cwe not in cwe_list:
            warnings.append(f"{where}: {cwe} is not in the checklist's verified CWE list; check the id on cwe.mitre.org")
        top10 = finding.get("top10")
        if top10 is not None and not (isinstance(top10, str) and TOP10.match(top10)):
            errors.append(f"{where}: `top10` must be A01 to A10 or null; found {top10!r}")
        elif cwe in cwe_list and cwe_list[cwe]["top10"] and top10 != cwe_list[cwe]["top10"]:
            warnings.append(f"{where}: OWASP Top 10:2025 maps {cwe} to {cwe_list[cwe]['top10']}, the ledger says {top10}")
        asvs = ASVS.match(text(finding.get("asvs")))
        if not asvs or not 1 <= int(asvs.group("chapter")) <= 17:
            errors.append(f"{where}: `asvs` must be an ASVS 5.0.0 ID such as V1.2.4 (chapters V1 to V17); found {finding.get('asvs')!r}")
        severity = finding.get("severity")
        if severity not in SEVERITIES:
            errors.append(f"{where}: severity must be one of {', '.join(SEVERITIES)}; found {severity!r}")
        else:
            severity_count[severity] += 1
            if severity == "P0" and finding.get("confidence") == "possible":
                warnings.append(f"{where}: P0 with confidence possible; P0 needs a demonstrated path, an exposed "
                                "credential or a missing authentication or authorization check")
        if finding.get("confidence") not in CONFIDENCES:
            errors.append(f"{where}: confidence must be one of {', '.join(CONFIDENCES)}; found {finding.get('confidence')!r}")
        errors += check_quote(finding.get("location"), f"{where} location", root, recorded)
        path = finding.get("path")
        if not isinstance(path, list):
            errors.append(f"{where}: `path` must be a list of steps (an empty list when the CWE needs no path)")
            path = []
        for step_index, step in enumerate(path, 1):
            at = f"{where} path step {step_index}"
            errors += check_quote(step, at, root, recorded, STEP_KEYS)
            if isinstance(step, dict) and step.get("role") not in ROLES:
                errors.append(f"{at}: role must be one of {', '.join(ROLES)}")
        roles = [s.get("role") for s in path if isinstance(s, dict)]
        if cwe in path_required:
            if "source" not in roles or "sink" not in roles:
                errors.append(f"{where}: {cwe} needs a path with at least a `source` step and a `sink` step")
            elif roles[0] != "source" or roles[-1] != "sink":
                errors.append(f"{where}: the path must start with the `source` step and end with the `sink` step")
        finding_refs = refs(finding.get("scan_ref"))
        if finding.get("scan_ref") not in (None, "", []) and not finding_refs:
            errors.append(f"{where}: `scan_ref` must be a scan id or a list of scan ids")
        secret_refs = []
        for ref in finding_refs:
            if ref not in items:
                errors.append(f"{where}: scan_ref {ref!r} is not an id in the recorded scans")
                continue
            used.setdefault(ref, []).append(where)
            if items[ref]["scan"] == "secrets":
                secret_refs.append(items[ref]["fingerprint"])
        given = sorted(set(refs(finding.get("secret_fingerprint"))))
        if secret_refs and given != sorted(set(secret_refs)):
            errors.append(f"{where}: `secret_fingerprint` must give the fingerprint of each referenced secret hit "
                          f"({', '.join(sorted(set(secret_refs)))})")
        elif given and not secret_refs:
            errors.append(f"{where}: `secret_fingerprint` needs a scan_ref to the secret hit it identifies")
        if cwe == "CWE-798" and not secret_refs:
            warnings.append(f"{where}: a hard-coded credential without a secret scan hit; make sure no quote contains the value")

    dismissed = ledger.get("dismissed_candidates") if isinstance(ledger.get("dismissed_candidates"), list) else None
    if dismissed is None:
        errors.append("`dismissed_candidates` must be a list")
        dismissed = []
    dismissed_ids: dict[str, int] = {}
    for index, entry in enumerate(dismissed, 1):
        where = f"dismissed candidate {index}"
        if not isinstance(entry, dict):
            errors.append(f"{where}: must be an object with scan_ref, reason and evidence")
            continue
        errors += unknown_keys(entry, DISMISSED_KEYS, where)
        ref = entry.get("scan_ref")
        if not isinstance(ref, str) or ref not in items:
            errors.append(f"{where}: scan_ref {ref!r} is not an id in the recorded scans")
        else:
            where = f"dismissed candidate {ref}"
            if ref not in required:
                errors.append(f"{where}: only scanner candidates are dismissed (sink hits, secret hits, packages with OSV records)")
            dismissed_ids[ref] = dismissed_ids.get(ref, 0) + 1
        if len(text(entry.get("reason"))) < 10:
            errors.append(f"{where}: `reason` must say why the candidate is not a weakness")
        evidence = entry.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{where}: needs at least one quoted `evidence` locator for the reason")
        else:
            for e_index, item in enumerate(evidence, 1):
                errors += check_quote(item, f"{where} evidence {e_index}", root, recorded)
    for ref, count in sorted(dismissed_ids.items()):
        if count > 1:
            errors.append(f"dismissed candidate {ref}: listed {count} times")
        if ref in used:
            errors.append(f"dismissed candidate {ref}: also referenced by {', '.join(used[ref])}; a candidate is either a finding or dismissed")
    unaccounted = sorted(required - set(used) - set(dismissed_ids))
    if unaccounted:
        shown = ", ".join(unaccounted[:20]) + (f" and {len(unaccounted) - 20} more" if len(unaccounted) > 20 else "")
        errors.append(f"{len(unaccounted)} scanner candidates are neither in a finding's scan_ref nor dismissed: {shown}")

    areas = {a["id"]: a for a in checklist["areas"]}
    coverage = ledger.get("coverage") if isinstance(ledger.get("coverage"), list) else None
    if coverage is None:
        errors.append("`coverage` must be a list with one entry per checklist area")
        coverage = []
    seen_areas: dict[str, int] = {}
    status_count = {s: 0 for s in COVERAGE}
    deps = scans.get("dependencies") or None
    for index, entry in enumerate(coverage, 1):
        if not isinstance(entry, dict):
            errors.append(f"coverage entry {index}: must be an object")
            continue
        area_id = entry.get("area")
        where = f"coverage {area_id}"
        seen_areas[area_id] = seen_areas.get(area_id, 0) + 1
        errors += unknown_keys(entry, COVERAGE_KEYS, where)
        if area_id not in areas:
            errors.append(f"{where}: not an area of checklist version {checklist['version']}")
            continue
        status = entry.get("status")
        if status not in COVERAGE:
            errors.append(f"{where}: status must be one of {', '.join(COVERAGE)}; found {status!r}")
            continue
        status_count[status] += 1
        if status == "reviewed" and not text(entry.get("checked")):
            errors.append(f"{where}: reviewed needs `checked` (what was inspected)")
        if status == "not-applicable" and not text(entry.get("reason")):
            errors.append(f"{where}: not-applicable needs a `reason`")
        if status == "not-assessable":
            errors += check_gap(entry.get("gap"), where)
        elif entry.get("gap") not in (None, {}):
            errors.append(f"{where}: only not-assessable carries a gap record")
        needs = areas[area_id].get("needs_scan")
        if needs == "secrets" and status == "reviewed" and not scans.get("secrets"):
            errors.append(f"{where}: reviewed needs the secret scan (scan_secrets.py) in the ledger")
        if needs == "dependencies-osv":
            answered = bool(deps) and deps["osv"].get("queried") and deps["osv"].get("status") == "ok" and \
                not any(p.get("status") == "UNAVAILABLE" for p in deps.get("packages", []))
            none_found = bool(deps) and not deps.get("packages")
            if status == "reviewed" and not answered:
                errors.append(f"{where}: reviewed needs list_dependencies.py --osv with every package answered; "
                              "otherwise mark it not-assessable with gap result UNAVAILABLE")
            if status == "not-applicable" and not none_found:
                errors.append(f"{where}: not-applicable only when the dependency scan found no packages; "
                              "otherwise mark it not-assessable")
            if status == "not-assessable" and not answered and isinstance(entry.get("gap"), dict) and \
                    entry["gap"].get("result") != "UNAVAILABLE":
                errors.append(f"{where}: the dependency vulnerability lookup did not run or failed: gap result must be UNAVAILABLE")
    for area_id in areas:
        if seen_areas.get(area_id, 0) == 0:
            errors.append(f"coverage {area_id}: missing from the ledger")
        elif seen_areas[area_id] > 1:
            errors.append(f"coverage {area_id}: listed {seen_areas[area_id]} times")

    limits = ledger.get("scope_limits")
    if not isinstance(limits, list) or not all(text(l) for l in limits):
        errors.append("`scope_limits` must be a list of non-empty texts")
    elif not limits:
        warnings.append("no scope limits recorded; state what was not reviewed")
    errors += leaks(written_text(ledger), secrets, "ledger")
    errors += verdict_text(ledger)
    facts = {**severity_count, "findings": len(findings), "dismissed": len(dismissed),
             "candidates": len(required), **{f"coverage_{k}": v for k, v in status_count.items()}}
    return errors, warnings, facts


# ---------------------------------------------------------------- rendering

def render_markdown(ledger: dict, checklist: dict) -> str:
    cwe_list, top10 = checklist["cwe"], checklist["top10"]
    areas = {a["id"]: a for a in checklist["areas"]}
    scans = ledger["scans"]
    items, required = scan_index(scans)
    scope = ledger["scope"]
    out = [f"# Code security review: {collapse(ledger['target']['name'])}", "", "## Scope", ""]
    if text(ledger["target"].get("description")):
        out += [collapse(ledger["target"]["description"]), ""]
    if scope["mode"] == "paths":
        out.append("Reviewed paths: " + ", ".join(f"`{p}`" for p in scope["paths"]))
    else:
        out.append(f"Reviewed change: {collapse(scope['diff']['source'])} ({len(scope['diff']['files'])} changed files)")
    out += [f"Evidence: {len(ledger['evidence_inventory'])} files under the review root, SHA-256 recorded when the review started.",
            f"Checklist: reviewing-code-security checklist version {ledger['checklist_version']} "
            f"({len(checklist['areas'])} areas, mapped to OWASP ASVS 5.0.0).", "", "Scope limits:"]
    out += [f"- {collapse(l)}" for l in ledger["scope_limits"]] or ["- none recorded"]

    findings = ledger["findings"]
    order = {s: i for i, s in enumerate(SEVERITIES)}
    out += ["", "## Summary", "", "| Severity | Findings |", "| --- | --- |"]
    for severity in SEVERITIES:
        ids = ", ".join(f["id"] for f in findings if f["severity"] == severity) or "-"
        out.append(f"| {severity} | {sum(1 for f in findings if f['severity'] == severity)}: {ids} |")
    status = {s: [c for c in ledger["coverage"] if c["status"] == s] for s in COVERAGE}
    out += ["", f"Scanner candidates: {len(required)}; in findings: {len(required & {r for f in findings for r in refs(f.get('scan_ref'))})}; "
                f"dismissed: {len(ledger['dismissed_candidates'])}.",
            f"Coverage: {len(status['reviewed'])} areas reviewed, {len(status['not-applicable'])} not applicable, "
            f"{len(status['not-assessable'])} not assessable."]

    def where(item: dict) -> str:
        return f"`{item['source']}:{item['locator'].replace('L', '')}`: \"{collapse(item['quote'])}\""

    out += ["", "## Findings", ""]
    if not findings:
        out += ["No finding was recorded in the reviewed scope. This is not a statement that the scope has no weaknesses; "
                "see the coverage and the limits below.", ""]
    groups = sorted({f.get("top10") or "" for f in findings}, key=lambda g: (g == "", g))
    for group in groups:
        out += [f"### {group} {top10[group]}" if group else "### Not mapped to an OWASP Top 10:2025 category", ""]
        for finding in sorted((f for f in findings if (f.get("top10") or "") == group),
                              key=lambda f: (order[f["severity"]], f["id"])):
            name = cwe_list.get(finding["cwe"], {}).get("name")
            out += [f"#### {finding['id']} [{finding['severity']}, {finding['confidence']}] {collapse(finding['title'])}", "",
                    f"- Weakness: {finding['cwe']}" + (f" {name}" if name else "") + f"; ASVS {finding['asvs']}",
                    f"- Location: {where(finding['location'])}"]
            if finding["path"]:
                out.append("- Path from untrusted input to the sink:")
                for number, step in enumerate(finding["path"], 1):
                    note = f" ({collapse(step['note'])})" if text(step.get("note")) else ""
                    out.append(f"  {number}. {step['role']}: {where(step)}{note}")
            if text(finding.get("rationale")):
                out.append(f"- Rationale: {collapse(finding['rationale'])}")
            out.append(f"- Fix: {collapse(finding['fix'])}")
            if refs(finding.get("scan_ref")):
                out.append("- Scanner candidates: " + ", ".join(f"`{r}`" for r in refs(finding["scan_ref"])))
            if refs(finding.get("secret_fingerprint")):
                out.append("- Secret fingerprint: " + ", ".join(f"`{f}`" for f in refs(finding["secret_fingerprint"])) +
                           " (the value is not reproduced; rotate it and remove it from the code and the history)")
            out.append("")

    out += ["", "## Dismissed scanner candidates", ""]
    if not ledger["dismissed_candidates"]:
        out.append("None.")
    for entry in sorted(ledger["dismissed_candidates"], key=lambda e: e["scan_ref"]):
        item = items[entry["scan_ref"]]
        label = item.get("cwe") or ("CWE-798" if item["scan"] == "secrets" else "CWE-1395")
        out.append(f"- `{entry['scan_ref']}` ({label}): {collapse(entry['reason'])}")
        out += [f"  - Evidence: {where(e)}" for e in entry["evidence"]]

    out += ["", "## Coverage", "", "| Area | Status | Basis |", "| --- | --- | --- |"]
    for entry in sorted(ledger["coverage"], key=lambda c: list(areas).index(c["area"])):
        basis = {"reviewed": entry.get("checked"), "not-applicable": entry.get("reason"),
                 "not-assessable": (entry.get("gap") or {}).get("claim")}[entry["status"]]
        out.append(f"| {entry['area']}: {areas[entry['area']]['title']} | {entry['status']} | {collapse(basis or '').replace('|', '/')} |")
    gaps = status["not-assessable"]
    if gaps:
        out += ["", "### Coverage gaps", ""]
        for entry in gaps:
            gap = entry["gap"]
            out += [f"GAP: {collapse(gap['claim'])}", f"- Checked: {collapse(gap['checked'])}",
                    f"- Result: {gap['result']}", f"- Would establish: {collapse(gap['would_establish'])}", ""]

    out += ["", "## Dependency check", ""]
    deps = scans.get("dependencies")
    if not deps:
        out.append("Not run: no dependency list is recorded in the ledger.")
    else:
        summary, run = deps["summary"], deps["osv"]
        out.append(f"Packages listed: {summary['packages']} ({summary['pinned']} pinned) from "
                   f"{', '.join(f'`{f}`' for f in deps['files_parsed']) or 'no dependency files'}.")
        if not run.get("queried"):
            out.append("OSV lookup: not run (it sends package names and versions to osv.dev and needs the user's permission).")
        elif run.get("status") != "ok":
            out.append(f"OSV lookup: UNAVAILABLE ({collapse(str(run.get('error')))}); the packages were not checked.")
        else:
            out.append(f"OSV lookup: {summary['osv-records']} packages with OSV records, {summary['no-osv-record']} "
                       f"without a record for their version, {summary['not-queried']} not queried (no exact version).")
        for package in deps["packages"]:
            if package.get("status") == "osv-records":
                out.append(f"- `{package['id']}` (`{package['file']}`): {', '.join(package['vulns'])}")

    out += ["", "## Scanner runs", ""]
    sinks, secrets = scans.get("sinks"), scans.get("secrets")
    out.append(f"- Sink and source patterns: " + (
        f"rules version {sinks['rules_version']}, {sinks['summary']['files_scanned']} files, "
        f"{sinks['summary']['sinks']} candidates, {sinks['summary']['sources']} source hits, "
        f"{sinks['summary']['skipped']} paths skipped." if sinks else "not run."))
    out.append(f"- Secrets: " + (
        f"{secrets['summary']['files_scanned']} files, {secrets['summary']['hits']} candidates, "
        f"{secrets['summary']['skipped']} paths skipped." if secrets else "not run."))
    out += ["", "## What this review does not establish", "", STATEMENT, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def receipt_target(output: Path, explicit: Path | None) -> Path:
    try:
        return common.token_receipt_path(output.resolve().with_name(f"{output.name}.{CHECK}.receipt.json"), explicit, "security-review")
    except ValueError as exc:
        raise UsageError(str(exc)) from None


# ---------------------------------------------------------------- commands

def resolve_root(args: argparse.Namespace, ledger: object) -> Path:
    if getattr(args, "root", None):
        return args.root.resolve()
    if isinstance(ledger, dict) and text(ledger.get("evidence_root")):
        return Path(ledger["evidence_root"])
    raise UsageError("no review root: pass --root")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    i = sub.add_parser("init")
    i.add_argument("--output", type=Path, required=True)
    i.add_argument("--root", type=Path, required=True)
    i.add_argument("--target", required=True)
    i.add_argument("--path", action="append", default=[], help="reviewed path, relative to --root")
    i.add_argument("--diff", help="the reviewed change, for example `git diff main...HEAD`")
    i.add_argument("--changes", type=Path, help="change inventory JSON from change_inventory.py (with --diff)")
    i.add_argument("--evidence", type=Path, nargs="+")
    i.add_argument("--exclude", action="append", default=[])
    i.add_argument("--sinks", type=Path)
    i.add_argument("--secrets", type=Path)
    i.add_argument("--deps", type=Path)
    c = sub.add_parser("check")
    c.add_argument("--ledger", type=Path, required=True)
    c.add_argument("--root", type=Path)
    c.add_argument("--json", action="store_true")
    r = sub.add_parser("render")
    r.add_argument("--ledger", type=Path, required=True)
    r.add_argument("--output", type=Path, required=True)
    r.add_argument("--root", type=Path)
    r.add_argument("--receipt-out", type=Path)
    d = sub.add_parser("checks-doc")
    d.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except UsageError as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return common.EXIT_USAGE
    except (OSError, UnicodeDecodeError, common.InvalidJSON, scan_common.ScanError) as exc:
        common.report({"check": CHECK, "result": "unavailable", "errors": [f"the check did not run: {exc}"]},
                      getattr(args, "json", False))
        return common.EXIT_UNAVAILABLE


def init(args: argparse.Namespace) -> int:
    if args.output.exists():
        raise UsageError(f"{args.output} exists; use a fresh file name")
    checklist = load_checklist()
    root = args.root.resolve()
    if not root.is_dir():
        raise UsageError(f"--root {root} is not a folder")
    if not args.target.strip():
        raise UsageError("--target must be non-empty")
    if bool(args.path) == bool(args.diff):
        raise UsageError("give either --path (one or more reviewed paths) or --diff with --changes")
    patterns = DEFAULT_EXCLUDES + args.exclude
    if args.diff:
        if not args.changes:
            raise UsageError("--diff needs --changes (the change inventory from change_inventory.py)")
        files = sorted(scan_common.load_changes(args.changes))
        scope = {"mode": "diff", "paths": [], "diff": {"source": args.diff.strip(),
                                                      "change_inventory": str(args.changes.resolve()), "files": files},
                 "files": None, "exclude": patterns}
    else:
        paths = []
        for item in args.path:
            resolved = (root / item).resolve() if not Path(item).is_absolute() else Path(item).resolve()
            if not resolved.exists():
                raise UsageError(f"--path {item} does not exist under {root}")
            try:
                paths.append(resolved.relative_to(root).as_posix() or ".")
            except ValueError:
                raise UsageError(f"--path {item} is outside --root {root}") from None
        scope = {"mode": "paths", "paths": paths, "diff": None,
                 "files": scope_files(paths, root, patterns, [args.output]), "exclude": patterns}
    evidence = inventory_entries(args.evidence or [root], root, patterns)
    if not evidence:
        raise UsageError("the evidence paths contain no files")
    secrets = load_scan(args.secrets, "secrets", root)
    sinks = load_scan(args.sinks, "sinks", root)
    if sinks:
        redact_sink_text(sinks, secrets, root)
    scans = {"sinks": sinks, "secrets": secrets, "dependencies": load_scan(args.deps, "dependencies", root)}
    common.write_json(args.output, skeleton(checklist, root, args.target.strip(), scope, evidence, scans))
    _, required = scan_index(scans)
    print(f"ledger with {len(checklist['areas'])} coverage areas, {len(evidence)} evidence files and "
          f"{len(required)} scanner candidates to account for -> {args.output}")
    return common.EXIT_PASS


def run(args: argparse.Namespace) -> int:
    if args.command == "checks-doc":
        checklist = load_checklist()
        problems = checklist_errors(checklist)
        if problems:
            common.report({"check": CHECK, "result": "fail", "subject": str(CHECKLIST), "errors": problems}, False)
            return common.EXIT_FAIL
        target, content = CHECKLIST.with_name("checklist.md"), checklist_markdown(checklist)
        current = target.read_text(encoding="utf-8") if target.is_file() else None
        if current == content:
            print("PASS checks-doc" if args.check else "checklist document current")
            return common.EXIT_PASS
        if args.check:
            common.report({"check": CHECK, "result": "fail", "subject": "checks-doc",
                           "errors": [f"{target.name} is out of date; run checks-doc"]}, False)
            return common.EXIT_FAIL
        target.write_text(content, encoding="utf-8")
        print(f"wrote {target}")
        return common.EXIT_PASS
    if args.command == "init":
        return init(args)

    ledger = common.read_json(args.ledger)
    root = resolve_root(args, ledger)
    checklist = load_checklist()
    own = [args.ledger] + ([args.output, receipt_target(args.output.resolve(), args.receipt_out)] if args.command == "render" else [])
    errors, warnings, facts = validate(ledger, checklist, root, own)
    result = {"check": CHECK, "subject": str(args.ledger), "result": "fail" if errors else "pass",
              "errors": errors, "warnings": warnings, "facts": facts}
    if args.command == "check" or errors:
        if args.command == "render" and errors:
            result["errors"] = ["the ledger is invalid; no report was written"] + errors
        common.report(result, getattr(args, "json", False))
        return common.EXIT_FAIL if errors else common.EXIT_PASS

    body = render_markdown(ledger, checklist)
    secrets, _ = secret_values(ledger["scans"], root)
    leaked = leaks(mask_identifiers(body, ledger), secrets, "report")
    if leaked:
        common.report({**result, "result": "fail", "errors": ["no report was written"] + leaked}, False)
        return common.EXIT_FAIL
    output = args.output.resolve()
    target = receipt_target(output, args.receipt_out)
    files = [root / e["path"] for e in ledger["evidence_inventory"]]
    # The report and its receipt must never replace the ledger, the checklist or a reviewed file.
    read = [args.ledger, CHECKLIST] + files
    problem = common.unsafe_output(output, read + [target], "the report") or common.unsafe_output(target, read, "the receipt")
    if problem:
        raise UsageError(problem)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(body + common.RESULT_TOKEN.format(check=CHECK, receipt=target) + "\n", encoding="utf-8")
    receipt = common.make_receipt(check=CHECK, contract=None,
                                  inputs={"ledger": [args.ledger], "checklist": [CHECKLIST], "evidence": files,
                                          "rendered": [output]},
                                  passed=True, errors=[], warnings=warnings, facts={**facts, "root": str(root)})
    common.write_receipt(target, receipt)
    common.report({**result, "subject": str(output), "receipt": str(target)}, False)
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
