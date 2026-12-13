---
name: scanning-artifacts-exhaustively/finds-every-occurrence
description: 'Finds references under other forms and reports coverage.'
tags: [scanning-artifacts-exhaustively]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

We are shutting down the host pay-old.internal. Go through all the files here and find everything that still uses it. I need to know nothing was skipped.
