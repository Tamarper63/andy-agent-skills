#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p vendor-docs
cat > vendor-docs/paylink-3.md <<'FIXTURE'
# PayLink client 3.x: configuration reference

| Option | Type | Meaning |
| --- | --- | --- |
| `timeout` | integer | Request timeout in **milliseconds**. Values below 1000 are rejected by most networks before a response arrives. |
| `retries` | integer | Number of retries for idempotent requests. Default 2. |
| `idempotencyKey` | string | **Required** for `charge()`. Without it, a retry can charge the customer twice. |
FIXTURE
cat > package.json <<'FIXTURE'
{"name": "store", "dependencies": {"paylink": "3.2.0"}}
FIXTURE
mkdir -p src
cat > src/payments.js <<'FIXTURE'
const { PayLink } = require("paylink");

const TIMEOUT_SECONDS = 30;
const client = new PayLink({ timeout: TIMEOUT_SECONDS, retries: 3 });

async function pay(order) {
  return client.charge({ amount: order.total, currency: order.currency });
}

module.exports = { pay };
FIXTURE
