"""Shared helpers of the Andy Agent Skills check tools: hashing, strict JSON, receipts and results.

Single source: tools/andy_common.py. tools/sync_skill_tools.py copies it, unchanged except for a
generated-file header, into the scripts/ folder of each skill that uses a shared tool, so an installed
skill runs without this repository. Standard library only; Python 3.9 or later.

A receipt records that a check ran, on which exact inputs, with which tool and contract versions, and
what it decided. A gate accepts a result only through verify_receipt(): the receipt must say `pass`,
and every recorded input must still have the recorded SHA-256, and the tool and contract versions must
be the current ones. A changed input, an older tool or a failed check makes the receipt stale or
failed, and the gate refuses it. A receipt proves what the check tested, never more: for example, that
a cited line exists, not that it supports the claim.
"""

from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import io
import json
import os
import re
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.parsers import expat

TOOLKIT_VERSION = "1.0.0"
RECEIPT_FORMAT = "andy-agent-skills/check-receipt"
RECEIPT_FORMAT_VERSION = 1

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_UNAVAILABLE = 3  # a required input could not be read: the check did not run

# A rendered result ends with this HTML comment (invisible when Markdown is rendered). It names the
# receipt of the check that produced the result, so a gate can find and verify it.
RESULT_TOKEN = "<!-- andy-result: {check} {receipt} -->"
RESULT_TOKEN_PATTERN = re.compile(r"<!-- andy-result: (?P<check>[a-z_]+) (?P<receipt>\S+) -->")

# run_and_record.py ends its `Run:` line with this HTML comment, naming the run's receipt. Copied with
# the line, it tells a gate which receipt backs it, wherever that receipt was written (another temp
# folder, a sandbox's private temp folder, --receipt-out). The path is percent-encoded, so it has no spaces.
RUN_TOKEN_PATTERN = re.compile(r"<!-- andy-run: (?P<receipt>\S+) -->")


def run_token(receipt: Path) -> str:
    from urllib.parse import quote
    return f"<!-- andy-run: {quote(str(Path(receipt).resolve()), safe='/:._-~')} -->"


def run_token_path(encoded: str) -> Path:
    from urllib.parse import unquote
    return Path(unquote(encoded))


def receipts_dir(create: bool = True) -> Path:
    """Default folder for run receipts: $ANDY_RECEIPTS_DIR, else <system temp>/andy-agent-skills-receipts.
    With create=False the folder is only named, for a reader that must not create it. A folder this
    creates is readable by its owner only (0700), whichever tool creates it first."""
    folder = Path(os.environ.get("ANDY_RECEIPTS_DIR") or Path(tempfile.gettempdir()) / "andy-agent-skills-receipts")
    if create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def normalize_text(text: str) -> str:
    """Text as a gate compares it: result and run tokens removed, line ends and trailing spaces ignored."""
    text = RUN_TOKEN_PATTERN.sub("", RESULT_TOKEN_PATTERN.sub("", text.replace("\r\n", "\n")))
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


class InvalidJSON(ValueError):
    """The text is not strict JSON (RFC 8259): duplicate keys, NaN/Infinity, invalid UTF-8, or nested
    deeper than the parser can read."""


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise InvalidJSON(f"duplicate key {key!r}")
        result[key] = value
    return result


def _constant(name: str) -> object:
    raise InvalidJSON(f"{name} is not a JSON value")


STALE_INPUT = "stale: input "  # how verify_receipt starts a problem with a changed or missing input
RECEIPT_MAX_BYTES = 1 << 20  # a run receipt keeps 40-line output tails; far below this
REPORT_MAX_BYTES = 16 << 20  # a rendered report an answer quotes in full


def read_bounded(path: Path, max_bytes: int) -> bytes:
    """The bytes of a regular file of at most `max_bytes`. The file is opened without blocking and
    checked on the open handle, so a FIFO, device or folder named by untrusted text is refused instead
    of blocking or exhausting memory."""
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise InvalidJSON("not a regular file")
        if info.st_size > max_bytes:
            raise InvalidJSON(f"larger than {max_bytes} bytes")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(max_bytes + 1)
    finally:
        os.close(fd)
    if len(data) > max_bytes:
        raise InvalidJSON(f"larger than {max_bytes} bytes")
    return data


# Untrusted containers: limits for what a tool decompresses into memory. Documents, sitemaps and
# source archives the skills read stay far below them; a decompression bomb does not.
ARCHIVE_MEMBER_MAX_BYTES = 64 << 20
ARCHIVE_TOTAL_MAX_BYTES = 1 << 30


class InputTooLarge(OSError):
    """An input decompresses to more than the tool reads; it is treated as an unreadable input."""


