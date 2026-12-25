#!/usr/bin/env python3
"""Check a final answer against the repository's output conventions and a skill's answer contract.

Single source: tools/check_answer.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.9 or later.

Usage:
    python3 check_answer.py --contract answer-contract.json --answer answer.md [--root DIR]
                            [--run-receipt FILE ...] [--receipt-out FILE] [--json]

What it checks, all without judging meaning, so it works in any language:
  D1 stop shape   When the first line is a stop marker, only gap records may follow: no conclusion,
                  no partial findings and no confidence score. A stop marker on any other line fails.
                  The contract says whether this skill may stop at all. A stop or pause marker alone
                  (`INSUFFICIENT_EVIDENCE`, `INSUFFICIENT_EVIDENCE:`, `NEEDS INPUT:`) fails: a stop states
                  what is missing and a pause asks its question.
  Gap records     Each `GAP: <claim>` block has `- Checked:`, `- Result:` (UNAVAILABLE or NOT FOUND)
                  and `- Would establish:`. `NOT ATTEMPTED` is refused outside quoted code (decision D1).
  Markers         A misspelt marker such as NOT_VERIFIED or Insufficient Evidence fails; the exact
                  tokens come from output_conventions.json.
  D2 confidence   `Confidence: N/100 (evidence strength, not a probability)` followed by `Basis: ...`,
                  0 <= N <= 100, at the end of the answer. Required, optional or forbidden per contract.
                  Forbidden refuses a score: a line in that form, or a `Confidence:` line followed by a
                  `Basis:` line; other text that starts with `Confidence:` (an author's own sentence in
                  a corrected text) is not a score.
  Severity        P-levels outside the P0-P2 scale fail when the contract rates severity. Not read as
                  severity: a P-token inside a path or file name (docs/P3/x.md), inside a run or result
                  token, inside inline code or a fenced code block, or inside the checked report that a
                  result receipt binds (its own check validated it).
  Local locators  With --root, `path:line[-line]` (relative to DIR, or absolute) and `[artifact §L10-L20]`
                  references must point at lines that exist. A reference to a file that does not exist
                  under DIR is an error; one that points outside every DIR (`../x.py:3`, an absolute
                  path elsewhere, a symlink that leads out of DIR), or an artifact label that is not a
                  file name, is a warning (an error with "locators": "strict"), and such a file is never
                  read. A file that is not UTF-8 text (a
                  DOCX, PDF or XLSX, or any file with NUL bytes) has no lines to count: its locators are
                  not checked and a warning says so. A valid line does not show that it supports the claim.
  Run claims      Every `Run: <command> -> exit <code>` claim, also several on one line (a table row),
                  and one whose command runs over several lines (read up to the line with its outcome,
                  at most 20 lines, ending at a blank line),
                  must be backed by a run receipt from run_and_record.py for the same command and exit
                  code: the receipt its run token (`<!-- andy-run: <path> -->`, after the claim) names,
                  or, for a claim without a token, one given with --run-receipt. The last claim of a
                  command (in the same folder) may not cite a run older than another run of that command
                  in that folder, among the given receipts and the shared receipts folder
                  ($ANDY_RECEIPTS_DIR, else <system temp>/andy-agent-skills-receipts), which
                  run_and_record.py writes every run to. Run from the CLI, a token's receipt is not
                  limited to a folder or an age; the completion hook adds those limits. A command string
                  in an answer does not show that it ran.
  Result receipt  When the contract names `result_check`, the answer must carry the result token
                  `<!-- andy-result: <check> <receipt> -->` written by that check's renderer; the receipt
                  must verify (passed, current, inputs unchanged) and the rendered text it recorded must
                  appear unchanged in the answer. Editing a checked report by hand fails here.
  Contract rules  `require` and `forbid` regular expressions of the contract. A forbid hit is reported
                  by its message and line number, never by the matched text (it may be a secret).
  Pause           An answer whose first line is `NEEDS INPUT: <question>` asks the user before giving a
                  result: the checks that require result parts are skipped, the others still apply.

It writes nothing by default. With --receipt-out FILE it writes a receipt recording the SHA-256 of the
answer, the contract, every file it checked against, and every file the run and result receipts it
relied on recorded (nothing in this repository reads it; to know whether an earlier pass still holds, run
the check again). The receipt is never written over one of those files. Exit status: 0 pass, 1 fail, 2 usage, 3 an input could not be read (the check did
not run).
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

CHECK = "check_answer"
CONTRACT_FORMAT = "andy-agent-skills/answer-contract"
CONFIDENCE_LINE = re.compile(r"^Confidence:\s*(?P<rest>.*)$")
CONFIDENCE_EXACT = re.compile(r"^Confidence: (?P<n>\d{1,3})/100 \(evidence strength, not a probability\)$")
# A P-level as a word: not part of a path or file name (docs/P3/x.md, P3.md), an identifier or a version.
SEVERITY_TOKEN = re.compile(r"(?<![\w/\\.-])P(\d{1,2})(?![\w/\\-]|\.\w)")
# Quoted code is the material's own text, not the answer's rating.
FENCED_CODE = re.compile(r"(?ms)^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[ \t]*$")
INLINE_CODE = re.compile(r"(`+)[^\n]*?\1")
# A file reference whose last part has an extension; an artifact label such as `Smith 2020` is not one.
FILE_NAME = re.compile(r"(?:^|[/\\])[^/\\\s]*[A-Za-z0-9_-]\.[A-Za-z0-9]{1,8}$")
# `Run:` where a claim can start: at the line start, after a list marker, `>`, `|`, `**` or within a
# sentence; not as the end of a word (`Rerun:`). `**Run:**` and `__Run:__` count as `Run:`.
RUN_MARK = re.compile(r"(?<![\w:-])(?:\*\*|__)?Run:(?:\*\*|__)?")
RUN_OUTCOME = re.compile(r"(?:->|→)[ \t]*exit[ \t]+(-?\d+)\b")
MAX_RUN_LINES = 20  # the lines one `Run:` claim may span (a command with line breaks in it)
PATH_LINE_REF = common.PATH_LINE_REF
ARTIFACT_REF = re.compile(r"\[(?P<id>[^\]§\n]+?)\s*§\s*(?P<loc>[^\]\n]+)\]")
LINE_RANGE = re.compile(r"^(?:L|lines?\s*)?(?P<a>\d+)(?:\s*[-–]\s*L?(?P<b>\d+))?$", re.IGNORECASE)


def load_conventions() -> dict:
    """The copy next to this script (in a skill), else the repository's single source (in tools/)."""
    here = Path(__file__).resolve().parent
    for path in (here / "output_conventions.json", here.parent / "policies" / "output-conventions.json"):
        if path.is_file():
            return common.read_json(path)
    raise FileNotFoundError("output_conventions.json is missing next to check_answer.py")


