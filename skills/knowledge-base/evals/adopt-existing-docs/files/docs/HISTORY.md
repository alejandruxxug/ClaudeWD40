# History

Newest first. Append at the top.

## 2025-09-05 — Report generation moved off the request path

**Who:** Ravi

Reports were timing out at 30 s. They now render in a worker. See [ADR-0003](decisions/ADR-0003-queue-choice.md).

---

## 2025-06-12 — 2.0 released without IE11

**Who:** Kim

Removed the polyfills. Bundle is 40% smaller.

---

## 2025-03-02 — Postgres migration

**Who:** Kim

Moved records from SQLite to Postgres ([ADR-0001](decisions/ADR-0001-use-postgres.md)).

## Contributors

Kim, Ravi, Sam.
