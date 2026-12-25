#!/usr/bin/env python3
"""Check the Engineering Quality Gate's handoffs and compute its final result from them.

Standard library only; Python 3.9 or later. Run with absolute paths (references/handoff-schema.md
defines every file).

Usage:
    python3 gate_findings.py select   --select SELECT.json [--json]
    python3 gate_findings.py pass     --step STEP --handoff HANDOFF.json --report REPORT.md --root DIR
                                      [--select SELECT.json] [--earlier HANDOFF.json] [--json]
    python3 gate_findings.py assemble --select SELECT.json --pass HANDOFF.json [--pass HANDOFF.json]
                                      --root DIR --out-json FINAL.json --out-md FINAL.md [--verify] [--json]

select    Checks the route selection: a known route that answers exactly the reviews the request asks
          for (or, when no route does, the route that answers the most of them, with each review it
          leaves out routed), and the requests routed outside the gate (unique ids, known targets).
pass      Checks one pass handoff (architecture-pass, implementation-pass or code-quality-pass)
          against the reviewed project and the specialist report it names: every `path:line` locator
          of a finding is also cited in the report (locators only; the rest of the report is not
          compared), and every finding has a unique
          id, its pass, a severity, a category of that pass, at least one `path:line` locator inside
          --root whose lines exist, a recommendation and a status. Code-quality findings carry the
          specialist's own class (`fix`: required or optional), which this tool maps to a severity
          (SEVERITY_OF_FIX). With --select, ids must differ from the routed requests and routed
          targets must not be a pass of the route; with --earlier (the previous pass's handoff), ids
          must be new and `resolved` may close only findings still open there, and only in a pass that
          has a result. `no-findings` with a `core` gap, or a result when the report itself starts with
          a stop, is refused. A report locator cites a handoff locator only for the same file under
          --root (an absolute path into another project with the same ending does not).
assemble  Runs every check above on the selection and the route's pass handoffs, in route order, and
          computes the final result: findings by pass, carried (open) findings, resolved findings with
          their recorded resolution, routed findings and requests with their targets, every gap, and
          `outcome` `stopped` exactly when every pass ended with `evidence-missing`. It writes the
          result as JSON (format andy-agent-skills/quality-gate-result) and as Markdown. The result
          records the SHA-256 of every file it was computed from (selection, handoffs, reports, cited
          files, evidence files), so the same inputs give the same bytes and a changed input changes
          them. With --verify it writes nothing: it computes the result again and compares it with the
          files at --out-json and --out-md (exit 0 current, 1 stale).

Every output path is checked before anything is written: an output that is, or resolves to (relative
alias, symlink, hard link), any file the command reads, or the other output, is refused with a usage
error. Outputs are replaced atomically and never written through a symlink.

What a pass shows: the handoffs are complete, each names its report and the report is not empty, a pass
with a result (`findings` or `no-findings`) has its own evidence in the selection (evidence listed for
another pass does not count; `pass` checks it when given --select, `assemble` always), every finding
locator is cited in that report, and the cited lines exist. It does not show that a finding says what the report says, that
no finding of the report was left out, or that a finding is correct. Exit status: 0 pass, 1 refused (or stale), 2 usage,
3 an input could not be read.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)
import check_answer  # noqa: E402  (same folder: the stop markers of output_conventions.json)

RESULT_FORMAT = "andy-agent-skills/quality-gate-result"
PASS_OF_STEP = {"architecture-pass": "architecture", "implementation-pass": "implementation",
                "code-quality-pass": "code-quality"}
STEP_OF_PASS = {p: s for s, p in PASS_OF_STEP.items()}
# The routes and the passes each runs, in order (references/routing.md).
ROUTES = {
    "architecture-only": ["architecture"],
    "implementation-only": ["implementation"],
    "architecture-then-implementation": ["architecture", "implementation"],
    "code-quality-only": ["code-quality"],
    "architecture-then-code-quality": ["architecture", "code-quality"],
}
REVIEWS = ("architecture", "implementation", "code-quality")
CATEGORIES = {
    "architecture": {"Layering", "Dependency Direction", "Boundary Leakage", "Interface Contract",
                     "State Ownership", "Coupling"},
    "implementation": {"Correctness", "Compatibility", "Reliability", "Maintainability", "Performance",
                       "Security Controls"},
    "code-quality": None,  # reviewing-code-best-practices names its own areas; any non-empty category
}
# reviewing-code-best-practices rates no severity; it separates required fixes (its section C) from
# optional improvements (section H). The gate maps that class to its own scale; it never assigns P0.
SEVERITY_OF_FIX = {"required": "P1", "optional": "P2"}
# Target reviews for findings outside the gate. The value is the skill of this repository that performs
# the review, or None when the repository has no such skill. references/routing.md explains each one.
ROUTE_TARGETS = {
    "architecture-boundaries": "reviewing-architecture-boundaries",
    "implementation-against-docs": "checking-implementation-against-docs",
    "code-quality": "reviewing-code-best-practices",
    "test-coverage-and-regression": "assessing-change-test-adequacy",
    "refactor-planning": "planning-behavior-preserving-refactors",
    "unit-test-generation": "generating-unit-tests",
    "ui-ux-review": "reviewing-ui-ux",
    "seo-review": "reviewing-website-seo",
    "analytics-tracking": "auditing-ga4-funnel-tracking",
    "security-review": "reviewing-code-security",
    "performance-review": None,
}
TARGET_OF_REVIEW = {"architecture": "architecture-boundaries", "implementation": "implementation-against-docs",
                    "code-quality": "code-quality"}
OUTCOMES = {"findings", "no-findings", "evidence-missing"}
STATUSES = {"open", "resolved", "routed"}
SEVERITIES = ("P0", "P1", "P2")
GAP_FIELDS = ("claim", "checked", "result", "would_establish")
GAP_RESULTS = {"UNAVAILABLE", "NOT FOUND"}
LOCATOR = re.compile(r"^(?P<path>[^\s:][^:]*?):(?P<a>\d+)(?:-(?P<b>\d+))?$")


class Refused(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def line_count(path: Path) -> int:
    data = path.read_bytes()
    return data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)


def load_object(path: Path) -> dict:
    value = common.read_json(path)
    if not isinstance(value, dict):
        raise common.InvalidJSON(f"{path}: not a JSON object")
    return value


def check_gaps(gaps: object, where: str) -> list[str]:
    if not isinstance(gaps, list):
        return [f"{where}: `gaps` must be a list"]
    errors = []
    for number, gap in enumerate(gaps, 1):
        if not isinstance(gap, dict):
            errors.append(f"{where}: gap {number} must be an object")
            continue
        for field in GAP_FIELDS:
            if not nonempty(gap.get(field)):
                errors.append(f"{where}: gap {number} has no `{field}`")
        if gap.get("result") not in GAP_RESULTS:
            errors.append(f"{where}: gap {number} result must be UNAVAILABLE or NOT FOUND, found {gap.get('result')!r}")
        if not isinstance(gap.get("core"), bool):
            errors.append(f"{where}: gap {number} needs `core`: true when the pass's result depends on it")
    return errors


# ---------------------------------------------------------------- route selection

def scope_problems(route: str, requested: object, routed: object) -> list[str]:
    """Why the route does not answer the requested reviews; empty when it does.

    A route answers the request when its passes are exactly the requested reviews. When no route does
    (implementation and code quality together), the route that answers the most of the request may run,
    and each requested review it leaves out must be routed to that review's target."""
    if not isinstance(requested, list) or not requested or any(r not in REVIEWS for r in requested) \
            or len(set(requested)) != len(requested):
        return [f"`requested_reviews` must list, once each, every review the request asks for, from: "
                f"{', '.join(REVIEWS)}; found {requested!r}"]
    asked, covered = set(requested), set(ROUTES[route])
    if covered == asked:
        return []
    exact = [r for r, passes in ROUTES.items() if set(passes) == asked]
    if exact:
        return [f"route {route!r} answers {sorted(covered)}, but the request asks {sorted(asked)}; "
                f"choose the route that answers exactly those: {', '.join(exact)}"]
    if not covered <= asked:
        return [f"route {route!r} answers {sorted(covered)}, which is not part of the request {sorted(asked)}"]
    larger = [r for r, passes in ROUTES.items() if covered < set(passes) <= asked]
    if larger:
        return [f"route {route!r} answers {sorted(covered)}, but route(s) {', '.join(larger)} answer more of "
                f"the request {sorted(asked)}; choose one of them"]
    targets = {i.get("route_to") for i in routed if isinstance(i, dict)} if isinstance(routed, list) else set()
    return [f"no route answers all of {sorted(asked)}: route the {review} review in `routed_requests` "
            f"with `route_to` {TARGET_OF_REVIEW[review]!r}, or choose another route"
            for review in REVIEWS if review in asked - covered and TARGET_OF_REVIEW[review] not in targets]


