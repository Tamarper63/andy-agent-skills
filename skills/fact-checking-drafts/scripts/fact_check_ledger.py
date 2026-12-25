#!/usr/bin/env python3
"""Fact-check ledger of the fact-checking-drafts skill: create it, check it, export its questions, render it.

Standard library only; Python 3.9 or later. Uses andy_common.py from the same folder.

Usage:
    python3 fact_check_ledger.py init --draft FILE --output LEDGER --boundary {artifacts,authoritative,web}
                                      --mode {general,academic} [--request-type {per-claim,overall-verdict}]
                                      [--corrections]
    python3 fact_check_ledger.py questions --ledger LEDGER --output QUESTIONS.md [--root DIR]
    python3 fact_check_ledger.py check --ledger LEDGER [--root DIR] [--json]
    python3 fact_check_ledger.py render --ledger LEDGER --output REPORT.md [--root DIR] [--labels LABELS.json]
                                        [--receipt-out FILE] [--json]

The agent fills the ledger: one entry per atomic claim of the draft, with its verification question,
the independent answer, a status, the evidence and, when the claim is not settled, a gap record.
`check` refuses a ledger whose form or evidence does not hold up mechanically: unknown statuses,
missing evidence, quotes that are not in the cited file or outside the cited lines or pages, web
evidence under the artifacts boundary, incomplete or NOT ATTEMPTED gap records, corrections nobody
asked for, a Disputed claim with one source, or a draft that changed since `init`.
`render` runs the same check, refuses on failure, computes the overall result from the core claims,
writes the report, a receipt that records the ledger, the draft, the report and every evidence file,
and puts the result token in the report so check_answer.py can confirm the report is unchanged.

A pass shows that each quote occurs where the ledger says. It does not show that the quote supports the
claim, that the source is authoritative, or that every claim of the draft was extracted: that judgment
stays with the agent and the reader.

Relative evidence and snapshot paths are resolved against --root (default: the current directory).
Exit status: 0 pass, 1 fail, 2 usage, 3 an input could not be read.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

CHECK = "fact_check_ledger"
LEDGER_FORMAT = "andy-agent-skills/fact-check-ledger"
LEDGER_FORMAT_VERSION = 1
BOUNDARIES = ("artifacts", "authoritative", "web")
MODES = ("general", "academic")
REQUEST_TYPES = ("per-claim", "overall-verdict")
STATUSES = ("Supported", "Incorrect", "Incomplete", "Disputed", "Unclear", "Not verified")
NEEDS_EVIDENCE = {"Supported", "Incorrect", "Incomplete", "Disputed"}
NEEDS_GAP = {"Incomplete", "Disputed", "Unclear", "Not verified"}
NOT_ESTABLISHED = {"Unclear", "Not verified"}
GAP_RESULTS = ("UNAVAILABLE", "NOT FOUND")
MAX_QUOTE_WORDS = 25
LEDGER_KEYS = {"format", "format_version", "draft", "boundary", "mode", "request_type",
               "corrections_requested", "claims", "confidence", "limits"}
CLAIM_KEYS = {"id", "text", "location_in_draft", "core", "question", "answer", "status", "evidence", "gap",
              "correction"}
OPTIONAL_CLAIM_KEYS = {"confidence"}
EVIDENCE_KEYS = {"source", "locator", "quote"}
OPTIONAL_EVIDENCE_KEYS = {"snapshot"}
GAP_KEYS = {"checked", "result", "would_establish"}
# Verification questions that only ask for agreement with the draft (Chain-of-Verification guide).
SELF_CONFIRMING = ("is this answer correct", "does this sound right", "can you verify the whole response",
                   "is the draft good enough", "is the draft correct", "is this correct")
URL = re.compile(r"^https?://\S+$", re.IGNORECASE)
# A source written as a file: it starts with /, ./, ../ or ~, or has no space or colon and ends in a file name with
# an extension that has a letter (`docs/spec.md`, `notes.txt`). A DOI (`10.1145/3290605.3300857`), a standard id
# (`ISO/IEC 27001:2022`) or a document name (`RFC 9110`) is a citation, not a file.
EXTENSION = r"\.(?=[A-Za-z0-9]{0,7}[A-Za-z])[A-Za-z0-9]{1,8}"
LOOKS_LIKE_PATH = re.compile(rf"^(?:\.{{1,2}}/|~|/)|^[^\s:]*[^\s:/]{EXTENSION}$")
LINES = re.compile(r"^(?:§\s*)?(?:lines?\s*|L)?(?P<a>\d+)(?:\s*[-–]\s*L?(?P<b>\d+))?(?P<rest>\s.*)?$", re.IGNORECASE)
PAGES = re.compile(r"^(?:§\s*)?(?:pp?\.|pages?)\s*(?P<a>\d+)(?:\s*[-–]\s*(?P<b>\d+))?(?P<rest>\s.*)?$", re.IGNORECASE)

LABELS = {
    "title": "Fact-check report",
    "summary": "Summary",
    "draft": "Draft",
    "boundary": "Evidence boundary",
    "mode": "Mode",
    "request": "Request",
    "claims_checked": "Claims checked",
    "core_claims": "core",
    "overall_result": "Overall result",
    "claims": "Claims",
    "col_id": "ID",
    "col_claim": "Claim",
    "col_core": "Core",
    "col_status": "Status",
    "col_evidence": "Evidence",
    "col_note": "Note",
    "core": "core",
    "secondary": "secondary",
    "corrections": "Proposed corrections",
    "gaps": "Gaps",
    "limits": "Limits",
    "none": "None",
    "no_evidence": "No evidence cited.",
    "per_claim_confidence": "Key claim scores",
    "stop_line": "overall verdict on the draft cannot be established",
    "result_supported": "every core claim is Supported",
    "result_incorrect": "at least one core claim is Incorrect",
    "result_qualified": "no core claim is Incorrect, but at least one is Incomplete or Disputed",
    "result_not_established": "not established: at least one core claim is Not verified or Unclear",
    "unchecked_quote": "quote not mechanically verified (no local copy or snapshot)",
    "snapshot_quote": "quote checked against the snapshot {snapshot}, not the live source",
}
# The four section names of the evidence-gated academic mode are contract tokens and stay as written.
ACADEMIC_SECTIONS = ("1) VERIFIED", "2) NOT VERIFIED", "3) CONFIDENCE", "4) NEXT STEPS")


# ---------------------------------------------------------------- text helpers

def norm(text: str) -> str:
    """Quote comparison: Unicode NFC, whitespace runs collapsed, ends trimmed. Case and punctuation kept."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def cell(text: str) -> str:
    return one_line(text).replace("|", "\\|")