def read_zip_member(archive: zipfile.ZipFile, member: str | zipfile.ZipInfo, max_bytes: int | None = None) -> bytes:
    """The decompressed bytes of one archive member (at most ARCHIVE_MEMBER_MAX_BYTES), read as a stream
    that stops past the limit whatever size the archive declares. KeyError for a missing member, as
    ZipFile.read."""
    max_bytes = ARCHIVE_MEMBER_MAX_BYTES if max_bytes is None else max_bytes
    info = member if isinstance(member, zipfile.ZipInfo) else archive.getinfo(member)
    if info.file_size > max_bytes:
        raise InputTooLarge(f"{info.filename} decompresses to {info.file_size} bytes, more than {max_bytes}")
    with archive.open(info) as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InputTooLarge(f"{info.filename} decompresses to more than {max_bytes} bytes")
    return data


def gunzip_bounded(data: bytes, max_bytes: int | None = None) -> bytes:
    """gzip-decompressed bytes (at most ARCHIVE_MEMBER_MAX_BYTES), refused past the limit instead of
    filling memory."""
    max_bytes = ARCHIVE_MEMBER_MAX_BYTES if max_bytes is None else max_bytes
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
        out = handle.read(max_bytes + 1)
    if len(out) > max_bytes:
        raise InputTooLarge(f"the gzip data decompresses to more than {max_bytes} bytes")
    return out


def parse_xml(data: bytes) -> ET.Element:
    """ElementTree root of untrusted XML. A document with a DTD (and so with entity declarations) is
    refused with ET.ParseError before it is parsed: Expat versions before 2.7.2, such as the one of
    Python 3.9 on macOS, expand nested entities without limit ("billion laughs"). Office files,
    sitemaps and feeds do not use a DTD."""
    def refuse(*_):
        raise ET.ParseError("the XML declares a DTD or entities, which this tool does not read from untrusted files")

    scan = expat.ParserCreate()
    scan.StartDoctypeDeclHandler = refuse
    scan.EntityDeclHandler = refuse
    try:
        scan.Parse(data, True)
    except expat.ExpatError:
        pass  # malformed XML is reported by ElementTree below, in its usual words
    return ET.fromstring(data)


def read_json(path: Path, max_bytes: int | None = None) -> object:
    """Strict JSON from a file. With `max_bytes`, only a regular file of at most that size is read
    (use it for paths taken from untrusted text, such as a run token in an answer).

    The same refusals as scripts/strict_json.py, the reader of the repository's published files (tools/
    cannot import scripts/, and this module is copied into installed skills): duplicate keys, NaN and
    Infinity, invalid UTF-8, and nesting too deep to parse. On Python 3.9 deep nesting raises
    RecursionError, which would otherwise escape every caller's `except InvalidJSON`. One difference
    stays: strict_json also refuses a lone surrogate escape; these tools only read such a string."""
    try:
        data = Path(path).read_bytes() if max_bytes is None else read_bounded(Path(path), max_bytes)
        return json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except RecursionError:
        raise InvalidJSON(f"{path}: nested too deeply") from None
    except UnicodeDecodeError as exc:
        raise InvalidJSON(f"{path}: not valid UTF-8 ({exc.reason} at byte {exc.start})") from None
    except InvalidJSON as exc:
        raise InvalidJSON(f"{path}: {exc}") from None
    except ValueError as exc:
        raise InvalidJSON(f"{path}: invalid JSON: {exc}") from None


def _umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


