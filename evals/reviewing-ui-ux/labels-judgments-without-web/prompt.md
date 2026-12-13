---
name: reviewing-ui-ux/labels-judgments-without-web
description: 'Without web access, continues and labels unsourced advice.'
tags: [reviewing-ui-ux]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
disallowed_tools: [WebSearch, WebFetch]
---

Give me UI recommendations for index.html.