def stop_spec(line: str, conventions: dict) -> dict | None:
    for marker in conventions["stop"]["markers"]:
        if "line" in marker and line.strip() == marker["line"]:
            return marker
        if "prefix" in marker and line.startswith(marker["prefix"]) and line[len(marker["prefix"]):].strip():
            return marker
    return None


def stop_marker(line: str, conventions: dict) -> str | None:
    marker = stop_spec(line, conventions)
    return None if marker is None else marker.get("line") or marker["prefix"].strip()


def gap_blocks(lines: list[str], conventions: dict) -> tuple[list[dict], list[str]]:
    """Parse every `GAP:` block. Returns the blocks and the errors in them."""
    spec = conventions["gap_record"]
    prefix = spec["first_line_prefix"]
    blocks, errors = [], []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.startswith(prefix):
            index += 1
            continue
        block = {"claim": line[len(prefix):].strip(), "line": index + 1, "fields": {}}
        index += 1
        while index < len(lines) and lines[index].strip() and not lines[index].startswith(prefix):
            match = re.match(r"^\s*[-*]\s*([A-Za-z ]+):\s*(.*)$", lines[index])
            if match and match.group(1).strip() in spec["fields"]:
                block["fields"][match.group(1).strip()] = match.group(2).strip()
            index += 1
        where = f"gap record at line {block['line']}"
        if not block["claim"]:
            errors.append(f"{where} names no claim")
        for field in spec["fields"]:
            if not block["fields"].get(field):
                errors.append(f"{where} has no `- {field}:` line")
        result = block["fields"].get("Result")
        if result and result not in spec["results"]:
            errors.append(f"{where}: Result must be one of {', '.join(spec['results'])}; found {result!r}")
        blocks.append(block)
    return blocks, errors


def check_stop(lines: list[str], contract: dict, conventions: dict) -> tuple[bool, list[str]]:
    errors: list[str] = []
    nonblank = [(i, l) for i, l in enumerate(lines) if l.strip()]
    if not nonblank:
        return False, ["the answer is empty"]
    first_index, first = nonblank[0]
    marker = stop_marker(first, conventions)
    for i, line in nonblank[1:]:
        if stop_marker(line, conventions) and not line.startswith("INSUFFICIENT_EVIDENCE: "):
            errors.append(f"line {i + 1}: a stop marker must be the first line of the answer, alone (D1)")
    if not marker:
        return False, errors
    if not contract.get("stop_allowed", True):
        errors.append("this skill's contract does not allow a stop; report gaps and continue")
    prefix = conventions["gap_record"]["first_line_prefix"]
    blocks, _ = gap_blocks(lines, conventions)
    if not blocks and stop_spec(first, conventions).get("gap_records") == "required":
        errors.append("a stop must be followed by at least one gap record (`GAP: <claim>` with Checked, Result, Would establish)")
    allowed = {f"- {f}:" for f in conventions["gap_record"]["fields"]} | {f"* {f}:" for f in conventions["gap_record"]["fields"]}
    for i, line in nonblank[1:]:
        stripped = line.strip()
        if common.RESULT_TOKEN_PATTERN.fullmatch(stripped) or stripped.startswith(prefix) or any(stripped.startswith(a) for a in allowed):
            continue
        errors.append(f"line {i + 1}: after a stop only gap records may follow; no conclusion or partial finding (D1)")
        break
    return True, errors