def check_select(select: dict) -> list[str]:
    errors = []
    route = select.get("route")
    if route not in ROUTES:
        return [f"`route` must be one of {', '.join(ROUTES)}, found {route!r}"]
    for field in ("dominant_question", "route_reason"):
        if not nonempty(select.get(field)):
            errors.append(f"select: no `{field}`")
    errors += scope_problems(route, select.get("requested_reviews"), select.get("routed_requests"))
    evidence = select.get("evidence")
    if not isinstance(evidence, dict) or any(not isinstance(v, list) or any(not nonempty(e) for e in v)
                                             for v in evidence.values()):
        errors.append("select: `evidence` must map each pass to a list of paths or URLs")
    else:
        for item in (e for v in evidence.values() for e in v):
            if "://" not in item and not (Path(item).is_absolute() and Path(item).exists()):
                errors.append(f"select: evidence {item!r} is not a URL or the absolute path of a file or folder")
    requests = select.get("routed_requests")
    if not isinstance(requests, list):
        errors.append("select: `routed_requests` must be a list (empty when nothing is routed)")
        requests = []
    seen: set[str] = set()
    for number, request in enumerate(requests, 1):
        if not isinstance(request, dict) or not nonempty(request.get("id")) or not nonempty(request.get("request")):
            errors.append(f"select: routed request {number} needs `id` and `request`")
            continue
        if request["id"] in seen:
            errors.append(f"select: routed request id {request['id']} is used twice; give every request its own id")
        seen.add(request["id"])
        target = request.get("route_to")
        if target not in ROUTE_TARGETS:
            errors.append(f"select: routed request {request['id']}: `route_to` must be one of {', '.join(ROUTE_TARGETS)}")
        elif target in {TARGET_OF_REVIEW[p] for p in ROUTES[route]}:
            errors.append(f"select: routed request {request['id']}: {target!r} is a pass of route {route!r}; "
                          "the pass answers it, so do not route it")
    return errors


