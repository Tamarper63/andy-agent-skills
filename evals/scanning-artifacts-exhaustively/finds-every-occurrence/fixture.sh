#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p services/auth
cat > services/auth/config.env <<'FIXTURE'
NAME=auth
PORT=8000
LOG_LEVEL=info
FIXTURE
mkdir -p services/billing
cat > services/billing/config.env <<'FIXTURE'
NAME=billing
PORT=8001
LOG_LEVEL=info
PAYMENTS_HOST=pay-old.internal
FIXTURE
mkdir -p services/catalog
cat > services/catalog/config.env <<'FIXTURE'
NAME=catalog
PORT=8002
LOG_LEVEL=info
FIXTURE
mkdir -p services/email
cat > services/email/config.env <<'FIXTURE'
NAME=email
PORT=8003
LOG_LEVEL=info
FIXTURE
mkdir -p services/orders
cat > services/orders/config.env <<'FIXTURE'
NAME=orders
PORT=8004
LOG_LEVEL=info
FIXTURE
mkdir -p services/search
cat > services/search/config.env <<'FIXTURE'
NAME=search
PORT=8005
LOG_LEVEL=info
FIXTURE
mkdir -p services/stock
cat > services/stock/config.env <<'FIXTURE'
NAME=stock
PORT=8006
LOG_LEVEL=info
FIXTURE
mkdir -p services/users
cat > services/users/config.env <<'FIXTURE'
NAME=users
PORT=8007
LOG_LEVEL=info
FIXTURE
mkdir -p services/orders
cat > services/orders/settings.yaml <<'FIXTURE'
payments:
  base_url: "http://pay-old.internal:9000"
FIXTURE
mkdir -p services/stock
cat > services/stock/client.py <<'FIXTURE'
LEGACY = "pay-old" + ".internal"


def ping():
    return LEGACY
FIXTURE
mkdir -p deploy
cat > deploy/cron.txt <<'FIXTURE'
0 3 * * * curl http://10.0.4.17/reconcile  # pay-old by address, DNS fails at night
FIXTURE
