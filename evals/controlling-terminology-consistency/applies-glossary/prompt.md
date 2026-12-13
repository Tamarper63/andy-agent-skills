---
name: controlling-terminology-consistency/applies-glossary
description: 'Applies a supplied glossary and keeps the claims.'
tags: [controlling-terminology-consistency]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

The terms in policy.md are all over the place. Make them consistent with glossary.md and show me the corrected text.