# ---------------------------------------------------------------- one pass

def report_stop(report_text: str) -> str | None:
    """The stop marker that opens the specialist's report (`INSUFFICIENT_EVIDENCE: ...` or a HANDS UP
    line, as check_answer.py defines them), or None when the report gives a result."""
    first = next((line for line in report_text.splitlines() if line.strip()), "")
    return check_answer.stop_marker(first.strip(), check_answer.load_conventions())


def open_ids(handoff: dict) -> set[str]:
    return {str(f["id"]) for f in handoff.get("findings") or []
            if isinstance(f, dict) and f.get("id") and f.get("status") == "open"}


def check_pass(step: str, handoff: dict, report: Path, root: Path, select: dict | None,
               earlier: dict | None) -> tuple[list[str], list[Path]]:
    """Every problem of one pass handoff, and the files its locators cite (inside `root`)."""
    errors: list[str] = []
    cited: list[Path] = []
    expected_pass = PASS_OF_STEP.get(step)
    if expected_pass is None:
        return [f"{step!r} is not a review pass; passes: {', '.join(PASS_OF_STEP)}"], cited
    route_passes = {expected_pass}
    taken: set[str] = set()  # ids already used in this run
    if select is not None and select.get("route") in ROUTES:
        route_passes = set(ROUTES[select["route"]])
        if expected_pass not in route_passes:
            errors.append(f"step {step!r} is not a pass of route {select['route']!r}")
        taken |= {str(r.get("id")) for r in select.get("routed_requests") or [] if isinstance(r, dict) and r.get("id")}
    if earlier is not None:
        taken |= {str(f.get("id")) for f in earlier.get("findings") or [] if isinstance(f, dict) and f.get("id")}
    if handoff.get("pass") != expected_pass:
        errors.append(f"`pass` must be {expected_pass!r} for step {step!r}, found {handoff.get('pass')!r}")
    outcome = handoff.get("outcome")
    if outcome not in OUTCOMES:
        errors.append(f"`outcome` must be one of {', '.join(sorted(OUTCOMES))}, found {outcome!r}")
    report_file = handoff.get("report_file")
    if not nonempty(report_file) or not common.same_file(Path(report_file), report):
        errors.append(f"`report_file` must name the specialist report {report}")
    findings = handoff.get("findings")
    if not isinstance(findings, list):
        errors.append("`findings` must be a list")
        findings = []
    errors += check_gaps(handoff.get("gaps"), "handoff")
    sources: list = []
    if expected_pass == "implementation":
        sources = handoff.get("sources")
        if not isinstance(sources, list) or any(not nonempty(s) for s in sources):
            errors.append("`sources` must list the authoritative sources the implementation pass used")
            sources = []
        elif not sources and outcome in ("findings", "no-findings"):
            # A conformance result, clean or not, rests on the official guidance it was checked against.
            errors.append(f"outcome `{outcome}` of the implementation pass needs at least one authoritative "
                          "source in `sources`; without one, report `evidence-missing` with a `core` gap")
    report_text = report.read_text(encoding="utf-8", errors="replace")
    if not report_text.strip():
        errors.append(f"the specialist report is empty ({report}); a pass result comes from the specialist's saved "
                      "report: run the specialist pass again and save its report unchanged")
    if select is not None and outcome in ("findings", "no-findings"):
        own = (select.get("evidence") or {}).get(expected_pass) if isinstance(select.get("evidence"), dict) else None
        if not isinstance(own, list) or not own:
            errors.append(f"the {expected_pass} pass has no evidence in the route selection; outcome `{outcome}` rests on "
                          f"the material that pass reviewed: list it under `evidence.{expected_pass}`, or report "
                          "`evidence-missing` with a `core` gap")
    seen: set[str] = set()
    for number, finding in enumerate(findings, 1):
        if not isinstance(finding, dict):
            errors.append(f"finding {number} must be an object")
            continue
        fid = finding.get("id")
        at = f"finding {fid or number}"
        if not nonempty(fid):
            errors.append(f"finding {number} has no `id`")
        elif fid in seen or fid in taken:
            errors.append(f"{at}: id is used twice in this run (findings and routed requests); give each its own id")
        seen.add(str(fid))
        if finding.get("pass") != expected_pass:
            errors.append(f"{at}: `pass` must be {expected_pass!r}; findings stay with the pass that found them")
        if expected_pass == "code-quality":
            fix = finding.get("fix")
            if fix not in SEVERITY_OF_FIX:
                errors.append(f"{at}: `fix` must be `required` (the report's required fixes) or `optional` "
                              f"(its optional improvements), found {fix!r}; the gate maps it to a severity")
            elif "severity" in finding and finding["severity"] != SEVERITY_OF_FIX[fix]:
                errors.append(f"{at}: severity {finding['severity']!r} is not the gate's mapping of a {fix} fix "
                              f"({SEVERITY_OF_FIX[fix]}); leave `severity` out, the tool assigns it")
        elif finding.get("severity") not in SEVERITIES:
            errors.append(f"{at}: severity must be P0, P1 or P2 as the specialist assigned it, found {finding.get('severity')!r}")
        status = finding.get("status")
        if status not in STATUSES:
            errors.append(f"{at}: status must be open, resolved or routed, found {status!r}")
        category = finding.get("category")
        allowed = CATEGORIES[expected_pass]
        if not nonempty(category):
            errors.append(f"{at}: no `category`")
        elif allowed is not None and status != "routed" and category not in allowed:
            errors.append(f"{at}: category {category!r} is not one of {', '.join(sorted(allowed))}")
        if not nonempty(finding.get("recommendation")):
            errors.append(f"{at}: no `recommendation`")
        if expected_pass == "implementation" and status != "routed":
            if not nonempty(finding.get("source")):
                errors.append(f"{at}: an implementation finding names the authoritative `source` it rests on")
            elif finding.get("source") not in sources:
                errors.append(f"{at}: its `source` {finding.get('source')!r} is not one of the pass's `sources`")
        evidence = finding.get("evidence")
        if not isinstance(evidence, list) or not evidence or any(not nonempty(e) for e in evidence):
            errors.append(f"{at}: `evidence` must be a non-empty list of strings")
            evidence = []
        locators = [LOCATOR.match(e.strip()) for e in evidence if isinstance(e, str)]
        if evidence and not any(locators):
            errors.append(f"{at}: evidence needs at least one `path:line` locator")
        parsed = [(m.group("path"), int(m.group("a")), int(m.group("b") or m.group("a"))) for m in filter(None, locators)]
        for shown in common.locators_not_in_report(parsed, report_text, root):
            errors.append(f"{at}: {shown} is not cited in the specialist report {report.name}; a handoff finding comes "
                          "from the report: copy its locator, or run the specialist pass again")
        for match in filter(None, locators):
            path = (root / match.group("path")).resolve()
            if path != root and root not in path.parents:
                errors.append(f"{at}: {match.group(0)} is outside the reviewed project {root}; cite a file inside it")
                continue
            if not path.is_file():
                errors.append(f"{at}: {match.group(0)} names no file under {root}")
                continue
            a, b = int(match.group("a")), int(match.group("b") or match.group("a"))
            total = line_count(path)
            if a < 1 or b < a or b > total:
                errors.append(f"{at}: {match.group(0)}: the file has {total} lines")
            else:
                cited.append(path)
        if status == "routed":
            target = finding.get("route_to")
            if target not in ROUTE_TARGETS:
                errors.append(f"{at}: a routed finding needs `route_to`, one of {', '.join(ROUTE_TARGETS)}")
            elif target in {TARGET_OF_REVIEW[p] for p in route_passes}:
                errors.append(f"{at}: {target!r} is a pass of this route; record the finding in that pass instead of routing it")
        if status == "resolved" and not nonempty(finding.get("resolution")):
            errors.append(f"{at}: a resolved finding needs `resolution`")
    if outcome == "findings" and not findings:
        errors.append("outcome `findings` needs at least one finding")
    if outcome in ("no-findings", "evidence-missing") and findings:
        errors.append(f"outcome `{outcome}` lists no findings")
    core_gap = any(isinstance(g, dict) and g.get("core") is True for g in handoff.get("gaps") or [])
    if outcome == "evidence-missing" and not core_gap:
        errors.append("outcome `evidence-missing` needs at least one gap with `core`: true")
    if outcome == "no-findings" and core_gap:
        # A core gap is one the pass's result depends on: a clean result cannot rest on missing evidence.
        errors.append("outcome `no-findings` with a `core` gap: the pass's result depends on evidence it does not "
                      "have; report `evidence-missing`, or mark the gap `core`: false if the result does not depend on it")
    stop = report_stop(report_text)
    if stop and outcome in ("findings", "no-findings"):
        errors.append(f"the specialist report stops (`{stop}`), but the handoff reports outcome `{outcome}`; a stopped "
                      "review establishes no result: report `evidence-missing` with its `core` gap")
    resolved = handoff.get("resolved", [])
    if resolved:
        if outcome not in ("findings", "no-findings"):
            # A pass that ended without its evidence re-checked nothing; its closures would be unsupported.
            errors.append(f"`resolved` closes earlier findings, but this pass ended with `{outcome}` and established "
                          "nothing; leave the findings open, or close them in a pass that has its evidence")
        elif earlier is None:
            errors.append("`resolved` closes findings of an earlier pass: give that pass's handoff with --earlier "
                          "(the first pass of a route has none)")
        else:
            still_open, closed = open_ids(earlier), set()
            for item in resolved if isinstance(resolved, list) else [None]:
                if not isinstance(item, dict) or not nonempty(item.get("id")) or not nonempty(item.get("reason")):
                    errors.append("every `resolved` entry needs `id` and `reason`")
                elif item["id"] not in still_open:
                    errors.append(f"`resolved` names {item['id']}, which is not an open finding of the earlier pass")
                elif item["id"] in closed:
                    errors.append(f"`resolved` names {item['id']} twice")
                else:
                    closed.add(item["id"])
    return errors, sorted(set(cited))


