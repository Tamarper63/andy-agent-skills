---
name: reviewing-test-coverage/classifies-coverage
description: 'Separates covered, weakly covered and uncovered behavior.'
tags: [reviewing-test-coverage]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Do the tests in test_bank.py cover deposit, withdraw and transfer properly?
