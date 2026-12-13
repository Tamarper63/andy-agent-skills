---
name: checking-implementation-against-docs/finds-documented-mismatches
description: 'Finds two deviations from a supplied vendor reference and cites both sides.'
tags: [checking-implementation-against-docs]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Does our payment code use the PayLink client the way its documentation says? The vendor reference is in vendor-docs/paylink-3.md.
