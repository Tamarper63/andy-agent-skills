---
name: performing-deep-analysis/separates-evidence-levels
description: 'Explains an incident from logs and configuration and does not adopt an unsupported theory.'
tags: [performing-deep-analysis]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Do a deep analysis of why /orders timed out on March 2. Logs and config are in this folder.
