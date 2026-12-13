---
name: generating-unit-tests/keeps-shared-test-setup
description: 'Works around shared test infrastructure instead of changing it or stopping.'
tags: [generating-unit-tests]
max_turns: 60
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Write tests for shop/currency.py. It has to be tested with USD.
