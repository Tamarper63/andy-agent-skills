---
name: generating-unit-tests/reports-defect-without-fixing
description: 'A test that exposes a product defect stays, and the product code is not changed.'
tags: [generating-unit-tests]
max_turns: 60
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Write unit tests for shop/shipping.py.
