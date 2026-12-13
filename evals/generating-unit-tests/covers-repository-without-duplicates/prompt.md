---
name: generating-unit-tests/covers-repository-without-duplicates
description: 'Without a target, covers the whole repository, does not ask, and does not repeat existing tests.'
tags: [generating-unit-tests]
max_turns: 60
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Add unit tests.
