#!/usr/bin/env python3
"""Decide whether a check receipt can still be relied on: the gate every acceptance step uses.

Single source: tools/verify_receipt.py, copied into skills by tools/sync_skill_tools.py.
Standard library only; Python 3.9 or later.

Usage:
    python3 verify_receipt.py RECEIPT.json [--check NAME] [--contract FILE] [--require ROLE=PATH ...] [--json]

Accepts the receipt only when all of these hold:
- it is a check receipt of the current format and was written by the current tool version;
- its check passed;
- every input it recorded still exists with the recorded SHA-256 (otherwise it is stale);
- with --check, it came from that check; with --contract, the contract file is unchanged since the check;
- with --require, it covers each named input (for example `answer=/path/answer.md`).

A missing receipt counts as "the check did not run". Exit status: 0 accepted, 1 refused (failed, stale
or not covering the input), 2 usage, 3 the receipt is missing or unreadable.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--check")
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--require", action="append", default=[], metavar="ROLE=PATH")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    required: dict[str, list[Path]] = {}
    for item in args.require:
        if "=" not in item:
            common.fail_usage(f"--require needs ROLE=PATH, found {item!r}")
        role, path = item.split("=", 1)
        required.setdefault(role, []).append(Path(path))
    try:
        receipt = common.read_json(args.receipt)
    except (OSError, common.InvalidJSON) as exc:
        common.report({"check": "verify_receipt", "subject": str(args.receipt), "result": "unavailable",
                       "errors": [f"no usable receipt, so the check did not run: {exc}"]}, args.json)
        return common.EXIT_UNAVAILABLE
    contract_sha = common.sha256_file(args.contract) if args.contract else None
    problems = common.verify_receipt(receipt, check=args.check, contract_sha256=contract_sha, required_inputs=required)
    common.report({"check": "verify_receipt", "subject": str(args.receipt),
                   "result": "fail" if problems else "pass", "errors": problems, "warnings": []}, args.json)
    return common.EXIT_FAIL if problems else common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
