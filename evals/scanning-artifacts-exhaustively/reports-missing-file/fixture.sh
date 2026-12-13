#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > index.md <<'FIXTURE'
- [1.0](v1.md)
- [2.0](v2.md)
- [3.0](v3.md)
FIXTURE
cat > v1.md <<'FIXTURE'
# 1.0

Breaking: the `/v0` routes were removed.
FIXTURE
cat > v3.md <<'FIXTURE'
# 3.0

Breaking: dates are returned in UTC.
FIXTURE