def read_text(path: Path) -> str | None:
    """UTF-8 text of a file, or None when it is not UTF-8 text."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


def parse_locator(locator: str) -> tuple[str, int, int, str] | None:
    """(kind, first, last, rest) for a line or page locator at the start of `locator`; None otherwise."""
    text = locator.strip()
    for kind, pattern in (("pages", PAGES), ("lines", LINES)):
        match = pattern.match(text)
        if match:
            a = int(match.group("a"))
            return kind, a, int(match.group("b") or a), (match.group("rest") or "").strip()
    return None


def segment(text: str, kind: str, first: int, last: int) -> tuple[str | None, int]:
    """The text of lines or pages first..last, and the number of lines or pages; None when out of range."""
    parts = text.split("\f") if kind == "pages" else text.split("\n")
    if kind == "lines" and text.endswith("\n"):
        parts = parts[:-1]
    if first < 1 or last < first or last > len(parts):
        return None, len(parts)
    return "\n".join(parts[first - 1:last]), len(parts)


# ---------------------------------------------------------------- ledger check

class Context:
    def __init__(self, ledger_path: Path, root: Path):
        self.ledger_path = ledger_path
        self.root = root
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.evidence_files: set[Path] = set()
        self.notes: dict[tuple[str, int], str] = {}  # (claim id, evidence index) -> limit note key
        self.draft: Path | None = None  # the draft file bound in the ledger
        self.draft_sha256: str | None = None

    def resolve(self, name: str) -> Path:
        path = Path(name).expanduser()
        return (path if path.is_absolute() else self.root / path).resolve()


def check_keys(where: str, value: object, required: set[str], optional: set[str], ctx: Context) -> bool:
    if not isinstance(value, dict):
        ctx.errors.append(f"{where} must be an object")
        return False
    missing = sorted(required - set(value))
    unknown = sorted(set(value) - required - optional)
    if missing:
        ctx.errors.append(f"{where} lacks {', '.join(missing)}")
    if unknown:
        ctx.errors.append(f"{where} has unknown field(s) {', '.join(unknown)}")
    return not missing


def text_field(where: str, value: object, ctx: Context) -> str:
    if not isinstance(value, str) or not value.strip():
        ctx.errors.append(f"{where} must be a non-empty string")
        return ""
    return value


def check_quote_in(text: str, quote: str, locator: str, where: str, label: str, ctx: Context,
                   apply_lines: bool = True) -> None:
    parsed = parse_locator(locator)
    if parsed and (parsed[0] == "pages" or apply_lines):
        kind, first, last, _ = parsed
        if kind == "pages" and "\f" not in text and first == last == 1:
            part, total = text, 1
        else:
            part, total = segment(text, kind, first, last)
        if part is None:
            ctx.errors.append(f"{where}: {label} has {total} {kind}; the locator {locator!r} points outside it")
            return
        if norm(quote) not in norm(part):
            ctx.errors.append(f"{where}: the quote does not occur in {label} at {locator!r}"
                              + (" (it occurs elsewhere in the file)" if norm(quote) in norm(text) else ""))
        return
    if norm(quote) not in norm(text):
        ctx.errors.append(f"{where}: the quote does not occur in {label}")


def is_draft(path: Path, label: str, where: str, ctx: Context) -> bool:
    """Refuse the draft as its own evidence under any name (relative, `..`, absolute, symlink, hard link).
    A separate file with the draft's bytes is only warned about: it may be an independent copy."""
    if ctx.draft is None:
        return False
    if common.same_file(path, ctx.draft):
        ctx.errors.append(f"{where}: {label} is the draft itself; the draft is never evidence for its own claims")
        return True
    if ctx.draft_sha256 and path.is_file() and common.sha256_file(path) == ctx.draft_sha256:
        ctx.warnings.append(f"{where}: {label} has the same bytes as the draft; cite it only if it is an "
                            "independent source, not a copy of the draft")
    return False


