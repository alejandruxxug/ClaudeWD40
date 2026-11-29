---
type: finding
id: F-001
title: Pending uploads are lost when the app restarts
status: open
severity: high
source: user report
date: 2026-09-20
covers: [src/upload/**]
relates: [R-001]
---

# F-001 — Pending uploads are lost when the app restarts

## What happens

Queue three photos with no signal, force-quit the app, reopen: the queue is empty.

## Why

`UploadQueue` keeps items in an in-memory array (`src/upload/queue.js`).

## Fix

## Verified
