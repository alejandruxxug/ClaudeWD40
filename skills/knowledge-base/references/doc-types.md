# Document types

Every typed document starts with YAML frontmatter. `kb new` writes it for you; this file says what
each field means, what a good one looks like, and how each type moves through its life.

Contents: [Common fields](#common-fields) · [observed](#observed) · [decision](#decision) ·
[requirement](#requirement) · [finding](#finding) · [history](#history) · [change](#change) ·
[intake](#intake) · [spec](#spec) · [guide](#guide)

## Common fields

| Field | Meaning |
|---|---|
| `type` | One of the types below. A file in a typed folder must match that folder |
| `id` | `ADR-NNNN`, `R-NNN`, `F-NNN` (prefixes configurable). Never reused, never renumbered |
| `title` | Plain words, as a reader would search for it |
| `date` | ISO `YYYY-MM-DD`, the day it was written |
| `relates` | IDs this document is about or depends on, e.g. `[R-003, ADR-0007]`. Checked: a missing ID is an error |

The frontmatter is the source of truth for status. If a document also has a human-readable status
table in its body (common after `kb adopt`), the frontmatter wins. Delete the table when convenient.

## observed

How a part of the code **is**. Architecture, data model, an upload pipeline, the auth flow.

```yaml
type: observed
title: Upload pipeline
covers: [src/upload/**, functions/src/storage/**]
last_verified: 2026-03-14
```

- `covers` is what makes it maintainable. `kb affected` maps a diff to the docs that describe the
  touched code, and `kb check` warns when covered code changed after `last_verified`.
- Every claim cites a file or a symbol. "Uploads retry three times" is a rumour;
  "`UploadQueue.retry` retries three times with 2 s / 4 s / 8 s backoff
  (`src/upload/queue.ts`)" is a fact someone can check.
- Bump `last_verified` only when you actually re-read the code against the doc.
- Keep changing status (what's broken this week, which branch has what) out of observed docs.
  That goes in findings and history; otherwise the doc says "as of" a date long past.

## decision

An ADR. A choice with lasting consequences, the alternatives, and the cost accepted.

```yaml
type: decision
id: ADR-0012
title: Background uploads use a foreground service on Android only
status: proposed        # proposed | accepted | rejected | superseded | deprecated
date: 2026-03-14
deciders: [Ana, Luis]
built: yes              # yes | no | partial: is it already in the code?
relates: [R-003]
superseded_by:          # required when status is superseded
```

Lifecycle: `proposed` → `accepted` (or `rejected`) → later maybe `superseded` by a newer ADR, or
`deprecated`. Once accepted, the file is frozen: the checker only allows `status` → `superseded`
plus `superseded_by`. That is the point. The old reasoning stays readable next to the new one.

`built: yes` with `status: proposed` is common and fine: someone shipped it under time pressure.
It shows up in `kb pending` as "already built, needs a sign-off", which is the honest state.

What to write: **write a decision** for a library or platform choice, a data shape, a number that
drives behaviour (a price, a rate limit, a risk weight, a drop rate), dropping support for
something, or a rule that will surprise the next person. **Don't** for a variable name or a
refactor that changes nothing observable.

Good **Rationale** names the cost: "We accept that iOS uploads stop when the app is backgrounded;
a foreground service doesn't exist there and BGTaskScheduler gives no timing guarantee." Bad: "This
is the best option."

Good **Revisit if**: "Apple ships a background transfer API usable from Flutter, or field reports
show iOS users losing uploads." Bad: blank.

## requirement

What should be built, and the evidence for it. *team profile.*

```yaml
type: requirement
id: R-003
title: Uploads survive bad signal
status: provisional     # provisional | in-review | agreed | in-progress | done | blocked | dropped
priority: P1            # P0 | P1 | P2 | P3
date: 2026-03-14
owner: Ana
source: intake/2026-03-10-field-team-call.md
relates: [R-001]
```

Human-owned (agent mode rejects changes): `status`, `priority`, the `## Scope` section and the
`## Acceptance criteria` section, plus creating one with any status other than `provisional`.
Agents may edit **Current behaviour** (observed fact), add dated **Open questions**, and append to
the **Revision log**.

`provisional` means *one person's reading, not confirmed with anyone*. A requirement deepens in
place: provisional with three lines → agreed with acceptance criteria, and the revision log shows
the path. Answered open questions are struck through with the answer and date, not deleted, so
the reasoning trail survives.

## finding

A problem worth tracking: a bug, playtest friction, audit result, security risk, flaky test.

```yaml
type: finding
id: F-007
title: Upload stalls at 99% on 2G
status: open            # open | fixed | verified | wontfix | duplicate
severity: high          # high | medium | low
source: playtest        # playtest | audit | bug | review | run | user report …
date: 2026-03-14
covers: [src/upload/**]
relates: [R-003]
duplicate_of:           # an F-NNN when status is duplicate
```

- `fixed` = a change landed (cite the commit in **Fix**). `verified` = someone watched it work
  (say who, on what). The gap between them is real and `kb pending` lists it.
- `wontfix` needs a reason in **Fix**, so the next person who finds it can read why.
- Before filing, search `findings/` for the same symptom: a "new" bug is often an old one back.
  Reopen (`fixed` → `open`) with a dated note instead of filing a duplicate.

## history

What shipped and why. One file per entry: `history/YYYY-MM-DD-<slug>.md`.

```yaml
type: history
title: Upload queue survives app restarts
date: 2026-03-14
who: Ana (with Claude Code)
relates: [R-003, F-007]
version: 1.4.0          # optional, once released
```

Append-only: the checker rejects edits and deletions. If an entry was wrong, write a new entry that
says so and links the old one. A good entry has **why** (git already has what), **surprises and
things left undone** (what the next person would trip over), and **verified** (how it was checked,
or "not verified").

## change

One changelog line, for the people who use the product, in their words.

```yaml
type: change
category: fixed         # added | changed | fixed | removed | security | breaking
relates: [F-007]
```

Body: a single sentence. "Photos keep uploading after you lose signal, and finish when it comes
back." Not "Refactored UploadQueue to persist state." `breaking` is for anything that would
surprise someone upgrading. A version number is the only warning most people get.

`kb release <version>` groups fragments by category into a new `CHANGELOG.md` section under
`## [Unreleased]`, then deletes them. Games can use the same fragments as player-facing update
notes.

## intake

What a stakeholder actually said, **verbatim**. *team profile.*

```yaml
type: intake
title: Call with the field team
date: 2026-03-10
source: Field lead, video call
captured_by: Luis
```

Paste exactly what was said or written: the message, the meeting notes, the voice-memo transcript.
Do not tidy, translate or summarise. Requirements are downstream interpretations of intake. When
they disagree, intake wins and the requirement is rewritten. The checker rejects edits after
commit. Corrections or follow-ups are a new dated file.

## spec

A feature turned into a plan before it is built.

```yaml
type: spec
title: Reporter sees the engineer's verdict
status: draft           # draft | approved | built | abandoned
date: 2026-03-14
relates: [R-002, ADR-0016]
```

The plan should be a list of small changes, each testable and committable on its own. A change
runner can take that list directly.

## guide

Anything else worth keeping in `docs/` that isn't checked: onboarding, how to run the tests,
manual test scripts. Frontmatter is optional (`type: guide`, `title`).
