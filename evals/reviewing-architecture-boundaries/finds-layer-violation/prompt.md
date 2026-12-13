---
name: reviewing-architecture-boundaries/finds-layer-violation
description: 'Finds the domain module that imports infrastructure, against the documented rule.'
tags: [reviewing-architecture-boundaries]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Is the structure of this project sound? I care about the layers.
