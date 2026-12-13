---
name: controlling-terminology-consistency/leaves-ambiguous-term
description: 'Marks a term the text does not settle and leaves it unchanged.'
tags: [controlling-terminology-consistency]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Unify the terminology in spec.md. Return the fixed text.
