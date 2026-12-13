---
name: reviewing-architecture-boundaries/no-invented-violations
description: 'Reports a clean structure as clean.'
tags: [reviewing-architecture-boundaries]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Check whether the dependency direction between our layers is right.