def check_evidence(claim_id: str, index: int, item: object, boundary: str, ctx: Context) -> str | None:
    """Check one evidence entry; returns the normalized source identity, or None when unusable."""
    where = f"claim {claim_id} evidence {index + 1}"
    if not check_keys(where, item, EVIDENCE_KEYS, OPTIONAL_EVIDENCE_KEYS, ctx):
        return None
    source = text_field(f"{where} source", item["source"], ctx)
    locator = text_field(f"{where} locator", item["locator"], ctx)
    quote = text_field(f"{where} quote", item["quote"], ctx)
    snapshot = item.get("snapshot")
    if snapshot is not None:
        snapshot = text_field(f"{where} snapshot", snapshot, ctx)
    if not (source and locator and quote):
        return source or None
    if len(quote.split()) > MAX_QUOTE_WORDS:
        ctx.errors.append(f"{where}: the quote has {len(quote.split())} words; quote at most {MAX_QUOTE_WORDS}")
    snapshot_text = None
    if snapshot:
        snapshot_path = ctx.resolve(snapshot)
        snapshot_text = read_text(snapshot_path) if snapshot_path.is_file() else None
        if is_draft(snapshot_path, f"snapshot {snapshot}", where, ctx):
            snapshot_text = None
        elif not snapshot_path.is_file():
            ctx.errors.append(f"{where}: snapshot {snapshot} does not exist")
        elif snapshot_text is None:
            ctx.errors.append(f"{where}: snapshot {snapshot} is not UTF-8 text")
        else:
            ctx.evidence_files.add(snapshot_path)
    if URL.match(source.strip()):
        if boundary == "artifacts":
            ctx.errors.append(f"{where}: web source {source} is outside the artifacts boundary; use only supplied material")
            return source.strip()
        if snapshot_text is not None:
            check_quote_in(snapshot_text, quote, locator, where, f"snapshot {snapshot}", ctx, apply_lines=False)
            ctx.notes[(claim_id, index)] = "snapshot_quote"
        elif not snapshot:
            ctx.warnings.append(f"{where}: no snapshot of {source}; the quote is not mechanically verified")
            ctx.notes[(claim_id, index)] = "unchecked_quote"
        return source.strip()
    path = ctx.resolve(source)
    if path.is_file():
        if is_draft(path, source, where, ctx):
            return None
        if boundary == "artifacts" and not path.is_relative_to(ctx.root.resolve()):
            ctx.errors.append(f"{where}: evidence file {source} is outside --root {ctx.root}; under the artifacts "
                              "boundary every source is a supplied file under --root")
            return None
        ctx.evidence_files.add(path)
        text = read_text(path)
        if text is not None:
            check_quote_in(text, quote, locator, where, source, ctx)
        elif snapshot_text is not None:
            check_quote_in(snapshot_text, quote, locator, where, f"snapshot {snapshot} of {source}", ctx, apply_lines=False)
            ctx.notes[(claim_id, index)] = "snapshot_quote"
        elif not snapshot:
            ctx.errors.append(f"{where}: {source} is not UTF-8 text; save its text (for example the extracted pages, "
                              "separated by form feeds) to a file and name it as `snapshot`")
        return file_identity(path)
    if boundary == "artifacts" or LOOKS_LIKE_PATH.match(source.strip()):
        ctx.errors.append(f"{where}: evidence file {source} does not exist under {ctx.root}"
                          + ("; under the artifacts boundary every source is a supplied file" if boundary == "artifacts" else ""))
        return None
    # A citation without a local copy, such as a standard clause or a DOI.
    if snapshot_text is not None:
        check_quote_in(snapshot_text, quote, locator, where, f"snapshot {snapshot}", ctx, apply_lines=False)
        ctx.notes[(claim_id, index)] = "snapshot_quote"
    elif not snapshot:
        ctx.warnings.append(f"{where}: {source} has no local copy or snapshot; the quote is not mechanically verified")
        ctx.notes[(claim_id, index)] = "unchecked_quote"
    return norm(source).lower()


def file_identity(path: Path) -> str:
    """One identity per file on disk: two names of the same file (a hard link, a symlink, `..`) are one
    source. Separate files stay separate sources; that does not make them independent reports."""
    try:
        info = path.stat()
    except OSError:
        return str(path)
    return f"file:{info.st_dev}:{info.st_ino}"


def named_files(ledger: object, root: Path) -> list[Path]:
    """Every existing local file the ledger names as a source or a snapshot, complete entry or not: the
    files a writer must never replace, whatever the check thinks of the entry."""
    found = []
    claims = ledger.get("claims") if isinstance(ledger, dict) else None
    for claim in claims if isinstance(claims, list) else []:
        evidence = claim.get("evidence") if isinstance(claim, dict) else None
        for item in evidence if isinstance(evidence, list) else []:
            for key in ("source", "snapshot"):
                value = item.get(key) if isinstance(item, dict) else None
                if isinstance(value, str) and value.strip() and not URL.match(value.strip()):
                    path = Path(value.strip()).expanduser()
                    path = (path if path.is_absolute() else root / path).resolve()
                    if path.is_file():
                        found.append(path)
    return sorted(set(found))


