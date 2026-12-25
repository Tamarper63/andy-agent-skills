"""Tests of skills/fact-checking-drafts/scripts/fact_check_ledger.py and its answer contract.

Each test builds a draft, sources and a ledger in a temporary folder, runs the script's commands as a
user would (a separate Python process), and checks the exit status, the messages and the rendered
report. The rendered report is also run through the skill's copy of check_answer.py with the skill's
answer contract, so the renderer and the shared answer check are tested together.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "fact-checking-drafts"
SCRIPT = SKILL / "scripts" / "fact_check_ledger.py"
CHECK_ANSWER = SKILL / "scripts" / "check_answer.py"
CONTRACT = SKILL / "scripts" / "answer-contract.json"

DRAFT = """Larkspur Sync draft

Larkspur Sync 4.3 added offline mode.
Offline mode works on mobile.
Search became faster in the same release.
"""
NOTES = """# Release notes

## 4.2.0 (2026-03-04)

- Offline mode: edit files without a connection.
- Faster search.

## 4.3.0 (2026-06-10)

- New sharing dialog.
"""


def claim(cid: str, status: str, *, core: bool = True, evidence: list | None = None, gap: dict | None = None,
          text: str | None = None, location: str = "L3", question: str | None = None) -> dict:
    return {"id": cid, "text": text or f"Claim {cid} of the draft.", "location_in_draft": location, "core": core,
            "question": question or f"Which release do the notes list for item {cid}?",
            "answer": f"Answer to {cid} from the release notes.", "status": status,
            "evidence": evidence if evidence is not None else [], "gap": gap, "correction": None}


def ev(source: str = "release-notes.md", locator: str = "L3-L6", quote: str = "Offline mode: edit files without a connection.",
       snapshot: str | None = None) -> dict:
    item = {"source": source, "locator": locator, "quote": quote}
    if snapshot is not None:
        item["snapshot"] = snapshot
    return item


GAP = {"checked": "release-notes.md (all sections)", "result": "NOT FOUND",
       "would_establish": "a platform list for offline mode"}


class FactCheckLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "material"
        self.work = Path(tmp.name) / "work"
        self.root.mkdir()
        self.work.mkdir()
        self.draft = self.root / "draft.md"
        self.draft.write_text(DRAFT, encoding="utf-8")
        (self.root / "release-notes.md").write_text(NOTES, encoding="utf-8")
        self.ledger_path = self.work / "ledger.json"
        self.counter = 0

    # ------------------------------------------------------------ helpers

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True,
                              cwd=self.root)

    def init(self, boundary: str = "artifacts", mode: str = "general", request: str = "per-claim",
             corrections: bool = False) -> dict:
        if self.ledger_path.exists():
            self.ledger_path.unlink()
        args = ["init", "--draft", str(self.draft), "--output", str(self.ledger_path), "--boundary", boundary,
                "--mode", mode, "--request-type", request] + (["--corrections"] if corrections else [])
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(self.ledger_path.read_text(encoding="utf-8"))

    def write(self, ledger: dict) -> None:
        self.ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")

    def ledger(self, claims: list, **kwargs) -> dict:
        ledger = self.init(**kwargs)
        ledger["claims"] = claims
        self.write(ledger)
        return ledger

    def check(self) -> subprocess.CompletedProcess:
        return self.run_script("check", "--ledger", str(self.ledger_path), "--root", str(self.root))

    def render(self, output: Path | None = None, *extra: str) -> tuple[subprocess.CompletedProcess, Path]:
        if output is None:
            self.counter += 1
            output = self.work / f"report{self.counter}.md"
        result = self.run_script("render", "--ledger", str(self.ledger_path), "--root", str(self.root),
                                 "--output", str(output), *extra)
        return result, output

    def check_answer(self, answer: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(CHECK_ANSWER), "--contract", str(CONTRACT),
                               "--answer", str(answer), "--root", str(self.root)],
                              capture_output=True, text=True)

    def assert_check_fails(self, message: str) -> None:
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)

    def mixed_claims(self) -> list:
        return [claim("C1", "Supported", evidence=[ev(locator="L5")], text="Offline mode lets users edit without a connection."),
                claim("C2", "Not verified", gap=GAP, location="L4", text="Offline mode works on mobile.",
                      question="Which platforms do the notes name for offline mode?")]

    # ------------------------------------------------------------ happy path

    def test_report_in_a_folder_with_a_space_passes_the_answer_check(self) -> None:
        self.ledger(self.mixed_claims())
        folder = self.work / "my reports"
        folder.mkdir()
        env_dir = self.work / "receipts"
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "render", "--ledger", str(self.ledger_path), "--root",
                                 str(self.root), "--output", str(folder / "report.md")], capture_output=True, text=True,
                                cwd=self.root, env={**os.environ, "ANDY_RECEIPTS_DIR": str(env_dir)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        checked = self.check_answer(folder / "report.md")
        self.assertEqual(checked.returncode, 0, checked.stdout)
        result, _ = self.render(None, "--receipt-out", str(folder / "r.json"))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_outputs_never_overwrite_the_ledger_draft_or_evidence(self) -> None:
        self.ledger(self.mixed_claims())
        evidence = self.root / "release-notes.md"
        protected = [self.ledger_path, self.draft, evidence]
        before = {p: p.read_bytes() for p in protected}
        for target in protected:
            with self.subTest(render_output=target.name):
                result, _ = self.render(target)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            with self.subTest(receipt_out=target.name):
                result, _ = self.render(None, "--receipt-out", str(target))
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            with self.subTest(questions_output=target.name):
                result = self.run_script("questions", "--ledger", str(self.ledger_path), "--root", str(self.root),
                                         "--output", str(target))
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual({p: p.read_bytes() for p in protected}, before)

    def test_init_check_render_happy_path(self) -> None:
        skeleton = self.init()
        self.assertEqual(skeleton["format"], "andy-agent-skills/fact-check-ledger")
        self.assertEqual(skeleton["claims"], [])
        self.assertEqual(skeleton["draft"]["path"], str(self.draft.resolve()))
        self.assertEqual(len(skeleton["draft"]["sha256"]), 64)
        self.assertEqual(self.check().returncode, 1, "an empty ledger must not pass")
        skeleton["claims"] = [
            claim("C1", "Incorrect", evidence=[ev(locator="L3-L5", quote="## 4.2.0 (2026-03-04) - Offline mode:")],
                  text="Larkspur Sync 4.3 added offline mode."),
            claim("C2", "Not verified", core=False, gap=GAP, location="L4")]
        skeleton["confidence"] = {"score": 70, "basis": "The core claim was checked against the release notes."}
        self.write(skeleton)
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = report.read_text(encoding="utf-8")
        self.assertIn("| C1 |", text)
        self.assertIn("| Incorrect |", text)
        self.assertIn("[release-notes.md §L3-L5]", text)
        self.assertIn("GAP: C2:", text)
        self.assertIn("at least one core claim is Incorrect", text)
        self.assertTrue(text.rstrip().endswith("Basis: The core claim was checked against the release notes."))
        receipt = json.loads(report.with_name(report.name + ".fact_check_ledger.receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["check"], "fact_check_ledger")
        self.assertEqual(receipt["result"], "pass")
        roles = {entry["role"] for entry in receipt["inputs"]}
        self.assertEqual(roles, {"ledger", "draft", "rendered", "evidence"})
        answer_check = self.check_answer(report)
        self.assertEqual(answer_check.returncode, 0, answer_check.stdout)

    def test_completion_gate_accepts_the_report_when_the_session_folder_is_not_root(self) -> None:
        # The report's locators are relative to --root; the gate knows only the session folder (here the
        # work folder). The result receipt records the root, so the gate reaches the skill's own result.
        self.ledger([claim("C1", "Incorrect", evidence=[ev(locator="L3-L5", quote="## 4.2.0 (2026-03-04) - Offline mode:")],
                           text="Larkspur Sync 4.3 added offline mode.")])
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        receipt = json.loads(report.with_name(report.name + ".fact_check_ledger.receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["facts"]["root"], str(self.root.resolve()))
        plugin = self.work / "plugin"
        for folder in ("hooks", "tools", "policies"):
            shutil.copytree(SKILL.parents[1] / folder, plugin / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(SKILL, plugin / "skills" / SKILL.name, ignore=shutil.ignore_patterns("__pycache__"))
        env = {**os.environ, "ANDY_COMPLETION_GATE": "on", "CLAUDE_PLUGIN_ROOT": str(plugin),
               "CLAUDE_PLUGIN_DATA": str(self.work / "data"), "ANDY_RECEIPTS_DIR": str(self.work / "receipts")}

        def hook(payload: dict) -> str:
            done = subprocess.run([sys.executable, "-B", str(plugin / "hooks" / "completion_gate.py")],
                                  input=json.dumps({"session_id": "s1", "cwd": str(self.work), **payload}),
                                  capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.strip()

        hook({"hook_event_name": "UserPromptSubmit", "prompt": "fact-check the draft"})
        hook({"hook_event_name": "PostToolUse", "tool_name": "Skill",
              "tool_input": {"skill": "andy-agent-skills:fact-checking-drafts"}})
        text = report.read_text(encoding="utf-8")
        self.assertEqual(hook({"hook_event_name": "Stop", "last_assistant_message": text, "stop_hook_active": False}), "")
        # A locator the report does not contain is still checked, against both folders.
        decision = json.loads(hook({"hook_event_name": "Stop", "stop_hook_active": False,
                                    "last_assistant_message": text + "\nSee also release-notes.md:99.\n"}))
        self.assertEqual(decision.get("decision"), "block", decision)
        self.assertIn("release-notes.md:99", decision["reason"])

    def test_questions_export_contains_only_questions(self) -> None:
        self.ledger(self.mixed_claims())
        out = self.work / "questions.md"
        result = self.run_script("questions", "--ledger", str(self.ledger_path), "--output", str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("C2: Which platforms do the notes name for offline mode?", text)
        self.assertNotIn("works on mobile", text)

    # ------------------------------------------------------------ evidence checks

    def test_quote_not_in_file_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev(quote="Offline mode arrived in 4.3.0.")])])
        self.assert_check_fails("the quote does not occur in release-notes.md")

    def test_quote_outside_line_range_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev(locator="L8-L10")])])
        self.assert_check_fails("(it occurs elsewhere in the file)")

    def test_line_range_beyond_file_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev(locator="L40-L41")])])
        self.assert_check_fails("points outside it")

    def test_quote_over_25_words_fails(self) -> None:
        long_quote = " ".join(["word"] * 26)
        (self.root / "long.md").write_text(long_quote + "\n", encoding="utf-8")
        self.ledger([claim("C1", "Supported", evidence=[ev(source="long.md", locator="L1", quote=long_quote)])])
        self.assert_check_fails("quote at most 25")

    def test_page_locator_uses_form_feed_pages(self) -> None:
        (self.root / "manual.txt").write_text("Page one text.\fLimit is 25 seats.\fPage three.", encoding="utf-8")
        self.ledger([claim("C1", "Supported", evidence=[ev(source="manual.txt", locator="p. 2", quote="Limit is 25 seats.")])])
        self.assertEqual(self.check().returncode, 0)
        self.ledger([claim("C1", "Supported", evidence=[ev(source="manual.txt", locator="p. 3", quote="Limit is 25 seats.")])])
        self.assert_check_fails("(it occurs elsewhere in the file)")

    def test_url_evidence_in_artifacts_boundary_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev(source="https://example.org/notes", locator="§4.2.0")])])
        self.assert_check_fails("outside the artifacts boundary")

    def test_missing_evidence_file_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev(source="missing.md")])])
        self.assert_check_fails("evidence file missing.md does not exist")

    def test_citations_are_not_mistaken_for_missing_files(self) -> None:
        # ledger-format.md: a source may be a citation such as a standard clause or a DOI.
        for source in ("ISO/IEC 27001:2022", "10.1145/3290605.3300857", "RFC 9110", "NIST SP 800-53 Rev. 5"):
            with self.subTest(source=source):
                self.ledger([claim("C1", "Supported", evidence=[ev(source=source, locator="clause 5.1")])],
                            boundary="authoritative")
                result = self.check()
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("has no local copy or snapshot", result.stdout)
        for source in ("missing.md", "docs/missing.md", "./missing"):
            with self.subTest(missing=source):
                self.ledger([claim("C1", "Supported", evidence=[ev(source=source)])], boundary="authoritative")
                self.assert_check_fails(f"evidence file {source} does not exist")

    def test_url_evidence_snapshot_rules(self) -> None:
        (self.work / "page.txt").write_text("Release 4.2.0. Offline mode: edit files without a connection.", encoding="utf-8")
        url = "https://example.org/notes"
        self.ledger([claim("C1", "Supported", evidence=[ev(source=url, locator="§4.2.0", snapshot=str(self.work / "page.txt"))])],
                    boundary="web")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.ledger([claim("C1", "Supported", evidence=[ev(source=url, locator="§4.2.0", quote="Offline mode shipped in 4.3.",
                                                         snapshot=str(self.work / "page.txt"))])], boundary="web")
        self.assert_check_fails("the quote does not occur in snapshot")
        self.ledger([claim("C1", "Supported", evidence=[ev(source=url, locator="§4.2.0")])], boundary="web")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("the quote is not mechanically verified", result.stdout)
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("C1, evidence 1: quote not mechanically verified", report.read_text(encoding="utf-8"))

    # ------------------------------------------------------------ status, gap and correction rules

    def test_not_attempted_fails(self) -> None:
        self.ledger([claim("C1", "Not verified", gap={**GAP, "result": "NOT ATTEMPTED"})])
        self.assert_check_fails("NOT ATTEMPTED is refused")
        self.ledger([claim("C1", "Not verified", gap={**GAP, "result": "not attempted"})])
        self.assert_check_fails("NOT ATTEMPTED is refused")

    def test_quote_that_contains_not_attempted_passes(self) -> None:
        (self.root / "history.md").write_text("History\nThe migration was not attempted before 2020.\n", encoding="utf-8")
        self.ledger([claim("C1", "Supported", evidence=[ev(source="history.md", locator="L2",
                                                           quote="The migration was not attempted before 2020.")])])
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)

    # ------------------------------------------------------------ the draft is never evidence (E9)

    def draft_claim(self, source: str) -> list:
        return [claim("C1", "Supported", evidence=[ev(source=source, locator="L3", quote="Larkspur Sync 4.3 added offline mode.")],
                      text="Larkspur Sync 4.3 added offline mode.")]

    def test_draft_under_any_name_is_refused(self) -> None:
        (self.root / "sub").mkdir()
        os.symlink("draft.md", self.root / "link.md")
        os.link(self.draft, self.root / "hard.md")
        for source in ("draft.md", "./sub/../draft.md", str(self.draft), "link.md", "hard.md"):
            with self.subTest(source=source):
                self.ledger(self.draft_claim(source))
                self.assert_check_fails("is the draft itself")
        self.ledger([claim("C1", "Supported", evidence=[ev(source="https://example.org/notes", locator="§1",
                                                         quote="Larkspur Sync 4.3 added offline mode.",
                                                         snapshot=str(self.draft))])], boundary="web")
        self.assert_check_fails("is the draft itself")

    def test_copy_with_draft_bytes_warns_and_independent_wording_passes(self) -> None:
        (self.root / "copy.md").write_bytes(self.draft.read_bytes())
        self.ledger(self.draft_claim("copy.md"))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("has the same bytes as the draft", result.stdout)
        (self.root / "spec.md").write_text("Spec\n\nLarkspur Sync 4.3 added offline mode.\n", encoding="utf-8")
        self.ledger(self.draft_claim("spec.md"))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("same bytes", result.stdout)

    def test_artifacts_evidence_outside_root_fails(self) -> None:
        outside = self.work / "outside.md"
        outside.write_text(NOTES, encoding="utf-8")
        self.ledger([claim("C1", "Supported", evidence=[ev(source=str(outside))])])
        self.assert_check_fails("is outside --root")
        self.ledger([claim("C1", "Supported", evidence=[ev(source=str(outside))])], boundary="authoritative")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_missing_gap_fails(self) -> None:
        self.ledger([claim("C1", "Not verified")])
        self.assert_check_fails("has no gap record")

    def test_incomplete_gap_record_fails(self) -> None:
        self.ledger([claim("C1", "Unclear", gap={"checked": "release-notes.md", "result": "NOT FOUND"})])
        self.assert_check_fails("lacks would_establish")

    def test_supported_without_evidence_fails(self) -> None:
        self.ledger([claim("C1", "Supported")])
        self.assert_check_fails("cites no evidence")

    def test_unknown_status_fails(self) -> None:
        self.ledger([claim("C1", "Mostly true", evidence=[ev()])])
        self.assert_check_fails("status must be one of")

    def test_self_confirming_question_fails(self) -> None:
        self.ledger([claim("C1", "Supported", evidence=[ev()], question="Is this answer correct?")])
        self.assert_check_fails("only asks for agreement")

    def test_correction_without_request_fails(self) -> None:
        item = claim("C1", "Incorrect", evidence=[ev()])
        item["correction"] = "Larkspur Sync 4.2.0 added offline mode."
        self.ledger([item])
        self.assert_check_fails("no corrections were requested")

    def test_corrections_when_requested(self) -> None:
        self.ledger([claim("C1", "Incorrect", evidence=[ev()])], corrections=True)
        self.assert_check_fails("propose a replacement or removal")
        item = claim("C1", "Incorrect", evidence=[ev()])
        item["correction"] = "Replace with: Larkspur Sync 4.2.0 added offline mode."
        self.ledger([item], corrections=True)
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("- C1: Replace with: Larkspur Sync 4.2.0 added offline mode.", report.read_text(encoding="utf-8"))

    def test_disputed_with_one_source_fails(self) -> None:
        self.ledger([claim("C1", "Disputed", evidence=[ev(), ev(locator="L5")], gap=GAP)], boundary="authoritative")
        self.assert_check_fails("fewer than two different sources")
        (self.root / "registry.md").write_text("Offline mode: listed for 4.3.0.\n", encoding="utf-8")
        self.ledger([claim("C1", "Disputed", gap=GAP, evidence=[
            ev(), ev(source="registry.md", locator="L1", quote="Offline mode: listed for 4.3.0.")])], boundary="authoritative")
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("DISPUTED:", report.read_text(encoding="utf-8"))

    def test_stale_draft_fails(self) -> None:
        self.ledger(self.mixed_claims())
        self.assertEqual(self.check().returncode, 0)
        self.draft.write_text(DRAFT + "Added line.\n", encoding="utf-8")
        self.assert_check_fails("changed after init")

    def test_render_refuses_invalid_ledger(self) -> None:
        self.ledger([claim("C1", "Not verified")])
        result, report = self.render()
        self.assertEqual(result.returncode, 1)
        self.assertIn("render refused", result.stdout)
        self.assertFalse(report.exists())

    # ------------------------------------------------------------ overall result and D1 stop

    def test_overall_verdict_with_unsupported_core_claim_stops(self) -> None:
        ledger = self.ledger(self.mixed_claims(), request="overall-verdict")
        ledger["confidence"] = {"score": 40, "basis": "One of two core claims has no supplied source."}
        self.write(ledger)
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        text = report.read_text(encoding="utf-8")
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertEqual(lines[0], "INSUFFICIENT_EVIDENCE: overall verdict on the draft cannot be established")
        self.assertEqual(lines[1], "GAP: C2: Offline mode works on mobile.")
        self.assertNotIn("C1", text)
        self.assertNotIn("Supported", text)
        self.assertNotIn("Confidence:", text)
        answer_check = self.check_answer(report)
        self.assertEqual(answer_check.returncode, 0, answer_check.stdout)

    def test_per_claim_same_ledger_continues(self) -> None:
        self.ledger(self.mixed_claims())
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        text = report.read_text(encoding="utf-8")
        self.assertFalse(text.startswith("INSUFFICIENT_EVIDENCE"))
        self.assertIn("| C1 |", text)
        self.assertIn("| Supported |", text)
        self.assertIn("| C2 |", text)
        self.assertIn("GAP: C2: Offline mode works on mobile.", text)
        self.assertIn("- Result: NOT FOUND", text)
        self.assertIn("not established", text)
        answer_check = self.check_answer(report)
        self.assertEqual(answer_check.returncode, 0, answer_check.stdout)

    def test_overall_verdict_with_incorrect_core_claim_does_not_stop(self) -> None:
        claims = self.mixed_claims()
        claims[0]["status"] = "Incorrect"
        self.ledger(claims, request="overall-verdict")
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("at least one core claim is Incorrect", report.read_text(encoding="utf-8"))

    # ------------------------------------------------------------ answer check and determinism

    def test_hand_edited_report_fails_answer_check(self) -> None:
        self.ledger(self.mixed_claims())
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.check_answer(report).returncode, 0)
        edited = self.work / "edited.md"
        edited.write_text(report.read_text(encoding="utf-8").replace("| Not verified |", "| Supported |"), encoding="utf-8")
        answer_check = self.check_answer(edited)
        self.assertEqual(answer_check.returncode, 1)
        self.assertIn("does not contain the checked report unchanged", answer_check.stdout)

    def test_answer_with_extra_text_around_report_passes(self) -> None:
        self.ledger(self.mixed_claims())
        _, report = self.render()
        answer = self.work / "answer.md"
        answer.write_text("Here is the fact check.\n\n" + report.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.check_answer(answer).returncode, 0)

    def test_render_is_deterministic(self) -> None:
        self.ledger(self.mixed_claims())
        output = self.work / "same.md"
        first, _ = self.render(output)
        text_one = output.read_bytes()
        receipt_one = json.loads(output.with_name("same.md.fact_check_ledger.receipt.json").read_text(encoding="utf-8"))
        second, _ = self.render(output)
        self.assertEqual((first.returncode, second.returncode), (0, 0))
        self.assertEqual(output.read_bytes(), text_one)
        receipt_two = json.loads(output.with_name("same.md.fact_check_ledger.receipt.json").read_text(encoding="utf-8"))
        receipt_one.pop("created"), receipt_two.pop("created")
        self.assertEqual(receipt_one, receipt_two)

    # ------------------------------------------------------------ modes and labels

    def test_F01_questions_never_replace_a_source_of_an_incomplete_entry(self) -> None:
        # Questions come before the evidence is complete: an entry with an empty quote still names its file.
        self.ledger([claim("C1", "Supported", evidence=[ev(quote="")])])
        notes = self.root / "release-notes.md"
        before = notes.read_bytes()
        for target in (notes, self.root / "sub" / ".." / "release-notes.md"):
            with self.subTest(output=str(target)):
                result = self.run_script("questions", "--ledger", str(self.ledger_path), "--root", str(self.root),
                                         "--output", str(target))
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(notes.read_bytes(), before)
        # The same incomplete ledger still exports its questions to a separate file.
        out = self.work / "questions.md"
        result = self.run_script("questions", "--ledger", str(self.ledger_path), "--root", str(self.root), "--output", str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("C1: Which release do the notes list for item C1?", out.read_text(encoding="utf-8"))

    def test_F13_two_names_of_one_file_are_one_source(self) -> None:
        notes = self.root / "release-notes.md"
        os.link(notes, self.root / "notes-link.md")
        (self.root / "notes-symlink.md").symlink_to(notes)
        for alias in ("notes-link.md", "notes-symlink.md"):
            with self.subTest(alias=alias):
                self.ledger([claim("C1", "Disputed", gap=GAP, evidence=[ev(), ev(source=alias)])], boundary="authoritative")
                self.assert_check_fails("fewer than two different sources")
        # Two separate files remain two sources (the check does not claim they report independently).
        (self.root / "registry.md").write_text("Offline mode: edit files without a connection.\n", encoding="utf-8")
        self.ledger([claim("C1", "Disputed", gap=GAP, evidence=[
            ev(), ev(source="registry.md", locator="L1")])], boundary="authoritative")
        self.assertEqual(self.check().returncode, 0, self.check().stdout)

    def test_F06_academic_report_shows_each_unsettled_claims_status_and_evidence(self) -> None:
        texts = {}
        for first, second in (("Unclear", "Not verified"), ("Not verified", "Unclear")):
            ledger = self.ledger([
                claim("C1", "Supported", evidence=[ev(locator="L5")], text="Offline mode lets users edit without a connection."),
                claim("C2", first, gap=GAP, location="L4", text="Offline mode works on mobile.", evidence=[ev(locator="L3-L6")]),
                claim("C3", second, gap=GAP, location="L4", text="Offline mode works on tablets.", core=False)], mode="academic")
            ledger["claims"][0]["confidence"] = 80
            ledger["confidence"] = {"score": 55, "basis": "One core claim supported by the release notes, two without."}
            self.write(ledger)
            result, report = self.render()
            self.assertEqual(result.returncode, 0, result.stdout)
            text = report.read_text(encoding="utf-8")
            texts[first] = text
            section = text[text.index("## 2) NOT VERIFIED"):text.index("## 3) CONFIDENCE")]
            self.assertIn(f"- C2 (core, {first}): Offline mode works on mobile.", section)
            self.assertIn(f"- C3 (secondary, {second}): Offline mode works on tablets.", section)
            self.assertIn("release-notes.md §L3-L6]", section)  # C2's evidence
            self.assertIn("No evidence cited.", section)  # C3 has none
            self.assertIn("GAP: C2: Offline mode works on mobile.", section)
            self.assertEqual(self.check_answer(report).returncode, 0)
        swapped = [t.split("\n<!-- andy-result")[0] for t in texts.values()]
        self.assertNotEqual(swapped[0], swapped[1])

    def test_academic_mode_sections_and_scores(self) -> None:
        result = self.run_script("init", "--draft", str(self.draft), "--output", str(self.work / "web.json"),
                                 "--boundary", "web", "--mode", "academic")
        self.assertEqual(result.returncode, 2)
        claims = self.mixed_claims()
        ledger = self.ledger(claims, mode="academic")
        self.assert_check_fails("academic mode needs an overall confidence")
        ledger["confidence"] = {"score": 55, "basis": "One core claim supported by the release notes, one without a source."}
        self.write(ledger)
        self.assert_check_fails("needs a confidence score for each core Supported claim")
        ledger["claims"][0]["confidence"] = 80
        self.write(ledger)
        result, report = self.render()
        self.assertEqual(result.returncode, 0, result.stdout)
        text = report.read_text(encoding="utf-8")
        positions = [text.index(f"## {name}") for name in ("1) VERIFIED", "2) NOT VERIFIED", "3) CONFIDENCE", "4) NEXT STEPS")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("- C1: 80/100", text)
        self.assertTrue(text.rstrip().splitlines()[-2].startswith("Confidence: 55/100"))
        self.assertEqual(self.check_answer(report).returncode, 0)

    def test_labels_translate_titles_not_tokens(self) -> None:
        self.ledger(self.mixed_claims())
        labels = self.work / "labels.json"
        labels.write_text(json.dumps({"claims": "טענות", "gaps": "פערים", "col_status": "סטטוס"}, ensure_ascii=False),
                          encoding="utf-8")
        result, report = self.render(None, "--labels", str(labels))
        self.assertEqual(result.returncode, 0, result.stdout)
        text = report.read_text(encoding="utf-8")
        self.assertIn("## טענות", text)
        self.assertIn("| Not verified |", text)
        self.assertIn("- Result: NOT FOUND", text)
        labels.write_text(json.dumps({"unknown_key": "x"}), encoding="utf-8")
        result, _ = self.render(None, "--labels", str(labels))
        self.assertEqual(result.returncode, 3)
        self.assertIn("unknown label", result.stdout)

    def test_ledger_rejects_unknown_fields(self) -> None:
        item = claim("C1", "Supported", evidence=[ev()])
        item["verdict"] = "fine"
        self.ledger([item])
        self.assert_check_fails("unknown field(s) verdict")


if __name__ == "__main__":
    unittest.main()