def misspelt_markers(text: str, conventions: dict) -> list[str]:
    """Marker-like spellings of the convention markers that are not exact, such as NOT_VERIFIED."""
    errors, seen = [], set()
    for marker in conventions["markers"]:
        token = marker["token"]
        words = re.split(r"[ _-]", token)
        fuzzy = re.compile(r"(?<![\w-])" + r"[ _-]?".join(re.escape(w) for w in words) + r"(?![\w-])", re.IGNORECASE)
        for match in fuzzy.finditer(text):
            found = match.group(0)
            # Prose such as "was not verified" is fine; a marker-like spelling that is not exact is not.
            if found != token and (found.isupper() or "_" in found or "-" in found) and found not in seen:
                seen.add(found)
                errors.append(f"`{found}` should be written exactly as `{token}`")
    return errors


def check_markers(text: str, conventions: dict) -> list[str]:
    errors = []
    # Quoted material (inline code, fenced code) is not the answer's own marker: a quoted log line may contain it.
    own = INLINE_CODE.sub(" ", FENCED_CODE.sub("\n", common.normalize_text(text)))
    for forbidden in conventions["forbidden_tokens"]:
        # Case-sensitive and whole words: the token is a marker, so prose such as "was not attempted" passes.
        if re.search(rf"(?<![A-Za-z_]){re.escape(forbidden['token'])}(?![A-Za-z_])", own):
            errors.append(f"`{forbidden['token']}` is not allowed: {forbidden['reason']} (a quotation of it belongs in "
                          "inline code or a code block)")
    return errors + misspelt_markers(own, conventions)


def check_confidence(lines: list[str], contract: dict, stopped: bool) -> list[str]:
    mode = contract.get("confidence", "optional")
    found = [(i, l) for i, l in enumerate(lines) if CONFIDENCE_LINE.match(l.strip())]
    errors = []
    if stopped:
        if found:
            errors.append("a stop gives no confidence score (D1, D2)")
        return errors
    if mode == "forbidden":
        # A score is the D2 line, or a Confidence line with its Basis line. Other text that starts with
        # `Confidence:` is not a score: in a corrected text it is the author's own sentence.
        scores = [i for i, line in found if CONFIDENCE_EXACT.match(line.strip()) or _next_is_basis(lines, i)]
        return [f"line {scores[0] + 1}: this skill gives no confidence score"] if scores else []
    if mode == "required" and not found:
        return ["the answer has no `Confidence: N/100 (evidence strength, not a probability)` line (D2)"]
    if len(found) > 1:
        errors.append(f"{len(found)} confidence lines; give one overall score (D2)")
    for i, line in found:
        match = CONFIDENCE_EXACT.match(line.strip())
        if not match:
            errors.append(f"line {i + 1}: write `Confidence: N/100 (evidence strength, not a probability)` (D2); found {line.strip()!r}")
            continue
        if int(match.group("n")) > 100:
            errors.append(f"line {i + 1}: the score must be between 0 and 100")
        rest = [l for l in lines[i + 1:] if l.strip() and not common.RESULT_TOKEN_PATTERN.fullmatch(l.strip())]
        if not rest or not rest[0].strip().startswith("Basis: "):
            errors.append(f"line {i + 1}: the next line must be `Basis: <what the score rests on>` (D2)")
        elif len(rest[0].strip()) < len("Basis: ") + 10:
            errors.append(f"line {i + 1}: the Basis line must say what the score rests on in at least 10 characters (D2)")
        elif len(rest) > 1:
            errors.append(f"line {i + 1}: the confidence score and its basis must end the answer")
    return errors


def _next_is_basis(lines: list[str], index: int) -> bool:
    rest = [l for l in lines[index + 1:] if l.strip()]
    return bool(rest) and rest[0].strip().startswith("Basis:")


def severity_text(text: str, checked_report: str | None = None) -> str:
    """The text whose P-tokens are severity ratings: without run and result tokens (paths), fenced code
    and inline code (quoted material), and the checked report a result receipt binds (validated by its
    own check, and it may quote code)."""
    text = common.normalize_text(text)
    if checked_report:
        text = text.replace(common.normalize_text(checked_report), "\n")
    return INLINE_CODE.sub(" ", FENCED_CODE.sub("\n", text))


def check_severity(text: str, contract: dict, conventions: dict, checked_report: str | None = None) -> list[str]:
    if not contract.get("severity"):
        return []
    scale = set(conventions["severity"]["scale"])
    found = {f"P{m.group(1)}" for m in SEVERITY_TOKEN.finditer(severity_text(text, checked_report))}
    bad = sorted(found - scale)
    return [f"severity {', '.join(bad)} is outside the scale {', '.join(sorted(scale))}"] if bad else []


def resolve(root: Path, name: str) -> Path | None:
    candidate = Path(name)
    path = candidate if candidate.is_absolute() else root / candidate
    try:
        path = path.resolve()
    except OSError:
        return None
    return path if path.is_file() else None