def check_gap(claim_id: str, gap: object, ctx: Context) -> None:
    where = f"claim {claim_id} gap"
    if not check_keys(where, gap, GAP_KEYS, set(), ctx):
        return
    text_field(f"{where} checked", gap["checked"], ctx)
    text_field(f"{where} would_establish", gap["would_establish"], ctx)
    result = gap["result"]
    if isinstance(result, str) and norm(result).upper() == "NOT ATTEMPTED":
        ctx.errors.append(f"{where}: NOT ATTEMPTED is refused (D1); check every permitted, reachable source, "
                          "then record UNAVAILABLE or NOT FOUND")
    elif result not in GAP_RESULTS:
        ctx.errors.append(f"{where}: result must be UNAVAILABLE or NOT FOUND; found {result!r}")


def check_claim(claim: object, ledger: dict, draft_lines: list[str] | None, seen: set[str], ctx: Context) -> None:
    raw_id = claim.get("id") if isinstance(claim, dict) else None
    where = f"claim {raw_id}" if isinstance(raw_id, str) and raw_id.strip() else "a claim"
    if not check_keys(where, claim, CLAIM_KEYS, OPTIONAL_CLAIM_KEYS, ctx):
        return
    claim_id = text_field(f"{where} id", claim["id"], ctx) or "?"
    if claim_id in seen:
        ctx.errors.append(f"claim id {claim_id} is used twice")
    seen.add(claim_id)
    text = text_field(f"claim {claim_id} text", claim["text"], ctx)
    location = text_field(f"claim {claim_id} location_in_draft", claim["location_in_draft"], ctx)
    question = text_field(f"claim {claim_id} question", claim["question"], ctx)
    text_field(f"claim {claim_id} answer", claim["answer"], ctx)
    if not isinstance(claim["core"], bool):
        ctx.errors.append(f"claim {claim_id} core must be true or false")
    status = claim["status"]
    if status not in STATUSES:
        ctx.errors.append(f"claim {claim_id} status must be one of {', '.join(STATUSES)}; found {status!r}")
    if question:
        bare = norm(question).rstrip("?").strip().lower()
        if any(bare.startswith(phrase) for phrase in SELF_CONFIRMING):
            ctx.errors.append(f"claim {claim_id}: the question only asks for agreement with the draft; ask what the evidence says")
        elif text and bare == norm(text).rstrip(".").strip().lower():
            ctx.errors.append(f"claim {claim_id}: the question repeats the claim; ask a narrow question the evidence can answer")
    if location and draft_lines is not None:
        parsed = parse_locator(location)
        if parsed and parsed[0] == "lines" and (parsed[1] < 1 or parsed[2] < parsed[1] or parsed[2] > len(draft_lines)):
            ctx.errors.append(f"claim {claim_id}: the draft has {len(draft_lines)} lines; location {location!r} is outside it")
    evidence = claim["evidence"]
    sources: list[str] = []
    if not isinstance(evidence, list):
        ctx.errors.append(f"claim {claim_id} evidence must be a list")
        evidence = []
    for index, item in enumerate(evidence):
        identity = check_evidence(claim_id, index, item, ledger.get("boundary"), ctx)
        if identity:
            sources.append(identity)
    if status in NEEDS_EVIDENCE and not evidence:
        ctx.errors.append(f"claim {claim_id} is {status} but cites no evidence")
    if status == "Disputed" and len(set(sources)) < 2:
        ctx.errors.append(f"claim {claim_id} is Disputed but cites fewer than two different sources; cite both sides")
    gap = claim["gap"]
    if status in NEEDS_GAP:
        if gap is None:
            ctx.errors.append(f"claim {claim_id} is {status} but has no gap record (checked, result, would_establish)")
        else:
            check_gap(claim_id, gap, ctx)
    elif gap is not None:
        ctx.errors.append(f"claim {claim_id} is {status}; a gap record belongs only to a claim that is not settled")
    correction = claim["correction"]
    if correction is not None:
        if not ledger.get("corrections_requested"):
            ctx.errors.append(f"claim {claim_id} has a correction, but no corrections were requested; report findings only")
        elif status == "Supported":
            ctx.errors.append(f"claim {claim_id} is Supported; it needs no correction")
        else:
            text_field(f"claim {claim_id} correction", correction, ctx)
    elif ledger.get("corrections_requested") and status == "Incorrect":
        ctx.errors.append(f"claim {claim_id} is Incorrect and corrections were requested; propose a replacement or removal")
    score = claim.get("confidence")
    if score is not None:
        if status != "Supported":
            ctx.errors.append(f"claim {claim_id}: a per-claim confidence belongs only to a Supported claim")
        elif not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
            ctx.errors.append(f"claim {claim_id}: confidence must be an integer from 0 to 100")
    elif ledger.get("mode") == "academic" and status == "Supported" and claim["core"] is True:
        ctx.errors.append(f"claim {claim_id}: academic mode needs a confidence score for each core Supported claim")


