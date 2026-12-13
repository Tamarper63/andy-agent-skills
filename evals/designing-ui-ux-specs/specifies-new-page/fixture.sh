#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > brief.md <<'FIXTURE'
# Product brief

**Product:** Seedling, a web page for a community garden with 60 plots in one town.
**Users:** residents, many over 60, mostly on phones.
**Main task:** see which plots are free and request one.
**Second task:** read the watering schedule for the week.
**Content:** plot list (number, size, sun, status), request form (name, email, plot number), watering schedule.
**Constraints:** one static page, HTML and CSS only, English, WCAG 2.2 AA as the target.
FIXTURE