def inside(root: Path, name: str) -> bool:
    """Whether the reference names a place under `root` (a relative name that does not climb out of it,
    or an absolute path below it), whether or not a file is there."""
    candidate = Path(name)
    try:
        root = root.resolve()  # a root given through a symlink (macOS /var -> /private/var) is the same folder
        path = (candidate if candidate.is_absolute() else root / candidate).resolve()
    except OSError:
        return False
    return path == root or root in path.parents


def line_count(path: Path) -> int | None:
    """The number of lines of a UTF-8 text file; None when the file is not UTF-8 text (a DOCX, PDF or
    XLSX container, UTF-16, or any file with NUL bytes): its bytes have no lines a locator can name."""
    with open(path, "rb") as handle:
        data = handle.read()
    if b"\0" in data:
        return None
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)


def check_locators(text: str, roots: list[Path], strict: bool) -> tuple[list[str], list[str], list[Path]]:
    errors, warnings, files = [], [], []
    refs = []
    for match in PATH_LINE_REF.finditer(text):
        refs.append((match.group(0), match.group("path"), match.group("a"), match.group("b"), True))
    for match in ARTIFACT_REF.finditer(text):
        loc = LINE_RANGE.match(match.group("loc").strip())
        name = match.group("id").strip()
        refs.append((match.group(0), name, loc.group("a") if loc else None, loc.group("b") if loc else None,
                     bool(FILE_NAME.search(name))))
    for shown, name, first, last, file_like in refs:
        # Only a file under a root is read: an absolute path elsewhere, `../` out of the root or a symlink
        # that leads out of it is outside the evidence the check may read.
        path = next((p for p in (resolve(r, name) for r in roots if inside(r, name)) if p), None)
        if path is None and file_like and common.looks_like_host(name):
            continue  # a host and port such as `api.example.com:443`, not a file of the material
        if path is None:
            where = ", ".join(str(r) for r in roots)
            if first and file_like and any(inside(r, name) for r in roots):
                # A file named under the project that is not there: a fabricated or mistyped locator.
                errors.append(f"{shown}: no file {name!r} under {where}")
            else:
                message = f"{shown}: no file {name!r} under {where}; not mechanically checked"
                (errors if strict and first else warnings).append(message)
            continue
        files.append(path)
        if first is None:
            continue
        a, b = int(first), int(last or first)
        total = line_count(path)
        if total is None:
            warnings.append(f"{shown}: {name} is not a UTF-8 text file, so its lines cannot be counted; "
                            "the locator is not mechanically checked")
            continue
        if a < 1 or b < a or b > total:
            errors.append(f"{shown}: {name} has {total} lines; lines {a}-{b} do not exist")
    return errors, warnings, sorted(set(files))


def _mtime_ns(path: Path) -> int:
    try:
        return Path(path).stat().st_mtime_ns
    except OSError:
        return 0


def _run_receipt(path: Path) -> tuple[dict | None, str | None]:
    """A run receipt read from a path taken from the answer or the receipts folder (bounded, regular
    file only): (receipt, None), or (None, why it cannot be read)."""
    try:
        receipt = common.read_json(path, max_bytes=common.RECEIPT_MAX_BYTES)
    except (OSError, common.InvalidJSON) as exc:
        return None, f"could not be read: {exc}"
    return (receipt, None) if isinstance(receipt, dict) else (None, "is not a receipt")


def _facts(receipt: dict) -> dict:
    facts = receipt.get("facts")
    return facts if isinstance(facts, dict) else {}


def _order(path: Path, receipt: dict) -> tuple:
    return str(receipt.get("created", "")), _mtime_ns(path), str(path)


def shared_runs() -> list[tuple[Path, dict]]:
    """The readable run receipts of the shared receipts folder, where run_and_record.py keeps every run
    (also one written with --receipt-out). Used only to find a newer run of a cited command; a file
    that is not a readable receipt is left out, since it backs nothing."""
    folder = common.receipts_dir(create=False)
    found = []
    try:
        paths = sorted(folder.glob("run-*.json")) if folder.is_dir() else []
    except OSError:
        return []
    for path in paths:
        receipt, _ = _run_receipt(path)
        if receipt is not None:
            found.append((path, receipt))
    return found


def newer_run(path: Path, receipt: dict, command: str, pool: list[tuple[Path, dict]]) -> Path | None:
    """The newest run of `command` in the same folder as `receipt` that is newer than it, if any. The
    last Run: claim of a command in a folder states its current outcome there: a newer run of the same
    command must not be hidden by citing an older receipt. The same run kept in two places
    (--receipt-out and the shared folder) has one run id."""
    cwd, mine = _facts(receipt).get("cwd"), _order(path, receipt)
    newer = sorted((_order(p, r), p) for p, r in pool
                   if _facts(r).get("command_display") == command and _facts(r).get("cwd") == cwd
                   and not _same_run(r, receipt) and not _same(p, path) and _order(p, r) > mine)
    return newer[-1][1] if newer else None