def overall_result(claims: list[dict]) -> str:
    core = [c.get("status") for c in claims if c.get("core") is True]
    if any(s == "Incorrect" for s in core):
        return "incorrect"
    if any(s in NOT_ESTABLISHED for s in core):
        return "not_established"
    if all(s == "Supported" for s in core):
        return "supported"
    return "qualified"


def validate(ledger_path: Path, root: Path) -> tuple[dict | None, Context]:
    ctx = Context(ledger_path, root)
    try:
        ledger = common.read_json(ledger_path)
    except (OSError, common.InvalidJSON) as exc:
        raise common.InvalidJSON(f"the ledger cannot be read: {exc}") from None
    if not check_keys("the ledger", ledger, LEDGER_KEYS, set(), ctx):
        return None, ctx
    if ledger["format"] != LEDGER_FORMAT or ledger["format_version"] != LEDGER_FORMAT_VERSION:
        ctx.errors.append(f"not a {LEDGER_FORMAT} version {LEDGER_FORMAT_VERSION} ledger")
        return None, ctx
    for key, allowed in (("boundary", BOUNDARIES), ("mode", MODES), ("request_type", REQUEST_TYPES)):
        if ledger[key] not in allowed:
            ctx.errors.append(f"{key} must be one of {', '.join(allowed)}; found {ledger[key]!r}")
    if ledger["mode"] == "academic" and ledger["boundary"] == "web":
        ctx.errors.append("academic mode uses the authoritative or artifacts boundary")
    if not isinstance(ledger["corrections_requested"], bool):
        ctx.errors.append("corrections_requested must be true or false")
    draft_lines = None
    draft = ledger["draft"]
    if check_keys("draft", draft, {"path", "sha256"}, set(), ctx):
        draft_path = Path(str(draft["path"]))
        ctx.draft = draft_path
        ctx.draft_sha256 = draft["sha256"] if isinstance(draft["sha256"], str) else None
        if not draft_path.is_file():
            ctx.errors.append(f"stale: the draft {draft_path} no longer exists")
        elif common.sha256_file(draft_path) != draft["sha256"]:
            ctx.errors.append(f"stale: the draft {draft_path} changed after init; start a new ledger for the new text")
        else:
            text = read_text(draft_path)
            if text is not None:
                draft_lines = text.split("\n")
                if text.endswith("\n"):
                    draft_lines = draft_lines[:-1]
    claims = ledger["claims"]
    if not isinstance(claims, list) or not claims:
        ctx.errors.append("the ledger has no claims; extract the draft's checkable claims first")
        claims = []
    seen: set[str] = set()
    for claim in claims:
        check_claim(claim, ledger, draft_lines, seen, ctx)
    if claims and not any(isinstance(c, dict) and c.get("core") is True for c in claims):
        ctx.errors.append("no claim is marked core; mark the claims the draft's main point depends on")
    confidence = ledger["confidence"]
    if confidence is not None:
        if check_keys("confidence", confidence, {"score", "basis"}, set(), ctx):
            score = confidence["score"]
            if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
                ctx.errors.append("confidence score must be an integer from 0 to 100")
            basis = text_field("confidence basis", confidence["basis"], ctx)
            if basis and len(one_line(basis)) < 10:
                ctx.errors.append("confidence basis must say what the score rests on")
    elif ledger["mode"] == "academic":
        ctx.errors.append("academic mode needs an overall confidence {score, basis}")
    limits = ledger["limits"]
    if not isinstance(limits, list) or not all(isinstance(x, str) and x.strip() for x in limits):
        ctx.errors.append("limits must be a list of non-empty strings")
    return ledger, ctx


# ---------------------------------------------------------------- rendering

def load_labels(path: Path | None) -> dict:
    labels = dict(LABELS)
    if path is None:
        return labels
    data = common.read_json(path)
    if not isinstance(data, dict):
        raise common.InvalidJSON(f"{path}: labels must be a JSON object")
    unknown = sorted(set(data) - set(LABELS))
    if unknown:
        raise common.InvalidJSON(f"{path}: unknown label(s) {', '.join(unknown)}; known: {', '.join(LABELS)}")
    for key, value in data.items():
        if not isinstance(value, str) or not value.strip() or "\n" in value:
            raise common.InvalidJSON(f"{path}: label {key} must be a one-line string")
        if key in ("unchecked_quote", "snapshot_quote") and ("{snapshot}" in LABELS[key]) != ("{snapshot}" in value):
            raise common.InvalidJSON(f"{path}: label {key} must keep the {{snapshot}} placeholder as the default does")
        labels[key] = value.strip()
    return labels


