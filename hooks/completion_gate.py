#!/usr/bin/env python3
"""Completion gate (optional, off by default): when a turn used one of this plugin's skills, check the
turn's final answer with the same tools/check_answer.py and answer contract the skill's own CHECKS step
runs. It repeats that check for an agent that skipped it; it adds no other check.

Registered by hooks/hooks.json for Claude Code and Codex plugin installs. Standard library only;
Python 3.9 or later.

Turning it on
  ANDY_COMPLETION_GATE=on in the environment the host starts its hooks with. Accepted values, compared
  without case and surrounding spaces: on, 1, true, yes. Any other value, including unset, empty, off,
  0, false and no, leaves the gate off: the hook reads its input, writes nothing, prints nothing and
  exits 0. The hosts also stop it as they stop every plugin hook: disabling the plugin; Claude Code
  `disableAllHooks`, managed `allowManagedHooksOnly`, `--bare`; Codex without hook trust or with
  `[features] hooks = false`.

Which skill uses count (only this plugin's, named `andy-agent-skills:<skill>` or found at this
plugin's installed path; a bare name or another plugin's skill of the same name does not count):
  UserPromptSubmit  starts a turn. A skill the user typed counts: `/andy-agent-skills:<skill>` at the
                    start of the prompt (Claude Code passes the typed line, not the expanded skill, as
                    `prompt`, and runs a typed skill only when its name opens the message; a name after
                    other text, as in a question about the skill, is not a use, and a run Claude then
                    starts is a Skill tool call), and, under Codex (which sets PLUGIN_ROOT), a `$<skill>`
                    or `$andy-agent-skills:<skill>` mention, Codex's explicit invocation. In Claude Code a
                    `/andy-agent-skills:<skill>` elsewhere in the prompt is recorded as named, not used: a
                    skill stacked after another one runs, and the VS Code extension can put the open file's
                    path or the selection before the command, but the prompt alone cannot show either. If no
                    other registration confirms such a skill, Stop says its answer was NOT checked.
  PostToolUse       (matcher Skill|Read|Bash) the Skill tool with `andy-agent-skills:<skill>`; a Read
                    of this plugin's installed `skills/<skill>/SKILL.md`; a Bash command that names
                    `<plugin root>/skills/<skill>/SKILL.md` or `<plugin root>/skills/<skill>/scripts/`
                    by its absolute path. Other tools, and paths elsewhere, register nothing.
  Stop              checks `last_assistant_message` against the contract
                    (skills/<skill>/scripts/answer-contract.json) of every skill used in the turn. A
                    workflow's contract replaces the contracts of the specialists it names in
                    `specialists`, and no other: a skill used in the same turn that the workflow does
                    not name keeps its contract, in whatever order the two were used.
                    `Run:` claims are backed only by run receipts whose command ran in the session
                    folder or below it, in the last 24 hours. A failed check blocks the stop with the
                    list of problems, at most MAX_BLOCKS times per turn, then lets the turn end with a
                    visible message that the answer was not accepted.

When the answer cannot be checked (a contract is missing or not valid, check_answer.py cannot be
imported, the state cannot be read or written, the host gave no final message, or the check runs past
CHECK_BUDGET_SECONDS) the hook shows a visible `systemMessage` saying the answer was NOT checked and
does not block: the agent cannot repair plugin files. The hook always exits 0.

State: one append-only file of events per session (turn start, skill used, block, pass) in
$CLAUDE_PLUGIN_DATA/completion-gate (Codex also sets PLUGIN_DATA), else in
<system temp>/andy-agent-skills-gate-<uid>. Each event is one O_APPEND write, so parallel PostToolUse
calls (both hosts run them concurrently) cannot lose one another's record. The folder is made 0700 and
refused when another user owns it; event files are opened without following symlinks.

What it cannot do: the failed answer was already shown, and blocking only makes the agent continue; it
checks form, locators and receipts, never whether a claim is true; a pass does not show that the
skill's procedure or scripts ran; receipts and state written by the same user can be forged by that
user. A skill used without one of the registrations above (a relative path, a renamed copy) is not
checked.
"""

from __future__ import annotations

import json
import os
import re
import signal
import stat
import sys
import tempfile
import time
from pathlib import Path

PLUGIN = "andy-agent-skills"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
ENABLED_VALUES = ("on", "1", "true", "yes")
MAX_BLOCKS = 2
RUN_RECEIPT_MAX_AGE = 24 * 3600
STATE_MAX_BYTES = 1 << 20
# Below the Stop hook's 60 s timeout in hooks.json: a check that runs out of time is reported as not
# checked instead of being cancelled by the host without a word.
CHECK_BUDGET_SECONDS = 45