def write_json(path: Path, value: object) -> None:
    """Write JSON atomically: to a new, uniquely named temporary file in the same folder, then
    renamed over `path`. A fixed `<name>.tmp` would destroy a user's file of that name, or write
    through a symlink planted there."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        os.chmod(tmp, 0o666 & ~_umask())  # the mode a plain new file gets (mkstemp makes it 0600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# A `path:line` or `path:line-line` locator in free text: a relative or absolute path with a file
# extension, so that times (10:30) and ratios (4.5:1) are not locators, and a path that is not part of a
# URL, a host name or a drive (`https://x/a.py:3`, `user@host:/a.py:3`, `C:/a.py:3` are not locators).
# Shared by check_answer.py and the workflow tools.
PATH_LINE_REF = re.compile(
    r"(?<![\w/.:@-])(?P<path>/?(?:[\w.-]+/)*[\w.-]*[A-Za-z0-9_-]\.(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{1,8}):(?:L)?(?P<a>\d+)(?:\s*[-–]\s*L?(?P<b>\d+))?(?![\w])")


# The last label of a host name, as in `api.example.com:443` or `db.internal:5432`: a name with this suffix
# and no folder is read as a host and port, not as a file and line, unless such a file exists. Generic and
# common internal DNS suffixes only; a host under another suffix (`db.example.de:5432`) is still read as a
# file name, and is reported as missing.
HOST_SUFFIXES = frozenset((
    "com", "net", "org", "edu", "gov", "mil", "int", "io", "co", "ai", "dev", "app", "cloud",
    "internal", "local", "localdomain", "localhost", "lan", "home", "corp", "intranet", "private",
    "cluster", "svc", "cache", "example", "invalid",
))


def looks_like_host(name: str) -> bool:
    """Whether a locator path without a folder reads as a host name (`api.example.com`), see HOST_SUFFIXES."""
    return "/" not in name and "." in name and name.rsplit(".", 1)[1].lower() in HOST_SUFFIXES


def _same_path(a: str, b: str, root: Path | None = None) -> bool:
    """Whether two locator paths name the same file. With `root`, the project folder that relative paths
    are relative to, both are resolved and compared: `app/x.py` and `<root>/app/x.py` are the same file;
    `/other/project/app/x.py` is not, whatever its ending. Without a root, which project a relative path
    belongs to is unknown, so only the same written path counts (`./` ignored): an absolute path is never
    taken for a relative one, and a bare file name names no particular file (`x.py` is not `app/x.py`)."""
    while a.startswith("./"):
        a = a[2:]
    while b.startswith("./"):
        b = b[2:]
    if a == b:
        return True
    if root is None:
        return False
    root = Path(root)
    return (root / a).resolve() == (root / b).resolve()


def locators_not_in_report(locators: list[tuple[str, int, int]], report_text: str,
                           root: Path | None = None) -> list[str]:
    """The handoff locators `(path, first, last)` that the specialist report does not cite.

    A locator is cited when the report has a `path:line` or `path:line-line` locator for the same file
    (_same_path, against the project folder `root` when the caller knows it) whose lines cover all of
    it: `x.py:1` does not cite `x.py:1-4`. A path that
    PATH_LINE_REF cannot read (no extension, as `Makefile`, or with spaces) is cited only by the same
    locator written out in full. The check compares locators only: it does not show that the report
    says what the handoff says about them."""
    text = normalize_text(report_text)
    cited = [(m.group("path"), int(m.group("a")), int(m.group("b") or m.group("a")))
             for m in PATH_LINE_REF.finditer(text)]
    missing: list[str] = []
    for path, first, last in locators:
        shown = f"{path}:{first}" + (f"-{last}" if last != first else "")
        if shown in missing:
            continue
        if any(_same_path(path, p, root) and a <= first and last <= b for p, a, b in cited):
            continue
        if not PATH_LINE_REF.fullmatch(shown) and re.search(r"(?<![\w./-])" + re.escape(shown) + r"(?![\d])", text):
            continue
        missing.append(shown)
    return missing


def locators_in(texts: list[str]) -> list[tuple[str, int, int]]:
    """Every `path:line` locator in the given strings, as `(path, first, last)`."""
    found = []
    for value in texts:
        for m in PATH_LINE_REF.finditer(normalize_text(value)):
            found.append((m.group("path"), int(m.group("a")), int(m.group("b") or m.group("a"))))
    return found


def same_file(a: Path, b: Path) -> bool:
    """True when the two paths name the same file: the same resolved path, or the same file on disk
    (a hard link, or a symlink to it)."""
    a, b = Path(a), Path(b)
    if a.resolve() == b.resolve():
        return True
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def unsafe_output(path: Path, protected, what: str = "the output") -> str | None:
    """Why writing `path` would replace one of the `protected` files (an input the check read, the
    evidence it cites, or another output of the same command); None when it would not."""
    for item in protected:
        if item is not None and same_file(path, item):
            return f"{what} {path} is {item}, a file this command reads or writes; choose another path"
    return None


def guard_output(path: Path, protected, what: str = "the output") -> None:
    """Refuse with a usage error (exit 2, nothing written) when unsafe_output() finds a clash."""
    problem = unsafe_output(path, protected, what)
    if problem:
        fail_usage(problem)


def write_receipt(path: Path, receipt: dict, *, protected=()) -> None:
    """Write a receipt, refusing a path that is one of the receipt's own inputs or another protected file,
    so a receipt can never replace the evidence, draft, ledger or result it describes."""
    inputs = [Path(entry["path"]) for entry in receipt.get("inputs") or [] if entry.get("path")]
    guard_output(path, list(inputs) + list(protected), "the receipt")
    write_json(path, receipt)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def receipt_path_for(result_file: Path) -> Path:
    """Where a check writes its receipt by default: next to the checked file."""
    result_file = Path(result_file)
    return result_file.with_name(result_file.name + ".receipt.json")


def token_receipt_path(default: Path, explicit: Path | None, fallback_stem: str) -> Path:
    """The receipt path of a renderer whose report ends with a result token. The token cannot carry
    whitespace, so an explicit path with whitespace is refused (ValueError) and a default path with
    whitespace is replaced by a file in receipts_dir() named after the default path's hash."""
    if explicit:
        target = Path(explicit).resolve()
        if re.search(r"\s", str(target)):
            raise ValueError("--receipt-out must be a path without spaces (the result token cannot carry spaces)")
        return target
    target = Path(default).resolve()
    if re.search(r"\s", str(target)):
        target = receipts_dir() / f"{fallback_stem}-{sha256_bytes(str(target).encode())[:16]}.receipt.json"
    return target