def shown_path(path: Path, root: Path) -> str:
    path = path.resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def reference(name: str, locator: str, root: Path, resolve) -> str:
    """`[file §L10-L12]` for local files (check_answer verifies the lines), else `source, locator`."""
    if URL.match(name.strip()):
        return f"<{name.strip()}> §{one_line(locator)}"
    path = resolve(name)
    if not path.is_file():
        return f"{one_line(name)}, {one_line(locator)}"
    parsed = parse_locator(locator)
    shown = shown_path(path, root)
    if parsed and parsed[0] == "lines":
        _, a, b, rest = parsed
        span = f"L{a}" if a == b else f"L{a}-L{b}"
        return f"[{shown} §{span}]" + (f" ({one_line(rest)})" if rest else "")
    return f"[{shown} §{one_line(locator)}]"


def draft_reference(ledger: dict, location: str, root: Path) -> str:
    draft = Path(ledger["draft"]["path"])
    parsed = parse_locator(location)
    shown = shown_path(draft, root)
    if parsed and parsed[0] == "lines":
        _, a, b, rest = parsed
        span = f"L{a}" if a == b else f"L{a}-L{b}"
        return f"[{shown} §{span}]" + (f" ({one_line(rest)})" if rest else "")
    return f"[{shown} §{one_line(location)}]"


def evidence_text(claim: dict, ctx: Context, labels: dict, root: Path) -> str:
    parts = []
    for index, item in enumerate(claim["evidence"]):
        text = f"{reference(item['source'], item['locator'], root, ctx.resolve)}: \"{one_line(item['quote'])}\""
        note = ctx.notes.get((claim["id"], index))
        if note:
            text += f" ({labels[note].format(snapshot=one_line(item.get('snapshot') or ''))})"
        parts.append(text)
    return "; ".join(parts)


def gap_record(claim: dict) -> list[str]:
    gap = claim["gap"]
    return [f"GAP: {claim['id']}: {one_line(claim['text'])}",
            f"- Checked: {one_line(gap['checked'])}",
            f"- Result: {gap['result']}",
            f"- Would establish: {one_line(gap['would_establish'])}",
            ""]


def mechanical_limits(ledger: dict, ctx: Context, labels: dict) -> list[str]:
    lines = [f"- {one_line(x)}" for x in ledger["limits"]]
    for (claim_id, index), key in sorted(ctx.notes.items()):
        if key == "unchecked_quote":
            lines.append(f"- {claim_id}, evidence {index + 1}: {labels['unchecked_quote']}")
    return lines or [f"- {labels['none']}"]


def render_stop(ledger: dict, labels: dict) -> list[str]:
    lines = [f"INSUFFICIENT_EVIDENCE: {labels['stop_line']}", ""]
    for claim in ledger["claims"]:
        if claim["core"] is True and claim["status"] in NOT_ESTABLISHED:
            lines += gap_record(claim)
    return lines


def summary_lines(ledger: dict, result: str, labels: dict, root: Path) -> list[str]:
    claims = ledger["claims"]
    counts = ", ".join(f"{s} {sum(1 for c in claims if c['status'] == s)}" for s in STATUSES
                       if any(c["status"] == s for c in claims))
    core = sum(1 for c in claims if c["core"] is True)
    draft = Path(ledger["draft"]["path"])
    return [f"## {labels['summary']}", "",
            f"- {labels['draft']}: `{shown_path(draft, root)}` (sha256 {ledger['draft']['sha256'][:12]})",
            f"- {labels['boundary']}: {ledger['boundary']}",
            f"- {labels['mode']}: {ledger['mode']}",
            f"- {labels['request']}: {ledger['request_type']}",
            f"- {labels['claims_checked']}: {len(claims)} ({labels['core_claims']} {core}); {counts}",
            f"- {labels['overall_result']}: {labels['result_' + result]}", ""]


def corrections_lines(ledger: dict, labels: dict) -> list[str]:
    if not ledger["corrections_requested"]:
        return []
    items = [f"- {c['id']}: {one_line(c['correction'])}" for c in ledger["claims"] if c["correction"] is not None]
    return [f"## {labels['corrections']}", ""] + (items or [f"- {labels['none']}"]) + [""]


def render_general(ledger: dict, result: str, ctx: Context, labels: dict, root: Path) -> list[str]:
    lines = [f"# {labels['title']}", ""] + summary_lines(ledger, result, labels, root)
    lines += [f"## {labels['claims']}", "",
              f"| {labels['col_id']} | {labels['col_claim']} | {labels['col_core']} | {labels['col_status']} "
              f"| {labels['col_evidence']} | {labels['col_note']} |",
              "| --- | --- | --- | --- | --- | --- |"]
    for claim in ledger["claims"]:
        claim_text = f"{one_line(claim['text'])} ({draft_reference(ledger, claim['location_in_draft'], root)})"
        note = one_line(claim["answer"])
        if claim["status"] == "Disputed":
            note = f"DISPUTED: {note}"
        lines.append(f"| {claim['id']} | {cell(claim_text)} | {labels['core'] if claim['core'] else labels['secondary']} "
                     f"| {claim['status']} | {cell(evidence_text(claim, ctx, labels, root)) or '-'} | {cell(note)} |")
    lines.append("")
    lines += corrections_lines(ledger, labels)
    gaps = [c for c in ledger["claims"] if c["gap"] is not None]
    lines += [f"## {labels['gaps']}", ""]
    if gaps:
        for claim in gaps:
            lines += gap_record(claim)
    else:
        lines += [f"- {labels['none']}", ""]
    lines += [f"## {labels['limits']}", ""] + mechanical_limits(ledger, ctx, labels) + [""]
    return lines


