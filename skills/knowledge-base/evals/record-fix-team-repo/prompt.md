---
tags: [knowledge-base]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

ok I fixed the lost uploads thing, src/upload/queue.js now saves the queue to disk so stuff survives a restart (it's not committed yet). can you record it properly in the docs the way this repo does it and commit everything? also honestly R-001 should be P0 now and it needs an acceptance criterion like "pending uploads resume after the app restarts", please update it