def token_receipt(token: str | None, command: str, code: int, pool: list, last: bool,
                  scope: tuple[Path, float] | None) -> tuple[Path | None, list[str]]:
    """The receipt a claim names with its andy-run token, and its problems; (None, []) when the claim
    has no token. `scope` (the gate's session folder and maximum age) applies the rules the gate uses
    for receipts it finds itself: a run elsewhere, or an old run, does not back the answer."""
    if token is None:
        return None, []
    path = common.run_token_path(token)
    receipt, unreadable = _run_receipt(path)
    if receipt is None:
        return path, [f"the receipt this claim names {unreadable}"]
    facts = _facts(receipt)
    problems = run_problems(receipt, last, code)
    if facts.get("command_display") != command:
        problems.append(f"the receipt records `{facts.get('command_display')}`, not `{command}`")
    if facts.get("exit_code") != code:
        problems.append(f"the receipt records exit {facts.get('exit_code')}, the answer says exit {code}")
    if scope is not None:
        project, max_age = scope
        ran_in = facts.get("cwd")
        if not (isinstance(ran_in, str) and (Path(ran_in) == project or project in Path(ran_in).parents)):
            problems.append(f"the run was in {ran_in}, not in the session folder {project} or below it")
        if time.time() - _mtime_ns(path) / 1e9 > max_age:
            problems.append("the run is older than the receipts the gate accepts")
    if last:
        newer = newer_run(path, receipt, command, pool)
        if newer:
            problems.append(f"a newer run of this command exists ({newer}); cite its `Run:` line")
    return path, problems


def _same_run(a: dict, b: dict) -> bool:
    run = _facts(a).get("run_id")
    return isinstance(run, str) and run == _facts(b).get("run_id")


def _token_cwd(token: str | None) -> str | None:
    """The folder the run a claim's token names ran in, when it can be read; used to tell apart runs of
    one command in different folders."""
    if token is None:
        return None
    receipt, _ = _run_receipt(common.run_token_path(token))
    cwd = _facts(receipt).get("cwd") if receipt is not None else None
    return cwd if isinstance(cwd, str) else None


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def check_runs(lines: list[str], receipts: list[Path],
               scope: tuple[Path, float] | None = None) -> tuple[list[str], list[Path]]:
    errors, used = [], []
    loaded = []
    for path in receipts:
        receipt, unreadable = _run_receipt(Path(path))
        if receipt is None:
            errors.append(f"run receipt {path} {unreadable}")
        else:
            loaded.append((Path(path), receipt))
    claims = [(i, command, code, token) for i, text in run_lines(lines) for command, code, token in run_claims(text)]
    if not claims:
        return errors, used
    # Every run of a command, given or kept in the shared folder, counts when deciding whether a cited
    # run is the newest one: the CLI applies the same rule as the completion gate.
    pool = loaded + [(p, r) for p, r in shared_runs() if not any(_same(p, q) for q, _ in loaded)]
    keys = [(command, _token_cwd(token)) for _, command, _, token in claims]
    last_of = {key: n for n, key in enumerate(keys)}
    for n, (i, command, code, token) in enumerate(claims):
        last = last_of[keys[n]] == n
        named, problems = token_receipt(token, command, code, pool, last, scope)
        if named is not None:
            if problems:
                errors.append(f"line {i + 1}: run receipt {named}: " + "; ".join(problems))
            else:
                used.append(named)
            continue
        candidates = [(p, r) for p, r in loaded if _facts(r).get("command_display") == command]
        if not candidates:
            errors.append(f"line {i + 1}: no run receipt records `{command}`; run it with run_and_record.py (a command string does not show it ran)")
            continue
        # The same command is often run several times (fix and rerun). The answer's last claim of a
        # command states its current outcome, so only the newest run of it can back that claim: an older
        # passing run must not hide a newer failing one. An earlier claim of the same command (the
        # history of a fix) is backed by any current receipt of it that records the stated exit code.
        candidates.sort(key=lambda pr: _order(*pr))
        if last:
            candidates = candidates[-1:]
        checked = []
        for path, receipt in reversed(candidates):
            problems = run_problems(receipt, last, code)
            recorded = _facts(receipt).get("exit_code")
            if recorded != code:
                problems.append(f"the receipt records exit {recorded}, the answer says exit {code}")
            if last:
                newer = newer_run(path, receipt, command, pool)
                if newer:
                    problems.append(f"a newer run of this command exists ({newer}); cite its `Run:` line")
            checked.append((path, problems))
            if not problems:
                break
        path, problems = checked[-1] if not checked[-1][1] else checked[0]
        if problems:
            errors.append(f"line {i + 1}: run receipt {path}: " + "; ".join(problems))
        else:
            used.append(path)
    return errors, used


def run_lines(lines: list[str]) -> list[tuple[int, str]]:
    """The answer's lines as (index, text), where a `Run:` claim whose `-> exit <code>` is on a later line
    (a command with a line break in it) is joined with the lines up to that outcome. Without the join,
    such a claim would not be read as a claim at all, and so would never be checked. The join stops at a
    blank line or another `Run:` mark, and after MAX_RUN_LINES lines."""
    joined, i = [], 0
    while i < len(lines):
        end = i
        marks = list(RUN_MARK.finditer(lines[i]))
        if marks and not RUN_OUTCOME.search(lines[i], marks[-1].end()):
            for j in range(i + 1, min(len(lines), i + MAX_RUN_LINES)):
                if not lines[j].strip() or RUN_MARK.search(lines[j]):
                    break
                if RUN_OUTCOME.search(lines[j]):
                    end = j
                    break
        joined.append((i, "\n".join(lines[i:end + 1])))
        i = end + 1
    return joined


