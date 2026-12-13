---
name: reviewing-regression-risk/finds-affected-callers
description: 'Finds both callers that rely on the behavior the uncommitted change removes.'
tags: [reviewing-regression-risk]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

What could my change break?
