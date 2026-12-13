---
name: reviewing-regression-risk/no-change-available
description: 'Reports missing evidence when there is no change to assess.'
tags: [reviewing-regression-risk]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Assess the regression risk of the change before we merge.
