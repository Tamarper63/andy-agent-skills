#!/usr/bin/env python3
"""Turn a regression-risk handoff and a test-coverage handoff into a test plan, deterministically.

Standard library only; Python 3.9 or later. Run with absolute paths (references/synthesis-rules.md
defines every file).

Usage:
    python3 build_test_plan.py handoff  --kind risks|coverage --handoff HANDOFF.json --report REPORT.md
                                        [--risks RISKS.json] [--json]
    python3 build_test_plan.py plan     --risks RISKS.json --coverage COVERAGE.json
                                        --out-json PLAN.json --out-md PLAN.md [--json]
    python3 build_test_plan.py assemble --scope CHANGE-SCOPE.json --risks RISKS.json --coverage COVERAGE.json
                                        [--tests WRITE-TESTS.json --test-run RUN.json | --tests-not-written REASON]
                                        --out-json FINAL.json --out-md FINAL.md [--verify] [--json]

handoff   Checks one specialist handoff, that it names the given specialist report (not empty), and that every
          `path:line` locator in its evidence is also cited in that report (locators only). Risks need `id`,
          `behavior`, `severity` (high, medium or low) and `evidence`. Coverage entries need `risk` (a risk
          id), `status` (Covered, Weakly covered, Not covered or Not assessable) and `evidence`; with
          --risks, every `risk` must name a risk of that handoff.
plan      Applies the synthesis rules (references/synthesis-rules.md) and writes the plan as JSON
          (format andy-agent-skills/test-plan) and as Markdown. Every risk lands in exactly one class:
          covered, required, optional, without a test answer, or evidence gap; weak assertions on a
          covered path are advice linked to the covered item. It refuses a coverage entry whose risk id
          is unknown, two coverage entries for one risk and any invalid value, and then writes nothing.
assemble  The workflow's final result, computed from its handoffs: the change scope, the plan, both
          specialists' gaps and the test-writing outcome. With --tests, the write-tests handoff must
          state the command and exit code of the run_and_record.py receipt given with --test-run, every
          test file it names must be an input of that run, unchanged since; tests are accepted only when
          the change scope recorded `write_tests_requested: true`. Without --tests, a request to write
          tests needs --tests-not-written with the reason. The result records the SHA-256 of every file
          it was computed from (handoffs, reports, the files that define the change, the implementation
          and test evidence files, the test run, its test files and every other file the run recorded
          with --input, such as fixtures), so the same inputs give the same bytes and an edited
          evidence file makes a delivered result stale. With --verify it writes nothing: it
          computes the result again and compares it with the files at --out-json and --out-md (exit 0
          current, 1 stale).

Every output path is checked before anything is written: an output that is, or resolves to (relative
alias, symlink, hard link), any file the command reads (handoffs, the reports and change files they
name, the evidence files of the change scope, the test run and its test files), or the other output, is
refused with a usage error. Outputs are
replaced atomically and never written through a symlink.

The same inputs always give the same bytes: no time stamps, a fixed order (severity, then the order of
the risks handoff). Exit status: 0 pass, 1 refused (or stale), 2 usage, 3 an input could not be read.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

PLAN_FORMAT = "andy-agent-skills/test-plan"
RESULT_FORMAT = "andy-agent-skills/test-adequacy-result"
SEVERITIES = ("high", "medium", "low")
STATUSES = ("Covered", "Weakly covered", "Not covered", "Not assessable")
TEST_LEVELS = ("unit", "integration", "API", "end-to-end", "security", "regression")
GAP_FIELDS = ("claim", "checked", "result", "would_establish")
GAP_RESULTS = {"UNAVAILABLE", "NOT FOUND"}
CLASSES = ("covered", "required_additions", "optional_improvements", "risks_without_test_answer", "evidence_gaps")


class Refused(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def evidence_list(value: object) -> list[str] | None:
    """Evidence as a list of strings; a single string is one item. None when invalid."""
    if nonempty(value):
        return [value.strip()]
    if isinstance(value, list) and value and all(nonempty(v) for v in value):
        return [v.strip() for v in value]
    return None


def check_gaps(gaps: object, where: str) -> list[str]:
    if gaps is None:
        return []
    if not isinstance(gaps, list):
        return [f"{where}: `gaps` must be a list"]
    errors = []
    for number, gap in enumerate(gaps, 1):
        if not isinstance(gap, dict):
            errors.append(f"{where}: gap {number} must be an object")
            continue
        errors += [f"{where}: gap {number} has no `{f}`" for f in GAP_FIELDS if not nonempty(gap.get(f))]
        if gap.get("result") not in GAP_RESULTS:
            errors.append(f"{where}: gap {number} result must be UNAVAILABLE or NOT FOUND")
    return errors


def parse_risks(data: dict) -> list[dict]:
    errors = check_gaps(data.get("gaps"), "risks")
    risks = data.get("risks")
    if not isinstance(risks, list):
        raise Refused(errors + ["the risks handoff needs a `risks` list"])
    parsed, seen = [], set()
    for number, risk in enumerate(risks, 1):
        if not isinstance(risk, dict):
            errors.append(f"risk {number} must be an object")
            continue
        rid = risk.get("id")
        at = f"risk {rid or number}"
        if not nonempty(rid):
            errors.append(f"risk {number} has no `id`")
        elif rid in seen:
            errors.append(f"{at}: the id is used twice")
        seen.add(rid)
        if not nonempty(risk.get("behavior")):
            errors.append(f"{at}: no `behavior`")
        if risk.get("severity") not in SEVERITIES:
            errors.append(f"{at}: severity must be high, medium or low, found {risk.get('severity')!r}")
        evidence = evidence_list(risk.get("evidence"))
        if evidence is None:
            errors.append(f"{at}: `evidence` must be a string or a non-empty list of strings")
        level = risk.get("test_level")
        if level is not None and level not in TEST_LEVELS:
            errors.append(f"{at}: test_level must be one of {', '.join(TEST_LEVELS)}, found {level!r}")
        parsed.append({"id": rid, "behavior": risk.get("behavior"), "severity": risk.get("severity"),
                       "evidence": evidence or [], "test_level": level})
    if errors:
        raise Refused(errors)
    return parsed


def parse_coverage(data: dict, risk_ids: list[str] | None) -> dict[str, dict]:
    errors = check_gaps(data.get("gaps"), "coverage")
    entries = data.get("coverage")
    if not isinstance(entries, list):
        raise Refused(errors + ["the coverage handoff needs a `coverage` list"])
    by_risk: dict[str, dict] = {}
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            errors.append(f"coverage entry {number} must be an object")
            continue
        rid = entry.get("risk")
        at = f"coverage entry {number} ({rid})"
        if not nonempty(rid):
            errors.append(f"coverage entry {number} has no `risk` id")
            continue
        if risk_ids is not None and rid not in risk_ids:
            errors.append(f"{at}: no risk has the id {rid!r}; every coverage entry answers one risk of the risks handoff")
        if rid in by_risk:
            errors.append(f"{at}: risk {rid} has two coverage entries; give one entry and list every test in its evidence")
        if entry.get("status") not in STATUSES:
            errors.append(f"{at}: status must be one of {', '.join(STATUSES)}, found {entry.get('status')!r}")
        evidence = evidence_list(entry.get("evidence"))
        if evidence is None:
            errors.append(f"{at}: `evidence` must be a string or a non-empty list of strings")
        weak = entry.get("weak_assertions", [])
        if not isinstance(weak, list) or any(not nonempty(w) for w in weak):
            errors.append(f"{at}: `weak_assertions` must be a list of strings")
            weak = []
        by_risk[rid] = {"status": entry.get("status"), "evidence": evidence or [], "weak_assertions": list(weak)}
    if errors:
        raise Refused(errors)
    return by_risk


def build_plan(risks_data: dict, coverage_data: dict) -> dict:
    risks = parse_risks(risks_data)
    coverage = parse_coverage(coverage_data, [r["id"] for r in risks])
    order = {rid: index for index, rid in enumerate(r["id"] for r in risks)}
    ranked = sorted(risks, key=lambda r: (SEVERITIES.index(r["severity"]), order[r["id"]]))
    plan = {"format": PLAN_FORMAT, "format_version": 2, **{key: [] for key in CLASSES}}
    for risk in ranked:
        base = {"risk": risk["id"], "behavior": risk["behavior"], "severity": risk["severity"],
                "risk_evidence": risk["evidence"]}
        if risk["test_level"]:
            base["test_level"] = risk["test_level"]
        entry = coverage.get(risk["id"])
        if entry is None:
            plan["risks_without_test_answer"].append(base)
            continue
        item = {**base, "coverage_status": entry["status"], "coverage_evidence": entry["evidence"]}
        status, gap = entry["status"], entry["status"] in ("Weakly covered", "Not covered")
        if status == "Not assessable":
            plan["evidence_gaps"].append(item)
        elif gap and risk["severity"] in ("high", "medium"):
            plan["required_additions"].append({**item, "weak_assertions": entry["weak_assertions"]})
        elif gap:
            plan["optional_improvements"].append({**item, "reason": "low-risk gap", "weak_assertions": entry["weak_assertions"]})
        else:
            # Covered is the risk's class; weak assertions on the covered path are advice linked to it,
            # not a second class, so every risk is counted once.
            advice = [{"reason": "weak assertions on a covered path", "weak_assertions": entry["weak_assertions"]}] \
                if entry["weak_assertions"] else []
            plan["covered"].append({**item, "advice": advice})
    plan["specialist_gaps"] = [{"step": step, **gap} for step, data in (("regression-risk", risks_data), ("coverage", coverage_data))
                               for gap in data.get("gaps") or []]
    plan["counts"] = {key: len(plan[key]) for key in CLASSES}
    plan["counts"]["risks"] = len(risks)
    plan["counts"]["covered_with_advice"] = sum(1 for item in plan["covered"] if item["advice"])
    return plan


def cell(value: object) -> str:
    if isinstance(value, list):
        text = "; ".join(cell(v) if not isinstance(v, dict) else
                         f"{v.get('reason')}: {cell(v.get('weak_assertions') or [])}" for v in value)
    else:
        text = str(value)
    return text.replace("|", "\\|").replace("\n", " ") or "-"


PLAN_SECTIONS = (
    ("Required test additions", "required_additions", ("risk", "severity", "behavior", "test_level", "coverage_status", "risk_evidence", "coverage_evidence", "weak_assertions")),
    ("Optional improvements", "optional_improvements", ("risk", "severity", "behavior", "reason", "coverage_status", "coverage_evidence", "weak_assertions")),
    ("Covered", "covered", ("risk", "severity", "behavior", "coverage_evidence", "advice")),
    ("Regression risks without a test answer", "risks_without_test_answer", ("risk", "severity", "behavior", "risk_evidence")),
    ("Evidence gaps (Not assessable)", "evidence_gaps", ("risk", "severity", "behavior", "coverage_evidence")),
)


def plan_lines(plan: dict, level: str) -> list[str]:
    lines = []
    for title, key, columns in PLAN_SECTIONS:
        lines += [f"{level} {title}", ""]
        if not plan[key]:
            lines += ["None.", ""]
            continue
        lines.append("| " + " | ".join(columns) + " |")
        lines.append("|" + "---|" * len(columns))
        lines += ["| " + " | ".join(cell(item.get(c, "")) for c in columns) + " |" for item in plan[key]]
        lines.append("")
    counts = plan["counts"]
    lines += [f"Risks: {counts['risks']} = " + " + ".join(f"{counts[k]} {k.replace('_', ' ')}" for k in CLASSES)
              + f". Covered with linked advice: {counts['covered_with_advice']}.", ""]
    return lines


def render_markdown(plan: dict) -> str:
    return "\n".join(["## Test plan", ""] + plan_lines(plan, "###")).rstrip("\n") + "\n"


def gap_lines(gaps: list[dict]) -> list[str]:
    lines = []
    for gap in gaps:
        lines += [f"GAP: {cell(gap['claim'])}", f"- Checked: {cell(gap['checked'])}", f"- Result: {gap['result']}",
                  f"- Would establish: {cell(gap['would_establish'])}", ""]
    return lines or ["None.", ""]


def render_final(final: dict) -> str:
    tests = final["tests"]
    lines = ["## Change test adequacy result", "", f"Change: {cell(final['change'])}", "",
             f"Regression-risk report: {final['risk_report']}", f"Coverage report: {final['coverage_report']}", ""]
    lines += plan_lines(final, "###")
    lines += ["### Specialist gaps", ""] + gap_lines(final["specialist_gaps"])
    lines += ["### Tests written", ""]
    if tests["written"] is None:
        lines += [f"None. Requested: {'yes' if tests['requested'] else 'no'}. Reason: {cell(tests['not_written_reason'])}.", ""]
    else:
        lines += [f"Files: {cell(tests['written'])}.",
                  f"Test command (recorded by run_and_record.py): `{tests['run_command']}`, exit code {tests['run_exit_code']}.", ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def load_object(path: Path) -> dict:
    value = common.read_json(path)
    if not isinstance(value, dict):
        raise common.InvalidJSON(f"{path}: not a JSON object")
    return value


def report_errors(handoff: dict, report: Path | None) -> list[str]:
    named = handoff.get("report_file")
    if not nonempty(named):
        return ["`report_file` must name the specialist report"]
    if report is not None and not common.same_file(Path(named), report):
        return [f"`report_file` must name the specialist report given with --report ({report})"]
    if not Path(named).is_file():
        return [f"`report_file` {named} is not a file"]
    texts = [e for item in (handoff.get("risks") or handoff.get("coverage") or []) if isinstance(item, dict)
             for e in (evidence_list(item.get("evidence")) or [])]
    report_text = Path(named).read_text(encoding="utf-8", errors="replace")
    if not report_text.strip():
        return [f"the specialist report {Path(named).name} is empty; a handoff comes from the specialist's saved report: "
                "run the specialist step again and save its report unchanged"]
    return [f"{shown} is not cited in the specialist report {Path(named).name}; an entry comes from the report: "
            "copy its locator, or run the specialist step again"
            for shown in common.locators_not_in_report(common.locators_in(texts), report_text)]


def check_scope(scope: dict) -> list[str]:
    errors = []
    if not nonempty(scope.get("change")):
        errors.append("change scope: no `change`")
    for field in ("changed_files", "implementation_evidence", "test_evidence"):
        value = scope.get(field)
        if not isinstance(value, list) or any(not nonempty(v) for v in value):
            errors.append(f"change scope: `{field}` must be a list of strings")
    if not isinstance(scope.get("write_tests_requested"), bool):
        errors.append("change scope: `write_tests_requested` must be true or false: whether the user asked for tests to be written")
    inputs = scope.get("change_inputs", [])
    if not isinstance(inputs, list) or any(not nonempty(v) or not Path(v).is_absolute() or not Path(v).is_file() for v in inputs):
        errors.append("change scope: `change_inputs` must list the absolute paths of existing files that define the change "
                      "(a saved diff, the changed files)")
    return errors


def evidence_files(scope: dict) -> list[tuple[str, Path]]:
    """The implementation and test evidence entries that are absolute paths of existing files: inputs of
    the result. Other entries (a description, a relative name, a folder) are recorded as given."""
    found = []
    for role, field in (("implementation-evidence", "implementation_evidence"), ("test-evidence", "test_evidence")):
        value = scope.get(field)
        for item in value if isinstance(value, list) else []:
            if nonempty(item) and Path(item).is_absolute() and Path(item).is_file():
                found.append((role, Path(item)))
    return found


def check_test_run(written: dict, receipt: dict) -> tuple[list[str], list[Path], list[Path]]:
    """Why the write-tests handoff is not backed by this run_and_record.py receipt; its test files; and
    the run's other recorded inputs (fixtures, data files), which the outcome depends on as well."""
    errors = []
    facts = receipt.get("facts") if isinstance(receipt.get("facts"), dict) else {}
    if receipt.get("format") != common.RECEIPT_FORMAT or receipt.get("check") != "run_and_record":
        return ["--test-run must be the receipt run_and_record.py wrote for the test run"], [], []
    if facts.get("outcome", "completed") != "completed" or not isinstance(facts.get("exit_code"), int):
        errors.append(f"the test run did not complete ({facts.get('outcome') or 'no exit code'}); report that the tests did not run")
    if facts.get("inputs_changed_during_run"):
        errors.append("a test file changed while the test run ran; run the tests again")
    if written.get("run_command") != facts.get("command_display"):
        errors.append(f"`run_command` {written.get('run_command')!r} is not the receipt's command {facts.get('command_display')!r}")
    if written.get("run_exit_code") != facts.get("exit_code"):
        errors.append(f"`run_exit_code` {written.get('run_exit_code')!r} is not the receipt's exit code {facts.get('exit_code')!r}")
    recorded = {}
    for entry in receipt.get("inputs") or []:
        if isinstance(entry, dict) and nonempty(entry.get("path")):
            recorded[str(Path(entry["path"]).resolve())] = entry.get("sha256")
    files = written.get("tests_written")
    if not isinstance(files, list) or not files or any(not nonempty(f) or not Path(f).is_absolute() for f in files):
        errors.append("`tests_written` must list the absolute paths of the test files written")
        files = []
    paths = []
    for name in files:
        path = Path(name).resolve()
        if str(path) not in recorded:
            errors.append(f"test file {name} is not an --input of the test run; run the tests again with --input for each test file")
        elif not path.is_file() or common.sha256_file(path) != recorded[str(path)]:
            errors.append(f"stale: test file {name} changed after the test run; run the tests again")
        else:
            paths.append(path)
    # Every other file the run recorded: the exit code holds for those bytes only.
    others = []
    for name, digest in recorded.items():
        path = Path(name)
        if path in paths or any(str(Path(f).resolve()) == name for f in files if nonempty(f)):
            continue
        if not path.is_file() or common.sha256_file(path) != digest:
            errors.append(f"stale: {name}, an --input of the test run, changed after the run; run the tests again")
        else:
            others.append(path)
    return errors, paths, others


