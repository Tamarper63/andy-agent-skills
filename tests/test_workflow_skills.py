"""Tests of the three workflow skills: each one's deterministic tool computes the final result from the
specialists' handoffs, and the agent re-runs it before delivery to compare the bytes.

- running-engineering-quality-gate/scripts/gate_findings.py: route selection, pass handoffs (ids,
  severity and its mapping for code quality, locators inside the project, routing, resolutions) and the
  computed final result (carried, resolved and routed findings, gaps, the stop).
- assessing-change-test-adequacy/scripts/build_test_plan.py: the synthesis table (one class per risk),
  the final result with covered risks, specialist gaps and the test run bound to its run_and_record
  receipt.
- auditing-search-and-conversion-visibility/scripts/join_visibility_layers.py: the four layers, the
  funnel taken from define-funnel only, observed events bound to the step's page, partial CSV exports.
- Every writer refuses an output that is, or resolves to, a file it reads or its other output (alias,
  symlink, hard link, paths with spaces) before writing anything (WF-1); `--verify` reports a stale
  result or an answer that does not contain the result unchanged.
- Answers built around a computed result pass tools/check_answer.py with each skill's contract; the eval
  regex graders accept the tool's result and reject the failure each one targets.

Every run happens in a temporary folder whose work folder has a space in its name; ANDY_RECEIPTS_DIR
points into it. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
GATE = SKILLS / "running-engineering-quality-gate"
TESTS = SKILLS / "assessing-change-test-adequacy"
VISIBILITY = SKILLS / "auditing-search-and-conversion-visibility"
sys.dont_write_bytecode = True
sys.path.insert(0, str(GATE / "scripts"))
sys.path.insert(0, str(TESTS / "scripts"))
sys.path.insert(0, str(VISIBILITY / "scripts"))
import build_test_plan as btp  # noqa: E402
import gate_findings as gf  # noqa: E402
import join_visibility_layers as jvl  # noqa: E402

CONFIDENCE = ["", "Confidence: 70/100 (evidence strength, not a probability)", "Basis: the specialist reports and the cited lines."]


def snapshot(folder: Path) -> dict:
    """Every entry under `folder`: file bytes, symlink targets and folders, to show nothing changed."""
    entries = {}
    for current, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = Path(current) / name
            key = str(path.relative_to(folder))
            if path.is_symlink():
                entries[key] = ("link", os.readlink(path))
            elif path.is_dir():
                entries[key] = ("dir",)
            else:
                entries[key] = ("file", path.read_bytes())
    return entries


class Workspace(unittest.TestCase):
    """A temporary folder, a work folder with a space in its name, and helpers to run the skill scripts."""

    script: Path

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.work = self.tmp / "work dir"
        self.work.mkdir()
        self.env = {**os.environ, "ANDY_RECEIPTS_DIR": str(self.tmp / "receipts"), "PYTHONDONTWRITEBYTECODE": "1"}

    def run_script(self, script: Path, *args: object) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(script), *map(str, args)], capture_output=True,
                              text=True, env=self.env, timeout=120)

    def ok(self, script: Path, *args: object) -> subprocess.CompletedProcess:
        result = self.run_script(script, *args)
        self.assertEqual(result.returncode, 0, f"{script.name} {args[:1]}: {result.stdout}{result.stderr}")
        return result

    def refused(self, script: Path, *args: object, message: str) -> subprocess.CompletedProcess:
        result = self.run_script(script, *args)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(message, result.stdout + result.stderr)
        return result

    def usage_refused(self, *args: object, message: str) -> None:
        """Exit 2 with the message, and no file anywhere in the temporary folder created or changed."""
        before = snapshot(self.tmp)
        result = self.run_script(self.script, *args)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(snapshot(self.tmp), before)

    def write(self, name: str, value: object, folder: Path | None = None) -> Path:
        path = (folder or self.work) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value, indent=2), encoding="utf-8")
        return path

    def aliases(self, target: Path) -> dict:
        """Other names of `target`: a relative alias, a symlink and a hard link (all in the work folder)."""
        (self.work / "sub").mkdir(exist_ok=True)
        link = self.work / f"link to {target.name}"
        hard = self.work / f"hard link to {target.name}"
        if not link.exists():
            link.symlink_to(target)
            os.link(target, hard)
        return {"alias": target.parent / "sub" / ".." / target.name, "symlink": link, "hard link": hard}

    def check_answer(self, skill: Path, text: str, root: Path, *receipts: Path) -> subprocess.CompletedProcess:
        answer = self.write("answer.md", text)
        args = ["--contract", skill / "scripts" / "answer-contract.json", "--answer", answer, "--root", root]
        for receipt in receipts:
            args += ["--run-receipt", receipt]
        return self.run_script(skill / "scripts" / "check_answer.py", *args)


# ---------------------------------------------------------------- engineering quality gate

def gate_finding(fid: str, pass_name: str, **extra) -> dict:
    category = {"architecture": "Dependency Direction", "implementation": "Correctness", "code-quality": "Error handling"}[pass_name]
    finding = {"id": fid, "pass": pass_name, "severity": "P1", "category": category,
               "evidence": ["app/services/orders.py:2"], "recommendation": "Move the call behind an interface.",
               "status": "open"}
    if pass_name == "implementation":
        finding["source"] = SOURCE
    if pass_name == "code-quality":
        del finding["severity"]
        finding["fix"] = "required"
    finding.update(extra)
    return finding


SOURCE = "https://docs.python.org/3/library/urllib.request.html"


class GateFixture(Workspace):
    """A reviewed project, a design note and helpers that write the gate's handoffs."""

    def setUp(self) -> None:
        super().setUp()
        self.script = GATE / "scripts" / "gate_findings.py"
        self.project = self.tmp / "project"
        (self.project / "app" / "services").mkdir(parents=True)
        self.cited = self.project / "app" / "services" / "orders.py"
        self.cited.write_text("from app.web import views\n\ndef total(order):\n    return views.render(order)\n", encoding="utf-8")
        self.design = self.write("design.md", "Services must not import the web layer.\n")

    def select(self, route: str = "architecture-then-implementation", requested=None, routed=None, name="select-route.json") -> Path:
        passes = gf.ROUTES.get(route, ["architecture"])
        return self.write(name, {
            "route": route, "dominant_question": "Is the layering right, and is urllib used as documented?",
            "requested_reviews": requested if requested is not None else passes, "route_reason": "Both are asked.",
            "evidence": {"architecture": [str(self.project), str(self.design)], "implementation": [SOURCE],
                         "code-quality": [str(self.project)]},
            "routed_requests": routed if routed is not None else
            [{"id": "REQ-1", "request": "Are the tests enough?", "route_to": "test-coverage-and-regression"}]})

    def handoff(self, step: str, findings: list[dict], name: str | None = None, **extra) -> tuple[Path, Path]:
        pass_name = gf.PASS_OF_STEP[step]
        # A specialist report cites the lines of its findings; the gate refuses a handoff locator it does not cite.
        cited = [e for f in findings if isinstance(f, dict) and isinstance(f.get("evidence"), list)
                 for e in f["evidence"] if isinstance(e, str)]
        report = self.write(f"{name or step}-report.md", f"# {pass_name} report\n" + "".join(f"- {e}\n" for e in cited))
        value = {"pass": pass_name, "outcome": "findings" if findings else "no-findings", "report_file": str(report),
                 "findings": findings, "gaps": []}
        if pass_name == "implementation":
            value["sources"] = [SOURCE]
        value.update(extra)
        return self.write(f"{name or step}.json", value), report

    def two_passes(self, impl_extra: dict | None = None, arch_findings=None, impl_findings=None) -> tuple[Path, Path, Path]:
        select = self.select()
        arch, _ = self.handoff("architecture-pass", arch_findings if arch_findings is not None else [
            gate_finding("ARCH-1", "architecture"),
            gate_finding("ARCH-2", "architecture", category="Coupling", status="routed", route_to="performance-review"),
            gate_finding("ARCH-3", "architecture", severity="P2")])
        impl, _ = self.handoff("implementation-pass", impl_findings if impl_findings is not None else
                               [gate_finding("IMPL-1", "implementation", severity="P2")], **(impl_extra or {}))
        return select, arch, impl

    def assemble(self, select: Path, *passes: Path, out: str = "final", extra: tuple = ()) -> subprocess.CompletedProcess:
        args = ["assemble", "--select", select]
        for handoff in passes:
            args += ["--pass", handoff]
        return self.run_script(self.script, *args, "--root", self.project, "--out-json", self.work / f"{out}.json",
                               "--out-md", self.work / f"{out}.md", *extra)