try:
    sys.path.insert(0, str(PLUGIN_ROOT / "tools"))
    import andy_common as common  # noqa: E402
    import check_answer  # noqa: E402
    IMPORT_ERROR = None
except Exception as exc:  # noqa: BLE001  a broken install is reported at Stop, never as a crash
    common = check_answer = None
    IMPORT_ERROR = f"{type(exc).__name__}: {exc}"


class CheckOutOfTime(Exception):
    pass


class StateUnavailable(Exception):
    pass


def enabled() -> bool:
    return os.environ.get("ANDY_COMPLETION_GATE", "").strip().lower() in ENABLED_VALUES


# ---------------------------------------------------------------- state: append-only events per session

def state_dir() -> Path:
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("PLUGIN_DATA")
    uid = os.getuid() if hasattr(os, "getuid") else None
    if base:
        Path(base).mkdir(parents=True, exist_ok=True)
        folder = Path(base) / "completion-gate"
    else:
        folder = Path(tempfile.gettempdir()) / f"andy-agent-skills-gate-{uid if uid is not None else 'user'}"
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    info = os.lstat(folder)
    if not stat.S_ISDIR(info.st_mode):
        raise StateUnavailable(f"{folder} is not a folder")
    if uid is not None and info.st_uid != uid:
        raise StateUnavailable(f"{folder} belongs to another user")
    if info.st_mode & 0o077:
        os.chmod(folder, 0o700)
    return folder


def events_file(session: str) -> Path:
    return state_dir() / (re.sub(r"[^A-Za-z0-9_.-]", "_", session or "no-session") + ".events")


