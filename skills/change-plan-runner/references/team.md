# Team mode: the orchestrator's playbook

The main session is the **orchestrator**. It plans, writes a brief per change,
starts a **fresh** subagent for each step, relays reports, commits and writes the
report. It doesn't build or test itself, except in the fast lane.

| Agent | Model | Does | Never |
|---|---|---|---|
| `cpr-builder` | Sonnet | Implements one change from its brief, runs the affected tests | Browser, dev server, commits, files outside the brief |
| `cpr-tester` | Sonnet | Runs the brief's test steps on localhost in Chrome, hunts edge cases, reads console and network | Edits files, git |
| `cpr-lead` | Opus | Confirms issues, measures the root cause, **fixes**; reviews risky diffs | Commits |

## Why it's shaped like this

| Choice | Why |
|---|---|
| Opus diagnoses and fixes, Sonnet builds and tests | Root-cause work is where the bigger model pays off; implementing a clear brief and running steps isn't |
| A fresh agent per step | Long-lived agents fill their context with old diffs and start guessing. On a long run the orchestrator's own context stays small too: it holds briefs and reports, not file dumps |
| **One agent at a time** | One browser, one dev server, one emulator. The dev server hot-reloads every edit, so a builder working on change N+1 changes the app under the tester's feet on change N. Serial is the rule, not a preference |
| Briefs as files | The brief is the agent's whole memory, the audit trail of what each commit was meant to do, and the report's source |
| Only the orchestrator commits | Commits by path, one per change, in order |
| Two failed fix rounds → park the change | Past that point the brief or the plan is wrong, and the user isn't there to say which |

## The loop for one change

1. Write the brief (template below) to
   `docs/change-reports/YYYY-MM-DD-<plan-slug>/C<nn>-<name>.md`.
2. `cpr-builder` with the brief's path. Read its report; if it stopped for a file
   outside the brief, widen the brief or decide yourself, then start a new builder.
3. `cpr-tester` with the brief's path and the builder's "how to see it".
4. Route the tester's issues:

   | Tester says | Goes to |
   |---|---|
   | All ✅ | Step 6 (or step 5 for a risky change) |
   | `BUG`, `WEIRD`, `VISUAL` | `cpr-lead` with the issue text **unchanged** and the brief path. Paraphrasing loses the repro details |
   | Browser tools failing | Reconnect yourself (the preflight browser rows, `list_connected_browsers`); still failing → skip the browser tests, harness-only, flagged in the report; try again at the next change |

   Then a fresh `cpr-tester`: the failed steps plus the happy path. Fixes break things.
5. **Risky changes** (who can see or do what, data writes or deletes, money, mail,
   anything hard to undo) get a `cpr-lead` review of the diff before commit, even when
   the tester is green.
6. Commit the change's files by path, fill the brief's Result section, narrate one
   line, next change.

**Parking a change** after two failed fix rounds: save the attempt
(`git diff > <brief folder>/C<nn>-attempt.patch`, plus copies of new files), restore
its files (`git checkout -- <files>`, `rm` the new ones), mark it ⛔ in the report
with the lead's last diagnosis, and skip the changes that depend on it. Independent
changes go on.

A **core** change (one most of the remaining plan builds on, marked in the approved
list) isn't parked: the run **stops** there. Save the patch, leave the change in the
working tree uncommitted, and write the report with what's left and why it stopped.

## Fast lane

One file, a few lines, nothing risky (copy text, a color, a label, a constant): the
orchestrator edits, runs the affected test, checks it in Chrome itself and commits.
Every fresh agent re-reads `CLAUDE.md` and the code; that's worth it for a feature,
wasteful for a typo.

## Brief template

```markdown
# C03: Export button on the orders list

Plan: <plan title> · Change 3/7 · Depends on: C01 · Risky: no

## Goal
One sentence: what a user can do after this change that they couldn't before.

## Decisions
The question-round answers and defaults that apply to this change.

## Files allowed
- src/components/orders/OrdersList.js
- src/services/backend/OrderService.js (add exportOrders)
- functions-tests/ordersExport.test.js (new)

## Must follow
Project conventions that matter here (permission gating, code language, UI copy
language, config pattern), with where they're written down.

## Done when
- Clicking "Exportar" downloads a CSV with exactly the rows the list shows.
- A user without `orders.export` doesn't see the button, and the backend refuses with 403.

## Harness
- `npm test -- OrdersList` · `npm run test:functions -- ordersExport`
- Already failing before the run: src/App.test.js

## Environment (for the tester)
- Dev server: http://localhost:3000 · local backend: :3005 (emulator data)
- Tab 1234: ADMIN (admin@test) · Tab 1235: USER (user@test)
- Console baseline: 2 known warnings (React Router future flags)
- Writes allowed: only `[TEST]` records on the emulator

## Test steps (tester)
1. ADMIN → Pedidos → filter "Vencidos" → Exportar → expect a CSV with the same 12 rows
2. Same with an empty filter result → expect the button disabled, no request
3. USER → Pedidos → expect no Exportar button; call the endpoint from the console → 403

## Result
(orchestrator fills: builder notes, tester verdict per step, lead diagnosis/fix, commit hash)
```
