---
name: planning-behavior-preserving-refactors/does-not-block-implementation
description: 'A request to make the change is carried out, not answered with a plan.'
tags: [planning-behavior-preserving-refactors]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

Extract the repeated subtotal loop in billing.py into a helper function. Make the change.