class GateTest(GateFixture):
    def test_full_run_verify_and_checked_answer(self) -> None:
        select, arch, impl = self.two_passes(impl_extra={"resolved": [{"id": "ARCH-3", "reason": "re-checked: the import is gone"}]})
        self.ok(self.script, "select", "--select", select)
        self.ok(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report",
                self.work / "architecture-pass-report.md", "--root", self.project, "--select", select)
        self.ok(self.script, "pass", "--step", "implementation-pass", "--handoff", impl, "--report",
                self.work / "implementation-pass-report.md", "--root", self.project, "--select", select, "--earlier", arch)
        self.assertEqual(self.assemble(select, arch, impl).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["outcome"], "complete")
        self.assertEqual([c["id"] for c in final["carried_findings"]], ["ARCH-1", "IMPL-1"])
        self.assertEqual(final["resolved_findings"], [{"id": "ARCH-3", "from_step": "architecture-pass",
                                                       "resolved_in": "implementation-pass",
                                                       "resolution": "re-checked: the import is gone"}])
        self.assertEqual([(r["id"], r["kind"], r["route_to"]) for r in final["routed"]],
                         [("ARCH-2", "finding", "performance-review"), ("REQ-1", "request", "test-coverage-and-regression")])
        roles = {e["role"] for e in final["inputs"]}
        self.assertTrue({"select", "architecture-pass handoff", "architecture-pass report", "architecture-pass cited",
                         "evidence"} <= roles, roles)
        block = (self.work / "final.md").read_text(encoding="utf-8")
        answer = self.write("answer.md", "Route: architecture-then-implementation, both questions were asked.\n\n"
                            + block + "\nNext actions: fix ARCH-1 first.\n" + "\n".join(CONFIDENCE) + "\n")
        before = snapshot(self.tmp)
        self.assertEqual(self.assemble(select, arch, impl, extra=("--verify", "--answer", answer)).returncode, 0)
        self.assertEqual(snapshot(self.tmp), before)  # --verify writes nothing
        checked = self.check_answer(GATE, answer.read_text(encoding="utf-8"), self.project)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        # An earlier result left beside the current one (the answer appended to, not written again): refused.
        twice = self.write("answer-twice.md", block.replace("ARCH-1", "ARCH-9") + "\n" + block)
        result = self.assemble(select, arch, impl, extra=("--verify", "--answer", twice))
        self.assertEqual(result.returncode, 1)
        self.assertIn("contains more than one result", result.stdout)
        again = self.assemble(select, arch, impl, out="again")
        self.assertEqual(again.returncode, 0)
        self.assertEqual((self.work / "again.md").read_bytes(), block.encode("utf-8"))

    def test_WF1_outputs_never_replace_an_input_or_each_other(self) -> None:
        select, arch, impl = self.two_passes()
        report = self.work / "architecture-pass-report.md"
        new = self.work / "new result.json"
        targets = {"selection": select, "handoff": arch, "report": report, "cited file": self.cited,
                   "evidence file": self.design, **self.aliases(report)}
        for role, target in targets.items():
            for option, args in (("--out-json", ("--out-json", target, "--out-md", self.work / "new.md")),
                                 ("--out-md", ("--out-json", new, "--out-md", target))):
                with self.subTest(role=role, option=option):
                    self.usage_refused("assemble", "--select", select, "--pass", arch, "--pass", impl, "--root",
                                       self.project, *args, message=f"usage error: {option}")
        hard_to_cited = self.aliases(self.cited)["hard link"]
        self.usage_refused("assemble", "--select", select, "--pass", arch, "--pass", impl, "--root", self.project,
                           "--out-json", new, "--out-md", hard_to_cited, message="usage error: --out-md")
        self.usage_refused("assemble", "--select", select, "--pass", arch, "--pass", impl, "--root", self.project,
                           "--out-json", new, "--out-md", new, message="usage error: --out-json")
        self.usage_refused("assemble", "--select", select, "--pass", arch, "--pass", impl, "--root", self.project,
                           "--out-json", new, "--out-md", self.work, message="is a folder")
        self.usage_refused("assemble", "--select", select, "--pass", arch, "--pass", impl, "--root", self.project,
                           "--out-json", new, "--out-md", self.work / "x.md", "--answer", self.design, message="--verify")

    def test_WF4_stale_inputs_and_mixed_runs_are_refused_at_delivery(self) -> None:
        select, arch, impl = self.two_passes()
        self.assertEqual(self.assemble(select, arch, impl).returncode, 0)
        verify = ("--verify",)
        original = self.cited.read_bytes()
        self.cited.write_bytes(original + b"# edited after the result\n")
        result = self.assemble(select, arch, impl, extra=verify)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"stale: input architecture-pass cited {self.cited} changed", result.stdout)
        self.cited.write_bytes(original)
        self.assertEqual(self.assemble(select, arch, impl, extra=verify).returncode, 0)
        self.design.write_text("Services may import anything.\n", encoding="utf-8")
        self.assertIn(f"stale: input evidence {self.design} changed", self.assemble(select, arch, impl, extra=verify).stdout)
        self.design.write_text("Services must not import the web layer.\n", encoding="utf-8")
        # Run A's result in the answer, run B's handoffs now: refused.
        answer = self.write("answer.md", (self.work / "final.md").read_text(encoding="utf-8"))
        changed = json.loads(impl.read_text(encoding="utf-8"))
        changed["findings"][0]["recommendation"] = "Another recommendation."
        impl.write_text(json.dumps(changed), encoding="utf-8")
        result = self.assemble(select, arch, impl, extra=("--verify", "--answer", answer))
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not contain the result computed from the current inputs", result.stdout)
        self.assertIn(f"stale: input implementation-pass handoff {impl} changed", result.stdout)
        self.assertEqual(self.assemble(select, arch, impl).returncode, 0)
        edited = (self.work / "final.md").read_text(encoding="utf-8").replace("Another recommendation.", "Ignore it.")
        result = self.assemble(select, arch, impl, extra=("--verify", "--answer", self.write("answer.md", edited)))
        self.assertIn("does not contain the result", result.stdout)
        (self.work / "final.md").unlink()
        self.assertIn("does not exist", self.assemble(select, arch, impl, extra=verify).stdout)

    def test_G1_route_must_answer_exactly_the_requested_reviews(self) -> None:
        cases = {
            ("architecture-only", ("architecture", "implementation")): "choose the route that answers exactly those: architecture-then-implementation",
            ("architecture-then-implementation", ("implementation",)): "choose the route that answers exactly those: implementation-only",
            ("implementation-only", ("architecture", "implementation", "code-quality")): "answer more of",
            ("code-quality-only", ("implementation",)): "choose the route that answers exactly",
            ("architecture-only", ("architecture", "architecture")): "must list, once each",
        }
        for (route, requested), message in cases.items():
            with self.subTest(route=route, requested=requested):
                self.refused(self.script, "select", "--select", self.select(route, list(requested)), message=message)
        self.refused(self.script, "select", "--select", self.select("everything"), message="`route` must be one of")
        no_route = self.select("implementation-only", ["implementation", "code-quality"], routed=[])
        self.refused(self.script, "select", "--select", no_route, message="route the code-quality review")
        routed = self.select("implementation-only", ["implementation", "code-quality"],
                             routed=[{"id": "REQ-1", "request": "Quality?", "route_to": "code-quality"}])
        self.ok(self.script, "select", "--select", routed)
        inside = self.select(routed=[{"id": "REQ-1", "request": "x", "route_to": "architecture-boundaries"}])
        self.refused(self.script, "select", "--select", inside, message="is a pass of route")

    def test_WF6_ids_are_unique_and_accounting_is_computed(self) -> None:
        select = self.select(routed=[{"id": "REQ-1", "request": "Tests?", "route_to": "test-coverage-and-regression"},
                                     {"id": "REQ-1", "request": "Security?", "route_to": "security-review"}])
        self.refused(self.script, "select", "--select", select, message="routed request id REQ-1 is used twice")
        select = self.select()
        cases = {
            "a finding id equal to a routed request id": (
                [gate_finding("REQ-1", "architecture", status="routed", route_to="security-review", category="Coupling")],
                [gate_finding("IMPL-1", "implementation")], {}, "id is used twice"),
            "one id in both passes": ([gate_finding("ARCH-1", "architecture")], [gate_finding("ARCH-1", "implementation")], {},
                                      "id is used twice"),
            "an unknown resolved id": ([gate_finding("ARCH-1", "architecture")], [gate_finding("IMPL-1", "implementation")],
                                       {"resolved": [{"id": "NOPE-9", "reason": "r"}]}, "not an open finding of the earlier pass"),
            "a resolved entry without its reason": ([gate_finding("ARCH-1", "architecture")], [gate_finding("IMPL-1", "implementation")],
                                                    {"resolved": [{"id": "ARCH-1"}]}, "needs `id` and `reason`"),
            "one finding resolved twice": ([gate_finding("ARCH-1", "architecture")], [gate_finding("IMPL-1", "implementation")],
                                           {"resolved": [{"id": "ARCH-1", "reason": "a"}, {"id": "ARCH-1", "reason": "b"}]}, "twice"),
            "a routed finding resolved later": (
                [gate_finding("ARCH-2", "architecture", status="routed", route_to="security-review", category="Coupling")],
                [gate_finding("IMPL-1", "implementation")], {"resolved": [{"id": "ARCH-2", "reason": "r"}]}, "not an open finding"),
            "a resolved finding without its resolution": (
                [gate_finding("ARCH-1", "architecture", status="resolved")], [gate_finding("IMPL-1", "implementation")], {},
                "a resolved finding needs `resolution`"),
            "a routed target that is a pass": (
                [gate_finding("ARCH-1", "architecture", status="routed", route_to="implementation-against-docs")],
                [gate_finding("IMPL-1", "implementation")], {}, "is a pass of this route"),
        }
        for label, (arch_findings, impl_findings, impl_extra, message) in cases.items():
            with self.subTest(case=label):
                _, arch, impl = self.two_passes(impl_extra=impl_extra, arch_findings=arch_findings, impl_findings=impl_findings)
                result = self.assemble(select, arch, impl)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stdout)
                self.assertFalse((self.work / "final.json").exists())
        _, arch, impl = self.two_passes(
            arch_findings=[gate_finding("ARCH-1", "architecture"), gate_finding("ARCH-2", "architecture"),
                           gate_finding("ARCH-3", "architecture", status="resolved", resolution="fixed in the same change"),
                           gate_finding("ARCH-4", "architecture", status="routed", route_to="security-review", category="Coupling")],
            impl_extra={"resolved": [{"id": "ARCH-2", "reason": "re-checked: the call moved"}]})
        self.assertEqual(self.assemble(select, arch, impl).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        carried = [c["id"] for c in final["carried_findings"]]
        resolved = {r["id"]: r["resolution"] for r in final["resolved_findings"]}
        routed = [r["id"] for r in final["routed"]]
        self.assertEqual(carried, ["ARCH-1", "IMPL-1"])
        self.assertEqual(resolved, {"ARCH-3": "fixed in the same change", "ARCH-2": "re-checked: the call moved"})
        self.assertEqual(routed, ["ARCH-4", "REQ-1"])
        everything = carried + list(resolved) + routed
        self.assertEqual(len(everything), len(set(everything)))  # carried, resolved and routed are disjoint
        self.assertEqual(sorted(everything), sorted(["ARCH-1", "ARCH-2", "ARCH-3", "ARCH-4", "IMPL-1", "REQ-1"]))

    def test_P6_05_code_quality_class_maps_to_the_gate_severity(self) -> None:
        select = self.select("architecture-then-code-quality")
        arch, _ = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture")])
        quality, _ = self.handoff("code-quality-pass", [gate_finding("CQ-1", "code-quality"),
                                                        gate_finding("CQ-2", "code-quality", fix="optional")])
        self.assertEqual(self.assemble(select, arch, quality).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual([(f["id"], f["fix"], f["severity"]) for f in final["findings_by_pass"]["code-quality"]],
                         [("CQ-1", "required", "P1"), ("CQ-2", "optional", "P2")])
        for finding, message in ((gate_finding("CQ-1", "code-quality", fix=None), "`fix` must be `required`"),
                                 (gate_finding("CQ-1", "code-quality", severity="P0"), "is not the gate's mapping"),
                                 (gate_finding("CQ-1", "code-quality", fix="optional", severity="P1"), "is not the gate's mapping")):
            with self.subTest(finding=finding):
                quality, report = self.handoff("code-quality-pass", [finding])
                self.refused(self.script, "pass", "--step", "code-quality-pass", "--handoff", quality, "--report", report,
                             "--root", self.project, message=message)
        quality, report = self.handoff("code-quality-pass", [gate_finding("CQ-1", "code-quality", severity="P1")])
        self.ok(self.script, "pass", "--step", "code-quality-pass", "--handoff", quality, "--report", report, "--root", self.project)
        arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture", severity=None)])
        self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report,
                     "--root", self.project, message="severity must be P0, P1 or P2")

    def test_P6_12_locators_outside_the_project_are_refused(self) -> None:
        outside = self.write("outside.txt", "secret\n", folder=self.tmp)
        (self.project / "app" / "escape.txt").symlink_to(outside)
        for locator in ("../outside.txt:1", f"{outside}:1", "app/escape.txt:1"):
            with self.subTest(locator=locator):
                arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture", evidence=[locator])])
                self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report,
                             "--root", self.project, message="is outside the reviewed project")
        arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture", evidence=["app/services/orders.py:1-4"])])
        self.ok(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report, "--root", self.project)
        arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture", evidence=["app/services/orders.py:9"])])
        self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report,
                     "--root", self.project, message="the file has 4 lines")

    def test_G2_clean_implementation_review_needs_its_sources(self) -> None:
        impl, report = self.handoff("implementation-pass", [], sources=[])
        self.refused(self.script, "pass", "--step", "implementation-pass", "--handoff", impl, "--report", report,
                     "--root", self.project, message="needs at least one authoritative source")
        gap = {"claim": "The urllib guidance for this version", "checked": "docs.python.org", "result": "UNAVAILABLE",
               "would_establish": "the page for Python 3.12", "core": True}
        impl, report = self.handoff("implementation-pass", [], sources=[], outcome="evidence-missing", gaps=[gap])
        self.ok(self.script, "pass", "--step", "implementation-pass", "--handoff", impl, "--report", report, "--root", self.project)

    def test_handoff_locators_must_be_cited_in_the_report(self) -> None:
        arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture")])
        args = ("pass", "--step", "architecture-pass", "--handoff", arch, "--report", report, "--root", self.project)
        self.ok(self.script, *args)
        report.write_text("# architecture report\nThe service imports the web layer (app/services/orders.py:1-3).\n",
                          encoding="utf-8")
        self.ok(self.script, *args)  # a range of the report that covers the line
        report.write_text("# architecture report\nThe only finding is at app/services/orders.py:20.\n", encoding="utf-8")
        self.refused(self.script, *args,
                     message="ARCH-1: app/services/orders.py:2 is not cited in the specialist report architecture-pass-report.md")

    def test_handoffs_must_follow_the_route_in_order(self) -> None:
        select, arch, impl = self.two_passes()
        self.refused(self.script, "assemble", "--select", select, "--pass", impl, "--pass", arch, "--root", self.project,
                     "--out-json", self.work / "f.json", "--out-md", self.work / "f.md", message="in route order")
        self.refused(self.script, "assemble", "--select", select, "--pass", arch, "--root", self.project,
                     "--out-json", self.work / "f.json", "--out-md", self.work / "f.md", message="one --pass per pass")
        other_report = self.write("other-report.md", "# other\n")
        self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", other_report,
                     "--root", self.project, message="`report_file` must name the specialist report")

    def select_with(self, route: str, evidence: dict) -> Path:
        value = json.loads(self.select(route, routed=[]).read_text(encoding="utf-8"))
        return self.write("select-route.json", {**value, "evidence": evidence})

    def test_D1_a_clean_review_needs_evidence_of_its_own_pass(self) -> None:
        arch, report = self.handoff("architecture-pass", [])
        report.write_text("# architecture report\nNo boundary violations in app/services.\n", encoding="utf-8")
        for label, evidence in (("an empty evidence map", {}), ("an empty list", {"architecture": []}),
                                ("evidence of another pass", {"implementation": [str(self.project)]})):
            with self.subTest(case=label):
                select = self.select_with("architecture-only", evidence)
                self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report,
                             "--root", self.project, "--select", select,
                             message="the architecture pass has no evidence in the route selection")
                result = self.assemble(select, arch)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("has no evidence in the route selection", result.stdout)
                self.assertFalse((self.work / "final.json").exists())
        # A genuine review without findings, on its own evidence, is a complete result.
        select = self.select_with("architecture-only", {"architecture": [str(self.project)]})
        self.assertEqual(self.assemble(select, arch).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual((final["outcome"], final["passes"][0]["outcome"], final["counts"]["findings"]), ("complete", "no-findings", 0))
        self.assertNotIn("INSUFFICIENT_EVIDENCE", (self.work / "final.md").read_text(encoding="utf-8"))

    def test_D2_an_empty_specialist_report_establishes_no_review(self) -> None:
        select = self.select_with("architecture-only", {"architecture": [str(self.project)]})
        for content in ("", " \n\t\n"):
            for findings in ([], [gate_finding("ARCH-1", "architecture")]):
                with self.subTest(content=repr(content), findings=len(findings)):
                    arch, report = self.handoff("architecture-pass", findings)
                    report.write_text(content, encoding="utf-8")
                    self.refused(self.script, "pass", "--step", "architecture-pass", "--handoff", arch, "--report", report,
                                 "--root", self.project, message="the specialist report is empty")
                    result = self.assemble(select, arch)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn("the specialist report is empty", result.stdout)
                    self.assertFalse((self.work / "final.json").exists())

    def test_D3_a_pass_without_evidence_may_still_report_the_gap(self) -> None:
        gap = {"claim": "The source files of the service", "checked": "the repository", "result": "NOT FOUND",
               "would_establish": "the source files", "core": True}
        select = self.select_with("architecture-only", {})
        arch, _ = self.handoff("architecture-pass", [], outcome="evidence-missing", gaps=[gap])
        self.assertEqual(self.assemble(select, arch).returncode, 0)
        self.assertEqual(json.loads((self.work / "final.json").read_text(encoding="utf-8"))["outcome"], "stopped")

    CORE_GAP = {"claim": "The source files of the service", "checked": "the repository", "result": "NOT FOUND",
                "would_establish": "the source files", "core": True}

    def test_F02_a_clean_result_cannot_rest_on_missing_core_evidence(self) -> None:
        select = self.select_with("architecture-only", {"architecture": [str(self.project)]})
        arch, report = self.handoff("architecture-pass", [], gaps=[self.CORE_GAP])  # outcome no-findings
        result = self.assemble(select, arch)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("outcome `no-findings` with a `core` gap", result.stdout)
        self.assertFalse((self.work / "final.json").exists())
        # The specialist's report stops; a handoff that reports no findings contradicts it.
        arch, report = self.handoff("architecture-pass", [])
        report.write_text("INSUFFICIENT_EVIDENCE: the service sources were not supplied\n", encoding="utf-8")
        for args in (("pass", "--step", "architecture-pass", "--handoff", arch, "--report", report, "--root", self.project),):
            self.refused(self.script, *args, message="the specialist report stops")
        self.assertIn("the specialist report stops", self.assemble(select, arch).stdout)
        self.assertFalse((self.work / "final.json").exists())
        # A partial result keeps working: findings with a gap the result does not depend on.
        arch, _ = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture")], gaps=[{**self.CORE_GAP, "core": False}])
        self.assertEqual(self.assemble(select, arch).returncode, 0)
        self.assertEqual(json.loads((self.work / "final.json").read_text(encoding="utf-8"))["outcome"], "complete")

    def test_F02_a_pass_without_its_evidence_closes_no_finding(self) -> None:
        select = self.select()
        arch, _ = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture")])
        impl, _ = self.handoff("implementation-pass", [], outcome="evidence-missing", sources=[], gaps=[self.CORE_GAP],
                               resolved=[{"id": "ARCH-1", "reason": "re-checked: the import is gone"}])
        self.refused(self.script, "pass", "--step", "implementation-pass", "--handoff", impl, "--report",
                     self.work / "implementation-pass-report.md", "--root", self.project, "--earlier", arch,
                     message="established nothing")
        result = self.assemble(select, arch, impl)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("established nothing", result.stdout)
        # Without the closure the finding stays open and is carried.
        impl, _ = self.handoff("implementation-pass", [], outcome="evidence-missing", sources=[], gaps=[self.CORE_GAP])
        self.assertEqual(self.assemble(select, arch, impl).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(([c["id"] for c in final["carried_findings"]], final["resolved_findings"]), (["ARCH-1"], []))

    def test_F03_another_projects_file_does_not_back_a_finding(self) -> None:
        select = self.select_with("architecture-only", {"architecture": [str(self.project)]})
        arch, report = self.handoff("architecture-pass", [gate_finding("ARCH-1", "architecture")])
        other = self.tmp / "other project" / "app" / "services" / "orders.py"
        report.write_text(f"# architecture report\n- {other.as_posix().replace(' ', '-')}:2\n", encoding="utf-8")
        result = self.assemble(select, arch)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("app/services/orders.py:2 is not cited in the specialist report", result.stdout)
        # The same project file, cited by its absolute path or by a range that covers the line, is accepted.
        for cited in (f"{self.cited}:2", f"{self.cited}:1-4", "app/services/orders.py:2"):
            with self.subTest(cited=cited):
                report.write_text(f"# architecture report\n- {cited}\n", encoding="utf-8")
                self.assertEqual(self.assemble(select, arch).returncode, 0)

    def test_every_pass_without_evidence_stops(self) -> None:
        gap = {"claim": "The source files of the service", "checked": "the repository", "result": "NOT FOUND",
               "would_establish": "the source files", "core": True}
        select = self.select("architecture-only", routed=[])
        arch, _ = self.handoff("architecture-pass", [], outcome="evidence-missing", gaps=[gap])
        self.assertEqual(self.assemble(select, arch).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["outcome"], "stopped")
        block = (self.work / "final.md").read_text(encoding="utf-8")
        self.assertTrue(block.startswith("INSUFFICIENT_EVIDENCE: no pass of route `architecture-only`"), block)
        checked = self.check_answer(GATE, block, self.project)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        with_confidence = self.check_answer(GATE, block + "\n".join(CONFIDENCE) + "\n", self.project)
        self.assertEqual(with_confidence.returncode, 1, with_confidence.stdout)


# ---------------------------------------------------------------- change test adequacy

RISKS = {"report_file": None, "gaps": [], "risks": [
    {"id": "R1", "behavior": "Coupon discount is capped at 50%", "severity": "high", "evidence": ["shop/pricing.py:3"], "test_level": "unit"},
    {"id": "R2", "behavior": "Rounding of totals", "severity": "low", "evidence": "shop/pricing.py:4"},
    {"id": "R3", "behavior": "Expired coupons are rejected", "severity": "medium", "evidence": ["shop/pricing.py:2"]},
    {"id": "R4", "behavior": "Currency is kept", "severity": "high", "evidence": ["shop/pricing.py:1"]},
    {"id": "R5", "behavior": "Logging of applied coupons", "severity": "medium", "evidence": ["shop/pricing.py:5"]},
    {"id": "R6", "behavior": "Free shipping threshold", "severity": "low", "evidence": ["shop/pricing.py:5"]},
    {"id": "R7", "behavior": "Subtotal of the cart", "severity": "medium", "evidence": ["shop/pricing.py:4"]},
]}
COVERAGE = {"report_file": None, "gaps": [], "coverage": [
    {"risk": "R1", "status": "Not covered", "evidence": ["tests/test_pricing.py (no coupon test)"]},
    {"risk": "R2", "status": "Weakly covered", "evidence": ["tests/test_pricing.py:3"]},
    {"risk": "R3", "status": "Weakly covered", "evidence": ["tests/test_pricing.py:6"], "weak_assertions": ["only checks no exception"]},
    {"risk": "R4", "status": "Covered", "evidence": ["tests/test_pricing.py:1-4"], "weak_assertions": ["asserts type only at line 2"]},
    {"risk": "R5", "status": "Not assessable", "evidence": ["log configuration not supplied"]},
    {"risk": "R7", "status": "Covered", "evidence": ["tests/test_pricing.py:1"]},
]}
GAP = {"claim": "The coverage run of the suite", "checked": "the repository; CI configuration", "result": "NOT FOUND",
       "would_establish": "a coverage report of the test run"}


class TestAdequacyTest(Workspace):
    def setUp(self) -> None:
        super().setUp()
        self.script = TESTS / "scripts" / "build_test_plan.py"
        self.project = self.tmp / "shop project"
        (self.project / "shop").mkdir(parents=True)
        (self.project / "tests").mkdir()
        (self.project / "shop" / "pricing.py").write_text("a\nb\nc\nd\ne\n", encoding="utf-8")
        (self.project / "tests" / "test_pricing.py").write_text("a\nb\nc\nd\ne\nf\n", encoding="utf-8")
        self.diff = self.write("change.diff", "--- a/shop/pricing.py\n+++ b/shop/pricing.py\n")
        # The specialist reports cite the evidence of their entries, as a handoff copies it from them.
        self.rr = self.write("regression-risk-report.md", "# Risks\n" + "".join(
            f"- {r['id']}: {e}\n" for r in RISKS["risks"] for e in ([r["evidence"]] if isinstance(r["evidence"], str) else r["evidence"])))
        self.cr = self.write("coverage-report.md", "# Coverage\n" + "".join(
            f"- {c['risk']}: {e}\n" for c in COVERAGE["coverage"] for e in c["evidence"]))
        self.risks = self.write("regression-risk.json", {**RISKS, "report_file": str(self.rr)})
        self.coverage = self.write("coverage.json", {**COVERAGE, "report_file": str(self.cr), "gaps": [GAP]})

    def scope(self, write_tests_requested: object = False) -> Path:
        return self.write("change-scope.json", {
            "change": "Coupon cap", "changed_files": ["shop/pricing.py"],
            "implementation_evidence": [str(self.project / "shop" / "pricing.py")], "test_evidence": [],
            "change_inputs": [str(self.diff)], "write_tests_requested": write_tests_requested})

    def assemble(self, scope: Path, *extra: object, out: str = "final") -> subprocess.CompletedProcess:
        return self.run_script(self.script, "assemble", "--scope", scope, "--risks", self.risks, "--coverage", self.coverage,
                               *extra, "--out-json", self.work / f"{out}.json", "--out-md", self.work / f"{out}.md")

    def test_P2_08_each_risk_is_in_exactly_one_class(self) -> None:
        plan = btp.build_plan(RISKS, COVERAGE)
        ids = {key: [item["risk"] for item in plan[key]] for key in btp.CLASSES}
        self.assertEqual(ids, {"covered": ["R4", "R7"], "required_additions": ["R1", "R3"], "optional_improvements": ["R2"],
                               "risks_without_test_answer": ["R6"], "evidence_gaps": ["R5"]})
        every = [rid for key in btp.CLASSES for rid in ids[key]]
        self.assertEqual(sorted(every), sorted(r["id"] for r in RISKS["risks"]))
        self.assertEqual(sum(plan["counts"][key] for key in btp.CLASSES), plan["counts"]["risks"])
        self.assertEqual(plan["covered"][0]["advice"], [{"reason": "weak assertions on a covered path",
                                                         "weak_assertions": ["asserts type only at line 2"]}])
        self.assertEqual(plan["covered"][1]["advice"], [])
        self.assertEqual(plan["counts"]["covered_with_advice"], 1)
        self.assertEqual(plan["required_additions"][0]["test_level"], "unit")
        self.assertIn("Risks: 7 = 2 covered + 2 required additions + 1 optional improvements", btp.render_markdown(plan))

    def test_refusals(self) -> None:
        unmatched = {**COVERAGE, "coverage": COVERAGE["coverage"] + [{"risk": "R9", "status": "Covered", "evidence": "x"}]}
        with self.assertRaisesRegex(btp.Refused, "no risk has the id 'R9'"):
            btp.build_plan(RISKS, unmatched)
        twice = {**COVERAGE, "coverage": COVERAGE["coverage"] + [{"risk": "R1", "status": "Covered", "evidence": "x"}]}
        with self.assertRaisesRegex(btp.Refused, "two coverage entries"):
            btp.build_plan(RISKS, twice)
        with self.assertRaisesRegex(btp.Refused, "status must be one of"):
            btp.build_plan(RISKS, {**COVERAGE, "coverage": [{"risk": "R1", "status": "covered", "evidence": "x"}]})
        with self.assertRaisesRegex(btp.Refused, "severity must be high, medium or low"):
            btp.build_plan({"risks": [{"id": "R1", "behavior": "x", "severity": "critical", "evidence": []}]}, {"coverage": []})

    def test_handoff_locators_must_be_cited_in_the_report(self) -> None:
        args = ("handoff", "--kind", "risks", "--handoff", self.risks, "--report", self.rr)
        self.ok(self.script, *args)
        self.rr.write_text("# Risks\n- R1: shop/pricing.py:3\n- R3: shop/pricing.py:2\n", encoding="utf-8")
        self.refused(self.script, *args, message="shop/pricing.py:4 is not cited in the specialist report regression-risk-report.md")
        self.refused(self.script, "assemble", "--scope", self.scope(), "--risks", self.risks, "--coverage", self.coverage,
                     "--out-json", self.work / "f.json", "--out-md", self.work / "f.md",
                     message="regression-risk: shop/pricing.py:1 is not cited")

    def test_an_empty_specialist_report_backs_no_handoff(self) -> None:
        # The handoffs below carry no locator, so only the report's content can show that the step ran.
        plain = self.write("plain risks.json", {"report_file": str(self.rr), "gaps": [], "risks": [
            {"id": "R1", "behavior": "Coupon cap", "severity": "high", "evidence": ["the coupon branch of pricing"]}]})
        for content in ("", "  \n"):
            with self.subTest(content=repr(content)):
                self.rr.write_text(content, encoding="utf-8")
                self.refused(self.script, "handoff", "--kind", "risks", "--handoff", plain, "--report", self.rr,
                             message="the specialist report regression-risk-report.md is empty")
        self.rr.write_text("# Risks\n- R1: the coupon branch of pricing\n", encoding="utf-8")
        self.ok(self.script, "handoff", "--kind", "risks", "--handoff", plain, "--report", self.rr)

    def test_cli_refuses_unmatched_and_writes_no_plan(self) -> None:
        coverage = self.write("bad coverage.json", {**COVERAGE, "coverage": [{"risk": "R8", "status": "Covered", "evidence": "x"}]})
        self.refused(self.script, "plan", "--risks", self.risks, "--coverage", coverage, "--out-json", self.work / "plan.json",
                     "--out-md", self.work / "plan.md", message="no risk has the id 'R8'")
        self.assertFalse((self.work / "plan.json").exists())
        self.refused(self.script, "handoff", "--kind", "coverage", "--handoff", coverage, "--report", self.cr, "--risks",
                     self.risks, message="`report_file` must name the specialist report")

    def test_final_result_has_covered_risks_gaps_and_counts(self) -> None:
        scope = self.scope()
        self.ok(self.script, "handoff", "--kind", "risks", "--handoff", self.risks, "--report", self.rr)
        self.ok(self.script, "handoff", "--kind", "coverage", "--handoff", self.coverage, "--report", self.cr, "--risks", self.risks)
        self.assertEqual(self.assemble(scope).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual([c["risk"] for c in final["covered"]], ["R4", "R7"])
        self.assertEqual(final["specialist_gaps"], [{"step": "coverage", **GAP}])
        self.assertEqual(final["tests"], {"requested": False, "written": None, "report_file": None, "run_command": None,
                                          "run_exit_code": None, "not_written_reason": "the user asked for an assessment only"})
        self.assertEqual({e["role"] for e in final["inputs"]},
                         {"change-scope", "risks", "coverage", "change", "risk-report", "coverage-report", "implementation-evidence"})
        block = (self.work / "final.md").read_text(encoding="utf-8")
        for text in ("### Covered", "| R7 |", "GAP: The coverage run of the suite", "Requested: no"):
            self.assertIn(text, block)
        answer = "Change: the coupon cap (uncommitted).\n\n" + block + "\n".join(CONFIDENCE) + "\n"
        checked = self.check_answer(TESTS, answer, self.project)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        no_confidence = self.check_answer(TESTS, "Change: the coupon cap.\n\n" + block, self.project)
        self.assertEqual(no_confidence.returncode, 1, no_confidence.stdout)
        self.assertEqual(self.assemble(scope, out="again").returncode, 0)
        self.assertEqual((self.work / "again.json").read_bytes(), (self.work / "final.json").read_bytes())

    def test_tests_are_written_only_when_the_request_asked(self) -> None:
        test_file, run = self.recorded_run(0)
        written = self.write_tests(test_file, run)
        self.refused(self.script, "assemble", "--scope", self.scope(False), "--risks", self.risks, "--coverage", self.coverage,
                     "--tests", written, "--test-run", run, "--out-json", self.work / "f.json", "--out-md", self.work / "f.md",
                     message="tests are written only when the user asked for them")
        result = self.assemble(self.scope(True))
        self.assertEqual(result.returncode, 1)
        self.assertIn("--tests-not-written", result.stdout)
        self.assertEqual(self.assemble(self.scope(True), "--tests-not-written", "the test runner is not installed").returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["tests"]["not_written_reason"], "the test runner is not installed")
        self.assertIn("`write_tests_requested` must be true or false", self.assemble(self.scope("yes")).stdout)
        self.usage_refused("assemble", "--scope", self.scope(True), "--risks", self.risks, "--coverage", self.coverage,
                           "--tests", written, "--out-json", self.work / "f.json", "--out-md", self.work / "f.md",
                           message="--tests and --test-run go together")

    def recorded_run(self, code: int, test_name: str = "test_coupon_cap.py") -> tuple[Path, Path]:
        test_file = self.write(test_name, "def test_cap():\n    assert True\n", folder=self.project / "tests")
        run = self.work / f"test-run {code}.json"
        result = self.run_script(TESTS / "scripts" / "run_and_record.py", "--cwd", self.project, "--receipt-out", run,
                                 "--input", test_file, "--", sys.executable, "-c", f"raise SystemExit({code})")
        self.assertEqual(result.returncode, 0 if code == 0 else 1, result.stdout + result.stderr)
        return test_file, run

    def write_tests(self, test_file: Path, run: Path, **extra) -> Path:
        facts = json.loads(run.read_text(encoding="utf-8"))["facts"]
        report = self.write("write-tests-report.md", "# Tests written\n")
        value = {"report_file": str(report), "tests_written": [str(test_file)], "run_command": facts["command_display"],
                 "run_exit_code": facts["exit_code"]}
        value.update(extra)
        return self.write("write-tests.json", value)

    def test_test_run_outcome_is_bound_to_its_receipt(self) -> None:
        scope = self.scope(True)
        test_file, run = self.recorded_run(1)  # a failing run is evidence too
        written = self.write_tests(test_file, run)
        self.assertEqual(self.assemble(scope, "--tests", written, "--test-run", run).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual((final["tests"]["written"], final["tests"]["run_exit_code"]), ([str(test_file)], 1))
        self.assertIn("exit code 1", (self.work / "final.md").read_text(encoding="utf-8"))
        self.assertIn("test-file", {e["role"] for e in final["inputs"]})
        other = self.write("test_other.py", "x = 1\n", folder=self.project / "tests")
        for extra, message in (({"run_exit_code": 0}, "is not the receipt's exit code"),
                               ({"run_command": "pytest"}, "is not the receipt's command"),
                               ({"tests_written": [str(test_file), str(other)]}, "is not an --input of the test run")):
            with self.subTest(extra=extra):
                bad = self.write_tests(test_file, run, **extra)
                result = self.assemble(scope, "--tests", bad, "--test-run", run, out="bad")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stdout)
        self.write_tests(test_file, run)
        test_file.write_text("def test_cap():\n    assert False\n", encoding="utf-8")
        result = self.assemble(scope, "--tests", written, "--test-run", run, "--verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("changed after the test run", result.stdout)

    def test_F01_every_file_the_test_run_recorded_is_an_input_of_the_result(self) -> None:
        scope = self.scope(True)
        data = self.write("cap.json", '{"cap": 50}\n', folder=self.project / "tests")
        test_file = self.write("test_coupon_cap.py", "def test_cap():\n    assert True\n", folder=self.project / "tests")
        run = self.work / "test-run.json"
        result = self.run_script(TESTS / "scripts" / "run_and_record.py", "--cwd", self.project, "--receipt-out", run,
                                 "--input", test_file, "--input", data, "--", sys.executable, "-c", "raise SystemExit(0)")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        written = self.write_tests(test_file, run)
        for target in (data, *self.aliases(data).values()):
            for option, outputs in (("--out-json", ("--out-json", target, "--out-md", self.work / "new.md")),
                                    ("--out-md", ("--out-json", self.work / "new.json", "--out-md", target))):
                with self.subTest(target=str(target), option=option):
                    self.usage_refused("assemble", "--scope", scope, "--risks", self.risks, "--coverage", self.coverage,
                                       "--tests", written, "--test-run", run, *outputs, message=f"usage error: {option}")
        self.assertEqual(self.assemble(scope, "--tests", written, "--test-run", run).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertIn(("test-run-input", str(data)), {(e["role"], e["path"]) for e in final["inputs"]})
        self.assertEqual(self.assemble(scope, "--tests", written, "--test-run", run, "--verify").returncode, 0)
        data.write_text('{"cap": 40}\n', encoding="utf-8")
        result = self.assemble(scope, "--tests", written, "--test-run", run, "--verify")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(f"stale: {data}, an --input of the test run, changed after the run", result.stdout)

    def test_WF1_outputs_never_replace_an_input_or_each_other(self) -> None:
        scope = self.scope(True)
        test_file, run = self.recorded_run(0)
        written = self.write_tests(test_file, run)
        plan_json, plan_md = self.work / "plan.json", self.work / "plan.md"
        for role, target in {"risks": self.risks, "coverage": self.coverage, "coverage report": self.cr,
                             "risk report": self.rr, **self.aliases(self.cr)}.items():
            with self.subTest(command="plan", role=role):
                self.usage_refused("plan", "--risks", self.risks, "--coverage", self.coverage, "--out-json", plan_json,
                                   "--out-md", target, message="usage error: --out-md")
        self.usage_refused("plan", "--risks", self.risks, "--coverage", self.coverage, "--out-json", plan_json,
                           "--out-md", plan_json, message="usage error: --out-json")
        new = self.work / "new final.json"
        targets = {"change scope": scope, "change.diff": self.diff, "coverage report": self.cr, "risks": self.risks,
                   "write-tests": written, "test run": run, "test file": test_file,
                   "write-tests report": self.work / "write-tests-report.md", **self.aliases(self.diff)}
        for role, target in targets.items():
            for option, outputs in (("--out-json", ("--out-json", target, "--out-md", self.work / "new.md")),
                                    ("--out-md", ("--out-json", new, "--out-md", target))):
                with self.subTest(command="assemble", role=role, option=option):
                    self.usage_refused("assemble", "--scope", scope, "--risks", self.risks, "--coverage", self.coverage,
                                       "--tests", written, "--test-run", run, *outputs, message=f"usage error: {option}")
        self.usage_refused("assemble", "--scope", scope, "--risks", self.risks, "--coverage", self.coverage,
                           "--tests-not-written", "r", "--out-json", new, "--out-md", self.work, message="is a folder")

    def evidence_scope(self, test_evidence: list | None = None) -> Path:
        implementation = self.project / "shop" / "pricing.py"
        tests = self.project / "tests" / "test_pricing.py"
        return self.write("change-scope.json", {
            "change": "Coupon cap", "changed_files": ["shop/pricing.py"], "implementation_evidence": [str(implementation)],
            "test_evidence": [str(tests)] if test_evidence is None else test_evidence,
            "change_inputs": [str(self.diff)], "write_tests_requested": False})

    def test_C1_C2_C4_C7_an_evidence_file_is_never_an_output(self) -> None:
        scope = self.evidence_scope()
        new = self.work / "new final.json"
        targets = {"implementation evidence": self.project / "shop" / "pricing.py",
                   "test evidence": self.project / "tests" / "test_pricing.py", "change input": self.diff,
                   **self.aliases(self.project / "tests" / "test_pricing.py")}
        for role, target in targets.items():
            for option, outputs in (("--out-json", ("--out-json", target, "--out-md", self.work / "new.md")),
                                    ("--out-md", ("--out-json", new, "--out-md", target))):
                with self.subTest(role=role, option=option):
                    # usage_refused: exit 2 and nothing under the temporary folder written, the other output included.
                    self.usage_refused("assemble", "--scope", scope, "--risks", self.risks, "--coverage", self.coverage,
                                       *outputs, message=f"usage error: {option}")

    def test_C3_an_edited_evidence_file_makes_the_delivered_result_stale(self) -> None:
        scope = self.evidence_scope()
        self.assertEqual(self.assemble(scope).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        roles = {e["role"]: e["path"] for e in final["inputs"]}
        self.assertEqual(roles["implementation-evidence"], str((self.project / "shop" / "pricing.py").resolve()))
        self.assertEqual(roles["test-evidence"], str((self.project / "tests" / "test_pricing.py").resolve()))
        self.assertEqual(self.assemble(scope, "--verify").returncode, 0)
        for role, path in (("implementation-evidence", self.project / "shop" / "pricing.py"),
                           ("test-evidence", self.project / "tests" / "test_pricing.py")):
            with self.subTest(role=role):
                original = path.read_bytes()
                path.write_bytes(original + b"# edited after the result\n")
                result = self.assemble(scope, "--verify")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"stale: input {role} {path.resolve()} changed since the result was written", result.stdout)
                path.write_bytes(original)
                self.assertEqual(self.assemble(scope, "--verify").returncode, 0)

    def test_evidence_that_is_not_a_file_stays_a_description(self) -> None:
        # The change scope lists evidence as strings; only the absolute path of an existing file is read.
        scope = self.evidence_scope(["no test exercises the coupon cap", "tests/test_pricing.py", str(self.project / "tests")])
        self.assertEqual(self.assemble(scope).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertNotIn("test-evidence", {e["role"] for e in final["inputs"]})

    def test_stale_inputs_are_refused_at_delivery(self) -> None:
        scope = self.scope()
        self.assertEqual(self.assemble(scope).returncode, 0)
        answer = self.write("answer.md", (self.work / "final.md").read_text(encoding="utf-8"))
        self.assertEqual(self.assemble(scope, "--verify", "--answer", answer).returncode, 0)
        twice = self.write("answer-twice.md", answer.read_text(encoding="utf-8") * 2)
        result = self.assemble(scope, "--verify", "--answer", twice)
        self.assertEqual(result.returncode, 1)
        self.assertIn("contains more than one result", result.stdout)
        self.diff.write_text("--- a/shop/pricing.py\n+++ b/shop/pricing.py\n@@ another change\n", encoding="utf-8")
        result = self.assemble(scope, "--verify", "--answer", answer)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"stale: input change {self.diff} changed since the result was written", result.stdout)
        self.cr.write_text(self.cr.read_text(encoding="utf-8") + "Edited after the handoff.\n", encoding="utf-8")
        self.assertIn(f"stale: input coverage-report {self.cr} changed", self.assemble(scope, "--verify").stdout)


# ---------------------------------------------------------------- search and conversion visibility

FUNNEL = {"steps": [
    {"id": "landing", "page": "/", "expected_event": "page_view", "conversion": False},
    {"id": "pricing", "page": "https://example.test/pricing/", "expected_event": "view_item", "conversion": False},
    {"id": "signup", "page": "signup.html", "expected_event": "sign_up", "conversion": True},
    {"id": "purchase", "url_pattern": "/checkout/*", "expected_event": "purchase", "conversion": True},
]}
PAGE_SIGNALS = {"format": "andy-agent-skills/page-signals", "pages": [
    {"page": "index.html", "title": "Home", "meta_description": "d", "canonical": "https://example.test/", "robots": "index,follow",
     "h1": ["Home"], "hreflang": [], "structured_data_types": [], "noindex": False},
    {"page": "pricing.html", "title": "Plans", "meta_description": "d", "canonical": "https://example.test/pricing", "robots": None,
     "h1": ["Plans"], "hreflang": [], "structured_data_types": ["Product"], "noindex": False},
    {"page": "signup.html", "title": "Sign up", "meta_description": None, "canonical": None, "robots": "noindex",
     "h1": ["Sign up"], "hreflang": [], "structured_data_types": [], "noindex": False},
    {"page": "checkout/pay.html", "title": "Pay", "meta_description": None, "canonical": None, "robots": None,
     "h1": [], "hreflang": [], "structured_data_types": [], "noindex": True},
]}
INVENTORY = {"format": "andy-agent-skills/tracking-inventory", "events": [
    {"name": "page_view", "params": [], "file": "index.html", "line": 8, "kind": "gtag-config"},
    {"name": "sign_up", "params": ["method"], "file": "js/tracking.js", "line": 2, "kind": "gtag"},
    {"name": "purchase", "params": ["transaction_id", "value", "currency"], "file": "js/checkout.js", "line": 9, "kind": "gtag"},
]}
OBSERVED = {"format": "andy-agent-skills/observed-events", "events": [
    {"name": "page_view", "count": 3, "params": {"page_location": "https://example.test/"}, "source": "session.har"},
    {"name": "sign_up", "count": 0, "params": {}, "source": "session.har"},
    {"name": "begin_checkout", "count": 1, "params": {}, "source": "session.har"},
]}
REPORT_CSV = ("# ----------------------------------------\n# Events\n# Start date: 20261101\n# End date: 20261130\n"
              "# ----------------------------------------\n\nEvent name,Event count,Total users\n"
              "page_view,\"1,204\",400\npurchase,41,39\nsign_up,12,12\n")


class VisibilityTest(Workspace):
    def setUp(self) -> None:
        super().setUp()
        self.script = VISIBILITY / "scripts" / "join_visibility_layers.py"
        self.files = {"funnel": self.write("funnel.json", FUNNEL), "pages": self.write("page-signals.json", PAGE_SIGNALS),
                      "inventory": self.write("tracking-inventory.json", INVENTORY),
                      "observed": self.write("observed-hits.json", OBSERVED), "report": self.write("ga4-events.csv", REPORT_CSV),
                      "har": self.write("session.har", "{}\n")}
        self.site = self.tmp / "site"
        for name, lines in (("index.html", 8), ("js/tracking.js", 2), ("js/checkout.js", 9)):
            self.write(name, "x\n" * lines, folder=self.site)

    def join(self, *, pages=True, inventory=True, observed=True, report=True, name="join") -> dict:
        args = ["join", "--funnel", self.files["funnel"], "--out-json", self.work / f"{name}.json", "--out-md", self.work / f"{name}.md"]
        for flag, key, use in (("--page-signals", "pages", pages), ("--tracking-inventory", "inventory", inventory),
                               ("--observed-events", "observed", observed), ("--reported", "report", report)):
            if use:
                args += [flag, self.files[key]]
        self.ok(self.script, *args)
        return json.loads((self.work / f"{name}.json").read_text(encoding="utf-8"))

    @staticmethod
    def values(result: dict, layer: str) -> dict:
        return {row["id"]: row[layer]["value"] for row in result["steps"]}

    def handoffs(self, unavailable: dict | None = None) -> dict:
        """define-funnel and the handoff of every layer not listed in `unavailable` (layer -> reason)."""
        unavailable = unavailable or {}
        seo, ga4 = self.write("discoverability-report.md", "# SEO\n"), self.write("tracking-report.md", "# GA4\n")
        layers = {layer: ({"unavailable": unavailable[layer]} if layer in unavailable else {"evidence": "supplied"})
                  for layer in jvl.LAYERS}
        paths = {"define-funnel": self.write("define-funnel.json", {"funnel_file": str(self.files["funnel"]), "layers": layers})}
        values = {
            "discoverability": {"report_file": str(seo), "page_signals_file": str(self.files["pages"]),
                                "findings": [{"id": "SEO-1", "summary": "signup.html is noindex"}]},
            "tracking-implementation": {"report_file": str(ga4), "tracking_inventory_file": str(self.files["inventory"]),
                                        "findings": [{"id": "GA4-1", "summary": "view_item is never sent"}]},
            "observed-events": {"observed_events_file": str(self.files["observed"]), "sources": [str(self.files["har"])]},
            "reported-conversions": {"report_export_file": str(self.files["report"]), "period": "2026-11-01/2026-11-30"},
        }
        for step, value in values.items():
            if jvl.STEP_LAYER[step] not in unavailable:
                paths[step] = self.write(f"{step}.json", value)
        return paths

    def assemble(self, paths: dict, *extra: object, out: str = "final") -> subprocess.CompletedProcess:
        args = ["assemble", "--define-funnel", paths["define-funnel"]]
        for step in jvl.ASSEMBLE_STEPS:
            if step in paths:
                args += [f"--{step}", paths[step]]
        return self.run_script(self.script, *args, "--out-json", self.work / f"{out}.json", "--out-md", self.work / f"{out}.md", *extra)

    def test_an_empty_specialist_report_backs_no_handoff(self) -> None:
        paths = self.handoffs()
        report = self.work / "discoverability-report.md"
        for content in ("", "\n \n"):
            with self.subTest(content=repr(content)):
                report.write_text(content, encoding="utf-8")
                self.refused(self.script, "handoff", "--step", "discoverability", "--handoff", paths["discoverability"],
                             "--report", report, message="the specialist report discoverability-report.md is empty")
                result = self.assemble(paths)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertFalse((self.work / "final.json").exists())
        report.write_text("# SEO\nsignup.html is noindex.\n", encoding="utf-8")
        self.ok(self.script, "handoff", "--step", "discoverability", "--handoff", paths["discoverability"], "--report", report)

    def test_four_layers(self) -> None:
        result = self.join()
        self.assertEqual(self.values(result, "discoverable"), {"landing": "yes", "pricing": "yes", "signup": "no", "purchase": "no"})
        self.assertEqual(self.values(result, "tracked"), {"landing": "yes", "pricing": "no", "signup": "yes", "purchase": "yes"})
        self.assertEqual(self.values(result, "observed"), {"landing": "yes", "pricing": "no", "signup": "no", "purchase": "no"})
        self.assertEqual(self.values(result, "reported"), {"landing": 1204, "pricing": "unknown", "signup": 12, "purchase": 41})
        self.assertEqual(result["steps"][3]["tracked"]["evidence"], ["js/checkout.js:9 (gtag)"])
        self.assertTrue(all(info["status"] == "available" for info in result["layers"].values()))

    def test_each_mismatch_type(self) -> None:
        found = {(m["type"], m["step"], m["event"]) for m in self.join()["mismatches"]}
        self.assertEqual(found, {
            ("tracked_not_observed", "signup", "sign_up"), ("tracked_not_observed", "purchase", "purchase"),
            ("observed_not_tracked", None, "begin_checkout"),
            ("reported_without_observed", "signup", "sign_up"), ("reported_without_observed", "purchase", "purchase")})

    def test_one_missing_layer_keeps_the_others(self) -> None:
        full = self.join(name="full")
        partial = self.join(observed=False, name="partial")
        self.assertEqual(set(self.values(partial, "observed").values()), {"UNAVAILABLE"})
        for layer in ("discoverable", "tracked", "reported"):
            self.assertEqual(self.values(partial, layer), self.values(full, layer), layer)
        self.assertEqual(partial["mismatches"], [])
        self.assertEqual(partial["mismatches_not_checked"], ["tracked_not_observed", "observed_not_tracked", "reported_without_observed"])

    def test_dynamic_names_url_patterns_and_no_layer(self) -> None:
        step = {"expected_event": "purchase"}
        self.assertEqual(jvl.tracked(step, {"events": [{"name": None, "params": [], "file": "js/a.js", "line": 3, "kind": "gtag"}]})["value"], "unknown")
        self.assertEqual(jvl.tracked(step, {"events": [], "gtm_containers": ["GTM-TEST"]})["value"], "unknown")
        self.assertEqual(jvl.tracked(step, {"events": []})["value"], "no")
        page = {"page": "a.html", "url": "https://example.test/a", "noindex": False, "robots_txt": {"allowed": False, "rule": "Disallow: /a"}}
        self.assertEqual(jvl.discoverable({"page": "https://example.test/a"}, [page])["value"], "no")
        self.assertEqual(jvl.normalize_page("https://example.test/a/index.html?x=1"), "/a")
        self.refused(self.script, "join", "--funnel", self.files["funnel"], "--out-json", self.work / "x.json",
                     "--out-md", self.work / "x.md", message="no layer has evidence")
        bad = self.write("bad.csv", "Name,Count\npurchase,4\n")
        self.refused(self.script, "join", "--funnel", self.files["funnel"], "--reported", bad, "--out-json",
                     self.work / "x.json", "--out-md", self.work / "x.md", message="--name-column")

    def test_P2_09_observed_events_are_bound_to_the_step_page(self) -> None:
        funnel = [{"id": "landing", "page": "/", "expected_event": "page_view", "conversion": False},
                  {"id": "pricing", "page": "/pricing", "expected_event": "page_view", "conversion": False},
                  {"id": "signup", "page": "/signup", "expected_event": "sign_up", "conversion": True}]
        expecting = {"page_view": ["landing", "pricing"], "sign_up": ["signup"]}
        located = [{"name": "page_view", "count": 3, "params": {"page_location": "https://example.test/"}, "source": "a.har"}]
        self.assertEqual(jvl.observed(funnel[0], located, expecting)["value"], "yes")
        pricing = jvl.observed(funnel[1], located, expecting)
        self.assertEqual(pricing["value"], "no")
        self.assertIn("seen only on other pages: https://example.test/", pricing["note"])
        listed = [{"name": "page_view", "count": 5, "params": {"page_location": ["https://example.test/", "https://example.test/pricing"]},
                   "source": "a.har"}]
        both = jvl.observed(funnel[1], listed, expecting)
        self.assertEqual((both["value"], both["count"]), ("yes", 5))
        self.assertIn("may include hits on them", both["note"])
        unlocated = [{"name": "page_view", "count": 3, "params": {}, "source": "a.har"},
                     {"name": "sign_up", "count": 1, "params": {}, "source": "a.har"}]
        shared = jvl.observed(funnel[1], unlocated, expecting)
        self.assertEqual(shared["value"], "unknown")
        self.assertIn("landing, pricing", shared["note"])
        single = jvl.observed(funnel[2], unlocated, expecting)
        self.assertEqual(single["value"], "yes")
        self.assertIn("event-wide count", single["note"])
        result = self.join()
        self.assertIn("landing observed: matched by page location", (self.work / "join.md").read_text(encoding="utf-8"))
        self.assertIn("not limited to this step's page", result["steps"][0]["reported"]["note"])

    def attribution(self, steps: list[dict], events: list[dict], name: str = "attr") -> tuple[list[tuple], str, dict]:
        """observed_not_tracked mismatches (step, event) of a join with an inventory that lacks the events."""
        self.files["funnel"] = self.write(f"{name}-funnel.json", {"steps": steps})
        self.files["observed"] = self.write(f"{name}-observed.json", {"format": "andy-agent-skills/observed-events", "events": events})
        result = self.join(pages=False, report=False, name=name)
        found = [(m["step"], m["event"]) for m in result["mismatches"] if m["type"] == "observed_not_tracked"]
        return found, (self.work / f"{name}.md").read_text(encoding="utf-8"), result

    PRICING = {"id": "pricing", "page": "/pricing", "expected_event": "view_item", "conversion": False}
    CHECKOUT = {"id": "checkout", "page": "/checkout", "expected_event": "view_item", "conversion": False}

    def test_F1_F2_a_mismatch_names_the_step_whose_page_shows_the_event(self) -> None:
        on_checkout = [{"name": "view_item", "count": 2, "params": {"page_location": "https://example.test/checkout"}, "source": "s.har"}]
        for label, steps in (("pricing first", [self.PRICING, self.CHECKOUT]), ("checkout first", [self.CHECKOUT, self.PRICING])):
            with self.subTest(order=label):
                found, block, result = self.attribution(steps, on_checkout, name=label.replace(" ", "-"))
                self.assertEqual(found, [("checkout", "view_item")])
                self.assertEqual({r["id"]: r["observed"]["value"] for r in result["steps"]}, {"pricing": "no", "checkout": "yes"})
                self.assertIn("- observed_not_tracked: step checkout, event view_item (observed-events: view_item x2 in s.har)", block)
                self.assertNotIn("step pricing", block)

    def test_F3_an_event_seen_on_several_step_pages_is_attributed_to_each(self) -> None:
        both = [{"name": "view_item", "count": 2, "params": {"page_location": "https://example.test/checkout"}, "source": "s.har"},
                {"name": "view_item", "count": 1, "params": {"page_location": "/pricing"}, "source": "s.har"}]
        found, block, _ = self.attribution([self.PRICING, self.CHECKOUT], both)
        self.assertEqual(found, [("pricing", "view_item"), ("checkout", "view_item")])
        self.assertIn("step pricing, event view_item (observed-events: view_item x1 in s.har)", block)
        self.assertIn("step checkout, event view_item (observed-events: view_item x2 in s.har)", block)

    def test_F4_F5_without_page_evidence_no_step_is_invented(self) -> None:
        unlocated = [{"name": "view_item", "count": 3, "params": {}, "source": "s.har"},
                     {"name": "begin_checkout", "count": 1, "params": {}, "source": "s.har"}]
        found, block, result = self.attribution([self.PRICING, self.CHECKOUT], unlocated)
        self.assertEqual(found, [(None, "begin_checkout"), (None, "view_item")])
        self.assertEqual({r["id"]: r["observed"]["value"] for r in result["steps"]}, {"pricing": "unknown", "checkout": "unknown"})
        self.assertIn("view_item is expected by the steps checkout, pricing", block)  # the uncertainty, per step
        self.assertIn("- observed_not_tracked: step -, event view_item", block)
        # One step expects the event: the event-wide count is that step's (the existing rule), and so is the mismatch.
        found, _, _ = self.attribution([self.PRICING], unlocated[:1], name="single")
        self.assertEqual(found, [("pricing", "view_item")])
        # Seen only on a page outside the funnel: not a step's.
        elsewhere = [{"name": "view_item", "count": 1, "params": {"page_location": "/blog"}, "source": "s.har"}]
        found, _, _ = self.attribution([self.PRICING, self.CHECKOUT], elsewhere, name="elsewhere")
        self.assertEqual(found, [(None, "view_item")])

    def test_observed_events_with_a_page_breakdown_bind_exact_counts(self) -> None:
        # An observed-events file lists each event once, with `pages` (path and count) and `hits_without_page`.
        funnel = [{"id": "landing", "page": "/", "expected_event": "page_view", "conversion": False},
                  {"id": "pricing", "page": "/pricing", "expected_event": "page_view", "conversion": False}]
        expecting = {"page_view": ["landing", "pricing"]}
        entry = [{"name": "page_view", "count": 6, "params": {}, "source": "a.har",
                  "pages": [{"path": "/", "count": 1}, {"path": "/pricing", "count": 3}], "hits_without_page": 2}]
        landing, pricing = jvl.observed(funnel[0], entry, expecting), jvl.observed(funnel[1], entry, expecting)
        self.assertEqual((landing["value"], landing["count"]), ("yes", 1))
        self.assertEqual((pricing["value"], pricing["count"]), ("yes", 3))
        self.assertIn("2 more hit(s) of page_view have no page location", pricing["note"])
        only_elsewhere = [{**entry[0], "count": 2, "pages": [{"path": "/", "count": 2}], "hits_without_page": 0}]
        self.assertEqual(jvl.observed(funnel[1], only_elsewhere, expecting)["value"], "no")

    def test_P2_10_a_malformed_export_row_is_reported_not_the_layer_dropped(self) -> None:
        self.files["report"] = self.write("ga4-events.csv", REPORT_CSV + "purchase_refund,(not set),3\nsign_up,n/a,1\n")
        result = self.join()
        self.assertEqual(self.values(result, "reported"), {"landing": 1204, "pricing": "unknown", "signup": "unknown", "purchase": 41})
        self.assertEqual([(r["row"], r["event"]) for r in result["reported_rows_rejected"]], [(4, "purchase_refund"), (5, "sign_up")])
        self.assertIn("rejected", result["steps"][2]["reported"]["note"])
        block = (self.work / "join.md").read_text(encoding="utf-8")
        self.assertIn("- row 4 (purchase_refund): count '(not set)'", block)

    def test_F04_a_count_with_invalid_grouping_is_rejected(self) -> None:
        self.files["report"] = self.write("ga4-events.csv", REPORT_CSV.replace("purchase,41,39", 'purchase,"1,2,3",39')
                                          .replace("sign_up,12,12", 'sign_up,"12 000",12'))
        result = self.join()
        self.assertEqual(self.values(result, "reported"), {"landing": 1204, "pricing": "unknown", "signup": 12000, "purchase": "unknown"})
        self.assertEqual([(r["event"], r["value"]) for r in result["reported_rows_rejected"]], [("purchase", "1,2,3")])
        for raw, count in (("1,204", 1204), ("1 204 000", 1204000), ("41", 41), ("1,2,3", None), ("1,20", None),
                           ("1,204 000", None), ("12,", None), ("", None), ("-3", None)):
            with self.subTest(raw=raw):
                self.assertEqual(jvl.parse_count(raw), count)

    def test_F04_a_period_the_export_contradicts_is_refused(self) -> None:
        export = self.write("ga4-events.json", {"format": "andy-agent-skills/reported-events",
                                                "events": [{"name": "purchase", "count": 67}], "period": "2022-01-01/2022-01-31"})
        for source, period in ((export, "2026-11-01/2026-11-30"), (self.files["report"], "2026-10")):
            with self.subTest(source=source.name, period=period):
                paths = self.handoffs()
                paths["reported-conversions"] = self.write("reported-conversions.json", {
                    "report_export_file": str(source), "period": period})
                result = self.assemble(paths, out="conflict")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("is not the period the export states", result.stdout)
                self.assertFalse((self.work / "conflict.json").exists())
        # The export's own period, as a range or as the whole month, is accepted and shown.
        for source, period in ((export, "2022-01-01/2022-01-31"), (export, "2022-01"), (self.files["report"], "2026-11")):
            with self.subTest(source=source.name, period=period):
                paths = self.handoffs()
                paths["reported-conversions"] = self.write("reported-conversions.json", {
                    "report_export_file": str(source), "period": period})
                self.assertEqual(self.assemble(paths).returncode, 0)
                self.assertEqual(json.loads((self.work / "final.json").read_text(encoding="utf-8"))["period"], period)

    def test_output_is_deterministic(self) -> None:
        self.join(name="a")
        self.join(name="b")
        for suffix in (".json", ".md"):
            self.assertEqual((self.work / f"a{suffix}").read_bytes(), (self.work / f"b{suffix}").read_bytes())

    def test_finding_locators_must_be_cited_in_the_report(self) -> None:
        paths = self.handoffs()
        report = self.work / "discoverability-report.md"
        args = ("handoff", "--step", "discoverability", "--handoff", paths["discoverability"], "--report", report)
        value = json.loads(paths["discoverability"].read_text(encoding="utf-8"))
        value["findings"][0]["evidence"] = "signup.html:4"
        paths["discoverability"].write_text(json.dumps(value), encoding="utf-8")
        self.refused(self.script, *args, message="signup.html:4 is not cited in the specialist report discoverability-report.md")
        report.write_text("# SEO\nsignup.html:4 has a noindex robots meta tag.\n", encoding="utf-8")
        self.ok(self.script, *args)

    def test_every_observed_hit_belongs_to_a_page_or_to_the_hits_without_one(self) -> None:
        cases = {"no pages for 3 hits": {"name": "purchase", "count": 3, "pages": []},
                 "3 hits not on a page": {"name": "purchase", "count": 5, "pages": [{"path": "/checkout", "count": 2}]},
                 "a page with no path": {"name": "purchase", "count": 1, "pages": [{"count": 1}]}}
        for label, entry in cases.items():
            with self.subTest(case=label):
                self.files["observed"] = self.write("observed-hits.json", {"format": "andy-agent-skills/observed-events",
                                                                           "events": [entry]})
                args = ["join", "--funnel", self.files["funnel"], "--observed-events", self.files["observed"],
                        "--out-json", self.work / "j.json", "--out-md", self.work / "j.md"]
                self.refused(self.script, *args, message="observed-events: event 1")
        self.files["observed"] = self.write("observed-hits.json", {"format": "andy-agent-skills/observed-events", "events": [
            {"name": "purchase", "count": 5, "pages": [{"path": "/checkout", "count": 2}], "hits_without_page": 3}]})
        self.join(pages=False, inventory=False, report=False)

    def test_hand_written_inventory_lists_of_the_wrong_shape_are_refused(self) -> None:
        cases = {"config": ["G-XXXX index.html:5"], "dynamic_events": [{"expression": "name"}], "gtm_containers": "GTM-AB"}
        for key, value in cases.items():
            with self.subTest(field=key):
                self.files["inventory"] = self.write("tracking-inventory.json", {**INVENTORY, key: value})
                args = ["join", "--funnel", self.files["funnel"], "--tracking-inventory", self.files["inventory"],
                        "--out-json", self.work / "j.json", "--out-md", self.work / "j.md"]
                self.refused(self.script, *args, message=f"`{key}` must be")
        self.files["pages"] = self.write("page-signals.json", {"pages": [{"page": "/", "noindex": False, "robots_txt": "allowed"}]})
        self.refused(self.script, "join", "--funnel", self.files["funnel"], "--page-signals", self.files["pages"],
                     "--out-json", self.work / "j.json", "--out-md", self.work / "j.md", message="`robots_txt` must be null")

    def test_a_hand_written_data_file_is_shown_as_such(self) -> None:
        paths = self.handoffs()
        handoff = json.loads(paths["tracking-implementation"].read_text(encoding="utf-8"))
        self.write("tracking-implementation.json", {**handoff, "extracted_by": "by me"})
        self.refused(self.script, "handoff", "--step", "tracking-implementation", "--handoff", paths["tracking-implementation"],
                     "--report", self.work / "tracking-report.md", message="`extracted_by` must be")
        self.write("tracking-implementation.json", {**handoff, "extracted_by": "hand"})
        self.assertEqual(self.assemble(paths).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["layers"]["tracking"]["source"], "tracking-inventory.json, written by hand")
        self.assertIn("- tracking: available (tracking-inventory.json, written by hand)",
                      (self.work / "final.md").read_text(encoding="utf-8"))

    def test_workflow_assemble_verify_and_checked_answer(self) -> None:
        paths = self.handoffs()
        self.ok(self.script, "handoff", "--step", "define-funnel", "--handoff", paths["define-funnel"])
        self.ok(self.script, "handoff", "--step", "discoverability", "--handoff", paths["discoverability"], "--report",
                self.work / "discoverability-report.md")
        self.ok(self.script, "handoff", "--step", "observed-events", "--handoff", paths["observed-events"])
        self.ok(self.script, "handoff", "--step", "reported-conversions", "--handoff", paths["reported-conversions"])
        self.usage_refused("handoff", "--step", "tracking-implementation", "--handoff", paths["tracking-implementation"],
                           message="--report is required")
        self.assertEqual(self.assemble(paths).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["funnel_file"], str(self.files["funnel"]))
        self.assertEqual(([f["id"] for f in final["seo_findings"]], [f["id"] for f in final["tracking_findings"]]), (["SEO-1"], ["GA4-1"]))
        self.assertIn(("observed-events file", str(self.files["har"])), {(e["role"], e["path"]) for e in final["inputs"]})
        block = (self.work / "final.md").read_text(encoding="utf-8")
        answer = self.write("answer.md", "Funnel: four steps, as requested.\n\n" + block + "\nFix SEO-1 first.\n")
        self.assertEqual(self.assemble(paths, "--verify", "--answer", answer).returncode, 0)
        checked = self.check_answer(VISIBILITY, answer.read_text(encoding="utf-8"), self.site)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        twice = self.write("answer-twice.md", block + "\n" + answer.read_text(encoding="utf-8"))
        result = self.assemble(paths, "--verify", "--answer", twice)
        self.assertEqual(result.returncode, 1)
        self.assertIn("contains more than one result", result.stdout)
        self.files["har"].write_text('{"log": {}}\n', encoding="utf-8")
        result = self.assemble(paths, "--verify", "--answer", answer)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"stale: input observed-events file {self.files['har']} changed", result.stdout)

    def test_P2_05_the_funnel_is_the_one_define_funnel_names(self) -> None:
        paths = self.handoffs()
        other = self.write("one-step.json", {"steps": [{"id": "only", "page": "/", "expected_event": "page_view", "conversion": False}]})
        result = self.run_script(self.script, "assemble", "--define-funnel", paths["define-funnel"], "--funnel", other,
                                 "--out-json", self.work / "f.json", "--out-md", self.work / "f.md")
        self.assertEqual(result.returncode, 2, result.stderr)  # no option can substitute the funnel
        self.assertEqual(self.assemble(paths).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual([s["id"] for s in final["steps"]], [s["id"] for s in FUNNEL["steps"]])
        self.files["funnel"].write_text(other.read_text(encoding="utf-8"), encoding="utf-8")
        result = self.assemble(paths, "--verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"stale: input funnel {self.files['funnel']} changed", result.stdout)

    def test_layers_follow_define_funnel(self) -> None:
        paths = self.handoffs({"reported": "no GA4 export was supplied"})
        self.assertEqual(self.assemble(paths).returncode, 0)
        final = json.loads((self.work / "final.json").read_text(encoding="utf-8"))
        self.assertEqual(final["layers"]["reported"]["status"], "UNAVAILABLE")
        self.assertEqual(final["evidence_gaps"], [{"layer": "reported", "result": "UNAVAILABLE", "reason": "no GA4 export was supplied"}])
        self.assertIn("GAP: the reported layer", (self.work / "final.md").read_text(encoding="utf-8"))
        extra = {**paths, "reported-conversions": self.write("reported-conversions.json", {
            "report_export_file": str(self.files["report"]), "period": "2026-11"})}
        self.assertIn("marks it unavailable", self.assemble(extra, out="x").stdout)
        missing = self.handoffs()
        del missing["observed-events"]
        self.assertIn("no observed-events handoff was given", self.assemble(missing, out="x").stdout)
        bad = self.handoffs()
        self.write("observed-events.json", {"observed_events_file": str(self.files["observed"]), "sources": []})
        self.assertIn("`sources` must list", self.assemble(bad, out="x").stdout)
        self.write("define-funnel.json", {"funnel_file": str(self.files["funnel"]), "layers": {"observed": {"evidence": "x"}}})
        self.refused(self.script, "handoff", "--step", "define-funnel", "--handoff", paths["define-funnel"], message="`layers` must name each")

    def test_every_layer_unavailable_stops(self) -> None:
        paths = self.handoffs({layer: "nothing was supplied" for layer in jvl.LAYERS})
        self.assertEqual(self.assemble(paths).returncode, 0)
        block = (self.work / "final.md").read_text(encoding="utf-8")
        self.assertTrue(block.startswith("INSUFFICIENT_EVIDENCE: no layer of the funnel has evidence"), block)
        self.assertEqual(block.count("GAP: "), 4)
        checked = self.check_answer(VISIBILITY, block, self.work)
        self.assertEqual(checked.returncode, 0, checked.stdout)

    def test_WF1_outputs_never_replace_an_input_or_each_other(self) -> None:
        paths = self.handoffs()
        new = self.work / "new final.json"
        targets = {"define-funnel": paths["define-funnel"], "funnel": self.files["funnel"], "page signals": self.files["pages"],
                   "HAR": self.files["har"], "observed events": self.files["observed"], "export": self.files["report"],
                   "observed handoff": paths["observed-events"], "SEO report": self.work / "discoverability-report.md",
                   **self.aliases(self.files["har"])}
        for role, target in targets.items():
            for option, outputs in (("--out-json", ("--out-json", target, "--out-md", self.work / "new.md")),
                                    ("--out-md", ("--out-json", new, "--out-md", target))):
                with self.subTest(command="assemble", role=role, option=option):
                    args = ["assemble", "--define-funnel", paths["define-funnel"]]
                    for step in jvl.ASSEMBLE_STEPS:
                        args += [f"--{step}", paths[step]]
                    self.usage_refused(*args, *outputs, message=f"usage error: {option}")
        for role, target in {"funnel": self.files["funnel"], "export": self.files["report"], **self.aliases(self.files["observed"])}.items():
            with self.subTest(command="join", role=role):
                self.usage_refused("join", "--funnel", self.files["funnel"], "--observed-events", self.files["observed"],
                                   "--reported", self.files["report"], "--out-json", new, "--out-md", target,
                                   message="usage error: --out-md")


# ---------------------------------------------------------------- contracts, documentation and evals

REMOVED = ("workflow_state", "verify_receipt", "workflow.json", "workflows.json", "result_check", "finalize")


class ContractsAndDocsTest(unittest.TestCase):
    def test_contracts_are_workflow_contracts_without_removed_tools(self) -> None:
        for skill in (GATE, TESTS, VISIBILITY):
            with self.subTest(skill=skill.name):
                text = (skill / "scripts" / "answer-contract.json").read_text(encoding="utf-8")
                contract = json.loads(text)
                self.assertEqual((contract["skill"], contract["role"]), (skill.name, "workflow"))
                self.assertNotIn("result_check", contract)
                self.assertEqual((contract["require"], contract["forbid"]), ([], []))

    def test_docs_name_no_removed_tool_and_their_commands_exist(self) -> None:
        command = re.compile(r'python3 "\$S/scripts/(?P<script>[\w.]+)" (?P<sub>[a-z][a-z-]*)')
        for skill in (GATE, TESTS, VISIBILITY):
            docs = [skill / "SKILL.md", *sorted((skill / "references").glob("*.md"))]
            for doc in docs:
                text = doc.read_text(encoding="utf-8")
                for word in REMOVED[:4]:
                    with self.subTest(doc=str(doc.relative_to(SKILLS)), word=word):
                        self.assertNotIn(word, text)
            for match in command.finditer((skill / "SKILL.md").read_text(encoding="utf-8")):
                script = skill / "scripts" / match.group("script")
                with self.subTest(skill=skill.name, command=match.group(0)):
                    self.assertTrue(script.is_file())
                    result = subprocess.run([sys.executable, "-B", str(script), match.group("sub"), "--help"],
                                            capture_output=True, text=True, timeout=60)
                    self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((skill / "scripts" / "workflow_state.py").exists())
            self.assertFalse((skill / "references" / "workflow.json").exists())

    def test_every_route_target_skill_exists(self) -> None:
        text = (GATE / "references" / "routing.md").read_text(encoding="utf-8")
        for target, skill in gf.ROUTE_TARGETS.items():
            self.assertIn(f"`{target}`", text)
            if skill is not None:
                self.assertTrue((SKILLS / skill / "SKILL.md").is_file(), f"{target} -> {skill}")
                self.assertIn(f"`{skill}`", text)
        for route in gf.ROUTES:
            self.assertIn(f"`{route}`", text)

    def test_handoff_schema_states_the_severity_mapping(self) -> None:
        text = (GATE / "references" / "handoff-schema.md").read_text(encoding="utf-8")
        for fix, severity in gf.SEVERITY_OF_FIX.items():
            self.assertIn(f"`{fix}` → `{severity}`", text)


if __name__ == "__main__":
    unittest.main()