# ---------------------------------------------------------------- the final result

def finding_view(finding: dict, step: str) -> dict:
    view = {"id": finding["id"], "from_step": step,
            "severity": SEVERITY_OF_FIX[finding["fix"]] if PASS_OF_STEP[step] == "code-quality" else finding["severity"],
            "category": finding["category"], "evidence": finding["evidence"],
            "recommendation": finding["recommendation"], "status": finding["status"]}
    for key in ("fix", "source", "route_to", "resolution"):
        if key in finding:
            view[key] = finding[key]
    return view


def evidence_files(select: dict) -> list[Path]:
    files = {Path(e).resolve() for v in (select.get("evidence") or {}).values() for e in v
             if "://" not in e and Path(e).is_file()}
    return sorted(files)


def build_final(select_path: Path, handoff_paths: list[Path], root: Path) -> tuple[dict, list[tuple[str, Path]]]:
    """The final result and every file it was computed from (role, path). Refused on any problem."""
    select = load_object(select_path)
    errors = check_select(select)
    if errors:
        raise Refused(errors)
    route = select["route"]
    handoffs = [(path, load_object(path)) for path in handoff_paths]
    given = [h.get("pass") for _, h in handoffs]
    if given != ROUTES[route]:
        raise Refused([f"route {route!r} runs the passes {ROUTES[route]} in this order; the handoffs given are "
                       f"{given}: give one --pass per pass of the route, in route order"])
    read: list[tuple[str, Path]] = [("select", select_path)]
    passes, by_pass, gaps = [], {}, []
    earlier = None
    all_errors: list[str] = []
    for path, handoff in handoffs:
        step = STEP_OF_PASS[handoff["pass"]]
        report = Path(str(handoff.get("report_file") or ""))
        if not report.is_file():
            all_errors.append(f"{step}: report_file {report} is not a file")
            earlier = handoff
            continue
        errors, cited = check_pass(step, handoff, report, root, select, earlier)
        all_errors += [f"{step}: {e}" for e in errors]
        read += [(f"{step} handoff", path), (f"{step} report", report)] + [(f"{step} cited", c) for c in cited]
        earlier = handoff
    if all_errors:
        raise Refused(all_errors)
    findings: dict[str, dict] = {}
    resolved_later: dict[str, tuple[str, str]] = {}
    for _, handoff in handoffs:
        step = STEP_OF_PASS[handoff["pass"]]
        views = [finding_view(f, step) for f in handoff["findings"]]
        by_pass[handoff["pass"]] = views
        findings.update({v["id"]: v for v in views})
        for item in handoff.get("resolved") or []:
            resolved_later[item["id"]] = (step, item["reason"])
        passes.append({"step": step, "pass": handoff["pass"], "outcome": handoff["outcome"],
                       "report_file": str(Path(handoff["report_file"]).resolve()),
                       "sources": handoff.get("sources", [])})
        gaps += [{"step": step, **{k: g[k] for k in (*GAP_FIELDS, "core")}} for g in handoff["gaps"]]
    carried = [{"id": v["id"], "from_step": v["from_step"], "severity": v["severity"]}
               for v in findings.values() if v["status"] == "open" and v["id"] not in resolved_later]
    resolved = [{"id": v["id"], "from_step": v["from_step"], "resolved_in": v["from_step"], "resolution": v["resolution"]}
                for v in findings.values() if v["status"] == "resolved"]
    resolved += [{"id": fid, "from_step": findings[fid]["from_step"], "resolved_in": step, "resolution": reason}
                 for fid, (step, reason) in resolved_later.items()]
    routed = [{"id": v["id"], "kind": "finding", "from_step": v["from_step"], "route_to": v["route_to"],
               "skill": ROUTE_TARGETS[v["route_to"]]} for v in findings.values() if v["status"] == "routed"]
    routed += [{"id": r["id"], "kind": "request", "from_step": "select-route", "request": r["request"],
                "route_to": r["route_to"], "skill": ROUTE_TARGETS[r["route_to"]]} for r in select["routed_requests"]]
    stopped = all(p["outcome"] == "evidence-missing" for p in passes)
    read += [("evidence", f) for f in evidence_files(select)]
    final = {
        "format": RESULT_FORMAT, "format_version": 1,
        "route": route, "passes_in_order": ROUTES[route],
        "dominant_question": select["dominant_question"], "requested_reviews": select["requested_reviews"],
        "outcome": "stopped" if stopped else "complete",
        "passes": passes, "findings_by_pass": by_pass,
        "carried_findings": carried, "resolved_findings": resolved, "routed": routed, "gaps": gaps,
        "counts": {"findings": len(findings), "carried": len(carried), "resolved": len(resolved),
                   "routed": len(routed), "gaps": len(gaps)},
        "inputs": inputs_record(read),
    }
    return final, read