def run_claims(line: str) -> list[tuple[str, int, str | None]]:
    """Every run claim of a line, `Run: <command> -> exit <code>`, as (command, code, token): a table row
    or a sentence can hold several, and each needs its receipt. A claim may start anywhere in the line
    (a list item, a quote, a table cell, bold, a sentence). Its command is the text between the last
    `Run:` before its `-> exit <code>` and that arrow; a backtick pair around it is not part of it. Each
    `Run:` mark starts at most one claim, so `Run: a -> exit 1 -> exit 0` is one claim (exit 1). Its
    token is the run token (`<!-- andy-run: ... -->`) before the next claim's `Run:` mark.
    One pass over the marks and outcomes, so the time is linear in the line length."""
    marks = [(m.start(), m.end()) for m in RUN_MARK.finditer(line)]
    if not marks:
        return []
    found = []  # (command, code, mark start, outcome end)
    last, used = -1, -1
    for outcome in RUN_OUTCOME.finditer(line):
        while last + 1 < len(marks) and marks[last + 1][1] <= outcome.start():
            last += 1
        if last <= used:
            continue
        command = line[marks[last][1]:outcome.start()].strip()
        if command.startswith("`"):
            command = command[1:]
        if command.endswith("`"):
            command = command[:-1]
        command = command.strip()
        if command:
            found.append((command, int(outcome.group(1)), marks[last][0], outcome.end()))
            used = last
    claims = []
    for n, (command, code, start, _) in enumerate(found):
        stop = found[n + 1][2] if n + 1 < len(found) else len(line)
        token = common.RUN_TOKEN_PATTERN.search(line, 0 if n == 0 else start, stop)
        claims.append((command, code, token.group("receipt") if token else None))
    return claims


def parse_run_line(line: str) -> tuple[str, int] | None:
    """The command and exit code of the first run claim of a line, or None (see run_claims)."""
    claims = run_claims(line)
    return (claims[0][0], claims[0][1]) if claims else None


def run_problems(receipt: dict, last: bool, code: int) -> list[str]:
    """Why a run receipt cannot back a claim of exit `code`, apart from the command and the exit code.
    run_and_record.py marks a completed run with a non-zero exit as `fail`, but that run is evidence of
    its exit code: for a completed run only an input that changed while the command ran (or since)
    is a problem. A run that timed out or never started backs no exit code."""
    problems = common.verify_receipt(receipt, check="run_and_record")
    facts = _facts(receipt)
    if facts.get("outcome") == "completed":
        problems = [p for p in problems if not p.startswith("the check failed")]
        if facts.get("inputs_changed_during_run"):
            problems.append("an input changed while the command ran, so the run does not show the result on the recorded files")
    return _as_history(problems, last, code)


def _as_history(problems: list[str], last: bool, code: int) -> list[str]:
    """An earlier failing Run: claim of a command (the history of a fix) reports a run whose inputs were
    then edited: its input staleness is expected and not a problem. The last claim of the command states
    the current outcome, and a success must be current, so both keep every problem."""
    if last or code == 0:
        return problems
    return [p for p in problems if not p.startswith(common.STALE_INPUT)]


def check_result_receipt(text: str, contract: dict) -> tuple[list[str], list[Path], str | None]:
    """Errors, the receipt read, and the checked report the answer contains (None when there is none)."""
    check = contract.get("result_check")
    if not check:
        return [], [], None
    tokens = [m for m in common.RESULT_TOKEN_PATTERN.finditer(text) if m.group("check") == check]
    if not tokens:
        return [f"the answer has no result token of {check}: deliver the report its renderer produced, unchanged"], [], None
    path = Path(tokens[-1].group("receipt"))
    try:
        # The path comes from the answer text: read only a regular file of bounded size.
        receipt = common.read_json(path, max_bytes=common.RECEIPT_MAX_BYTES)
    except (OSError, common.InvalidJSON) as exc:
        return [f"result receipt {path} cannot be read, so the check did not run: {exc}"], [], None
    problems = common.verify_receipt(receipt, check=check)
    if problems:
        # A receipt that does not verify is not read further: its rendered path may name anything.
        return [f"result receipt {path}: {p}" for p in problems], [path], None
    rendered = [Path(e["path"]) for e in receipt["inputs"] if e.get("role") == "rendered"]
    report = None
    if not rendered:
        problems.append("the result receipt records no rendered report")
    else:
        try:
            report = common.read_bounded(rendered[0], common.REPORT_MAX_BYTES).decode("utf-8")
            if common.normalize_text(report) not in common.normalize_text(text):
                problems.append("the answer does not contain the checked report unchanged")
                report = None
        except (OSError, UnicodeDecodeError, common.InvalidJSON) as exc:
            problems.append(f"the rendered report cannot be read: {exc}")
    return [f"result receipt {path}: {p}" for p in problems], [path], report


