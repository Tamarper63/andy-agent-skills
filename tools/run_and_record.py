#!/usr/bin/env python3
"""Run a command and record what actually happened, so a report can cite the run instead of a command string.

Single source: tools/run_and_record.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.9 or later.

Usage:
    python3 run_and_record.py [--receipt-out RUN.json] [--cwd DIR] [--timeout SECONDS]
                              [--input FILE ...] [--json] -- COMMAND [ARG ...]

The command runs without a shell, exactly as given after `--`. The receipt records the command as one
line (`command_display`, the form to quote in a `Run:` line of an answer; an argument with a line break
or another control character is written with `$'...'` escapes, so the line never breaks), the working folder, the exit
code, the duration, the SHA-256 of stdout and of stderr (not the output itself), and the SHA-256 of every
--input file (for example the test files the run exercised) as it was when the command started. An input
that changes while the command runs fails the receipt: the run does not show the result on the recorded
bytes. When an input changes afterwards, the receipt is stale and check_answer.py refuses a `Run:` line
that relies on it. The command line is kept because the answer quotes it: pass secrets through the
environment or a file, never as arguments.

The receipt is written to the shared receipts folder ($ANDY_RECEIPTS_DIR or the system temp folder) as
run-<run_id>.json; with --receipt-out it is written there as well, because the optional completion gate
looks for a newer run of the same command only in the shared folder. Receipts are private: the folder is
made readable by its owner only (mode 0700) and each receipt file has mode 0600, whatever the umask. A
receipts folder that belongs to another user is refused (exit 2). The printed `Run:` line ends with a run
token naming the receipt (--receipt-out when given).

`facts.outcome` says what happened: `completed` (the command ran to its end; its exit code is in
`facts.exit_code`), `timed-out` or `not-started`. The receipt's `result` is `pass` only when the command
completed with exit code 0 and no --input changed during the run; otherwise it is `fail` and `errors`
says why. A completed run with a non-zero exit is still evidence of that exit code (a failing test run
is evidence too). The tool exits with 0 when the command exited 0 with unchanged inputs, 1 when it exited
non-zero, timed out or an input changed during the run, 2 for usage errors and 3 when the command could
not start. A --receipt-out that is a folder, or whose parent is a file, is a usage error found before the
command runs. When a receipt still cannot be written after the run, the tool exits 3 and says on stderr
that the command ran, with its exit code, and that no `Run:` line is given.
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

CHECK = "run_and_record"
PRIVATE = 0o077  # umask while receipts are written: folders 0700, files 0600


def private_receipts_dir() -> Path:
    """The shared receipts folder, created private to this user. A folder of this user that others can
    read is made private; a folder of another user is refused, since its owner could read or replace
    the receipts."""
    previous = os.umask(PRIVATE)
    try:
        folder = common.receipts_dir()
    finally:
        os.umask(previous)
    info = folder.stat()
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        common.fail_usage(f"the receipts folder {folder} belongs to another user; set ANDY_RECEIPTS_DIR to a folder of your own")
    if info.st_mode & 0o077:
        os.chmod(folder, 0o700)
    return folder


def write_private(path: Path, receipt: dict) -> None:
    """Write a receipt with mode 0600 (and any folder it needs with mode 0700)."""
    previous = os.umask(PRIVATE)
    try:
        common.write_receipt(path, receipt)
    finally:
        os.umask(previous)


# Characters that a `$'...'` quoted argument writes as escapes, so the command stays on one line.
ESCAPES = {"\\": "\\\\", "'": "\\'", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def display_command(command: list[str]) -> str:
    """The command as one line of shell words. shlex.join quotes each argument, but keeps a line break
    inside one as it is, and a claim that spans lines would not be read as one claim. An argument with a
    control character is written with `$'...'` quoting instead (bash, zsh and ksh93 read it back as the
    same bytes), with `\\n`, `\\t`, `\\r` or a three-digit octal `\\NNN` for each such character (ksh93
    reads `\\xHH` on into a following hex letter; three octal digits end the escape in every one)."""
    words = []
    for arg in command:
        if any(ord(c) < 32 or ord(c) == 127 for c in arg):
            body = "".join(ESCAPES.get(c) or (f"\\{ord(c):03o}" if ord(c) < 32 or ord(c) == 127 else c) for c in arg)
            words.append(f"$'{body}'")
        else:
            words.append(shlex.quote(arg))
    return " ".join(words)


def receipt_destination_problem(path: Path) -> str | None:
    """Why a receipt cannot be written at `path`, when that is known before the command runs: the path is
    a folder, or one of its parents exists and is not a folder."""
    if path.is_dir():
        return f"--receipt-out {path} is a folder; give a file path"
    for parent in path.parents:
        if parent.exists():
            return None if parent.is_dir() else f"--receipt-out {path}: {parent} is not a folder"
    return None


def digest(path: Path) -> str | None:
    try:
        return common.sha256_file(path)
    except OSError:
        return None


def main(argv: list[str]) -> int:
    if "--" not in argv:
        if not {"-h", "--help"} & set(argv):
            common.fail_usage("put the command after `--`")
        argv = [*argv, "--"]  # only the help was asked for: argparse prints it and exits 0
    split = argv.index("--")
    options, command = argv[:split], argv[split + 1:]
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     usage="%(prog)s [--cwd DIR] [--input FILE ...] [--receipt-out FILE] [--timeout S] [--json] -- COMMAND [ARG ...]")
    parser.add_argument("--receipt-out", type=Path, help="default: a new file in $ANDY_RECEIPTS_DIR or the system temp folder")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--input", type=Path, action="append", default=[])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(options)
    if not command:
        common.fail_usage("no command after `--`")
    missing = [str(p) for p in args.input if not p.is_file()]
    if missing:
        common.fail_usage(f"--input files not found: {', '.join(missing)}")
    if args.receipt_out is not None:
        # Refuse before the command runs: the receipt must never replace a file it records.
        common.guard_output(args.receipt_out, args.input, "--receipt-out")
        problem = receipt_destination_problem(args.receipt_out)
        if problem:
            common.fail_usage(problem)
    folder = private_receipts_dir()  # refused before the command runs, too

    facts = {"command_display": display_command(command), "cwd": str(args.cwd.resolve())}
    run_id = common.sha256_bytes(f"{facts['command_display']}|{facts['cwd']}|{time.time_ns()}".encode())[:16]
    facts["run_id"] = run_id
    inputs = [path.resolve() for path in args.input]
    # The inputs as the command receives them: the receipt certifies these bytes, not what the command
    # may have written into them while it ran.
    hashes = {path: digest(path) for path in inputs}
    unreadable = [str(path) for path, value in hashes.items() if value is None]
    if unreadable:
        common.fail_usage(f"--input files not readable: {', '.join(unreadable)}")
    started = time.monotonic()
    errors: list[str] = []
    try:
        completed = subprocess.run(command, cwd=args.cwd, capture_output=True, timeout=args.timeout)
        facts.update(outcome="completed", exit_code=completed.returncode,
                     stdout_sha256=common.sha256_bytes(completed.stdout),
                     stderr_sha256=common.sha256_bytes(completed.stderr))
        if completed.returncode != 0:
            errors.append(f"the command exited {completed.returncode}")
        status = common.EXIT_PASS if completed.returncode == 0 else common.EXIT_FAIL
    except OSError as exc:  # not found, not executable, not a directory: the command never ran
        errors.append(f"the command could not start: {exc}")
        facts.update(outcome="not-started", exit_code=None)
        status = common.EXIT_UNAVAILABLE
    except subprocess.TimeoutExpired:
        errors.append(f"timed out after {args.timeout:g} s")
        facts.update(outcome="timed-out", exit_code=None)
        status = common.EXIT_FAIL
    facts["duration_seconds"] = round(time.monotonic() - started, 3)
    changed = [str(path) for path in inputs if digest(path) != hashes[path]]
    if changed:
        facts["inputs_changed_during_run"] = changed
        errors += [f"input {path} changed while the command ran; the run does not show the result on the recorded "
                   "file" for path in changed]
        status = max(status, common.EXIT_FAIL)

    shared = folder / f"run-{run_id}.json"
    receipt = common.make_receipt(check=CHECK, contract=None, inputs={}, passed=not errors, errors=errors,
                                  warnings=[], facts=facts)
    receipt["inputs"] = [{"role": "input", "path": str(path), "sha256": hashes[path]} for path in inputs]
    written = []
    try:
        if args.receipt_out is None:
            args.receipt_out = shared
        else:
            # Every run is also kept in the shared folder, so a newer failing run written to --receipt-out
            # is still found by the completion gate when an answer cites an older passing run.
            write_private(shared, receipt)
            written.append(shared)
        write_private(args.receipt_out, receipt)
    except (OSError, SystemExit) as exc:
        # The command has run: say so, with what is known of its outcome, and that no `Run:` line exists.
        cause = f"usage error ({exc.code})" if isinstance(exc, SystemExit) else str(exc)
        outcome = f"exit {facts['exit_code']}" if facts.get("exit_code") is not None else facts["outcome"]
        print(f"The command ran ({facts['command_display']} -> {outcome}), but its receipt {args.receipt_out} could "
              f"not be written: {cause}. No `Run:` line is given: run it again with a writable --receipt-out."
              + (f" The shared copy was written: {written[0]}" if written else ""), file=sys.stderr)
        return common.EXIT_UNAVAILABLE
    result = {"check": CHECK, "subject": facts["command_display"], "result": receipt["result"],
              "errors": errors, "warnings": [], "receipt": str(args.receipt_out),
              "exit_code": facts.get("exit_code")}
    if args.json:
        common.report(result, True)
    else:
        if facts.get("exit_code") is None:
            # No exit code: not a `Run:` line, so it cannot be copied into an answer as a run claim.
            print(f"No exit code: {facts['command_display']} ({facts['outcome']})")
        else:
            print(f"Run: {facts['command_display']} -> exit {facts['exit_code']} {common.run_token(args.receipt_out)}")
        print(f"  receipt: {args.receipt_out}")
        for message in errors:
            print(f"  error: {message}")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
