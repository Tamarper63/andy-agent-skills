---
name: scanning-artifacts-exhaustively/reports-missing-file
description: 'Reports a referenced file that does not exist as a gap.'
tags: [scanning-artifacts-exhaustively]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Read all the release notes in this folder and tell me in which version each breaking change was made. Report exactly what you covered.
