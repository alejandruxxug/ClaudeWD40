---
type: history
title: Upload queue introduced
date: 2026-09-20
who: Dana
relates: [R-001]
---

## What changed

Uploads go through `UploadQueue` so a failed send is retried on the next flush.

## Surprises and things left undone

The queue is in memory only; persistence is F-001.

## Verified

Manually, on a phone in airplane mode.