def receipt_root(path: Path) -> Path | None:
    """The folder a verified result receipt's renderer resolved the evidence against (`facts.root`), or None.
    The answer's locators are relative to it, whichever folder the check itself runs from."""
    try:
        receipt = common.read_json(path, max_bytes=common.RECEIPT_MAX_BYTES)
    except (OSError, common.InvalidJSON):
        return None
    facts = receipt.get("facts") if isinstance(receipt, dict) else None
    root = facts.get("root") if isinstance(facts, dict) else None
    if not isinstance(root, str) or not Path(root).is_absolute() or not Path(root).is_dir():
        return None
    return Path(root)


def with_run_claims(text: str) -> str:
    """The answer followed by each run claim in its canonical form, `Run: <command> -> exit <code>`.
    run_claims owns what a claim is; the contract's require/forbid patterns are written against the
    canonical form, so they see a claim in a list item, quote, table cell or bold the same way."""
    canonical = [f"Run: {command} -> exit {code}" for _, line in run_lines(text.splitlines())
                 for command, code, _ in run_claims(line)]
    return text + "".join(f"\n{line}" for line in canonical) if canonical else text


def check_patterns(text: str, contract: dict, answer_lines: int | None = None) -> list[str]:
    """The contract's require and forbid rules. A forbid hit is named by its line, never by the matched
    text: the rule may exist to keep a secret out of the answer. Lines past `answer_lines` are the
    canonical run claims with_run_claims appended."""
    errors = []
    for rule in contract.get("require", []):
        if not re.search(rule["pattern"], text, re.MULTILINE):
            errors.append(rule["message"])
    for rule in contract.get("forbid", []):
        match = re.search(rule["pattern"], text, re.MULTILINE)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            where = "a `Run:` claim" if answer_lines is not None and line > answer_lines else f"line {line}"
            errors.append(f"{rule['message']} ({where})")
    return errors


def load_contract(contract_path: Path) -> dict:
    contract = common.read_json(contract_path)
    if not isinstance(contract, dict) or contract.get("format") != CONTRACT_FORMAT:
        raise common.InvalidJSON(f"{contract_path}: not an answer contract ({CONTRACT_FORMAT})")
    return contract


def run(contract_path: Path, answer_path: Path, roots: list[Path], run_receipts: list[Path]) -> dict:
    result = check_text(load_contract(contract_path), answer_path.read_text(encoding="utf-8"), roots, run_receipts)
    result["subject"] = str(answer_path)
    result["contract"]["sha256"] = common.sha256_file(contract_path)
    result["inputs"].update(answer=[answer_path], contract=[contract_path])
    return result


def bare_control_line(lines: list[str], conventions: dict) -> list[str]:
    """A first line that is only a stop or pause marker (`INSUFFICIENT_EVIDENCE`, `INSUFFICIENT_EVIDENCE:`,
    `NEEDS INPUT:`), without the missing evidence or the question it must state. It is neither a valid stop
    nor a valid pause, so it is never an answer. Only the first line is read: a marker named in the text
    of an answer is not a control line."""
    first = next(((i, l.strip()) for i, l in enumerate(lines) if l.strip()), None)
    if first is None:
        return []
    prefixes = [m["prefix"] for m in conventions["stop"]["markers"] if "prefix" in m] + [conventions["pause"]["prefix"]]
    for prefix in prefixes:
        token = prefix.strip().rstrip(":").strip()
        if first[1] in (token, token + ":"):
            what = "the question it asks" if prefix == conventions["pause"]["prefix"] else "the specific missing evidence"
            return [f"line {first[0] + 1}: `{first[1]}` alone is not a complete stop or pause; write "
                    f"`{prefix.strip()} <{what}>`, or give the result"]
    return []


def is_pause(lines: list[str], conventions: dict) -> bool:
    first = next((l for l in lines if l.strip()), "")
    prefix = conventions["pause"]["prefix"]
    return first.startswith(prefix) and bool(first[len(prefix):].strip())


def pause_errors(lines: list[str], text: str, contract: dict, conventions: dict) -> list[str]:
    """A pause asks before the result, so it must not carry a result: without this check a full
    answer behind the pause prefix would skip the result checks."""
    rule = conventions["pause"]
    errors = []
    filled = [l for l in lines if l.strip()]
    if len(filled) > rule.get("max_lines", 12):
        errors.append(f"a pause (`{rule['prefix'].strip()}`) asks one question and gives no result; it has "
                      f"{len(filled)} lines, at most {rule.get('max_lines', 12)} are allowed")
    parts = []
    if common.RESULT_TOKEN_PATTERN.search(text):
        parts.append("a result token")
    if any(CONFIDENCE_LINE.match(l.strip()) for l in lines):
        parts.append("a Confidence line")
    if any(parse_run_line(l) for _, l in run_lines(lines)):
        parts.append("a Run: line")
    if any(re.match(r"\s{0,3}#{1,6}\s", l) for l in lines):
        parts.append("a heading")
    if any(re.match(r"\s*\|.*\|\s*$", l) for l in lines):
        parts.append("a table row")
    if contract.get("severity") and re.search(r"\b(?:%s)\b" % "|".join(map(re.escape, conventions["severity"]["scale"])), text):
        parts.append("a severity token")
    if parts:
        errors.append(f"a pause (`{rule['prefix'].strip()}`) gives no result, but this one has " + ", ".join(parts)
                      + "; ask the question alone, or give the full result without the pause prefix")
    return errors