def make_receipt(*, check: str, contract: dict | None, inputs: dict[str, list[Path]], passed: bool,
                 errors: list[str], warnings: list[str], facts: dict | None = None) -> dict:
    recorded = []
    for role, paths in inputs.items():
        for path in paths:
            path = Path(path).resolve()
            recorded.append({"role": role, "path": str(path), "sha256": sha256_file(path)})
    return {
        "format": RECEIPT_FORMAT,
        "format_version": RECEIPT_FORMAT_VERSION,
        "check": check,
        "toolkit_version": TOOLKIT_VERSION,
        "contract": contract,
        "inputs": recorded,
        "result": "pass" if passed else "fail",
        "errors": errors,
        "warnings": warnings,
        "facts": facts or {},
        "created": now(),
    }


def verify_receipt(receipt: dict, *, check: str | None = None, contract_sha256: str | None = None,
                   required_inputs: dict[str, list[Path]] | None = None) -> list[str]:
    """Every reason the receipt cannot be accepted; empty when it can."""
    problems: list[str] = []
    if not isinstance(receipt, dict) or receipt.get("format") != RECEIPT_FORMAT:
        return ["not a check receipt"]
    inputs, contract, errors = receipt.get("inputs"), receipt.get("contract"), receipt.get("errors")
    if not isinstance(inputs if inputs is not None else [], list) \
            or not all(isinstance(e, dict) and isinstance(e.get("path"), str) and e.get("path") for e in inputs or []) \
            or not isinstance(contract if contract is not None else {}, dict) \
            or not isinstance(errors if errors is not None else [], list):
        # A receipt of another shape was not written by these tools; refuse it instead of failing on it.
        return ["not a check receipt: `inputs` must be a list of entries with a path, `contract` an object "
                "and `errors` a list"]
    if receipt.get("format_version") != RECEIPT_FORMAT_VERSION:
        problems.append(f"receipt format_version {receipt.get('format_version')!r} is not {RECEIPT_FORMAT_VERSION}")
    if check is not None and receipt.get("check") != check:
        problems.append(f"receipt is for check {receipt.get('check')!r}, not {check!r}")
    if receipt.get("toolkit_version") != TOOLKIT_VERSION:
        problems.append(f"stale: made by tool version {receipt.get('toolkit_version')!r}, current is {TOOLKIT_VERSION}")
    if contract_sha256 is not None and (receipt.get("contract") or {}).get("sha256") != contract_sha256:
        problems.append("stale: the contract changed after the check ran")
    if receipt.get("result") != "pass":
        problems.append("the check failed: " + "; ".join(map(str, receipt.get("errors") or ["no errors recorded"])))
    for entry in receipt.get("inputs") or []:
        path = Path(entry["path"])
        role = entry.get("role")
        named = STALE_INPUT + ("" if role in (None, "input") else f"{role} ") + str(path)
        if not path.is_file():
            problems.append(f"{named} no longer exists")
        elif sha256_file(path) != entry.get("sha256"):
            problems.append(f"{named} changed after the check ran")
    if required_inputs:
        recorded = {(e.get("role"), e.get("path")) for e in receipt.get("inputs") or []}
        for role, paths in required_inputs.items():
            for path in paths:
                if (role, str(Path(path).resolve())) not in recorded:
                    problems.append(f"the receipt does not cover {role} {Path(path).resolve()}")
    return problems


def report(result: dict, as_json: bool) -> None:
    """Print a check result: JSON for programs, or one line per problem for people."""
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    status = result.get("result", "fail").upper()
    print(f"{status} {result.get('check', '')} {result.get('subject', '')}".rstrip())
    for message in result.get("errors", []):
        print(f"  error: {message}")
    for message in result.get("warnings", []):
        print(f"  warning: {message}")
    if result.get("receipt"):
        print(f"  receipt: {result['receipt']}")


def fail_usage(message: str) -> None:
    print(f"usage error: {message}", file=sys.stderr)
    sys.exit(EXIT_USAGE)
