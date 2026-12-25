"""Tests for hooks/completion_gate.py, run as the hosts run it: JSON on stdin, JSON decision on stdout.

The hook is copied into a temporary plugin with one demo skill, so the tests do not depend on the
contracts of the real skills. The gate is off unless ANDY_COMPLETION_GATE=on; setUp turns it on.
Claude Code and Codex payload shapes are both exercised: Claude Code reports the Skill tool with the
namespaced name, Codex reports a shell command that names the skill's installed SKILL.md.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOOD = ("Finding P1 at app.py:1.\n\nConfidence: 80/100 (evidence strength, not a probability)\n"
        "Basis: the finding was checked in app.py.\n")
CONTRACT = {"format": "andy-agent-skills/answer-contract", "format_version": 1, "skill": "demo-skill", "version": "1.0.0",
            "role": "skill", "confidence": "required", "stop_allowed": True, "severity": True, "locators": "verify"}


class CompletionGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.plugin = self.tmp / "plugin"
        for folder in ("hooks", "tools", "policies"):
            shutil.copytree(ROOT / folder, self.plugin / folder, ignore=shutil.ignore_patterns("__pycache__"))
        skill = self.plugin / "skills" / "demo-skill"
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo-skill\ndescription: demo\n---\n", encoding="utf-8")
        (skill / "scripts" / "answer-contract.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
        other = self.plugin / "skills" / "plain-skill"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("---\nname: plain-skill\ndescription: demo\n---\n", encoding="utf-8")
        self.project = self.tmp / "project"
        self.project.mkdir()
        (self.project / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.env = {**os.environ, "CLAUDE_PLUGIN_DATA": str(self.tmp / "data"), "ANDY_RECEIPTS_DIR": str(self.tmp / "receipts")}
        self.env["ANDY_COMPLETION_GATE"] = "on"
        self.env["CLAUDE_PLUGIN_ROOT"] = str(self.plugin)  # as both hosts set it for plugin hooks
        self.env.pop("PLUGIN_ROOT", None)  # set by Codex only; the Codex cases add it
        self.CODEX_CALL = {"tool_name": "Bash", "tool_input": {"command": f"cat {self.plugin}/skills/demo-skill/SKILL.md"}}

    def hook(self, payload: dict, env=None) -> dict | None:
        payload = {"session_id": "s1", "cwd": str(self.project), **payload}
        result = subprocess.run([sys.executable, "-B", str(self.plugin / "hooks" / "completion_gate.py")],
                                input=json.dumps(payload), capture_output=True, text=True, env=env or self.env, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def start_turn(self, skill_call: dict | None):
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "review"})
        if skill_call:
            self.hook({"hook_event_name": "PostToolUse", **skill_call})

    def stop(self, text, active=False):
        return self.hook({"hook_event_name": "Stop", "last_assistant_message": text, "stop_hook_active": active})

    CLAUDE_CALL = {"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:demo-skill"}}

    def test_valid_answer_is_accepted(self):
        for call in (self.CLAUDE_CALL, self.CODEX_CALL):
            with self.subTest(call=call["tool_name"]):
                self.start_turn(call)
                self.assertIsNone(self.stop(GOOD))

    def test_invalid_answer_is_blocked_then_corrected_answer_accepted(self):
        for call in (self.CLAUDE_CALL, self.CODEX_CALL):
            with self.subTest(call=call["tool_name"]):
                self.start_turn(call)
                decision = self.stop(GOOD.replace("80/100 (evidence strength, not a probability)", "80%"))
                self.assertEqual(decision["decision"], "block")
                self.assertIn("Confidence: N/100", decision["reason"])
                self.assertIsNone(self.stop(GOOD, active=True))

    def test_block_limit_then_visible_refusal(self):
        self.start_turn(self.CLAUDE_CALL)
        bad = GOOD.replace("app.py:1", "app.py:40")
        self.assertEqual(self.stop(bad)["decision"], "block")
        self.assertEqual(self.stop(bad, active=True)["decision"], "block")
        final = self.stop(bad, active=True)
        self.assertNotIn("decision", final)
        self.assertIn("not accepted", final["systemMessage"])

    def test_turn_without_the_skill_is_not_checked(self):
        self.start_turn(None)
        self.assertIsNone(self.stop("Anything at all, Confidence: high"))
        self.start_turn({"tool_name": "Skill", "tool_input": {"skill": "plain-skill"}})  # a bare name is not this plugin's
        self.assertIsNone(self.stop("Anything at all"))
        self.start_turn({"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:plain-skill"}})  # no contract
        decision = self.stop("Anything at all")
        self.assertNotIn("decision", decision)
        self.assertIn("NOT checked for plain-skill", decision["systemMessage"])

    def test_new_turn_forgets_previous_skill(self):
        self.start_turn(self.CLAUDE_CALL)
        self.start_turn(None)
        self.assertIsNone(self.stop("short follow-up answer"))

    def test_pause_question_is_not_blocked(self):
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop("NEEDS INPUT: which module is in scope?"))

    def test_pause_prefix_does_not_let_a_result_through(self):
        # A full answer behind the pause prefix would otherwise skip the result checks.
        for text in ("NEEDS INPUT: ok?\n\n" + GOOD.replace("80/100 (evidence strength, not a probability)", "80%"),
                     "NEEDS INPUT: ok?\n\n# Report\n\nNo findings.",
                     "NEEDS INPUT: ok?\n\n" + "\n".join(f"line {i}" for i in range(20))):
            with self.subTest(text=text[:40]):
                self.start_turn(self.CLAUDE_CALL)
                decision = self.stop(text)
                self.assertEqual((decision or {}).get("decision"), "block", decision)
                self.assertIn("gives no result", decision["reason"])

    def add_contract_skill(self, name: str, contract: dict) -> None:
        skill = self.plugin / "skills" / name
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\n", encoding="utf-8")
        (skill / "scripts" / "answer-contract.json").write_text(json.dumps({**contract, "skill": name}), encoding="utf-8")

    def test_reading_another_skill_does_not_replace_the_contract(self):
        # A second skill with a laxer contract: the first skill's contract still applies to the answer.
        self.add_contract_skill("lax-skill", {**CONTRACT, "confidence": "optional", "severity": False})
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        for later in ({"tool_name": "Read", "tool_input": {"file_path": str(self.plugin / "skills" / "lax-skill" / "SKILL.md")}},
                      {"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:lax-skill"}}):
            with self.subTest(later=later["tool_name"]):
                self.start_turn(self.CLAUDE_CALL)
                self.hook({"hook_event_name": "PostToolUse", **later})
                decision = self.stop(bad)
                self.assertEqual((decision or {}).get("decision"), "block", decision)
                self.assertIn("[demo-skill]", decision["reason"])

    def record_run(self, cwd: Path, exit_code: int) -> None:
        subprocess.run([sys.executable, "-B", str(self.plugin / "tools" / "run_and_record.py"), "--cwd", str(cwd),
                        "--", sys.executable, "-c", f"import sys; sys.exit({exit_code})"],
                       capture_output=True, text=True, env=self.env)

    def run_answer(self) -> str:
        command = f"{sys.executable} -c 'import sys; sys.exit(0)'"
        return f"Run: {command} -> exit 0\n" + GOOD

    def test_run_receipt_of_another_project_does_not_back_the_answer(self):
        other = self.tmp / "other-project"
        other.mkdir()
        self.record_run(other, 0)
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(self.run_answer())
        self.assertEqual((decision or {}).get("decision"), "block", decision)
        self.assertIn("no run receipt records", decision["reason"])
        self.record_run(self.project, 0)
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(self.run_answer()))

    def printed_run(self, cwd: Path, exit_code: int, env: dict | None = None, receipt_out: Path | None = None) -> str:
        """The `Run:` line run_and_record.py prints, as the agent copies it into the answer."""
        extra = ["--receipt-out", str(receipt_out)] if receipt_out else []
        out = subprocess.run([sys.executable, "-B", str(self.plugin / "tools" / "run_and_record.py"), "--cwd", str(cwd),
                              *extra, "--", sys.executable, "-c", f"import sys; sys.exit({exit_code})"],
                             capture_output=True, text=True, env=env or self.env).stdout
        return next(line for line in out.splitlines() if line.startswith("Run: "))

    def test_run_token_backs_the_line_wherever_the_receipt_was_written(self):
        # R-02: the run and the hook see different temp folders (a sandbox); R-06: --receipt-out.
        producer = {**self.env, "ANDY_RECEIPTS_DIR": str(self.tmp / "sandbox temp" / "receipts")}
        cases = {"another receipts folder": lambda: self.printed_run(self.project, 0, env=producer),
                 "--receipt-out": lambda: self.printed_run(self.project, 0, receipt_out=self.tmp / "work" / "test-run.json")}
        (self.tmp / "work").mkdir()
        for name, make in cases.items():
            with self.subTest(case=name):
                line = make()
                self.assertIn("<!-- andy-run: ", line)
                self.start_turn(self.CLAUDE_CALL)
                self.assertIsNone(self.stop(line + "\n" + GOOD))
                self.start_turn(self.CLAUDE_CALL)
                decision = self.stop(line.split(" <!--")[0] + "\n" + GOOD)
                if name == "--receipt-out":
                    # Every run is also kept in the shared folder, so the line is backed without its token.
                    self.assertIsNone(decision)
                else:  # without the token the line has no receipt the gate can find
                    self.assertIn("no run receipt records", (decision or {}).get("reason", ""))

    def test_run_token_keeps_the_receipt_checks(self):
        other = self.tmp / "other-project"
        other.mkdir()
        elsewhere = self.printed_run(other, 0)
        failing = self.printed_run(self.project, 1)
        older = self.printed_run(self.project, 0)
        newer = self.printed_run(self.project, 0)
        cases = {"run in another project": (elsewhere, "not in the session folder"),
                 "exit code changed in the answer": (failing.replace("-> exit 1", "-> exit 0"), "records exit 1"),
                 "older run of the same command": (older, "a newer run of this command exists"),
                 "missing receipt": (newer.replace("run-", "run-missing-"), "could not be read")}
        for name, (line, expected) in cases.items():
            with self.subTest(case=name):
                self.start_turn(self.CLAUDE_CALL)
                decision = self.stop(line + "\n" + GOOD)
                self.assertEqual((decision or {}).get("decision"), "block", decision)
                self.assertIn(expected, decision["reason"])
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(older + "\n" + newer + "\n" + GOOD))  # history of a fix, then its current outcome

    def test_F3_token_naming_a_fifo_or_large_file_is_refused_without_blocking(self):
        sys.path.insert(0, str(self.plugin / "tools"))
        import andy_common  # noqa: E402
        large = self.tmp / "large.json"
        large.write_bytes(b" " * (andy_common.RECEIPT_MAX_BYTES + 1) + b"{}")
        cases = {"large file": (large, "larger than")}
        if hasattr(os, "mkfifo"):
            fifo = self.tmp / "receipt.fifo"
            os.mkfifo(fifo)
            cases["fifo"] = (fifo, "not a regular file")
        for name, (path, expected) in cases.items():
            with self.subTest(case=name):
                self.start_turn(self.CLAUDE_CALL)
                line = f"Run: true -> exit 0 {andy_common.run_token(path)}"
                decision = self.stop(line + "\n" + GOOD)  # hook() fails the test after 60 s instead of hanging
                self.assertIn(expected, (decision or {}).get("reason", ""))

    def test_B1_tokens_naming_json_of_another_shape_block_instead_of_crashing(self):
        sys.path.insert(0, str(self.plugin / "tools"))
        import andy_common  # noqa: E402
        contract = self.plugin / "skills" / "demo-skill" / "scripts" / "answer-contract.json"
        contract.write_text(json.dumps({**CONTRACT, "result_check": "demo_check"}), encoding="utf-8")
        for name, value in {"list": [1, 2], "string": "x", "bad inputs": {"format": andy_common.RECEIPT_FORMAT, "inputs": "ab"}}.items():
            path = self.tmp / f"odd-{name.replace(' ', '-')}.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            for token in (f"<!-- andy-result: demo_check {path} -->", f"Run: true -> exit 0 {andy_common.run_token(path)}"):
                with self.subTest(case=name, token=token[:12]):
                    self.start_turn(self.CLAUDE_CALL)
                    decision = self.stop(token + "\n" + GOOD)  # hook() requires exit 0
                    self.assertEqual((decision or {}).get("decision"), "block", decision)

    def test_B1_a_check_that_fails_is_reported_as_not_checked_without_blocking(self):
        # P3-04: the agent cannot repair plugin files, so a failed check is a visible message, not a block.
        with (self.plugin / "tools" / "check_answer.py").open("a", encoding="utf-8") as handle:
            handle.write("\n\ndef check_text(*args, **kwargs):\n    raise RuntimeError('broken check')\n")
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(GOOD)
        self.assertNotIn("decision", decision)
        self.assertIn("NOT checked", decision["systemMessage"])
        self.assertIn("RuntimeError: broken check", decision["systemMessage"])
        self.start_turn(None)  # a turn without a plugin skill is not checked, so nothing fails
        self.assertIsNone(self.stop(GOOD))

    def test_P3_04_missing_or_corrupt_contract_and_broken_install_are_reported_not_passed(self):
        contract = self.plugin / "skills" / "demo-skill" / "scripts" / "answer-contract.json"
        for name, damage in {"missing contract": lambda: contract.unlink(),
                             "corrupt contract": lambda: contract.write_text("{not json", encoding="utf-8")}.items():
            with self.subTest(case=name):
                saved = contract.read_text(encoding="utf-8")
                damage()
                self.start_turn(self.CLAUDE_CALL)
                decision = self.stop(GOOD.replace("80/100 (evidence strength, not a probability)", "80%"))
                contract.write_text(saved, encoding="utf-8")
                self.assertNotIn("decision", decision)
                self.assertIn("NOT checked for demo-skill", decision["systemMessage"])
        (self.plugin / "tools" / "andy_common.py").unlink()  # hook() also asserts exit 0, never 1 or 2
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(GOOD)
        self.assertNotIn("decision", decision)
        self.assertIn("check_answer.py cannot be loaded", decision["systemMessage"])

    @unittest.skipUnless(hasattr(__import__("signal"), "SIGALRM"), "needs SIGALRM")
    def test_B1_a_check_past_its_time_budget_is_reported_before_the_host_timeout(self):
        sys.path.insert(0, str(self.plugin / "hooks"))
        import importlib
        import io
        import time
        from unittest import mock
        gate = importlib.import_module("completion_gate")
        self.addCleanup(sys.modules.pop, "completion_gate", None)
        timeout = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"][0]["timeout"]
        self.assertLess(gate.CHECK_BUDGET_SECONDS, timeout)
        payload = json.dumps({"hook_event_name": "Stop", "session_id": "slow", "last_assistant_message": GOOD})
        out = io.StringIO()
        stdin = mock.Mock(buffer=io.BytesIO(payload.encode("utf-8")))
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": str(self.tmp / "data"), "ANDY_COMPLETION_GATE": "on"}), \
                mock.patch.object(gate, "CHECK_BUDGET_SECONDS", 1), \
                mock.patch.object(gate, "gate", side_effect=lambda *a: time.sleep(5)), \
                mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stdout", out):
            started = time.monotonic()
            self.assertEqual(gate.main(), 0)
        self.assertLess(time.monotonic() - started, 4)
        decision = json.loads(out.getvalue())
        self.assertNotIn("decision", decision)
        self.assertIn("NOT checked", decision["systemMessage"])
        self.assertIn("CheckOutOfTime", decision["systemMessage"])

    def test_B1_run_line_parsing_is_linear_and_keeps_its_meaning(self):
        sys.path.insert(0, str(self.plugin / "tools"))
        import time
        import check_answer  # noqa: E402
        cases = {
            "Run: `pytest -q` -> exit 0": ("pytest -q", 0),
            "- Run: make test → exit 2": ("make test", 2),
            "* Run:`a -> b` -> exit -1 (failed)": ("a -> b", -1),
            "  Run: echo x -> exit 1 -> exit 0": ("echo x", 1),
            "Run: -> exit 0": None,
            "Run: pytest": None,
            "Ran: pytest -> exit 0": None,
            "Run: pytest -> exit 0x": None,
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(check_answer.parse_run_line(line), expected)
        for hostile in ("Run:" + " " * 20000 + "x", "Run: `" + "`" * 20000, "Run: " + "-> " * 20000):
            started = time.monotonic()
            check_answer.parse_run_line(hostile)
            self.assertLess(time.monotonic() - started, 1.0)

    def test_B1_receipt_of_another_shape_is_refused_not_crashed_on(self):
        sys.path.insert(0, str(self.plugin / "tools"))
        import andy_common  # noqa: E402
        base = {"format": andy_common.RECEIPT_FORMAT, "format_version": andy_common.RECEIPT_FORMAT_VERSION,
                "check": "c", "toolkit_version": andy_common.TOOLKIT_VERSION, "result": "pass"}
        for name, extra in {"inputs string": {"inputs": "ab"}, "input not object": {"inputs": [1]},
                            "input without path": {"inputs": [{"role": "r"}]}, "contract string": {"contract": "x"},
                            "errors string": {"errors": "e", "result": "fail"}}.items():
            with self.subTest(case=name):
                problems = andy_common.verify_receipt({**base, **extra}, check="c", contract_sha256="s",
                                                      required_inputs={"r": [self.project / "app.py"]})
                self.assertTrue(problems and problems[0].startswith("not a check receipt"), problems)
        self.assertEqual(andy_common.verify_receipt({**base, "inputs": [], "contract": None, "errors": []}, check="c"), [])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs mkfifo")
    def test_B1_result_receipt_that_does_not_verify_is_not_read_further(self):
        sys.path.insert(0, str(self.plugin / "tools"))
        import andy_common  # noqa: E402
        import check_answer  # noqa: E402
        fifo = self.tmp / "report.fifo"
        os.mkfifo(fifo)  # reading it would wait forever
        receipt = {"format": andy_common.RECEIPT_FORMAT, "format_version": andy_common.RECEIPT_FORMAT_VERSION,
                   "check": "c", "toolkit_version": andy_common.TOOLKIT_VERSION, "result": "pass",
                   "inputs": [{"role": "rendered", "path": str(fifo), "sha256": "0"}]}
        path = self.tmp / "result.json"
        path.write_text(json.dumps(receipt), encoding="utf-8")
        problems, _, _ = check_answer.check_result_receipt(f"<!-- andy-result: c {path} -->", {"result_check": "c"})
        self.assertTrue(any("no longer exists" in p for p in problems), problems)

    def test_F4_same_command_in_two_folders_is_judged_per_folder(self):
        a, b = self.project / "a", self.project / "b"
        a.mkdir()
        b.mkdir()
        in_a = self.printed_run(a, 0)
        in_b = self.printed_run(b, 0)
        for order in ((in_a, in_b), (in_b, in_a)):
            with self.subTest(first="a" if order[0] is in_a else "b"):
                self.start_turn(self.CLAUDE_CALL)
                self.assertIsNone(self.stop("\n".join(order) + "\n" + GOOD))
        newer_in_a = self.printed_run(a, 0)
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(in_b + "\n" + in_a + "\n" + GOOD)  # a's last line hides a newer run in a
        self.assertIn("a newer run of this command exists", (decision or {}).get("reason", ""))
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(in_b + "\n" + in_a + "\n" + newer_in_a + "\n" + GOOD))

    def test_F5_newer_failing_run_with_receipt_out_is_not_hidden(self):
        (self.tmp / "work").mkdir()
        script = self.project / "t.py"

        def run(code: int, *extra: str) -> str:  # one command whose outcome changes, as with a test suite
            script.write_text(f"import sys; sys.exit({code})\n", encoding="utf-8")
            out = subprocess.run([sys.executable, "-B", str(self.plugin / "tools" / "run_and_record.py"), "--cwd",
                                  str(self.project), *extra, "--", sys.executable, "t.py"],
                                 capture_output=True, text=True, env=self.env).stdout
            return next(line for line in out.splitlines() if line.startswith("Run: "))

        passing = run(0)
        failing = run(1, "--receipt-out", str(self.tmp / "work" / "test-run.json"))
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(passing + "\n" + GOOD)
        self.assertIn("a newer run of this command exists", (decision or {}).get("reason", ""))
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(failing + "\n" + GOOD)  # the newest run is cited: only its exit code counts
        self.assertNotIn("a newer run", (decision or {}).get("reason", ""))
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(passing + "\n" + failing + "\n" + GOOD))  # history, then the current outcome

    def test_run_token_in_a_folder_with_a_space(self):
        out = self.tmp / "my work" / "run.json"
        out.parent.mkdir()
        line = self.printed_run(self.project, 0, receipt_out=out)
        self.assertNotIn("my work", line)  # percent-encoded: the token has no space
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(line + "\n" + GOOD))

    def test_unreadable_receipt_in_the_shared_folder_does_not_break_the_gate(self):
        folder = self.tmp / "receipts"
        folder.mkdir(exist_ok=True)
        (folder / "run-broken.json").write_text("[]", encoding="utf-8")
        (folder / "run-garbage.json").write_text("{not json", encoding="utf-8")
        self.start_turn(self.CLAUDE_CALL)
        decision = self.stop(GOOD.replace("80/100 (evidence strength, not a probability)", "80%"))
        self.assertEqual((decision or {}).get("decision"), "block", decision)

    def test_missing_message_is_reported_not_passed(self):
        self.start_turn(self.CLAUDE_CALL)
        decision = self.hook({"hook_event_name": "Stop"})
        self.assertIn("NOT checked", decision["systemMessage"])

    def test_OD3_off_by_default_and_on_only_for_the_documented_values(self):
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        for value in (None, "", "off", "0", "false", "no", "enabled"):
            with self.subTest(value=value):
                env = {k: v for k, v in self.env.items() if k != "ANDY_COMPLETION_GATE"}
                if value is not None:
                    env["ANDY_COMPLETION_GATE"] = value
                for payload in ({"hook_event_name": "UserPromptSubmit", "prompt": "/andy-agent-skills:demo-skill x"},
                                {"hook_event_name": "PostToolUse", **self.CLAUDE_CALL},
                                {"hook_event_name": "Stop", "last_assistant_message": bad}):
                    self.assertIsNone(self.hook(payload, env=env))
        self.assertFalse((self.tmp / "data" / "completion-gate").exists())  # off writes no state
        for value in ("on", "ON", " 1 ", "true", "yes"):
            with self.subTest(value=value):
                env = {**self.env, "ANDY_COMPLETION_GATE": value}
                self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "review"}, env=env)
                self.hook({"hook_event_name": "PostToolUse", **self.CLAUDE_CALL}, env=env)
                decision = self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}, env=env)
                self.assertEqual((decision or {}).get("decision"), "block", decision)

    def test_P3_02_only_this_plugins_skills_register(self):
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        installed = self.plugin / "skills" / "demo-skill"
        ignored = {
            "another plugin's skill": {"tool_name": "Skill", "tool_input": {"skill": "other-plugin:demo-skill"}},
            "a bare skill name": {"tool_name": "Skill", "tool_input": {"skill": "demo-skill"}},
            "a SKILL.md elsewhere": {"tool_name": "Read", "tool_input": {"file_path": "/home/u/notes/demo-skill/SKILL.md"}},
            "an edit that mentions the path": {"tool_name": "Edit", "tool_input": {
                "file_path": "README.md", "old_string": "a", "new_string": f"see {installed}/scripts/check.py"}},
            "a relative path in a command": {"tool_name": "Bash", "tool_input": {"command": "cat skills/demo-skill/SKILL.md"}},
        }
        for name, call in ignored.items():
            with self.subTest(ignored=name):
                self.start_turn(call)
                self.assertIsNone(self.stop(bad))
        counted = {
            "the namespaced Skill tool": self.CLAUDE_CALL,
            "a Read of the installed SKILL.md": {"tool_name": "Read", "tool_input": {"file_path": str(installed / "SKILL.md")}},
            "a command running an installed script": {"tool_name": "Bash", "tool_input": {
                "command": f"python3 '{installed}/scripts/check_answer.py' --contract x"}},
        }
        for name, call in counted.items():
            with self.subTest(counted=name):
                self.start_turn(call)
                self.assertEqual((self.stop(bad) or {}).get("decision"), "block")

    def test_P3_01_a_skill_the_user_typed_registers(self):
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        codex = {**self.env, "PLUGIN_ROOT": str(self.plugin)}
        cases = [("/andy-agent-skills:demo-skill review src/", self.env, True),
                 ("  /andy-agent-skills:demo-skill review src/", self.env, True),
                 # A skill name after other text does not run the skill (code.claude.com/docs/en/skills).
                 ("src/app.py\n/andy-agent-skills:demo-skill review", self.env, False),
                 ("Can you explain how /andy-agent-skills:demo-skill works?", self.env, False),
                 ("/other-plugin:demo-skill review src/", self.env, False),
                 ("please read /andy-agent-skills:demo-skillx", self.env, False),
                 ("$demo-skill review src/", codex, True),
                 ("Use $andy-agent-skills:demo-skill, then stop.", codex, True),
                 ("$demo-skill review src/", self.env, False),  # `$` invokes a skill only in Codex
                 ("cost is $5 and $other", codex, False)]
        for prompt, env, registered in cases:
            with self.subTest(prompt=prompt, codex="PLUGIN_ROOT" in env):
                self.hook({"hook_event_name": "UserPromptSubmit", "prompt": prompt}, env=env)
                decision = self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}, env=env)
                self.assertEqual((decision or {}).get("decision") == "block", registered, decision)

    def test_P3_02_a_skill_named_later_in_the_prompt_is_reported_as_not_checked(self):
        # A stacked skill runs, and the VS Code extension can put the open file's path or the selection before
        # the command (code.claude.com/docs/en/hooks, UserPromptSubmit input); the prompt alone cannot show either,
        # so such a skill is never registered as used, and is never passed silently.
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        for prompt in ("/write-tests /andy-agent-skills:demo-skill review src/",
                       "src/app.py\n/andy-agent-skills:demo-skill review",
                       "Can you explain how /andy-agent-skills:demo-skill works?"):
            with self.subTest(prompt=prompt):
                self.hook({"hook_event_name": "UserPromptSubmit", "prompt": prompt})
                decision = self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}) or {}
                self.assertNotEqual(decision.get("decision"), "block", decision)
                self.assertIn("NOT checked for demo-skill", decision.get("systemMessage", ""))
        # A later registration confirms the use: the answer is checked, and nothing is reported as unchecked.
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "src/app.py\n/andy-agent-skills:demo-skill review"})
        self.hook({"hook_event_name": "PostToolUse", **self.CLAUDE_CALL})
        decision = self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}) or {}
        self.assertEqual(decision.get("decision"), "block", decision)
        self.assertNotIn("NOT checked", decision.get("systemMessage", ""))
        # A prompt that names no skill of the plugin adds nothing; Codex does not invoke skills with `/`.
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "review the change"})
        self.assertIsNone(self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}))
        codex = {**self.env, "PLUGIN_ROOT": str(self.plugin)}
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "see /andy-agent-skills:demo-skill"}, env=codex)
        self.assertIsNone(self.hook({"hook_event_name": "Stop", "last_assistant_message": bad}, env=codex))

    def test_P3_03_parallel_tool_calls_keep_the_registration(self):
        bad = GOOD.replace("80/100 (evidence strength, not a probability)", "80%")
        lost = 0
        for trial in range(8):
            session = f"par{trial}"
            self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": session})
            calls = [self.CLAUDE_CALL] + [{"tool_name": "Read", "tool_input": {"file_path": f"/x/{i}.py"}} for i in range(3)]
            threads = [threading.Thread(target=self.hook, args=({"hook_event_name": "PostToolUse", "session_id": session, **c},))
                       for c in calls]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            decision = self.hook({"hook_event_name": "Stop", "last_assistant_message": bad, "session_id": session})
            lost += (decision or {}).get("decision") != "block"
        self.assertEqual(lost, 0)

    @unittest.skipUnless(hasattr(os, "symlink") and hasattr(os, "O_NOFOLLOW"), "needs symlinks and O_NOFOLLOW")
    def test_P3_03_a_planted_symlink_is_not_followed(self):
        victim = self.tmp / "victim.txt"
        victim.write_text("keep\n", encoding="utf-8")
        folder = self.tmp / "data" / "completion-gate"
        folder.mkdir(parents=True)
        (folder / "s1.events").symlink_to(victim)
        message = self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "x"})
        self.assertIn("NOT checked", message["systemMessage"])
        message = self.hook({"hook_event_name": "PostToolUse", **self.CLAUDE_CALL})
        self.assertIn("NOT checked for demo-skill", message["systemMessage"])
        self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")
        self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)

    def test_P3_12_a_deeply_nested_receipt_in_the_shared_folder_is_skipped(self):
        folder = self.tmp / "receipts"
        folder.mkdir(exist_ok=True)
        (folder / "run-deep.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        self.start_turn(self.CLAUDE_CALL)
        self.assertIsNone(self.stop(GOOD))

    def test_can_be_turned_off(self):
        self.start_turn(self.CLAUDE_CALL)
        env = {**self.env, "ANDY_COMPLETION_GATE": "off"}
        self.assertIsNone(self.hook({"hook_event_name": "Stop", "last_assistant_message": "bad"}, env=env))

    def test_invalid_stdin_never_breaks_the_session(self):
        result = subprocess.run([sys.executable, "-B", str(self.plugin / "hooks" / "completion_gate.py")],
                                input="not json", capture_output=True, text=True, env=self.env)
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def add_workflow(self, specialists: list) -> None:
        self.add_contract_skill("demo-workflow", {**CONTRACT, "role": "workflow", "confidence": "optional",
                                                  "specialists": specialists})

    WORKFLOW_CALL = {"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:demo-workflow"}}

    def test_H5_workflow_contract_replaces_the_contracts_of_its_own_specialists(self):
        self.add_workflow(["demo-skill"])
        for first, second in ((self.WORKFLOW_CALL, self.CLAUDE_CALL), (self.CLAUDE_CALL, self.WORKFLOW_CALL)):
            with self.subTest(first=first["tool_input"]["skill"]):
                self.start_turn(first)
                self.hook({"hook_event_name": "PostToolUse", **second})
                self.assertIsNone(self.stop("Combined result without a score, P2."))

    def test_H3_H4_a_workflow_does_not_suppress_an_unrelated_skill(self):
        # Before: any workflow in the turn replaced every other contract, so the unrelated skill's answer passed.
        self.add_workflow(["another-specialist"])
        bad = "Combined result without a score, P2."
        for first, second in ((self.WORKFLOW_CALL, self.CLAUDE_CALL), (self.CLAUDE_CALL, self.WORKFLOW_CALL)):
            with self.subTest(first=first["tool_input"]["skill"]):
                self.start_turn(first)
                self.hook({"hook_event_name": "PostToolUse", **second})
                decision = self.stop(bad)
                self.assertEqual((decision or {}).get("decision"), "block", decision)
                self.assertIn("[demo-skill]", decision["reason"])
                self.assertNotIn("[demo-workflow]", decision["reason"])

    def test_H2_H3_H4_real_contracts_fact_checking_is_checked_beside_the_quality_gate(self):
        for name in ("fact-checking-drafts", "running-engineering-quality-gate"):
            self.add_contract_skill(name, json.loads((ROOT / "skills" / name / "scripts" / "answer-contract.json")
                                                     .read_text(encoding="utf-8")))
        fact = {"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:fact-checking-drafts"}}
        gate = {"tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:running-engineering-quality-gate"}}
        unchecked = "All claims of the draft are supported."  # no rendered fact-check report
        for calls in ((fact,), (gate, fact), (fact, gate)):
            with self.subTest(order=[c["tool_input"]["skill"] for c in calls]):
                self.start_turn(calls[0])
                for call in calls[1:]:
                    self.hook({"hook_event_name": "PostToolUse", **call})
                decision = self.stop(unchecked)
                self.assertEqual((decision or {}).get("decision"), "block", decision)
                self.assertIn("[fact-checking-drafts] the answer has no result token of fact_check_ledger", decision["reason"])

    def test_H6_independent_skills_each_keep_their_contract(self):
        self.add_contract_skill("strict-skill", {**CONTRACT, "confidence": "optional", "severity": False,
                                                 "forbid": [{"pattern": "TODO", "message": "an unfinished answer"}]})
        self.start_turn(self.CLAUDE_CALL)
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Skill", "tool_input": {"skill": "andy-agent-skills:strict-skill"}})
        decision = self.stop("TODO P2.")
        self.assertIn("[demo-skill]", decision["reason"])
        self.assertIn("[strict-skill] an unfinished answer", decision["reason"])

    def test_H9_a_workflow_contract_that_names_no_specialists_replaces_nothing(self):
        self.add_contract_skill("demo-workflow", {**CONTRACT, "role": "workflow", "confidence": "optional"})
        self.start_turn(self.WORKFLOW_CALL)
        self.hook({"hook_event_name": "PostToolUse", **self.CLAUDE_CALL})
        self.assertEqual((self.stop("Combined result without a score, P2.") or {}).get("decision"), "block")

    def test_hooks_json_registers_the_three_events(self):
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(set(config["hooks"]), {"UserPromptSubmit", "PostToolUse", "Stop"})
        # Only the tools that can register a skill start the hook (Claude Code: an exact list of names).
        self.assertEqual([entry["matcher"] for entry in config["hooks"]["PostToolUse"]], ["Skill|Read|Bash"])
        for entries in config["hooks"].values():
            for entry in entries:
                for hook in entry["hooks"]:
                    self.assertIn("hooks/completion_gate.py", hook["command"])



class DocumentedRunsMatchTheGate(unittest.TestCase):
    """The gate counts a run receipt only when its command ran in the session folder or below it
    (`recent_run_receipts`). A documented run_and_record.py command that runs in the skill's own folder
    records that folder instead, which is not under the project in a plugin install."""

    @staticmethod
    def commands(text: str) -> list[str]:
        lines, found, pending = text.splitlines(), [], ""
        for line in lines:
            line = line.strip().strip("`")
            if pending:
                pending += " " + line.rstrip("\\").strip()
                if not line.endswith("\\"):
                    found.append(pending)
                    pending = ""
            elif "run_and_record.py" in line and " -- " in line + " ":
                if line.endswith("\\"):
                    pending = line.rstrip("\\").strip()
                else:
                    found.append(line)
        return [c for c in found if " -- " in c]

    def test_every_documented_run_passes_cwd_and_an_absolute_skill_script(self):
        checked = 0
        for skill_md in sorted((ROOT / "skills").glob("*/SKILL.md")):
            for command in self.commands(skill_md.read_text(encoding="utf-8")):
                checked += 1
                with self.subTest(skill=skill_md.parent.name, command=command):
                    self.assertIn("--cwd", command.split(" -- ", 1)[0])
                    wrapped = command.split(" -- ", 1)[1]
                    self.assertNotRegex(wrapped, r"(?:^|\s)scripts/", "the wrapped command runs in --cwd, not in the skill folder")
        self.assertGreater(checked, 0)  # the scan finds the documented runs; their number depends on the skills present

if __name__ == "__main__":
    unittest.main()