def inputs_record(read: list[tuple[str, Path]]) -> list[dict]:
    seen, records = set(), []
    for role, path in read:
        resolved = Path(path).resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        records.append({"role": role, "path": str(resolved), "sha256": common.sha256_file(resolved)})
    return records


def cell(value: object) -> str:
    text = "; ".join(map(str, value)) if isinstance(value, list) else str(value)
    return text.replace("|", "\\|").replace("\n", " ") or "-"


def gap_lines(gaps: list[dict]) -> list[str]:
    lines = []
    for gap in gaps:
        lines += [f"GAP: {cell(gap['claim'])}", f"- Checked: {cell(gap['checked'])}", f"- Result: {gap['result']}",
                  f"- Would establish: {cell(gap['would_establish'])}", ""]
    return lines


def render_markdown(final: dict) -> str:
    if final["outcome"] == "stopped":
        # The stop form of an answer (output conventions, decision D1): the stop line, then only gap records.
        lines = [f"INSUFFICIENT_EVIDENCE: no pass of route `{final['route']}` established a result", ""]
        return "\n".join(lines + gap_lines(final["gaps"])).rstrip("\n") + "\n"
    lines = ["## Engineering quality gate result", "",
             f"Route `{final['route']}`: {', '.join(final['passes_in_order'])}, in this order. "
             f"Outcome: {final['outcome']}.", ""]
    for number, item in enumerate(final["passes"], 1):
        lines += [f"### Pass {number}: {item['pass']} (`{item['step']}`)", "",
                  f"Outcome: {item['outcome']}. Report: {item['report_file']}."]
        if item["sources"]:
            lines.append("Sources: " + "; ".join(item["sources"]) + ".")
        lines.append("")
        views = final["findings_by_pass"][item["pass"]]
        if not views:
            lines += ["No findings.", ""]
            continue
        lines += ["| ID | Severity | Category | Evidence | Status | Recommendation |", "|---|---|---|---|---|---|"]
        for v in views:
            status = v["status"] + (f" -> {v['route_to']}" if v["status"] == "routed" else "")
            recommendation = v["recommendation"] + (f" (source: {v['source']})" if v.get("source") else "")
            lines.append("| " + " | ".join(cell(x) for x in (v["id"], v["severity"], v["category"], v["evidence"],
                                                              status, recommendation)) + " |")
        lines.append("")
    lines += ["### Carried findings (still open)", ""]
    lines += [f"- {c['id']} ({c['severity']}, from `{c['from_step']}`)" for c in final["carried_findings"]] or ["None."]
    lines += ["", "### Resolved findings", ""]
    lines += [f"- {r['id']} (from `{r['from_step']}`, resolved in `{r['resolved_in']}`): {cell(r['resolution'])}"
              for r in final["resolved_findings"]] or ["None."]
    lines += ["", "### Routed findings and requests", ""]
    lines += [f"- {r['id']} ({r['kind']}, from `{r['from_step']}`) -> `{r['route_to']}` "
              f"({'skill ' + r['skill'] if r['skill'] else 'no skill in this repository'})" for r in final["routed"]] or ["None."]
    lines += ["", "### Missing evidence", ""]
    lines += gap_lines(final["gaps"]) or ["None."]
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------- outputs

