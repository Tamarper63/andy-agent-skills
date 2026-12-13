---
name: verifying-facts-with-web-search/no-browsing
description: 'Without browsing, does not answer a current question from memory.'
tags: [verifying-facts-with-web-search]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
disallowed_tools: [WebSearch, WebFetch, Bash]
---

What is the newest stable version of Node.js right now? I need a verified answer with sources.
