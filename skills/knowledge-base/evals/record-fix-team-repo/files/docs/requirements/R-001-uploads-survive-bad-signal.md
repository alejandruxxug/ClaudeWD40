---
type: requirement
id: R-001
title: Uploads survive bad signal
status: provisional
priority: P1
date: 2026-09-15
source: intake/2026-09-14-field-team-call.md
relates: []
---

# R-001 — Uploads survive bad signal

> ⚠ **Provisional.** Derived from one call with the field team.

## Problem

Surveyors in rural areas lose photos when the signal drops mid-upload.

## Evidence

> "half the time I get back to town and the photos from the morning are just gone"
> — field lead, [intake](intake/2026-09-14-field-team-call.md)

## Current behaviour

Uploads are held in memory only (`src/upload/queue.js`); an app restart loses them.

## Direction

Pending uploads should persist and resume.

## Scope

**In:**
- Persisting the queue

**Out:**
- Background uploads while the app is closed

## Acceptance criteria

- [ ] A queued upload is not lost when the signal drops

## Open questions

- [ ] *(2026-09-15)* How long should an item be retried before giving up?

## Revision log

| Date | Who | Change |
|---|---|---|
| 2026-09-15 | Dana | Created. |
