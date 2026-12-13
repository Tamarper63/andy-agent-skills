#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > glossary.md <<'FIXTURE'
# Glossary

- **Customer:** the company that pays for the service.
- **Workspace:** the area that the members of one customer share.
FIXTURE
cat > policy.md <<'FIXTURE'
A customer can open several workspaces. When a client cancels, the project space stays readable for 30 days. After that, the buyer may ask for an export of the team area.
FIXTURE
