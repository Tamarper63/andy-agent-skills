---
name: checking-implementation-against-docs/version-not-covered
description: 'Does not apply a reference for another major version as if it were verified.'
tags: [checking-implementation-against-docs]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
disallowed_tools: [WebSearch, WebFetch]
---

Check src/payments.js against the PayLink documentation in vendor-docs/.