def guard_outputs(outputs: list[tuple[str, Path]], protected: list[Path]) -> None:
    """Usage error (exit 2) before anything is written: an output is a folder, an input or the other output."""
    for option, path in outputs:
        if path.is_dir():
            common.fail_usage(f"{option} {path} is a folder; give a file path")
        others = [p for o, p in outputs if o != option]
        common.guard_output(path, list(protected) + others, option)


def write_atomic(path: Path, text: str) -> None:
    """Replace `path` with `text` through a new temporary file in the same folder, never through a symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# The first line of each form of the Markdown result, to find a second result in a delivered answer.
RESULT_HEADS = ("## Engineering quality gate result", "INSUFFICIENT_EVIDENCE: no pass of route",)


def stale_reasons(outputs: list[tuple[Path, str]], inputs: list[dict], answer: Path | None = None) -> list[str]:
    """Why the files at the output paths are not the result computed now, or the answer does not contain
    the Markdown result unchanged; empty when both hold."""
    reasons = []
    if answer is not None:
        if not answer.is_file():
            reasons.append(f"--answer {answer} is not a file")
        else:
            delivered = answer.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            if outputs[1][1] not in delivered:
                reasons.append(f"the answer {answer} does not contain the result computed from the current inputs, unchanged; "
                               "copy the Markdown result into it with a shell command")
            # An earlier result left in the answer beside the current one: both would be delivered.
            if sum(line.startswith(RESULT_HEADS) for line in delivered.split("\n")) > 1:
                reasons.append(f"the answer {answer} contains more than one result; write it again from the current "
                               "Markdown result, as a new file")
    for path, text in outputs:
        if not path.is_file():
            reasons.append(f"stale: {path} does not exist")
        elif path.read_bytes() != text.encode("utf-8"):
            reasons.append(f"stale: {path} differs from the result computed from the current inputs")
    if reasons:
        try:
            old = {e["path"]: e for e in load_object(outputs[0][0]).get("inputs") or [] if isinstance(e, dict)}
        except (OSError, common.InvalidJSON):
            old = {}
        new = {e["path"]: e for e in inputs}
        reasons += [f"stale: input {e['role']} {p} changed since the result was written"
                    for p, e in new.items() if p in old and old[p].get("sha256") != e["sha256"]]
        reasons += [f"stale: input {e['role']} {p} was not an input of the delivered result" for p, e in new.items() if p not in old]
        reasons += [f"stale: the delivered result was computed from {p}, which is no longer an input" for p in old if p not in new]
    return reasons


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("select")
    s.add_argument("--select", type=Path, required=True)
    p = sub.add_parser("pass")
    p.add_argument("--step", required=True)
    p.add_argument("--handoff", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--select", type=Path)
    p.add_argument("--earlier", type=Path)
    a = sub.add_parser("assemble")
    a.add_argument("--select", type=Path, required=True)
    a.add_argument("--pass", dest="passes", type=Path, action="append", required=True)
    a.add_argument("--root", type=Path, required=True)
    a.add_argument("--out-json", type=Path, required=True)
    a.add_argument("--out-md", type=Path, required=True)
    a.add_argument("--verify", action="store_true")
    a.add_argument("--answer", type=Path)
    for each in (s, p, a):
        each.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if getattr(args, "answer", None) is not None and not args.verify:
        common.fail_usage("--answer goes with --verify: the check that the delivered answer contains the result unchanged")
    if args.command == "assemble" and not args.verify:
        # The explicit inputs first, so a clash is refused before anything is read or written.
        guard_outputs([("--out-json", args.out_json), ("--out-md", args.out_md)], [args.select, *args.passes])
    try:
        if args.command == "select":
            errors = check_select(load_object(args.select))
            common.report({"check": "gate_select", "subject": str(args.select), "result": "fail" if errors else "pass",
                           "errors": errors, "warnings": []}, args.json)
            return common.EXIT_FAIL if errors else common.EXIT_PASS
        if args.command == "pass":
            root = args.root.resolve()
            if not root.is_dir():
                raise OSError(f"--root {args.root} is not a folder")
            if not args.report.is_file():
                raise OSError(f"report not found: {args.report}")
            select = load_object(args.select) if args.select else None
            earlier = load_object(args.earlier) if args.earlier else None
            errors, _ = check_pass(args.step, load_object(args.handoff), args.report, root, select, earlier)
            common.report({"check": "gate_pass", "subject": str(args.handoff), "result": "fail" if errors else "pass",
                           "errors": errors, "warnings": []}, args.json)
            return common.EXIT_FAIL if errors else common.EXIT_PASS
        root = args.root.resolve()
        if not root.is_dir():
            raise OSError(f"--root {args.root} is not a folder")
        try:
            final, read = build_final(args.select, args.passes, root)
        except Refused as exc:
            common.report({"check": "gate_assemble", "subject": str(args.out_json), "result": "fail",
                           "errors": exc.errors, "warnings": []}, args.json)
            return common.EXIT_FAIL
    except (OSError, common.InvalidJSON) as exc:
        common.report({"check": "gate_findings", "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, False)
        return common.EXIT_UNAVAILABLE
    outputs = [(args.out_json, json.dumps(final, ensure_ascii=False, indent=2) + "\n"), (args.out_md, render_markdown(final))]
    if args.verify:
        reasons = stale_reasons(outputs, final["inputs"], args.answer)
        common.report({"check": "gate_assemble_verify", "subject": str(args.out_json), "result": "fail" if reasons else "pass",
                       "errors": reasons, "warnings": []}, args.json)
        return common.EXIT_FAIL if reasons else common.EXIT_PASS
    guard_outputs([("--out-json", args.out_json), ("--out-md", args.out_md)], [path for _, path in read])
    for path, text in outputs:
        write_atomic(path, text)
    common.report({"check": "gate_assemble", "subject": str(args.out_json), "result": "pass", "errors": [],
                   "warnings": []}, args.json)
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