def check_text(contract: dict, text: str, roots: list[Path], run_receipts: list[Path],
               run_scope: tuple[Path, float] | None = None) -> dict:
    """The checks on an answer's text; used by run() and by the completion gate hook."""
    conventions = load_conventions()
    lines = text.splitlines()
    if contract.get("answer") == "text":
        # The answer is the user's own text, revised (humanizing-text): markers, stop lines, confidence
        # and locators in it belong to the author, so only the contract's require/forbid rules apply.
        # An empty revision is never the deliverable: with nothing to revise, the skill asks instead.
        errors = (["the answer is empty"] if not text.strip() else []) + check_patterns(text, contract)
        return {"check": CHECK, "subject": "", "result": "fail" if errors else "pass", "stopped": False,
                "paused": False, "errors": errors, "warnings": [],
                "contract": {"skill": contract.get("skill"), "sha256": None},
                "inputs": {"cited": [], "run-receipt": [], "result-receipt": [], "run-input": [], "result-input": []}}
    paused = is_pause(lines, conventions)
    pause_problems = pause_errors(lines, text, contract, conventions) if paused else []
    if paused:
        contract = {**contract, "confidence": "forbidden" if contract.get("confidence") == "forbidden" else "optional",
                    "result_check": None, "require": []}
    stopped, errors = check_stop(lines, contract, conventions)
    errors = bare_control_line(lines, conventions) + pause_problems + errors
    _, gap_errors = gap_blocks(lines, conventions)
    errors += gap_errors + check_markers(text, conventions) + check_confidence(lines, contract, stopped)
    if stopped and not common.RESULT_TOKEN_PATTERN.search(text):
        result_errors, result_receipts, report = [], [], None  # a stop has no report to check
    else:
        result_errors, result_receipts, report = check_result_receipt(text, contract)
    errors += check_severity(text, contract, conventions, report)
    if report is not None and result_receipts:
        # The checked report's locators are relative to its renderer's --root: check them there too, so the
        # completion gate, which knows only the session folder, reaches the skill's own result.
        rendered_root = receipt_root(result_receipts[-1])
        if rendered_root is not None and not any(_same(rendered_root, r) for r in roots):
            roots = [*roots, rendered_root]
    warnings: list[str] = []
    checked_files: list[Path] = []
    if roots and contract.get("locators", "verify") != "off":
        loc_errors, warnings, checked_files = check_locators(text, roots, contract.get("locators") == "strict")
        errors += loc_errors
    run_errors, used_receipts = check_runs(lines, run_receipts, run_scope)
    errors += run_errors + result_errors
    if not stopped:
        errors += check_patterns(with_run_claims(text), contract, len(text.split("\n")))
    return {
        "check": CHECK, "subject": "", "result": "fail" if errors else "pass",
        "stopped": stopped, "paused": paused, "errors": errors, "warnings": warnings,
        "contract": {"skill": contract.get("skill"), "sha256": None},
        "inputs": {"cited": checked_files,
                   "run-receipt": used_receipts, "result-receipt": result_receipts,
                   # The files those receipts recorded are inputs of this result too: a receipt of this
                   # check goes stale when one changes, and is never written over one.
                   "run-input": recorded_inputs(used_receipts), "result-input": recorded_inputs(result_receipts)},
    }


def recorded_inputs(receipts: list[Path]) -> list[Path]:
    """The existing files the given (already verified) receipts record as their inputs."""
    files: list[Path] = []
    for path in receipts:
        receipt, _ = _run_receipt(Path(path))
        for entry in (receipt or {}).get("inputs") or []:
            if isinstance(entry, dict) and isinstance(entry.get("path"), str) and Path(entry["path"]).is_file():
                files.append(Path(entry["path"]))
    return sorted(set(files))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--answer", type=Path, required=True)
    parser.add_argument("--root", type=Path, action="append", default=[], help="folder that cited paths are relative to")
    parser.add_argument("--run-receipt", type=Path, action="append", default=[])
    parser.add_argument("--receipt-out", type=Path, help="write a receipt of this check to FILE (nothing is written by default)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run(args.contract, args.answer, [r.resolve() for r in args.root], args.run_receipt)
    except (OSError, UnicodeDecodeError, common.InvalidJSON) as exc:
        common.report({"check": CHECK, "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, args.json)
        return common.EXIT_UNAVAILABLE
    inputs = result.pop("inputs")
    if args.receipt_out:
        receipt = common.make_receipt(check=CHECK, contract=result["contract"], inputs=inputs,
                                      passed=result["result"] == "pass", errors=result["errors"],
                                      warnings=result["warnings"], facts={"stopped": result["stopped"]})
        target = args.receipt_out
        common.write_receipt(target, receipt, protected=[args.answer, args.contract, *args.run_receipt])
        result["receipt"] = str(target)
    common.report(result, args.json)
    return common.EXIT_PASS if result["result"] == "pass" else common.EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