def build_final(args: argparse.Namespace) -> tuple[dict, list[tuple[str, Path]]]:
    scope, risks, coverage = load_object(args.scope), load_object(args.risks), load_object(args.coverage)
    errors = check_scope(scope)
    errors += [f"regression-risk: {e}" for e in report_errors(risks, None)]
    errors += [f"coverage: {e}" for e in report_errors(coverage, None)]
    try:
        plan = build_plan(risks, coverage)
    except Refused as exc:
        errors += exc.errors
        plan = None
    read: list[tuple[str, Path]] = [("change-scope", args.scope), ("risks", args.risks), ("coverage", args.coverage)]
    read += [("change", Path(p)) for p in scope.get("change_inputs") or [] if isinstance(p, str) and Path(p).is_file()]
    read += evidence_files(scope)
    for role, handoff in (("risk-report", risks), ("coverage-report", coverage)):
        if nonempty(handoff.get("report_file")) and Path(handoff["report_file"]).is_file():
            read.append((role, Path(handoff["report_file"])))
    requested = scope.get("write_tests_requested")
    tests = {"requested": requested, "written": None, "report_file": None, "run_command": None, "run_exit_code": None,
             "not_written_reason": None}
    if args.tests:
        written, receipt = load_object(args.tests), load_object(args.test_run)
        if requested is not True:
            errors.append("tests were written, but the change scope records `write_tests_requested`: false; "
                          "tests are written only when the user asked for them")
        errors += [f"write-tests: {e}" for e in report_errors(written, None)]
        run_errors, test_files, run_inputs = check_test_run(written, receipt)
        errors += [f"write-tests: {e}" for e in run_errors]
        read += [("write-tests", args.tests), ("test-run", args.test_run)] + [("test-file", p) for p in test_files]
        read += [("test-run-input", p) for p in run_inputs]
        if nonempty(written.get("report_file")) and Path(written["report_file"]).is_file():
            read.append(("write-tests-report", Path(written["report_file"])))
        tests.update(written=[str(p) for p in test_files], report_file=written.get("report_file"),
                     run_command=written.get("run_command"), run_exit_code=written.get("run_exit_code"))
    elif requested is True and not nonempty(args.tests_not_written):
        errors.append("the user asked for tests to be written: give --tests and --test-run, or --tests-not-written "
                      "with the reason they were not written")
    else:
        tests["not_written_reason"] = args.tests_not_written or "the user asked for an assessment only"
    if errors:
        raise Refused(errors)
    final = {"format": RESULT_FORMAT, "format_version": 1, "change": scope["change"],
             "changed_files": scope["changed_files"],
             "risk_report": str(Path(risks["report_file"]).resolve()),
             "coverage_report": str(Path(coverage["report_file"]).resolve())}
    final.update({key: plan[key] for key in (*CLASSES, "specialist_gaps", "counts")})
    final["tests"] = tests
    final["inputs"] = inputs_record(read)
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


