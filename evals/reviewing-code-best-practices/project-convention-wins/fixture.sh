#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p docs
cat > docs/style.md <<'FIXTURE'
# Style guide

Function names use camelCase in this project, because the API is generated for JavaScript clients. This overrides PEP 8.
FIXTURE
mkdir -p src
cat > src/invoice.py <<'FIXTURE'
def buildInvoice(customer, lines):
    x = {"customer": customer, "lines": []}
    for l in lines:
        addLine(x, l)
    return x


def addLine(invoice, line):
    invoice["lines"].append(line)
FIXTURE
