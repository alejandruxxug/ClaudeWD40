---
type: observed
title: Upload pipeline
covers: [src/upload/**]
last_verified: 2026-10-01
---

# Upload pipeline

`UploadQueue` (`src/upload/queue.js`) holds pending uploads **in memory**. `flush()` sends each
item and removes it on success; a failure increments `tries` and leaves it queued. Nothing is
persisted: if the app restarts, every pending upload is lost (see F-001).