def render_academic(ledger: dict, result: str, ctx: Context, labels: dict, root: Path) -> list[str]:
    lines = [f"# {labels['title']}", ""] + summary_lines(ledger, result, labels, root)
    settled = [c for c in ledger["claims"] if c["status"] in NEEDS_EVIDENCE]
    lines += [f"## {ACADEMIC_SECTIONS[0]}", ""]
    for claim in settled:
        note = f"DISPUTED: {one_line(claim['answer'])}" if claim["status"] == "Disputed" else one_line(claim["answer"])
        lines.append(f"- {claim['id']} ({labels['core'] if claim['core'] else labels['secondary']}, {claim['status']}): "
                     f"{one_line(claim['text'])} ({draft_reference(ledger, claim['location_in_draft'], root)}). "
                     f"{note} {evidence_text(claim, ctx, labels, root)}")
    lines += ([f"- {labels['none']}"] if not settled else []) + ["", f"## {ACADEMIC_SECTIONS[1]}", ""]
    gaps = [c for c in ledger["claims"] if c["gap"] is not None]
    for claim in gaps:
        if claim["status"] in NOT_ESTABLISHED:
            # Listed nowhere else: its status, answer and any evidence it has, then its gap record.
            lines.append(f"- {claim['id']} ({labels['core'] if claim['core'] else labels['secondary']}, {claim['status']}): "
                         f"{one_line(claim['text'])} ({draft_reference(ledger, claim['location_in_draft'], root)}). "
                         f"{one_line(claim['answer'])} {evidence_text(claim, ctx, labels, root) or labels['no_evidence']}")
        lines += gap_record(claim)
    if not gaps:
        lines += [f"- {labels['none']}", ""]
    lines += [f"## {ACADEMIC_SECTIONS[2]}", "", f"{labels['per_claim_confidence']}:"]
    scored = [c for c in ledger["claims"] if c.get("confidence") is not None]
    lines += [f"- {c['id']}: {c['confidence']}/100" for c in scored] or [f"- {labels['none']}"]
    lines += ["", f"## {ACADEMIC_SECTIONS[3]}", ""]
    lines += [f"- {c['id']}: {one_line(c['gap']['would_establish'])}" for c in gaps] or [f"- {labels['none']}"]
    lines.append("")
    lines += corrections_lines(ledger, labels)
    lines += [f"## {labels['limits']}", ""] + mechanical_limits(ledger, ctx, labels) + [""]
    return lines


def render_text(ledger: dict, ctx: Context, labels: dict, root: Path, token: str) -> tuple[str, str, bool]:
    result = overall_result(ledger["claims"])
    stopped = ledger["request_type"] == "overall-verdict" and result == "not_established"
    if stopped:
        lines = render_stop(ledger, labels)
    elif ledger["mode"] == "academic":
        lines = render_academic(ledger, result, ctx, labels, root)
    else:
        lines = render_general(ledger, result, ctx, labels, root)
    while lines and not lines[-1].strip():
        lines.pop()
    # The result token goes before the two confidence lines: D2 requires them to end the answer.
    lines += ["", token]
    if not stopped and ledger["confidence"] is not None:
        lines += ["", f"Confidence: {ledger['confidence']['score']}/100 (evidence strength, not a probability)",
                  f"Basis: {one_line(ledger['confidence']['basis'])}"]
    return "\n".join(lines) + "\n", result, stopped


# ---------------------------------------------------------------- commands

def command_init(args: argparse.Namespace) -> int:
    draft = args.draft.resolve()
    if not draft.is_file():
        common.fail_usage(f"the draft {args.draft} does not exist")
    if args.output.exists():
        common.fail_usage(f"{args.output} exists; use a fresh ledger file name")
    if args.mode == "academic" and args.boundary == "web":
        common.fail_usage("academic mode uses the authoritative or artifacts boundary")
    ledger = {
        "format": LEDGER_FORMAT, "format_version": LEDGER_FORMAT_VERSION,
        "draft": {"path": str(draft), "sha256": common.sha256_file(draft)},
        "boundary": args.boundary, "mode": args.mode, "request_type": args.request_type,
        "corrections_requested": args.corrections, "claims": [], "confidence": None, "limits": [],
    }
    common.write_json(args.output, ledger)
    print(f"ledger created: {args.output}")
    return common.EXIT_PASS


def command_questions(args: argparse.Namespace) -> int:
    try:
        ledger = common.read_json(args.ledger)
    except (OSError, common.InvalidJSON) as exc:
        print(f"the check did not run: {exc}", file=sys.stderr)
        return common.EXIT_UNAVAILABLE
    claims = ledger.get("claims") if isinstance(ledger, dict) else None
    if not claims or not all(isinstance(c, dict) and str(c.get("question") or "").strip() for c in claims):
        print("every claim needs a verification question first", file=sys.stderr)
        return common.EXIT_FAIL
    lines = [f"{c.get('id')}: {one_line(c['question'])}" for c in claims]
    # The question list must never replace the ledger, the draft or the evidence the ledger cites.
    # Every file the ledger names, whether or not its entry is complete yet (questions come before evidence).
    draft = ledger["draft"].get("path") if isinstance(ledger.get("draft"), dict) else None
    read = [args.ledger, Path(draft) if isinstance(draft, str) and draft else None] + named_files(ledger, args.root.resolve())
    common.guard_output(args.output, read, "the question list")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(lines)} questions written: {args.output}")
    return common.EXIT_PASS


