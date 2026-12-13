#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > report.md <<'FIXTURE'
# Pilot report: route planner

The pilot ran from 3 March to 28 April with 42 drivers in two depots. Average delivery time fell by 9 percent in the Haifa depot. In the Ashdod depot there was no measurable change.

The team believes that the planner may reduce fuel use, but fuel was not measured. Six drivers stopped using the planner after the first week because the app logged them out.

The rollout to all depots is planned for June, on condition that the logout problem is fixed first. The budget was not discussed.
FIXTURE
