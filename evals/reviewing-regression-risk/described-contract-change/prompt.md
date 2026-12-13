---
name: reviewing-regression-risk/described-contract-change
description: 'Assesses a change that is only described.'
tags: [reviewing-regression-risk]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch]
---

We are about to rename the field `user_id` to `userId` in the JSON response of GET /orders, and we are releasing the backend before the mobile app. What is the regression risk?