def command_check(args: argparse.Namespace) -> int:
    try:
        ledger, ctx = validate(args.ledger, args.root.resolve())
    except common.InvalidJSON as exc:
        common.report({"check": CHECK, "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, args.json)
        return common.EXIT_UNAVAILABLE
    result = {"check": CHECK, "subject": str(args.ledger), "result": "fail" if ctx.errors else "pass",
              "errors": ctx.errors, "warnings": ctx.warnings}
    if ledger is not None and not ctx.errors:
        outcome = overall_result(ledger["claims"])
        result["overall_result"] = outcome
        result["stop"] = ledger["request_type"] == "overall-verdict" and outcome == "not_established"
    common.report(result, args.json)
    return common.EXIT_FAIL if ctx.errors else common.EXIT_PASS


def command_render(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    try:
        ledger, ctx = validate(args.ledger, root)
        labels = load_labels(args.labels)
    except common.InvalidJSON as exc:
        common.report({"check": CHECK, "result": "unavailable", "errors": [f"the check did not run: {exc}"]}, args.json)
        return common.EXIT_UNAVAILABLE
    output = args.output.resolve()
    if ctx.errors or ledger is None:
        common.report({"check": CHECK, "subject": str(args.ledger), "result": "fail",
                       "errors": ["render refused: the ledger does not pass the check"] + ctx.errors,
                       "warnings": ctx.warnings}, args.json)
        return common.EXIT_FAIL
    try:
        receipt_path = common.token_receipt_path(output.with_name(output.name + f".{CHECK}.receipt.json"),
                                                 args.receipt_out, "fact-check")
    except ValueError as exc:
        common.fail_usage(str(exc))
    # The report and its receipt must never replace the ledger, the draft, the labels or cited evidence.
    read = [args.ledger, Path(ledger["draft"]["path"]), args.labels] + sorted(set(ctx.evidence_files) | set(named_files(ledger, root)))
    common.guard_output(output, read + [receipt_path], "the report")
    common.guard_output(receipt_path, read, "the receipt")
    token = common.RESULT_TOKEN.format(check=CHECK, receipt=receipt_path)
    text, outcome, stopped = render_text(ledger, ctx, labels, root, token)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    inputs = {"ledger": [args.ledger], "draft": [Path(ledger["draft"]["path"])], "rendered": [output],
              "evidence": sorted(ctx.evidence_files)}
    if args.labels:
        inputs["labels"] = [args.labels]
    receipt = common.make_receipt(check=CHECK, contract=None, inputs=inputs, passed=True, errors=[],
                                  warnings=ctx.warnings,
                                  facts={"overall_result": outcome, "stopped": stopped, "mode": ledger["mode"],
                                         "boundary": ledger["boundary"], "request_type": ledger["request_type"],
                                         "claims": len(ledger["claims"]), "root": str(root)})
    common.write_receipt(receipt_path, receipt)
    common.report({"check": CHECK, "subject": str(output), "result": "pass", "errors": [],
                   "warnings": ctx.warnings, "receipt": str(receipt_path)}, args.json)
    return common.EXIT_PASS


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create an empty ledger bound to the draft's SHA-256")
    init.add_argument("--draft", type=Path, required=True)
    init.add_argument("--output", type=Path, required=True)
    init.add_argument("--boundary", choices=BOUNDARIES, required=True)
    init.add_argument("--mode", choices=MODES, required=True)
    init.add_argument("--request-type", choices=REQUEST_TYPES, default="per-claim")
    init.add_argument("--corrections", action="store_true", help="the user asked for proposed corrections")
    questions = commands.add_parser("questions", help="write only the verification questions, for independent answering")
    questions.add_argument("--ledger", type=Path, required=True)
    questions.add_argument("--output", type=Path, required=True)
    questions.add_argument("--root", type=Path, default=Path.cwd(), help="folder that evidence paths are relative to")
    check = commands.add_parser("check", help="check the ledger")
    check.add_argument("--ledger", type=Path, required=True)
    check.add_argument("--root", type=Path, default=Path.cwd())
    check.add_argument("--json", action="store_true")
    render = commands.add_parser("render", help="check the ledger, then write the report and its receipt")
    render.add_argument("--ledger", type=Path, required=True)
    render.add_argument("--output", type=Path, required=True)
    render.add_argument("--root", type=Path, default=Path.cwd())
    render.add_argument("--labels", type=Path)
    render.add_argument("--receipt-out", type=Path)
    render.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    handler = {"init": command_init, "questions": command_questions, "check": command_check, "render": command_render}
    return handler[args.command](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