def _open(path: Path, flags: int) -> int:
    fd = os.open(str(path), flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise StateUnavailable(f"{path} is not a regular file")
    return fd


def record(session: str, event: dict) -> None:
    """Append one event as one write: concurrent hooks append whole lines, never replace a file."""
    line = (json.dumps(event, separators=(",", ":")) + "\n").encode("utf-8")
    fd = _open(events_file(session), os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def turn_state(session: str) -> tuple[list[str], int, list[str]]:
    """The skills used in the current turn, in first-use order, the blocks since its last pass, and the skills
    the prompt named where the gate cannot tell whether they ran."""
    try:
        fd = _open(events_file(session), os.O_RDONLY)
    except FileNotFoundError:
        return [], 0, []
    try:
        data = os.read(fd, STATE_MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > STATE_MAX_BYTES:
        raise StateUnavailable("the session's event file is larger than expected")
    skills: list[str] = []
    named: list[str] = []
    blocks = 0
    for line in data.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue  # a line cut by a crash; every complete event is still read
        kind = event.get("e") if isinstance(event, dict) else None
        if kind == "turn":
            skills, named, blocks = [], [], 0
        elif kind == "skill" and isinstance(event.get("name"), str) and event["name"] not in skills:
            skills.append(event["name"])
        elif kind == "named" and isinstance(event.get("name"), str) and event["name"] not in named:
            named.append(event["name"])
        elif kind == "block":
            blocks += 1
        elif kind == "pass":
            blocks = 0
    return skills, blocks, named


# ---------------------------------------------------------------- which skill uses count

def plugin_skills() -> set[str]:
    return {p.name for p in (PLUGIN_ROOT / "skills").iterdir() if (p / "SKILL.md").is_file()}


def plugin_roots() -> list[str]:
    """This plugin's install folder as the hook sees it, and as the host names it to commands."""
    roots = {str(PLUGIN_ROOT)}
    for name in ("CLAUDE_PLUGIN_ROOT", "PLUGIN_ROOT"):
        value = os.environ.get(name)
        if value:
            roots.add(value.rstrip("/\\"))
    return sorted(roots)


def skills_in_prompt(prompt: object, known: set[str]) -> list[str]:
    if not isinstance(prompt, str):
        return []
    # Claude Code runs a typed skill only when its name opens the message; after other text the name only
    # permits a run, and a run then goes through the Skill tool, which PostToolUse records.
    names = re.findall(rf"\A\s*/{re.escape(PLUGIN)}:([A-Za-z0-9_-]+)(?=\s|$)", prompt)
    if os.environ.get("PLUGIN_ROOT"):  # Codex: a skill is invoked by a `$<skill>` mention
        names += re.findall(rf"(?:^|\s)\$(?:{re.escape(PLUGIN)}:)?([A-Za-z0-9_-]+)(?=[\s.,;:!?)]|$)", prompt)
    return [n for n in dict.fromkeys(names) if n in known]


def skills_named_in_prompt(prompt: object, known: set[str]) -> list[str]:
    """Claude Code: this plugin's skills typed as `/andy-agent-skills:<skill>` anywhere in the prompt. Only the
    first one is a use the prompt shows (skills_in_prompt); a later one may be a stacked skill that ran, or a
    command after a path the VS Code extension added, or a mention in a question."""
    if not isinstance(prompt, str) or os.environ.get("PLUGIN_ROOT"):
        return []
    names = re.findall(rf"(?:^|\s)/{re.escape(PLUGIN)}:([A-Za-z0-9_-]+)(?=\s|$)", prompt)
    return [n for n in dict.fromkeys(names) if n in known]


def skills_in_tool_call(payload: dict, known: set[str]) -> list[str]:
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return []
    if tool == "Skill":
        name = str(tool_input.get("skill", ""))
        prefix = f"{PLUGIN}:"
        return [name[len(prefix):]] if name.startswith(prefix) and name[len(prefix):] in known else []
    if tool == "Read":
        try:
            path = Path(str(tool_input.get("file_path", ""))).resolve()
        except (OSError, RuntimeError):
            return []
        skills = PLUGIN_ROOT / "skills"
        return [path.parent.name] if path.name == "SKILL.md" and path.parent.parent == skills and path.parent.name in known else []
    if tool == "Bash":
        command = str(tool_input.get("command", ""))
        found = []
        for name in sorted(known):
            for root in plugin_roots():
                base = f"{root}/skills/{name}/"
                if base + "SKILL.md" in command or base + "scripts/" in command:
                    found.append(name)
                    break
        return found
    return []


# ---------------------------------------------------------------- the check at Stop

def contract_of(name: str) -> tuple[dict | None, str | None]:
    path = PLUGIN_ROOT / "skills" / name / "scripts" / "answer-contract.json"
    if not path.is_file():
        return None, "the skill has no answer contract (scripts/answer-contract.json)"
    try:
        return check_answer.load_contract(path), None
    except (OSError, common.InvalidJSON) as exc:
        return None, f"its answer contract cannot be read: {str(exc)[:200]}"


def specialists_of(contract: dict) -> list[str]:
    """The skills a workflow contract declares as its specialists; none when the field is missing or not a
    list of names (then the workflow replaces no contract)."""
    value = contract.get("specialists")
    return [s for s in value if isinstance(s, str)] if isinstance(value, list) else []


def recent_run_receipts(project: Path) -> list[Path]:
    """Run receipts of the last RUN_RECEIPT_MAX_AGE seconds whose command ran in `project` or below it.
    The receipts folder is shared by every project, so a run elsewhere must not back this answer;
    files that are not readable receipts, and a folder another user owns, back nothing."""
    folder = common.receipts_dir(create=False)
    try:
        info = os.stat(folder)
    except OSError:
        return []
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        return []
    cutoff = time.time() - RUN_RECEIPT_MAX_AGE
    project = project.resolve()
    found = []
    for path in sorted(folder.glob("run-*.json")):
        try:
            if path.stat().st_mtime < cutoff:
                continue
            receipt = common.read_json(path, max_bytes=common.RECEIPT_MAX_BYTES)
        except (OSError, common.InvalidJSON):
            continue
        ran_in = (receipt.get("facts") or {}).get("cwd") if isinstance(receipt, dict) else None
        if isinstance(ran_in, str) and (Path(ran_in) == project or project in Path(ran_in).parents):
            found.append(path)
    return found


def not_checked(names, cause: str) -> dict:
    return {"systemMessage": f"{PLUGIN} completion gate: the answer was NOT checked for {', '.join(names)}: {cause}"}


def gate(payload: dict, session: str) -> dict | None:
    """The hook output for Stop, or None to let the turn end silently."""
    used, blocks, named = turn_state(session)
    unconfirmed = [n for n in named if n not in used]
    notes = [not_checked(unconfirmed, "it was named in the prompt after other text or after another skill, so "
                                      "the gate cannot tell whether it ran")["systemMessage"]] if unconfirmed else []
    if not used:
        return {"systemMessage": notes[0]} if notes else None
    if IMPORT_ERROR:
        return {"systemMessage": "; ".join(notes + [not_checked(used, f"check_answer.py cannot be loaded ({IMPORT_ERROR})")["systemMessage"]])}
    contracts, unreadable = [], []
    for name in used:
        contract, problem = contract_of(name)
        if contract is None:
            unreadable.append((name, problem))
        else:
            contracts.append((name, contract))
    # Every skill used in this turn keeps its contract: using another skill later must not replace the
    # contract the answer has to meet. A workflow's answer is its final report, made from its specialist
    # skills' results, so a workflow's contract replaces the contracts of the specialists it declares
    # (`specialists`), and only those: an unrelated skill used in the same turn is still checked.
    replaced = {s for _, c in contracts if c.get("role") == "workflow" for s in specialists_of(c)}
    selected = [(n, c) for n, c in contracts if n not in replaced]
    missing = [f"{n} ({problem})" for n, problem in unreadable if n not in replaced]
    notes += [not_checked(missing, "no usable contract")["systemMessage"]] if missing else []
    if not selected:
        return {"systemMessage": "; ".join(notes)}
    names = [n for n, _ in selected]
    text = payload.get("last_assistant_message")
    if not isinstance(text, str):
        return {"systemMessage": "; ".join(notes + [not_checked(names, "the host gave no final message to check")["systemMessage"]])}
    cwd = Path(payload.get("cwd") or os.getcwd())
    receipts = recent_run_receipts(cwd)
    problems = []
    for name, contract in selected:
        result = check_answer.check_text(contract, text, [cwd], receipts, (cwd.resolve(), RUN_RECEIPT_MAX_AGE))
        problems += [f"[{name}] {e}" for e in result["errors"]]
    output: dict = {"systemMessage": "; ".join(notes)} if notes else {}
    if not problems:
        record(session, {"e": "pass"})
        return output or None
    if blocks < MAX_BLOCKS:
        record(session, {"e": "block"})
        output.update(decision="block", reason=(
            "The answer does not meet the skill's output contract. Correct these points and give the corrected "
            "answer in full (if you need the user's decision first, start with `NEEDS INPUT: `):\n- " + "\n- ".join(problems)))
        return output
    message = (f"{PLUGIN} completion gate: the answer was not accepted by the {', '.join(names)} checks after "
               f"{MAX_BLOCKS} corrections: " + "; ".join(problems[:5]))
    return {"systemMessage": "; ".join(notes + [message])}


def handle(event: object, payload: dict, session: str) -> dict | None:
    if event == "UserPromptSubmit":
        try:
            record(session, {"e": "turn"})
            known = plugin_skills()
            used = skills_in_prompt(payload.get("prompt"), known)
            for name in used:
                record(session, {"e": "skill", "name": name})
            for name in skills_named_in_prompt(payload.get("prompt"), known):
                if name not in used:
                    record(session, {"e": "named", "name": name})
        except (OSError, StateUnavailable) as exc:
            return {"systemMessage": f"{PLUGIN} completion gate: its state cannot be written ({exc}); answers in "
                                     "this turn are NOT checked."}
    elif event == "PostToolUse":
        names = skills_in_tool_call(payload, plugin_skills())
        try:
            for name in names:
                record(session, {"e": "skill", "name": name})
        except (OSError, StateUnavailable) as exc:
            return not_checked(names, f"the skill's use could not be recorded ({exc})")
    elif event == "Stop":
        try:
            return gate(payload, session)
        except (OSError, StateUnavailable) as exc:
            return {"systemMessage": f"{PLUGIN} completion gate: its state cannot be read ({exc}); the answer "
                                     "was NOT checked."}
    return None


def within_budget(work, seconds: int):
    """Run `work`, raising CheckOutOfTime after `seconds` where the platform has SIGALRM."""
    if not hasattr(signal, "SIGALRM"):
        return work()

    def expire(signum, frame):
        raise CheckOutOfTime(f"the check took longer than {seconds} s")

    previous = signal.signal(signal.SIGALRM, expire)
    signal.alarm(seconds)
    try:
        return work()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def main() -> int:
    raw = sys.stdin.buffer.read()  # read in full, so the host never writes into a closed pipe
    if not enabled():
        return 0
    try:
        payload = json.loads(raw.decode("utf-8"))
    except ValueError:
        return 0  # not a hook call this script understands; never break the session
    if not isinstance(payload, dict):
        return 0
    event = payload.get("hook_event_name")
    session = str(payload.get("session_id", ""))
    try:
        output = within_budget(lambda: handle(event, payload, session), CHECK_BUDGET_SECONDS)
    except Exception as exc:  # noqa: BLE001  a check that cannot run is reported, never a silent pass
        cause = f"{type(exc).__name__}: {exc}"[:300]
        what = "the answer was NOT checked" if event == "Stop" else f"a skill used in this {event} may not be recorded, so the answer may NOT be checked"
        output = {"systemMessage": f"{PLUGIN} completion gate: {what}: the hook failed ({cause})."}
    if output:
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