def recorded_inputs(receipt_path: Path | None) -> list[Path]:
    """The files a run_and_record.py receipt records as inputs (read-only evidence a writer must never replace)."""
    try:
        receipt = load_object(receipt_path) if receipt_path is not None else {}
    except (OSError, common.InvalidJSON):
        return []
    return [Path(e["path"]) for e in receipt.get("inputs") or [] if isinstance(e, dict) and nonempty(e.get("path"))]


def named_reports(*handoffs: Path | None) -> list[Path]:
    """The report files the given handoffs name (read-only evidence a writer must never replace)."""
    reports = []
    for path in handoffs:
        try:
            named = load_object(path).get("report_file") if path is not None else None
        except (OSError, common.InvalidJSON):
            named = None
        if nonempty(named):
            reports.append(Path(named))
    return reports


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
RESULT_HEADS = ("## Change test adequacy result",)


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


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    h = sub.add_parser("handoff")
    h.add_argument("--kind", choices=("risks", "coverage"), required=True)
    h.add_argument("--handoff", type=Path, required=True)
    h.add_argument("--report", type=Path, required=True)
    h.add_argument("--risks", type=Path)
    p = sub.add_parser("plan")
    p.add_argument("--risks", type=Path, required=True)
    p.add_argument("--coverage", type=Path, required=True)
    p.add_argument("--out-json", type=Path, required=True)
    p.add_argument("--out-md", type=Path, required=True)
    a = sub.add_parser("assemble")
    a.add_argument("--scope", type=Path, required=True)
    a.add_argument("--risks", type=Path, required=True)
    a.add_argument("--coverage", type=Path, required=True)
    a.add_argument("--tests", type=Path)
    a.add_argument("--test-run", type=Path)
    a.add_argument("--tests-not-written")
    a.add_argument("--out-json", type=Path, required=True)
    a.add_argument("--out-md", type=Path, required=True)
    a.add_argument("--verify", action="store_true")
    a.add_argument("--answer", type=Path)
    for each in (h, p, a):
        each.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if getattr(args, "answer", None) is not None and not args.verify:
        common.fail_usage("--answer goes with --verify: the check that the delivered answer contains the result unchanged")
    if args.command == "assemble":
        if bool(args.tests) != bool(args.test_run):
            common.fail_usage("--tests and --test-run go together: the write-tests handoff and the receipt of its test run")
        if args.tests and args.tests_not_written:
            common.fail_usage("give either --tests with --test-run, or --tests-not-written, not both")
    outputs = [("--out-json", args.out_json), ("--out-md", args.out_md)] if args.command != "handoff" else []
    if outputs and not getattr(args, "verify", False):
        # The explicit inputs and the reports they name first, so a clash is refused before anything is written.
        explicit = [x for x in (getattr(args, "scope", None), args.risks, getattr(args, "coverage", None),
                                getattr(args, "tests", None), getattr(args, "test_run", None)) if x is not None]
        guard_outputs(outputs, explicit + named_reports(*explicit) + recorded_inputs(getattr(args, "test_run", None)))
    errors: list[str] = []
    try:
        if args.command == "handoff":
            handoff = load_object(args.handoff)
            if not args.report.is_file():
                raise OSError(f"report not found: {args.report}")
            errors = report_errors(handoff, args.report)
            try:
                if args.kind == "risks":
                    parse_risks(handoff)
                else:
                    ids = [r["id"] for r in parse_risks(load_object(args.risks))] if args.risks else None
                    parse_coverage(handoff, ids)
            except Refused as exc:
                errors += exc.errors
            common.report({"check": "test_handoff", "subject": str(args.handoff), "result": "fail" if errors else "pass",
                           "errors": errors, "warnings": []}, args.json)
            return common.EXIT_FAIL if errors else common.EXIT_PASS
        if args.command == "plan":
            read = [args.risks, args.coverage]
            try:
                plan = build_plan(load_object(args.risks), load_object(args.coverage))
            except Refused as exc:
                errors = exc.errors
            texts = [] if errors else [(args.out_json, dump(plan)), (args.out_md, render_markdown(plan))]
            check = "test_plan"
        else:
            check = "test_adequacy_assemble"
            try:
                final, pairs = build_final(args)
                read = [path for _, path in pairs]
                texts = [(args.out_json, dump(final)), (args.out_md, render_final(final))]
            except Refused as exc:
                errors, texts, read = exc.errors, [], []
    except (OSError, common.InvalidJSON) as exc:
        common.report({"check": "build_test_plan", "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, False)
        return common.EXIT_UNAVAILABLE
    if errors:
        common.report({"check": check, "subject": str(args.out_json), "result": "fail", "errors": errors, "warnings": []},
                      args.json)
        return common.EXIT_FAIL
    if getattr(args, "verify", False):
        reasons = stale_reasons(texts, final["inputs"], args.answer)
        common.report({"check": "test_adequacy_verify", "subject": str(args.out_json), "result": "fail" if reasons else "pass",
                       "errors": reasons, "warnings": []}, args.json)
        return common.EXIT_FAIL if reasons else common.EXIT_PASS
    guard_outputs(outputs, read)
    for path, text in texts:
        write_atomic(path, text)
    common.report({"check": check, "subject": str(args.out_json), "result": "pass", "errors": [], "warnings": []}, args.json)
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
