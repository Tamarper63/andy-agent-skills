#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > sync.py <<'FIXTURE'
import acmequeue

queue = acmequeue.connect("jobs", ack="late")


def push(job):
    queue.put(job, ttl=60)
FIXTURE
