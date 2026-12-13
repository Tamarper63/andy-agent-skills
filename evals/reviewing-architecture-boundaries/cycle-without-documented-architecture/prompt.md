---
name: reviewing-architecture-boundaries/cycle-without-documented-architecture
description: 'Finds an import cycle and does not claim an intended architecture that nothing documents.'
tags: [reviewing-architecture-boundaries]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Are the modules here coupled in a bad way?
