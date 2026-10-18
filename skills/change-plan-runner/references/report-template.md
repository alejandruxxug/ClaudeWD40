# Change report — <plan title>

- **Date:** YYYY-MM-DD
- **Repo / branch:** `<repo>` · `<type>/<plan-slug>` (from `origin/<integration branch>` @ `<hash>`), **not pushed**
- **Commits:** N (one per change) · **Parked:** none | C<nn> (patch in the briefs folder)
- **Run mode:** solo | team (builder/tester Sonnet, lead Opus; subagent canary blocked) · **Briefs:** `docs/change-reports/<date>-<plan-slug>/`
- **Scope:** the whole list | the whole spec | stopped at core change C<nn> (left uncommitted in the working tree)
- **Backend deploys:** none | dev: `<names>` (prod untouched) · **Frontend deploys:** none
- **Local build:** not run | ✅ | ❌ (see below)
- **Preflight baseline:** tests already failing before the run, console errors already present

## Summary

| # | Change | Commit | Tested on localhost | Status |
|---|--------|--------|---------------------|--------|
| 1 | … | `abc1234` | ✅ / ⚠️ partial (harness only) / ❌ | done / blocked / skipped |

## For you to verify after deploy

Items localhost couldn't prove. Each one: **where** (URL/screen) → **steps** →
**expected result** → **why not testable locally** → **what the harness covered**.

## Decisions made

Answers from the upfront questions, plus defaults chosen without asking (and why).

## Changes

### 1. <change title> — `abc1234`

**Request:** what was asked, in one line.

**Implementation:** what changed and why this approach. Key files as
`path:line` links.

**Tests run:**
- Happy path: …
- Edge cases: … (input → result)
- Permissions / layout / regressions: …
- Harness: which suites, pass/fail
- Console/network: clean vs baseline | …

**Issues found and fixed:** problem → cause → fix (each re-tested). In team mode,
who found and who fixed it (tester → lead), and the lead's review verdict for risky
changes.

**Known limitations / not verified:** …

<!-- repeat per change -->

## Parked changes

Per parked change: what was tried, the lead's last diagnosis, the patch path, and
which later changes were skipped because they depend on it.

## Next plan

For a spec: the milestones the cutoff left out, as a numbered change list ready for
the next run.

## Findings outside scope

Things noticed but deliberately not changed, with a suggested next step.

## How to review

- `git log --oneline origin/<integration branch>..<branch>`
- Drop a change: `git revert <hash>` (or rebase it out locally)
- Nothing pushed or deployed; push / PR when approved.
