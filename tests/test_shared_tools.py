"""Tests for the shared check tools in tools/: answer checks, receipts, runs, inventory, versions, sync."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
import andy_common as common  # noqa: E402
import check_answer  # noqa: E402
import detect_versions  # noqa: E402
import inventory_files  # noqa: E402

CONTRACT = {"format": "andy-agent-skills/answer-contract", "format_version": 1, "skill": "demo", "version": "1.0.0",
            "role": "skill", "confidence": "required", "stop_allowed": True, "severity": True, "locators": "verify"}
GOOD = """Finding P1: the value differs (src.txt:2).
Claim X is NOT VERIFIED.

GAP: Claim X
- Checked: src.txt
- Result: NOT FOUND
- Would establish: the configuration export

Confidence: 70/100 (evidence strength, not a probability)
Basis: one of two claims checked against src.txt.
"""


def run_tool(*args, env=None):
    return subprocess.run([sys.executable, "-B", *map(str, args)], capture_output=True, text=True, env=env)


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        # The shared receipts folder takes part in the newest-run rule: one per test, so runs of the same
        # command in other tests cannot count as newer runs here.
        previous = os.environ.get("ANDY_RECEIPTS_DIR")
        os.environ["ANDY_RECEIPTS_DIR"] = str(self.tmp / "shared-receipts")
        self.addCleanup(lambda: os.environ.pop("ANDY_RECEIPTS_DIR") if previous is None
                        else os.environ.__setitem__("ANDY_RECEIPTS_DIR", previous))
        (self.tmp / "src.txt").write_text("a\nb\nc\n", encoding="utf-8")
        self.contract = self.tmp / "contract.json"
        self.contract.write_text(json.dumps(CONTRACT), encoding="utf-8")

    def check(self, text, contract=None, receipts=()):
        return check_answer.check_text(contract or CONTRACT, text, [self.tmp], list(receipts))


class HandoffLocators(unittest.TestCase):
    """The workflow tools refuse a handoff locator its specialist report does not cite."""

    def test_same_line_or_covering_range_of_the_same_file_cites_a_locator(self) -> None:
        report = "See app/x.py:3, lib/y.py:10-20, ./docs/a.md:5 and /abs/project/src/z.py:7. The meeting is at 10:30."
        locators = [("app/x.py", 3, 3), ("lib/y.py", 12, 14), ("docs/a.md", 5, 5), ("src/z.py", 7, 7),
                    ("/abs/project/app/x.py", 3, 3), ("app/x.py", 4, 4), ("lib/y.py", 19, 21), ("q.py", 10, 10), ("q.py", 10, 10)]
        # With the project folder, an absolute path in it and the relative path name the same file.
        self.assertEqual(common.locators_not_in_report(locators, report, Path("/abs/project")),
                         ["app/x.py:4", "lib/y.py:19-21", "q.py:10"])
        # Without it, only the same written path counts: which project `src/z.py` belongs to is unknown.
        self.assertEqual(common.locators_not_in_report(locators, report),
                         ["src/z.py:7", "/abs/project/app/x.py:3", "app/x.py:4", "lib/y.py:19-21", "q.py:10"])

    def test_F03_another_projects_file_with_the_same_ending_is_not_the_same_file(self) -> None:
        report = "See /other/project/app/x.py:3."
        self.assertEqual(common.locators_not_in_report([("app/x.py", 3, 3)], report, Path("/abs/project")), ["app/x.py:3"])
        self.assertEqual(common.locators_not_in_report([("app/x.py", 3, 3)], report), ["app/x.py:3"])
        self.assertEqual(common.locators_not_in_report([("app/x.py", 3, 3)], report, Path("/other/project")), [])
        self.assertEqual(common.locators_not_in_report([("app/x.py", 3, 3)], "/abs/project/app/x.py:1-9",
                                                       Path("/abs/project")), [])

    def test_G3_a_single_line_does_not_cite_a_range_that_starts_there(self) -> None:
        self.assertEqual(common.locators_not_in_report([("x.py", 1, 4)], "Only x.py:1 is cited."), ["x.py:1-4"])
        self.assertEqual(common.locators_not_in_report([("x.py", 1, 4)], "x.py:1-4 and x.py:1"), [])
        self.assertEqual(common.locators_not_in_report([("x.py", 2, 3)], "x.py:1-4"), [])

    def test_G4_files_that_share_only_a_basename_are_different_files(self) -> None:
        # A bare file name, or another folder, does not name the same file as app/x.py.
        for report in ("x.py:3", "lib/x.py:3", "/abs/project/lib/x.py:3"):
            with self.subTest(report=report):
                self.assertEqual(common.locators_not_in_report([("app/x.py", 3, 3)], report), ["app/x.py:3"])
        self.assertEqual(common.locators_not_in_report([("x.py", 3, 3)], "app/x.py:3"), ["x.py:3"])
        self.assertEqual(common.locators_not_in_report([("y.py", 12, 14)], "lib/y.py:10-20"), ["y.py:12-14"])

    def test_locators_in_free_text(self) -> None:
        self.assertEqual(common.locators_in(["shop/a.py:3 and b.md:1-2", "ratio 4.5:1 at 10:30", "no locator"]),
                         [("shop/a.py", 3, 3), ("b.md", 1, 2)])

    def test_G6_absolute_paths_are_locators_and_urls_are_not(self) -> None:
        self.assertEqual(common.locators_in(["see /abs/project/x.py:3 and (/abs/y.md:1-2)"]),
                         [("/abs/project/x.py", 3, 3), ("/abs/y.md", 1, 2)])
        self.assertEqual(common.locators_in(["https://example.com/a/b.py:3", "file:///abs/c.py:4", "localhost:3000",
                                             "ratio 4.5:1", "at 10:30:15", "C:/w/x.py:3", "user@host:/x.py:2"]), [])


class AnswerChecks(Workspace):
    def test_good_answer_passes(self):
        result = self.check(GOOD)
        self.assertEqual(result["errors"], [])
        self.assertFalse(result["stopped"])

    def test_each_defect_is_reported(self):
        cases = {
            "NOT ATTEMPTED": GOOD.replace("Result: NOT FOUND", "Result: NOT ATTEMPTED"),
            "NOT_VERIFIED": GOOD.replace("NOT VERIFIED", "NOT_VERIFIED"),
            "Confidence: N/100": GOOD.replace("70/100 (evidence strength, not a probability)", "70%"),
            "outside the scale": GOOD.replace("P1", "P4"),
            "do not exist": GOOD.replace("src.txt:2", "src.txt:9"),
            "Basis:": GOOD.replace("Basis: one of two claims checked against src.txt.", "Because."),
            "Would establish": GOOD.replace("- Would establish: the configuration export\n", ""),
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected):
                errors = self.check(text)["errors"]
                self.assertTrue(any(expected in e for e in errors), errors)

    def test_prose_spelling_is_not_a_marker_error(self):
        text = GOOD.replace("Claim X is NOT VERIFIED.", "Claim X was not verified and the page was unavailable.")
        self.assertEqual(self.check(text)["errors"], [])

    def test_required_confidence_missing(self):
        text = GOOD.split("Confidence:")[0]
        self.assertTrue(any("no `Confidence" in e for e in self.check(text)["errors"]))

    def test_contrast_ratios_are_not_locators(self):
        import check_answer
        refs = [m.group("path") for m in check_answer.PATH_LINE_REF.finditer("Ratio 4.5:1 and 1.67:1; see app.css:12 and v2/x.py:3-4.")]
        self.assertEqual(refs, ["app.css", "v2/x.py"])

    def test_forbidden_token_in_quoted_code_is_not_a_marker(self):
        quoted = ("The CI log says `job 4: status NOT ATTEMPTED`.\n\n```text\njob 5: status NOT ATTEMPTED\n```\n\n" + GOOD)
        self.assertEqual(self.check(quoted)["errors"], [])
        errors = self.check("Job 4 status: NOT ATTEMPTED.\n" + GOOD)["errors"]
        self.assertTrue(any("NOT ATTEMPTED` is not allowed" in e for e in errors), errors)

    def test_marker_spelling_in_quoted_code_is_not_a_marker(self):
        quoted = "The handler returns `HTTPStatus.NOT_FOUND`.\n\n```python\nreturn HTTPStatus.NOT_FOUND\n```\n\n" + GOOD
        self.assertEqual(self.check(quoted)["errors"], [])
        errors = self.check("The handler returns NOT_FOUND.\n" + GOOD)["errors"]
        self.assertTrue(any("`NOT_FOUND` should be written exactly as `NOT FOUND`" in e for e in errors), errors)

    def test_short_basis_line_names_the_minimum(self):
        errors = self.check(GOOD.replace("Basis: one of two claims checked against src.txt.", "Basis: diff"))["errors"]
        self.assertTrue(any("at least 10 characters" in e for e in errors), errors)

    def test_forbidden_token_is_a_case_sensitive_marker(self):
        self.assertEqual(self.check("The rerun was not attempted.\n" + GOOD)["errors"], [])
        self.assertTrue(any("NOT ATTEMPTED" in e for e in self.check("Rerun: NOT ATTEMPTED.\n" + GOOD)["errors"]))

    def test_text_answers_are_the_authors_own_words(self):
        import check_answer
        author = "Confidence: high\nNOT_VERIFIED is our ticket label.\nGAP: none\n"
        contract = {"answer": "text", "confidence": "optional", "stop_allowed": False}
        self.assertEqual(check_answer.check_text(contract, author, [], [])["errors"], [])
        self.assertTrue(check_answer.check_text({**contract, "answer": "report"}, author, [], [])["errors"])

    def test_result_token_after_confidence_is_allowed(self):
        self.assertEqual(self.check(GOOD + "<!-- andy-result: demo_render /tmp/r.json -->\n")["errors"], [])

    def test_confidence_must_end_the_answer(self):
        text = GOOD + "\nOne more paragraph.\n"
        self.assertTrue(any("must end the answer" in e for e in self.check(text)["errors"]))

    def test_F09_a_bare_control_marker_is_not_an_answer(self):
        import check_answer
        stop = ("INSUFFICIENT_EVIDENCE: the retention period cannot be established\n\n"
                "GAP: The service retains logs for 45 days.\n- Checked: policy.pdf p. 1-12\n- Result: NOT FOUND\n"
                "- Would establish: the current retention schedule\n")
        pause = "NEEDS INPUT: Which branch should the review compare against?\n"
        mention = "INSUFFICIENT_EVIDENCE is the marker a skill writes when it stops.\n"
        five = ("assessing-change-test-adequacy", "auditing-search-and-conversion-visibility", "fact-checking-drafts",
                "reviewing-code-security", "running-engineering-quality-gate")
        for path in (ROOT / "skills" / name / "scripts" / "answer-contract.json" for name in five):
            contract = check_answer.load_contract(path)
            for bare in ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE:", "NEEDS INPUT:", "NEEDS INPUT", "  NEEDS INPUT:  \n\n"):
                with self.subTest(skill=contract["skill"], answer=bare):
                    errors = check_answer.check_text(contract, bare + "\n", [self.tmp], [])["errors"]
                    self.assertTrue(any("alone is not a complete stop or pause" in e for e in errors), errors)
            with self.subTest(skill=contract["skill"], answer="valid stop and pause"):
                self.assertEqual(check_answer.check_text(contract, stop, [self.tmp], [])["errors"], [])
                self.assertEqual(check_answer.check_text(contract, pause, [self.tmp], [])["errors"], [])
                errors = check_answer.check_text(contract, mention, [self.tmp], [])["errors"]
                self.assertFalse(any("alone is not a complete" in e for e in errors), errors)
        # A text contract (the user's own words, revised) keeps its exception.
        text_contract = {"answer": "text", "confidence": "optional", "stop_allowed": False}
        self.assertEqual(check_answer.check_text(text_contract, "NEEDS INPUT:\n", [], [])["errors"], [])

    def test_d1_stop_with_gap_records_passes(self):
        text = ("INSUFFICIENT_EVIDENCE: the retention period cannot be established\n\n"
                "GAP: retention is 45 days\n- Checked: policy.md\n- Result: UNAVAILABLE\n- Would establish: the policy\n")
        result = self.check(text)
        self.assertTrue(result["stopped"])
        self.assertEqual(result["errors"], [])

    def test_d1_stop_rejects_partial_findings_and_score(self):
        text = ("HANDS UP – no source, cannot verify.\nGAP: x\n- Checked: a\n- Result: NOT FOUND\n- Would establish: b\n"
                "It is probably 45 days.\nConfidence: 40/100 (evidence strength, not a probability)\nBasis: a guess here.\n")
        errors = self.check(text)["errors"]
        self.assertTrue(any("only gap records" in e for e in errors), errors)
        self.assertTrue(any("no confidence" in e for e in errors), errors)

    def test_rule_sentinel_alone_is_accepted_as_the_rules_that_define_it_require(self):
        # Current limitation (E5): the HANDS UP rules say to give the line alone, so gap records are optional.
        self.assertEqual(self.check("HANDS UP – no source, cannot verify.\n")["errors"], [])
        errors = self.check("HANDS UP – no source, cannot verify.\nProbably true anyway.\n")["errors"]
        self.assertTrue(any("only gap records" in e for e in errors))

    def test_stop_without_gap_and_marker_not_first(self):
        self.assertTrue(any("at least one gap" in e for e in self.check("INSUFFICIENT_EVIDENCE: x\n")["errors"]))
        late = "Some text.\nHANDS UP – no source, cannot verify.\n"
        self.assertTrue(any("first line" in e for e in self.check(late)["errors"]))

    def test_stop_refused_when_contract_forbids_it(self):
        text = "INSUFFICIENT_EVIDENCE: x\nGAP: y\n- Checked: a\n- Result: NOT FOUND\n- Would establish: b\n"
        errors = self.check(text, {**CONTRACT, "stop_allowed": False})["errors"]
        self.assertTrue(any("does not allow a stop" in e for e in errors))

    def test_pause_skips_result_requirements_only(self):
        self.assertEqual(self.check("NEEDS INPUT: which file is the baseline?\n")["errors"], [])
        errors = self.check("NEEDS INPUT: which file?\nResult: NOT ATTEMPTED\n")["errors"]
        self.assertTrue(any("NOT ATTEMPTED" in e for e in errors))

    def test_E11_missing_file_is_an_error_under_the_root_and_a_warning_outside(self):
        for name in ("missing.py:3", "sub/missing.py:3", "[missing.md §L3]"):
            with self.subTest(locator=name):
                self.assertTrue(any("no file" in e for e in self.check(GOOD.replace("src.txt:2", name))["errors"]))
        for name in ("../elsewhere/missing.py:3", "[Smith 2020 §L3]"):  # outside --root; a label, not a file
            with self.subTest(locator=name):
                result = self.check(GOOD.replace("src.txt:2", name))
                self.assertEqual(result["errors"], [])
                self.assertTrue(result["warnings"])
                self.assertTrue(self.check(GOOD.replace("src.txt:2", name), {**CONTRACT, "locators": "strict"})["errors"])

    def test_P4_12_locators_into_files_that_are_not_utf8_text_are_skipped_with_a_warning(self):
        import zipfile
        with zipfile.ZipFile(self.tmp / "draft.docx", "w") as archive:
            archive.writestr("word/document.xml", "<w:document>" + "<w:p/>" * 150 + "</w:document>")
        (self.tmp / "data.bin").write_bytes(b"a\0b\nc\n")
        (self.tmp / "latin.txt").write_bytes(b"caf\xe9\n")
        for name in ("draft.docx:150", "[draft.docx §L3]", "data.bin:9", "latin.txt:5"):
            with self.subTest(locator=name):
                result = self.check(GOOD.replace("src.txt:2", name))
                self.assertEqual(result["errors"], [])
                self.assertTrue(any("not a UTF-8 text file" in w for w in result["warnings"]), result["warnings"])
        self.assertTrue(self.check(GOOD.replace("src.txt:2", "src.txt:9"))["errors"])  # text files are still counted

    def test_G1_G2_relative_and_absolute_paths_are_checked_the_same_way(self):
        (self.tmp / "one.py").write_text("x = 1\n", encoding="utf-8")
        for name in ("one.py:92", f"{self.tmp}/one.py:92"):
            with self.subTest(locator=name):
                errors = self.check(GOOD.replace("src.txt:2", name))["errors"]
                self.assertTrue(any("one.py has 1 lines; lines 92-92 do not exist" in e for e in errors), errors)
        for name in ("one.py:1", f"{self.tmp}/one.py:1", "src.txt:1-3", f"{self.tmp}/src.txt:2-3"):
            with self.subTest(valid=name):
                self.assertEqual(self.check(GOOD.replace("src.txt:2", name))["errors"], [])
        errors = self.check(GOOD.replace("src.txt:2", f"{self.tmp}/missing.py:3"))["errors"]
        self.assertTrue(any("no file" in e and "missing.py" in e for e in errors), errors)

    def test_G7_a_file_outside_the_root_is_never_read_or_verified(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        (outside / "secret.py").write_text("x = 1\n", encoding="utf-8")
        (self.tmp / "inner").mkdir()
        (self.tmp / "inner" / "link.py").symlink_to(outside / "secret.py")
        root = self.tmp / "inner"
        for name in (f"{outside}/secret.py:1", f"{outside}/secret.py:99", "../../" + outside.name + "/secret.py:1", "link.py:1"):
            with self.subTest(locator=name):
                result = check_answer.check_text(CONTRACT, GOOD.replace("src.txt:2", name), [root], [])
                self.assertFalse(any("secret.py" in e for e in result["errors"]), result["errors"])
                self.assertTrue(any("not mechanically checked" in w for w in result["warnings"]), result["warnings"])
                self.assertNotIn(outside / "secret.py", result["inputs"]["cited"])
                strict = check_answer.check_text({**CONTRACT, "locators": "strict"}, GOOD.replace("src.txt:2", name), [root], [])
                self.assertTrue(any("not mechanically checked" in e for e in strict["errors"]), strict["errors"])

    def test_host_port_and_urls_are_not_file_locators(self):
        text = GOOD.replace("(src.txt:2)", "(https://example.com/a.html:80 and localhost:3000)")
        self.assertEqual(self.check(text)["errors"], [])

    def test_host_names_with_a_port_are_not_file_locators(self):
        for hosts in ("api.example.com:443", "`db.internal:5432`", "```\nredis.cache:6379\n```"):
            with self.subTest(hosts=hosts):
                result = self.check(GOOD.replace("(src.txt:2)", f"(src.txt:2)\n\n{hosts}\n"))
                self.assertEqual(result["errors"], [])
                self.assertFalse(any("api.example" in w or "db.internal" in w for w in result["warnings"]), result["warnings"])
        # A file of the material with such a name is still checked; a missing source file still fails.
        (self.tmp / "notes.com").write_text("one\n", encoding="utf-8")
        self.assertTrue(any("do not exist" in e for e in self.check(GOOD.replace("src.txt:2", "notes.com:9"))["errors"]))
        self.assertTrue(any("no file" in e for e in self.check(GOOD.replace("src.txt:2", "missing.py:3"))["errors"]))

    def test_contract_patterns(self):
        contract = {**CONTRACT, "require": [{"pattern": r"\bP[0-2]\b", "message": "rate severity"}],
                    "forbid": [{"pattern": r"(?i)\bguaranteed\b", "message": "no guarantees"}]}
        self.assertEqual(self.check(GOOD, contract)["errors"], [])
        errors = self.check(GOOD.replace("P1", "guaranteed"), contract)["errors"]
        self.assertTrue(any("rate severity" in e for e in errors) and any("no guarantees" in e for e in errors))

    def test_deterministic(self):
        self.assertEqual(self.check(GOOD), self.check(GOOD))


class SeverityTokens(Workspace):
    """P3-09 / P6-02 / P7-03: P-tokens in paths, run tokens, quoted code and the checked report are not
    severity ratings; a rating outside the scale still fails."""

    def test_paths_tokens_and_code_are_not_ratings(self):
        token = common.run_token(self.tmp / "agents" / "P7" / "run.json")
        for text in ("Finding P1: see docs/P3/notes.md and P4.md.", "Finding P1 in src\\P5\\x.py.",
                     f"Finding P1.\nRun: true -> exit 0 {token}",
                     "Finding P1: `app.py:2` `PRIORITY = \"P4\"` is read as a priority.",
                     "Finding P1:\n```python\nPRIORITY = 'P4'\n```"):
            with self.subTest(text=text[:40]):
                self.assertEqual(check_answer.check_severity(text, CONTRACT, check_answer.load_conventions()), [])

    def test_ratings_outside_the_scale_still_fail(self):
        for text in ("One more P3 issue.", "Severity: P3.", "Finding (P4): x", "| F1 | P5 | open |", "[P3, security]"):
            with self.subTest(text=text):
                self.assertTrue(check_answer.check_severity(text, CONTRACT, check_answer.load_conventions()))

    def test_the_checked_report_is_validated_by_its_own_check(self):
        rendered = self.tmp / "report.md"
        rendered.write_text("Quoted line: \"PRIORITY = 'P4'\" (P1)\n", encoding="utf-8")
        receipt_path = self.tmp / "report.receipt.json"
        common.write_json(receipt_path, common.make_receipt(check="demo_render", contract=None, inputs={"rendered": [rendered]},
                                                            passed=True, errors=[], warnings=[]))
        contract = {**CONTRACT, "confidence": "optional", "result_check": "demo_render"}
        token = common.RESULT_TOKEN.format(check="demo_render", receipt=receipt_path)
        report = rendered.read_text(encoding="utf-8")
        self.assertEqual(self.check(f"Intro.\n\n{report}{token}\n", contract)["errors"], [])
        errors = self.check(f"Intro with a P3 finding.\n\n{report}{token}\n", contract)["errors"]
        self.assertTrue(any("severity P3" in e for e in errors), errors)


class ContractRuleOutput(Workspace):
    def test_P5_03_a_forbid_hit_is_named_by_line_never_by_its_text(self):
        contract = {**CONTRACT, "forbid": [{"pattern": "api_secret[=:]\\s*\\w{6,}", "message": "no secret"}]}
        errors = self.check("Intro.\napi_secret=SYNTHSECRETzz9999\n" + GOOD, contract)["errors"]
        self.assertIn("no secret (line 2)", errors)
        self.assertFalse(any("SYNTHSECRET" in e for e in errors), errors)

    def test_P3_11_forbidden_confidence_refuses_a_score_not_the_authors_sentence(self):
        contract = {**CONTRACT, "confidence": "forbidden", "severity": False}
        author = "Corrected version:\n\nConfidence: 80% of users agree with the change.\nThe rest follows.\n"
        self.assertEqual(self.check(author, contract)["errors"], [])
        for score in ("Done.\n\nConfidence: 70/100 (evidence strength, not a probability)\nBasis: the full text was read.\n",
                      "Done.\n\nConfidence: high\nBasis: the full text was read twice.\n"):
            with self.subTest(score=score[-40:]):
                self.assertTrue(any("gives no confidence score" in e for e in self.check(score, contract)["errors"]))


class StrictJsonAlignment(unittest.TestCase):
    def test_P3_12_deep_nesting_is_invalid_json_not_a_recursion_error(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        deep = tmp / "deep.json"
        deep.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        # Python 3.9 raises RecursionError here, which every caller's `except InvalidJSON` missed; newer
        # versions may parse it. Either outcome is fine, an escaping RecursionError is not.
        try:
            self.assertIsInstance(common.read_json(deep), list)
        except common.InvalidJSON as exc:
            self.assertIn("nested too deeply", str(exc))
        (tmp / "ok.json").write_text("[[[1]]]", encoding="utf-8")
        self.assertEqual(common.read_json(tmp / "ok.json"), [[[1]]])


class R36EmptyAndUnsourcedAnswers(unittest.TestCase):
    """An empty answer is never a deliverable (A19.R-07). The contract rules of single skills are tested
    with those skills (test_evidence_check_skills.py, test_auditing_ga4_funnel_tracking_scripts.py)."""

    def test_empty_answer_is_refused_for_every_contract(self):
        for path in sorted((ROOT / "skills").glob("*/scripts/answer-contract.json")):
            contract = json.loads(path.read_text(encoding="utf-8"))
            for text in ("", "  \n\t\n"):
                with self.subTest(skill=contract["skill"], text=repr(text)):
                    errors = check_answer.check_text(contract, text, [], [])["errors"]
                    self.assertTrue(any("the answer is empty" in e for e in errors), errors)


class OwnInputOutputs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, "-B", str(TOOLS / name), *map(str, args)], capture_output=True, text=True)

    def test_detect_versions_never_writes_over_a_manifest(self):
        project = self.tmp / "proj"
        project.mkdir()
        manifest = project / "package.json"
        manifest.write_text('{"dependencies": {"react": "^18.0.0"}}\n', encoding="utf-8")
        before = manifest.read_bytes()
        result = self.run_tool("detect_versions.py", project, "--output", manifest)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(manifest.read_bytes(), before)
        self.assertEqual(self.run_tool("detect_versions.py", project, "--output", self.tmp / "v.json").returncode, 0)

    def test_check_answer_receipt_never_replaces_the_answer(self):
        answer = self.tmp / "answer.md"
        answer.write_text("x\n", encoding="utf-8")
        contract = self.tmp / "c.json"
        contract.write_text(json.dumps({"format": "andy-agent-skills/answer-contract", "format_version": 1, "skill": "d",
                                        "version": "1.0.0", "role": "skill", "confidence": "optional"}), encoding="utf-8")
        for target in (answer, contract):
            result = self.run_tool("check_answer.py", "--contract", contract, "--answer", answer, "--receipt-out", target)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(answer.read_text(encoding="utf-8"), "x\n")

    def test_C5_a_check_receipt_never_replaces_a_file_a_cited_run_recorded_and_goes_stale_with_it(self):
        env = {**os.environ, "ANDY_RECEIPTS_DIR": str(self.tmp / "receipts")}
        source = self.tmp / "test_a.py"
        source.write_text("def test_a():\n    assert True\n", encoding="utf-8")
        run = subprocess.run([sys.executable, "-B", str(TOOLS / "run_and_record.py"), "--cwd", self.tmp, "--input", source,
                              "--", sys.executable, "-c", "pass"], capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        answer = self.tmp / "answer.md"
        answer.write_text(run.stdout.splitlines()[0] + "\n", encoding="utf-8")
        contract = self.tmp / "c.json"
        contract.write_text(json.dumps({**CONTRACT, "confidence": "optional", "severity": False}), encoding="utf-8")
        before = source.read_bytes()
        refused = subprocess.run([sys.executable, "-B", str(TOOLS / "check_answer.py"), "--contract", contract, "--answer", answer,
                                  "--receipt-out", source], capture_output=True, text=True, env=env)
        self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
        self.assertIn("usage error: the receipt", refused.stderr)
        self.assertEqual(source.read_bytes(), before)
        receipt = self.tmp / "check.receipt.json"
        checked = subprocess.run([sys.executable, "-B", str(TOOLS / "check_answer.py"), "--contract", contract, "--answer", answer,
                                  "--receipt-out", receipt], capture_output=True, text=True, env=env)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        recorded = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertIn(str(source.resolve()), {e["path"] for e in recorded["inputs"]})
        self.assertEqual(common.verify_receipt(recorded), [])
        source.write_text("def test_a():\n    assert False\n", encoding="utf-8")
        self.assertTrue(any(p.startswith(common.STALE_INPUT) and "test_a.py" in p for p in common.verify_receipt(recorded)))


class WriteJsonTests(unittest.TestCase):
    def test_a_file_named_like_a_temporary_is_kept_and_a_planted_symlink_is_not_followed(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "out.json.tmp").write_text("user data\n", encoding="utf-8")
        victim = tmp / "victim.txt"
        victim.write_text("keep\n", encoding="utf-8")
        (tmp / "other.json.tmp").symlink_to(victim)
        common.write_json(tmp / "out.json", {"a": 1})
        common.write_json(tmp / "other.json", {"b": 2})
        self.assertEqual((tmp / "out.json.tmp").read_text(encoding="utf-8"), "user data\n")
        self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")
        self.assertEqual(common.read_json(tmp / "other.json"), {"b": 2})
        self.assertFalse((tmp / "other.json").is_symlink())
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["other.json", "other.json.tmp", "out.json", "out.json.tmp", "victim.txt"])


class RunClaims(Workspace):
    def record(self, *command):
        receipt = self.tmp / f"run-{len(list(self.tmp.glob('run-*')))}.json"
        result = run_tool(TOOLS / "run_and_record.py", "--receipt-out", receipt, "--", *command)
        return receipt, result

    def test_run_line_needs_matching_receipt(self):
        receipt, result = self.record(sys.executable, "-c", "print(1)")
        self.assertEqual(result.returncode, 0, result.stderr)
        display = common.read_json(receipt)["facts"]["command_display"]
        text = f"Run: {display} -> exit 0\n" + GOOD
        self.assertEqual(self.check(text, receipts=[receipt])["errors"], [])
        self.assertTrue(self.check(text)["errors"])  # no receipt: a command string is not evidence
        wrong = text.replace("-> exit 0", "-> exit 1")
        self.assertTrue(any("records exit 0" in e for e in self.check(wrong, receipts=[receipt])["errors"]))

    def test_F05_a_command_with_a_line_break_is_one_checked_claim(self):
        receipt, result = self.record(sys.executable, "-c", "import sys\nsys.exit(0)")
        self.assertEqual(result.returncode, 0, result.stderr)
        display = common.read_json(receipt)["facts"]["command_display"]
        self.assertNotIn("\n", display)
        self.assertIn("$'import sys\\nsys.exit(0)'", display)
        token = common.run_token(receipt)
        for claimed, ok in (("0", True), ("2", False)):
            with self.subTest(exit=claimed, token=True):
                errors = self.check(f"Run: {display} -> exit {claimed} {token}\n" + GOOD)["errors"]
                self.assertEqual(errors == [], ok, errors)
            with self.subTest(exit=claimed, token=False):
                errors = self.check(f"Run: {display} -> exit {claimed}\n" + GOOD, receipts=[receipt])["errors"]
                self.assertEqual(errors == [], ok, errors)
        # A claim written over two lines is read as one claim and checked, never skipped.
        split = f"Run: {sys.executable} -c 'import sys\nsys.exit(0)' -> exit 2 {token}\n"
        errors = self.check(split + GOOD)["errors"]
        self.assertTrue(any("line 1: run receipt" in e for e in errors), errors)
        errors = self.check(f"Run: {sys.executable} -c 'import sys\nsys.exit(0)' -> exit 0\n" + GOOD, receipts=[receipt])["errors"]
        self.assertTrue(any("no run receipt records" in e for e in errors), errors)
        # A `Run:` that has no outcome before the next blank line is not a claim (prose about the tool).
        self.assertEqual(self.check("Run: the tests first.\n\n" + GOOD)["errors"], [])

    def test_F11_help_and_F7_command_that_cannot_start(self):
        for flag in ("--help", "-h"):
            shown = run_tool(TOOLS / "run_and_record.py", flag)
            self.assertEqual(shown.returncode, 0, shown.stderr)
            self.assertIn("-- COMMAND", shown.stdout)
        self.assertEqual(run_tool(TOOLS / "run_and_record.py", "--cwd", self.tmp).returncode, 2)
        not_executable = self.tmp / "tool.sh"
        not_executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        for command in ([str(not_executable)], [str(self.tmp / "src.txt" / "x")]):
            with self.subTest(command=command):
                receipt = self.tmp / f"r-{len(list(self.tmp.glob('r-*')))}.json"
                result = run_tool(TOOLS / "run_and_record.py", "--receipt-out", receipt, "--", *command)
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIsNone(common.read_json(receipt)["facts"]["exit_code"])

    def test_R28_prefixed_and_inline_run_claims_need_a_receipt(self):
        receipt, result = self.record(sys.executable, "-c", "print(1)")
        self.assertEqual(result.returncode, 0, result.stderr)
        display = common.read_json(receipt)["facts"]["command_display"]
        forms = {"plain": "Run: {c} -> exit 0", "bullet": "- Run: {c} -> exit 0", "numbered": "1. Run: {c} -> exit 0",
                 "bold": "**Run:** {c} -> exit 0", "bold command": "**Run:** `{c}` -> exit 0", "quote": "> Run: {c} -> exit 0",
                 "table": "| Run: {c} -> exit 0 |", "inline": "Tests pass. Run: `{c}` → exit 0."}
        for name, form in forms.items():
            with self.subTest(form=name):
                text = form.format(c=display) + "\n" + GOOD
                self.assertEqual(check_answer.parse_run_line(form.format(c=display)), (display, 0))
                self.assertTrue(any("no run receipt records" in e for e in self.check(text)["errors"]), name)
                self.assertEqual(self.check(text, receipts=[receipt])["errors"], [], name)
        for prose in ("Rerun: make -> exit 0", "The Run: column -> exit codes", "Run: nothing here"):
            with self.subTest(prose=prose):
                self.assertIsNone(check_answer.parse_run_line(prose))

    def test_R28_contract_patterns_see_every_run_claim_form(self):
        # A skill's `require` rule for Run: lines is tested with that skill (test_engineering_skill_contracts.py).
        forbidden = "a refused publish is not a result"
        gate_contract = {**CONTRACT, "confidence": "optional", "forbid": [{
            "pattern": "(?m)^\\s*(?:[-*]\\s+)?Run:[^\\n]*publish\\.py[\\\"']? release\\b[^\\n]*(?:->|→)\\s*exit [1-9]",
            "message": forbidden}]}
        for form in ("**Run:** python3 publish.py release --tag v1 -> exit 1",
                     "1. Run: `python3 publish.py release --tag v1` → exit 2"):
            with self.subTest(form=form):
                errors = check_answer.check_text(gate_contract, form + "\n", [], [])["errors"]
                self.assertTrue(any(e.startswith(forbidden) for e in errors), errors)

    def test_R28_fail_edit_pass_history_is_accepted_but_stale_success_is_not(self):
        script = self.tmp / "t.py"
        receipts_dir = self.tmp / "runs"
        env = {**os.environ, "ANDY_RECEIPTS_DIR": str(receipts_dir)}

        def run(code: int) -> str:
            script.write_text(f"import sys; sys.exit({code})\n", encoding="utf-8")
            out = run_tool(TOOLS / "run_and_record.py", "--cwd", self.tmp, "--input", script, "--", sys.executable, "-B", script, env=env)
            return next(line for line in out.stdout.splitlines() if line.startswith("Run: "))

        failed, passed = run(1), run(0)  # fail, edit, pass: the failing run's input has changed since
        receipts = sorted(receipts_dir.glob("run-*.json"))
        result = self.check(f"{failed}\n{passed}\n" + GOOD, receipts=receipts)
        self.assertEqual(result["errors"], [], result["errors"])
        alone = self.check(f"{failed}\n" + GOOD, receipts=receipts)["errors"]  # as the current outcome it is stale
        self.assertTrue(any("stale" in e for e in alone), alone)
        self.assertFalse(any("input input" in e for e in alone), alone)
        passed_old, failed_new = run(0), run(1)  # pass, edit, fail: the earlier success is stale
        receipts = sorted(receipts_dir.glob("run-*.json"))
        stale_success = self.check(f"{passed_old}\n{failed_new}\n" + GOOD, receipts=receipts)["errors"]
        self.assertTrue(any("stale" in e and "line 1" in e for e in stale_success), stale_success)

    def test_rerun_command_is_matched_by_exit_code_in_any_order(self):
        import os
        code = "import os, sys; sys.exit(int(os.environ['ANDY_TEST_EXIT']))"
        receipts = []
        for exit_code in ("1", "0"):  # fail, then fixed and rerun
            os.environ["ANDY_TEST_EXIT"] = exit_code
            try:
                receipts.append(self.record(sys.executable, "-c", code)[0])
            finally:
                del os.environ["ANDY_TEST_EXIT"]
        display = common.read_json(receipts[0])["facts"]["command_display"]
        for order in (receipts, receipts[::-1]):
            with self.subTest(order=[p.name for p in order]):
                # The current outcome is the newest run's, whatever order the receipts are given in.
                self.assertEqual(self.check(f"Run: {display} -> exit 0\n" + GOOD, receipts=order)["errors"], [])
                errors = self.check(f"Run: {display} -> exit 1\n" + GOOD, receipts=order)["errors"]
                self.assertTrue(any("answer says exit 1" in e for e in errors), errors)
                # The history of the fix: an earlier Run: line may state the earlier run's exit code.
                history = f"Run: {display} -> exit 1\nRun: {display} -> exit 0\n"
                self.assertEqual(self.check(history + GOOD, receipts=order)["errors"], [])
                errors = self.check(f"Run: {display} -> exit 2\n" + GOOD, receipts=order)["errors"]
                self.assertTrue(any("answer says exit 2" in e for e in errors), errors)

    def test_older_passing_run_does_not_hide_a_newer_failing_one(self):
        import os
        code = "import os, sys; sys.exit(int(os.environ['ANDY_TEST_EXIT']))"
        receipts = []
        for exit_code in ("0", "1"):  # passed, then the code changed and the same command fails
            os.environ["ANDY_TEST_EXIT"] = exit_code
            try:
                receipts.append(self.record(sys.executable, "-c", code)[0])
            finally:
                del os.environ["ANDY_TEST_EXIT"]
        display = common.read_json(receipts[0])["facts"]["command_display"]
        for order in (receipts, receipts[::-1]):
            with self.subTest(order=[p.name for p in order]):
                errors = self.check(f"Run: {display} -> exit 0\n" + GOOD, receipts=order)["errors"]
                self.assertTrue(any("records exit 1, the answer says exit 0" in e for e in errors), errors)

    def test_printed_run_line_names_its_receipt(self):
        receipt, result = self.record(sys.executable, "-c", "print(1)")
        line = next(l for l in result.stdout.splitlines() if l.startswith("Run: "))
        self.assertIn(common.run_token(receipt), line)
        self.assertEqual(self.check(line + "\n" + GOOD)["errors"], [])  # the token finds the receipt
        other, _ = self.record(sys.executable, "-c", "print(2)")
        swapped = line.replace(common.run_token(receipt), common.run_token(other))
        errors = self.check(swapped + "\n" + GOOD)["errors"]
        self.assertTrue(any("not `" in e for e in errors), errors)  # a receipt of another command
        self.assertEqual(common.normalize_text(line), common.normalize_text(line.split(" <!--")[0]))

    def test_failing_command_is_recorded_with_its_exit_code_and_backs_that_exit_code(self):
        receipt, result = self.record(sys.executable, "-c", "import sys; sys.exit(3)")
        self.assertEqual(result.returncode, 1)
        data = common.read_json(receipt)
        self.assertEqual((data["result"], data["facts"]["outcome"], data["facts"]["exit_code"]), ("fail", "completed", 3))
        display = data["facts"]["command_display"]
        # A completed run is evidence of its exit code, whatever the receipt's result says.
        self.assertEqual(self.check(f"Run: {display} -> exit 3\n" + GOOD, receipts=[receipt])["errors"], [])
        self.assertTrue(self.check(f"Run: {display} -> exit 0\n" + GOOD, receipts=[receipt])["errors"])

    def test_P3_05_every_claim_on_a_line_needs_its_receipt(self):
        receipt, result = self.record(sys.executable, "-c", "print(1)")
        display = common.read_json(receipt)["facts"]["command_display"]
        row = f"| tests | Run: {display} -> exit 0 ; Run: pytest -q tests/test_all.py -> exit 0 |"
        errors = self.check(row + "\n" + GOOD, receipts=[receipt])["errors"]
        self.assertTrue(any("no run receipt records `pytest -q tests/test_all.py`" in e for e in errors), errors)
        self.assertEqual(len(errors), 1, errors)
        both = f"| tests | Run: {display} -> exit 0 | Run: `{display}` → exit 0 |"
        self.assertEqual(self.check(both + "\n" + GOOD, receipts=[receipt])["errors"], [])
        self.assertEqual([c[:2] for c in check_answer.run_claims(row)], [(display, 0), ("pytest -q tests/test_all.py", 0)])
        self.assertEqual(check_answer.with_run_claims(row).count("\nRun: "), 2)
        token_line = result.stdout.splitlines()[0]  # `Run: ... -> exit 0 <!-- andy-run: ... -->`
        swapped = token_line + " and Run: pytest -q -> exit 0"
        errors = self.check(swapped + "\n" + GOOD)["errors"]  # the token backs the first claim only
        self.assertEqual(errors, [e for e in errors if "pytest -q" in e])
        self.assertTrue(errors)

    def test_P3_08_cli_applies_the_newest_run_rule_with_the_shared_folder(self):
        script = self.tmp / "t.py"
        env = {**os.environ}

        def run(code: int) -> tuple[str, Path]:
            script.write_text(f"import sys; sys.exit({code})\n", encoding="utf-8")
            out = run_tool(TOOLS / "run_and_record.py", "--cwd", self.tmp, "--", sys.executable, "-B", script, env=env).stdout
            line = next(l for l in out.splitlines() if l.startswith("Run: "))
            return line, Path(next(l for l in out.splitlines() if "receipt: " in l).split("receipt: ", 1)[1])

        older, older_receipt = run(0)
        newer, _ = run(1)
        for text, receipts in ((older, []), (older.split(" <!--")[0], [older_receipt])):
            with self.subTest(token=" <!--" in text):
                errors = self.check(text + "\n" + GOOD, receipts=receipts)["errors"]
                self.assertTrue(any("a newer run of this command exists" in e for e in errors), errors)
        self.assertEqual(self.check(newer + "\n" + GOOD)["errors"], [])
        self.assertEqual(self.check(older + "\n" + newer + "\n" + GOOD)["errors"], [])  # history, then the outcome

    def test_missing_command_cannot_start(self):
        receipt, result = self.record("definitely-not-a-command-xyz")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(common.read_json(receipt)["result"], "fail")

    def test_changed_input_makes_run_receipt_stale(self):
        test_file = self.tmp / "test_x.py"
        test_file.write_text("x = 1\n", encoding="utf-8")
        receipt = self.tmp / "run-input.json"
        run_tool(TOOLS / "run_and_record.py", "--receipt-out", receipt, "--input", test_file, "--", sys.executable, "-c", "pass")
        self.assertEqual(common.verify_receipt(common.read_json(receipt)), [])
        test_file.write_text("x = 2\n", encoding="utf-8")
        self.assertTrue(any("changed" in p for p in common.verify_receipt(common.read_json(receipt))))

    def test_receipt_never_replaces_an_input_and_the_command_does_not_run(self):
        test_file = self.tmp / "test_x.py"
        test_file.write_text("x = 1\n", encoding="utf-8")
        marker = self.tmp / "ran"
        result = run_tool(TOOLS / "run_and_record.py", "--receipt-out", test_file, "--input", test_file, "--",
                          sys.executable, "-c", f"open({str(marker)!r}, 'w').close()")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("usage error: --receipt-out", result.stderr)
        self.assertEqual(test_file.read_text(encoding="utf-8"), "x = 1\n")
        self.assertFalse(marker.exists())


class ReceiptsAndCli(Workspace):
    def test_P3_07_cli_writes_no_receipt_unless_asked(self):
        answer = self.tmp / "answer.md"
        answer.write_text(GOOD, encoding="utf-8")
        before = sorted(p.name for p in self.tmp.iterdir())
        for extra in ([],):
            result = run_tool(TOOLS / "check_answer.py", "--contract", self.contract, "--answer", answer, "--root", self.tmp, *extra)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("receipt:", result.stdout)
            self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)
        target = self.tmp / "out" / "check.json"
        result = run_tool(TOOLS / "check_answer.py", "--contract", self.contract, "--answer", answer, "--root", self.tmp,
                          "--receipt-out", target)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(common.verify_receipt(common.read_json(target), check="check_answer"), [])
        failing = self.tmp / "failing.md"
        failing.write_text(GOOD.replace("P1", "P7"), encoding="utf-8")
        self.assertEqual(run_tool(TOOLS / "check_answer.py", "--contract", self.contract, "--answer", failing).returncode, 1)
        self.assertFalse(common.receipt_path_for(failing).exists())

    def test_unreadable_contract_is_unavailable_not_pass(self):
        answer = self.tmp / "answer.md"
        answer.write_text(GOOD, encoding="utf-8")
        self.contract.write_text("{", encoding="utf-8")
        self.assertEqual(run_tool(TOOLS / "check_answer.py", "--contract", self.contract, "--answer", answer).returncode, 3)

    def test_other_tool_version_is_stale(self):
        receipt = common.make_receipt(check="x", contract=None, inputs={}, passed=True, errors=[], warnings=[])
        receipt["toolkit_version"] = "0.0.1"
        self.assertTrue(any("stale" in p for p in common.verify_receipt(receipt)))

    def test_result_token_requires_unchanged_rendered_report(self):
        rendered = self.tmp / "report.md"
        rendered.write_text("Report body P1\n", encoding="utf-8")
        receipt_path = self.tmp / "report.receipt.json"
        common.write_json(receipt_path, common.make_receipt(check="demo_render", contract=None, inputs={"rendered": [rendered]},
                                                            passed=True, errors=[], warnings=[]))
        contract = {**CONTRACT, "confidence": "optional", "result_check": "demo_render"}
        token = common.RESULT_TOKEN.format(check="demo_render", receipt=receipt_path)
        self.assertEqual(self.check(f"Intro.\n\nReport body P1\n{token}\n", contract)["errors"], [])
        self.assertTrue(self.check("Report body P2 edited\n" + token, contract)["errors"])
        self.assertTrue(self.check("Report body P1\n", contract)["errors"])  # no token at all


LAUGHS = (b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
          b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]><r>&c;</r>')


class UntrustedContainers(unittest.TestCase):
    """B3/B4: XML with a DTD is refused before parsing; archive members are read within a limit."""

    def test_xml_with_a_dtd_or_entities_is_refused_and_plain_xml_is_parsed(self):
        for data in (LAUGHS, b'<!DOCTYPE r SYSTEM "http://x/r.dtd"><r/>', b'<!DOCTYPE r><r/>'):
            with self.subTest(data=data[:30]):
                with self.assertRaises(ET.ParseError):
                    common.parse_xml(data)
        self.assertEqual(common.parse_xml(b'<?xml version="1.0"?><r><a>1</a></r>').find("a").text, "1")
        with self.assertRaises(ET.ParseError):
            common.parse_xml(b"<r>")

    def test_archive_member_and_gzip_are_read_within_the_limit(self):
        import gzip
        import io
        import zipfile
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("small", b"x" * 10)
            archive.writestr("big", b"0" * 1000)
        with zipfile.ZipFile(buffer) as archive:
            self.assertEqual(common.read_zip_member(archive, "small", 10), b"x" * 10)
            with self.assertRaises(common.InputTooLarge):
                common.read_zip_member(archive, "big", 999)
            with self.assertRaises(KeyError):
                common.read_zip_member(archive, "missing")
        self.assertTrue(issubclass(common.InputTooLarge, OSError))
        self.assertEqual(common.gunzip_bounded(gzip.compress(b"y" * 5), 5), b"y" * 5)
        with self.assertRaises(common.InputTooLarge):
            common.gunzip_bounded(gzip.compress(b"0" * 1000), 999)

    def test_inventory_of_an_archive_that_decompresses_too_far_is_unavailable(self):
        import zipfile
        from unittest import mock
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        bomb = tmp / "bomb.zip"
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
            for n in range(3):
                archive.writestr(f"m{n}", b"0" * 4000)
        with mock.patch.object(common, "ARCHIVE_MEMBER_MAX_BYTES", 3999):
            with self.assertRaises(common.InputTooLarge):
                inventory_files.build([bomb], [])
        with mock.patch.object(common, "ARCHIVE_TOTAL_MAX_BYTES", 10000):
            with self.assertRaisesRegex(common.InputTooLarge, "extract it"):
                inventory_files.build([bomb], [])
        self.assertEqual(len(inventory_files.build([bomb], [])["files"]), 3)

class Inventory(Workspace):
    def test_ledger_must_account_for_every_file(self):
        material = self.tmp / "material"
        (material / ".git").mkdir(parents=True)
        (material / ".git" / "HEAD").write_text("x", encoding="utf-8")
        (material / "a.md").write_text("one\ntwo\n", encoding="utf-8")
        (material / "b.bin").write_bytes(b"\0\1")
        inventory = inventory_files.build([material], [])
        self.assertEqual([f["kind"] for f in inventory["files"]], ["text", "binary"])
        self.assertEqual(inventory["files"][0]["lines"], 2)
        self.assertEqual(len(inventory["excluded"]), 1)
        ledger = {"format": inventory_files.LEDGER_FORMAT, "entries": [{"path": inventory["files"][0]["path"], "status": "read"}]}
        errors, _ = inventory_files.check(inventory, ledger)
        self.assertTrue(any("not accounted" in e for e in errors))
        ledger["entries"].append({"path": inventory["files"][1]["path"], "status": "not-readable", "reason": "binary"})
        self.assertEqual(inventory_files.check(inventory, ledger)[0], [])
        ledger["entries"][1]["reason"] = ""
        self.assertTrue(inventory_files.check(inventory, ledger)[0])
        (material / "a.md").write_text("changed\n", encoding="utf-8")
        ledger["entries"][1]["reason"] = "binary"
        self.assertTrue(any("stale" in e for e in inventory_files.check(inventory, ledger)[0]))

    def inventory_cli(self, *args):
        return run_tool(TOOLS / "inventory_files.py", *args)

    def test_build_output_never_replaces_an_inventoried_file(self):
        import zipfile
        material = self.tmp / "material"
        material.mkdir()
        (material / "a.md").write_text("one\n", encoding="utf-8")
        archive = self.tmp / "bundle.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("inside.txt", "x\n")
        for target, paths in ((material / "a.md", [material]), (self.tmp / "src.txt", [self.tmp / "src.txt"]),
                              (archive, [archive])):
            with self.subTest(target=target.name):
                before = target.read_bytes()
                result = self.inventory_cli("build", *paths, "--output", target)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("usage error: --output", result.stderr)
                self.assertEqual(target.read_bytes(), before)
        # A new file under the material is not an inventoried file.
        self.assertEqual(self.inventory_cli("build", material, "--output", material / "inventory.json").returncode, 0)

    def test_init_ledger_refuses_an_existing_ledger(self):
        material = self.tmp / "material"
        material.mkdir()
        (material / "a.md").write_text("one\n", encoding="utf-8")
        inventory, ledger = self.tmp / "inventory.json", self.tmp / "ledger.json"
        self.assertEqual(self.inventory_cli("build", material, "--output", inventory).returncode, 0)
        self.assertEqual(self.inventory_cli("init-ledger", "--inventory", inventory, "--output", ledger).returncode, 0)
        filled = ledger.read_text(encoding="utf-8").replace('"unread"', '"read"')
        ledger.write_text(filled, encoding="utf-8")
        for target in (ledger, inventory):
            with self.subTest(target=target.name):
                before = target.read_bytes()
                result = self.inventory_cli("init-ledger", "--inventory", inventory, "--output", target)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("usage error:", result.stderr)
                self.assertIn("exists", result.stderr)
                self.assertEqual(target.read_bytes(), before)

    def test_check_receipt_never_replaces_the_inventory_the_ledger_or_a_file(self):
        material = self.tmp / "material"
        material.mkdir()
        (material / "a.md").write_text("one\n", encoding="utf-8")
        inventory, ledger = self.tmp / "inventory.json", self.tmp / "ledger.json"
        self.inventory_cli("build", material, "--output", inventory)
        self.inventory_cli("init-ledger", "--inventory", inventory, "--output", ledger)
        for target in (ledger, inventory, material / "a.md"):
            with self.subTest(target=target.name):
                before = target.read_bytes()
                result = self.inventory_cli("check", "--inventory", inventory, "--ledger", ledger, "--receipt-out", target)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("usage error: the receipt", result.stderr)
                self.assertEqual(target.read_bytes(), before)

    def test_C6_a_file_added_to_the_material_is_not_hidden_by_naming_it_as_the_receipt(self):
        material = self.tmp / "material"
        material.mkdir()
        (material / "a.md").write_text("one\n", encoding="utf-8")
        inventory, ledger = material / "inventory.json", material / "ledger.json"
        self.inventory_cli("build", material, "--output", inventory)
        self.inventory_cli("init-ledger", "--inventory", inventory, "--output", ledger)
        ledger.write_text(ledger.read_text(encoding="utf-8").replace('"unread"', '"read"'), encoding="utf-8")
        # C8: the working files inside the material, and the default receipt, are this run's own files.
        for _ in range(2):
            result = self.inventory_cli("check", "--inventory", inventory, "--ledger", ledger)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        added = material / "added later.md"
        added.write_text("new evidence\n", encoding="utf-8")
        result = self.inventory_cli("check", "--inventory", inventory, "--ledger", ledger, "--receipt-out", added)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("usage error: the receipt", result.stderr)
        self.assertEqual(added.read_text(encoding="utf-8"), "new evidence\n")
        result = self.inventory_cli("check", "--inventory", inventory, "--ledger", ledger)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("added later.md is not in the inventory", result.stdout)


class Versions(Workspace):
    def test_declared_and_resolved_are_kept_apart(self):
        project = self.tmp / "p"
        project.mkdir()
        (project / "package.json").write_text(json.dumps({"dependencies": {"react": "^18.2.0"}, "engines": {"node": ">=20"}}), encoding="utf-8")
        (project / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
            "": {}, "node_modules/react": {"version": "18.3.1"}, "node_modules/a/node_modules/b": {"version": "1"}}}), encoding="utf-8")
        (project / "requirements.txt").write_text("django==5.1.2\nrequests>=2\n", encoding="utf-8")
        (project / ".nvmrc").write_text("20.11.0\n", encoding="utf-8")
        result = detect_versions.detect(project, [])
        react = [r for r in result["records"] if r["package"] == "react"]
        self.assertEqual({(r["declared"], r["resolved"]) for r in react}, {("^18.2.0", None), (None, "18.3.1")})
        django = next(r for r in result["records"] if r["package"] == "django")
        self.assertEqual((django["resolved"], django["file"], django["line"]), ("5.1.2", "requirements.txt", 1))
        self.assertIsNone(next(r for r in result["records"] if r["package"] == "requests")["resolved"])
        self.assertEqual(detect_versions.detect(project, []), result)

    def project(self, files):
        project = self.tmp / "p"
        for name, content in files.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
        return project

    @staticmethod
    def rows(result, *fields):
        return [tuple(r.get(f) for f in fields) for r in result["records"]]

    def test_go_mod_reads_require_lines_and_applies_replace(self):
        project = self.project({"go.mod": (
            "module example.com/app\n"                                    # 1
            "\n"                                                          # 2
            "go 1.21\n"                                                   # 3
            "toolchain go1.21.5\n"                                        # 4
            "require example.com/lib v1.2.0\n"                            # 5
            "require (\n"                                                 # 6
            "\texample.com/other v0.3.0 // indirect\n"                    # 7
            "\texample.com/local v1.0.0\n"                                # 8
            "\texample.com/gone v0.9.0\n"                                 # 9
            ")\n"                                                         # 10
            "replace example.com/lib v1.2.0 => example.com/lib v1.4.1\n"  # 11
            "replace (\n"                                                 # 12
            "\texample.com/local v1.0.0 => ../local\n"                    # 13
            "\texample.com/unused => example.com/fork v2.0.0\n"           # 14
            ")\n"                                                         # 15
            "exclude (\n"                                                 # 16
            "\texample.com/gone v0.9.0\n"                                 # 17
            "\texample.com/bad v0.1.0\n"                                  # 18
            ")\n"                                                         # 19
            "retract v0.0.1\n")})                                         # 20
        result = detect_versions.detect(project, [])
        self.assertEqual(self.rows(result, "ecosystem", "package", "declared", "resolved", "line"), [
            ("runtime", "go", "1.21", None, 3),
            ("runtime", "go", "go1.21.5", None, 4),
            ("go", "example.com/lib", "v1.2.0", "v1.4.1", 5),
            ("go", "example.com/other", "v0.3.0", "v0.3.0", 7),
            ("go", "example.com/local", "v1.0.0", None, 8),
            ("go", "example.com/gone", "v0.9.0", None, 9)])
        by_name = {r["package"]: r for r in result["records"]}
        self.assertEqual(by_name["example.com/lib"]["replace"], {"path": "example.com/lib", "version": "v1.4.1", "line": 11})
        self.assertEqual(by_name["example.com/local"]["replace"], {"path": "../local", "version": None, "line": 13})
        self.assertIn("local", by_name["example.com/local"]["note"])
        self.assertIn("go.mod:17", by_name["example.com/gone"]["note"])
        self.assertNotIn("replace", by_name["example.com/other"])
        self.assertIn("toolchain", result["records"][1]["note"])

    def test_npm_workspace_entries_are_attributed_and_ancestor_lock_is_used(self):
        lock = {"lockfileVersion": 3, "packages": {
            "": {"workspaces": ["packages/*"]},
            "node_modules/a": {"resolved": "packages/a", "link": True},
            "node_modules/lodash": {"version": "4.17.21"},
            "node_modules/react": {"version": "18.3.1"},
            "node_modules/lodash/node_modules/x": {"version": "1.0.0"},
            "packages/a": {"version": "1.0.0"},
            "packages/a/node_modules/react": {"version": "17.0.2"},
            "packages/a/node_modules/react/node_modules/y": {"version": "2.0.0"}}}
        project = self.project({
            "package.json": json.dumps({"workspaces": ["packages/*"]}),
            "package-lock.json": json.dumps(lock, indent=2),
            "packages/a/package.json": json.dumps({"dependencies": {"react": "^17.0.0", "lodash": "^4.0.0"}}),
            "packages/b/package.json": json.dumps({"dependencies": {"left-pad": "1"}})})
        root = detect_versions.detect(project, [])
        self.assertEqual(sorted(self.rows(root, "package", "resolved", "workspace")),
                         [("a", None, None), ("lodash", "4.17.21", None), ("react", "17.0.2", "packages/a"),
                          ("react", "18.3.1", None)])
        lines = (project / "package-lock.json").read_text(encoding="utf-8").splitlines()
        nested = next(r for r in root["records"] if r.get("workspace") == "packages/a")
        self.assertIn('"packages/a/node_modules/react"', lines[nested["line"] - 1])

        workspace = detect_versions.detect(project / "packages" / "a", [])
        self.assertEqual(workspace["not_read"], [])
        locked = [r for r in workspace["records"] if r["file"] != "package.json"]
        self.assertEqual(sorted(self.rows({"records": locked}, "package", "resolved", "file", "workspace")),
                         [("lodash", "4.17.21", "../../package-lock.json", "packages/a"),
                          ("react", "17.0.2", "../../package-lock.json", "packages/a")])
        lodash = next(r for r in locked if r["package"] == "lodash")
        self.assertIn('"node_modules/lodash"', lines[lodash["line"] - 1])

        unlisted = detect_versions.detect(project / "packages" / "b", [])
        self.assertEqual([r["resolved"] for r in unlisted["records"]], [None])
        self.assertEqual([e["file"] for e in unlisted["not_read"]], ["../../package-lock.json"])
        self.assertIn("packages/b", unlisted["not_read"][0]["reason"])

    def test_package_json_lines_are_found_in_their_own_section(self):
        project = self.project({"package.json": (
            '{\n'
            '  "name": "react-app",\n'
            '  "peerDependencies": {\n'
            '    "react": ">=17"\n'
            '  },\n'
            '  "devDependencies": {\n'
            '    "react": "^18.2.0"\n'
            '  }\n'
            '}\n')})
        result = detect_versions.detect(project, [])
        self.assertEqual(sorted(self.rows(result, "declared", "line")), [(">=17", 4), ("^18.2.0", 7)])

    @unittest.skipIf(detect_versions.tomllib is None, "TOML needs Python 3.11")
    def test_toml_lines_are_found_in_their_own_table_or_stanza(self):
        project = self.project({
            "pyproject.toml": (
                '[tool.poetry]\n'                         # 1
                'name = "python-requests-app"\n'          # 2
                '\n'                                      # 3
                '[tool.poetry.dependencies]\n'            # 4
                'python = "^3.11"\n'                      # 5
                'requests = "^2.31"\n'),                  # 6
            "uv.lock": (
                'version = 1\n'                           # 1
                '\n'                                      # 2
                '[[package]]\n'                           # 3
                'name = "app"\n'                          # 4
                'version = "0.1.0"\n'                     # 5
                'dependencies = [\n'                      # 6
                '    { name = "numpy", version = "1.26.4" },\n'  # 7
                '    { name = "numpy", version = "2.1.0" },\n'   # 8
                ']\n'                                     # 9
                '\n'                                      # 10
                '[[package]]\n'                           # 11
                'name = "numpy"\n'                        # 12
                'version = "1.26.4"\n'                    # 13
                '\n'                                      # 14
                '[[package]]\n'                           # 15
                'name = "numpy"\n'                        # 16
                'version = "2.1.0"\n'),                   # 17
            "Cargo.lock": (
                'version = 3\n'                           # 1
                '\n'                                      # 2
                '[[package]]\n'                           # 3
                'name = "syn"\n'                          # 4
                'version = "1.0.109"\n'                   # 5
                '\n'                                      # 6
                '[[package]]\n'                           # 7
                'name = "syn"\n'                          # 8
                'version = "2.0.48"\n')})                 # 9
        result = detect_versions.detect(project, [])
        self.assertEqual(self.rows(result, "file", "package", "resolved", "line"), [
            ("pyproject.toml", "python", None, 5), ("pyproject.toml", "requests", None, 6),
            ("uv.lock", "app", "0.1.0", 4), ("uv.lock", "numpy", "1.26.4", 12), ("uv.lock", "numpy", "2.1.0", 16),
            ("Cargo.lock", "syn", "1.0.109", 4), ("Cargo.lock", "syn", "2.0.48", 8)])

    @unittest.skipIf(detect_versions.tomllib is None, "TOML needs Python 3.11")
    def test_pep_621_lines_are_found_in_their_own_table(self):
        project = self.project({"pyproject.toml": (
            '[project]\n'                                 # 1
            'name = "httpx-tools"\n'                      # 2
            'description = "uses httpx>=0.27"\n'          # 3
            'requires-python = ">=3.9"\n'                 # 4
            'dependencies = [\n'                          # 5
            '    "httpx>=0.27",\n'                        # 6
            ']\n'                                         # 7
            '\n'                                          # 8
            '[dependency-groups]\n'                       # 9
            'docs = ["sphinx"]\n'                         # 10
            'test = ["httpx>=0.27", "pytest"]\n')})       # 11
        result = detect_versions.detect(project, [])
        self.assertEqual(self.rows(result, "package", "line"),
                         [("python", 4), ("httpx", 6), ("sphinx", 10), ("httpx", 11), ("pytest", 11)])

    def test_requirements_pins_follow_pep_440_and_markers(self):
        project = self.project({"requirements.txt": (
            "Django==4.2.*\n"                                    # 1
            "foo===1.0-custom\n"                                 # 2
            'bar==1.0; python_version < "3.9"\n'                 # 3
            "baz[extra] == 2.0 , !=1.9\n"                        # 4
            "qux==1.0,==2.0\n"                                   # 5
            "hashed==3.1 \\\n"                                   # 6
            "    --hash=sha256:abc\n"                            # 7
            "# baz==2.0 mentioned again\n"                       # 8
            "spam>=1\n")})                                       # 9
        result = detect_versions.detect(project, [])
        self.assertEqual(self.rows(result, "package", "resolved", "line", "condition"), [
            ("Django", None, 1, None), ("foo", "1.0-custom", 2, None), ("bar", None, 3, 'python_version < "3.9"'),
            ("baz", "2.0", 4, None), ("qux", None, 5, None), ("hashed", "3.1", 6, None), ("spam", None, 9, None)])

    def test_undecodable_manifest_is_listed_as_not_read(self):
        project = self.project({"go.mod": b"go 1.21\n\xff\xfe\n", "package.json": b"\xff{}",
                                "requirements.txt": "django==5.1.2\n"})
        result = detect_versions.detect(project, [])
        self.assertEqual(sorted(e["file"] for e in result["not_read"]), ["go.mod", "package.json"])
        self.assertEqual(self.rows(result, "package", "resolved"), [("django", "5.1.2")])
        cli = run_tool(TOOLS / "detect_versions.py", project)
        self.assertEqual(cli.returncode, 0, cli.stderr)


class Sync(unittest.TestCase):
    def test_copies_are_current(self):
        result = run_tool(TOOLS / "sync_skill_tools.py", "--check")
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
