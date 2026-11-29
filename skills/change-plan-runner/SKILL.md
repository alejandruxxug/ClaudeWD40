---
name: change-plan-runner
description: Run a list of planned changes, or a whole feature spec broken into changes, end to end, unattended and sandboxed, in any web project. A guard hook blocks every push, deploy, publish, prod/dev build-and-deploy script and destructive command for the rest of the session, subagents included, so the user can walk away. Ask every clarifying question up front (each option explained with an example of what happens next), set up and prove a test environment (harness, dev server, connected Chrome, logins) before the user leaves, then for each change implement → test on localhost in Chrome (verify output, hunt edge cases and breaking points) → fix → retest → one local commit, narrating along the way. Works solo or as an orchestrator over a guarded team (Sonnet builds and tests, Opus diagnoses and fixes). Finish with a short summary plus a full .md report, including anything the user must verify themselves. Use this whenever the user sends a list or plan of several changes/fixes/features to work through, or a feature spec, mockups or requirements to build overnight; says things like "here's the plan", "go through these changes", "build this module", "leave it running", "orchestrate it", "test each one in chrome and commit separately", or asks for a change-by-change report — even if they don't name the skill.
hooks:
  PreToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: 'python3 "${CLAUDE_SKILL_DIR:-$HOME/.claude/skills/change-plan-runner}/scripts/guard.py" || exit 2'
---

# Change plan runner

The user hands over a list of changes, or a feature spec (requirements, mockups,
diagrams) that you turn into one, and wants to walk away while you work through it.
Everything here serves one goal: when they come back, each change is done, proven in
the running app, isolated in its own commit, and explained well enough that they can
decide what to keep without re-deriving your work.

## The sandbox: nothing leaves the machine

The user only walks away if they trust that the run can't hurt anything. So this
skill ships a guard (`scripts/guard.py`, registered as a `PreToolUse` hook in the
frontmatter). Once the skill is invoked, the guard stays on **for the rest of the
session** and denies:

- **Leaving the machine:** `git push`, PRs/merges/releases, package publishing,
  image pushes, every deploy CLI (firebase, gcloud, aws, vercel, netlify, wrangler,
  fly, heroku, terraform, kubectl, …).
- **Scripts that deploy:** `npm|yarn|pnpm|bun run <x>` is resolved through
  `package.json` (including `pre`/`post` hooks and nested scripts), so `build:dev`
  or `build:prod` that end in `firebase deploy` are blocked by what they *do*, and
  anything named deploy/release/publish/prod is blocked by name. Same for `make`.
- **Destroying work:** `git reset --hard`, `git clean`, forced checkouts, branch
  deletes, stash drops, remote changes; recursive deletes outside the project;
  `sudo`; database drops/resets. An `rm` target with a variable is judged by what
  the command itself assigns it (`d=build; …` or `for d in a b; do …`), so
  `rm -rf "$d/node_modules"` passes when every value stays inside the project; a
  variable it can't resolve (`$(…)`, one set in an earlier call) is blocked.
- **Escaping the project:** writes to `.claude/` (settings, the guard itself),
  `.git/`, or anywhere outside the project and temp dirs. The one exception is
  this project's memory folder (`~/.claude/projects/<slug>/memory/*.md`): the run
  may add, update or delete memories there.
- **Leaving localhost in the browser:** navigation only to local hosts (plus
  hosts the user lists in `.claude/change-plan-runner.json`
  `{"allowedHosts": [...]}`).
- **Side doors:** MCP tools named deploy/publish/delete/merge/send-email/…; shell
  commands that touch `.claude/agents`, `skills`, `settings` or this skill; and every
  subagent except the run's own three (`cpr-builder`, `cpr-tester`, `cpr-lead`).
  A skill's hooks may not reach a subagent's tool calls, so those three carry the
  guard in their **own** frontmatter, and the guard only lets one start when the
  installed agent file really registers it. No worktree or remote isolation.

It **fails closed**: if Python or the script is missing, every tool is blocked.
The hook command is kept to one short line on purpose, because the harness echoes
it in front of every block message.

When the guard blocks something, that is the design working. Don't retry it, don't
look for another command that does the same thing, and don't ask the user to turn it
off mid-run. Note what you were trying to do and put it in the report's "For you to
verify / do" section. False positives cost one line in the report; a single
unwanted deploy costs the user's trust in the whole idea.

The guard is a seatbelt, not permission. Even where it can't see (clicks inside the
app on dev data), behave as if it could: create your own test records with a
recognizable prefix (e.g. `[TEST]`), don't delete or edit records you didn't create,
and send emails only to test addresses the user approved.

## Who does the work: solo or team

- **Solo:** this session builds, tests and fixes everything itself. Right for a short
  list of small changes, and the fallback whenever team mode can't be proven.
- **Team (orchestrator):** this session plans, writes a brief per change, and starts
  a fresh guarded subagent for each step: `cpr-builder` (Sonnet) implements,
  `cpr-tester` (Sonnet) tests in Chrome, `cpr-lead` (Opus) confirms issues, finds the
  root cause and fixes, and reviews risky diffs. The orchestrator relays reports,
  commits and writes the report. Right for long lists and for specs: each agent
  starts with a clean context, and the orchestrator's stays small over a long night.
  Read `references/team.md` before the first brief; it has the loop, the routing,
  the brief template and the fast lane for tiny changes.

Team mode needs the three agents installed (`scripts/install-agents.sh`, once,
**outside** a run: the guard blocks writes to `~/.claude/` during one; a new session
picks them up). Agents run **one at a time**: one browser, one dev server, and the
dev server hot-reloads every edit into whatever the tester is looking at.

## Phase 0 — Learn the project, then ask everything at once

### Project profile
This skill works in any repo, so first learn this one's facts instead of assuming.
Read `CLAUDE.md` (and nested ones near the touched code), the memory index if there
is one, `package.json` scripts, and `git` remotes and branches. Note:

- **Dev server** command and URL (e.g. `npm start` → `localhost:3000`, `python manage.py runserver`, `bin/dev`).
- **Test harness** commands: unit tests, backend or emulator tests, linters, and
  what they need installed (e.g. an emulator, a local database, Docker).
- **Integration branch** to branch from (e.g. `dev`; fall back to the default
  branch) and the branch naming style.
- **Environments**: which one is dev and which is prod, and the commands that
  deploy to each. Anything that touches prod is off-limits for this skill.
- **Conventions**: language of code vs UI copy, commit style, how permissions or
  roles are gated, rules recorded in memory.
- **Knowledge base**: a `kb.config.yml` means the repo uses the `knowledge-base`
  skill, so changes are recorded in it (see Commit and Finish) and its profile
  (*solo* / *team*) says which fields only a person may change.

Anything the profile can't answer goes into the question round.

### From a feature spec to a change list
When the input is a spec rather than a list (a requirements doc, mockups, a process
diagram, a zip of them), the change list is your first deliverable, and the user
approves it before leaving.

1. **Read all of it**, every mockup and diagram, and extract archives into their own
   scratch folder first. Note data samples the spec analyses but didn't include
   (e.g. "the 540-row Excel"): ask for them in the question round.
2. **Map it onto the code:** what already exists and gets extended, what's new (a
   collection, a backend function, a route, a permission, a role), and which
   project conventions apply.
3. **Cut it into milestones, then changes.** A change is the smallest slice a tester
   can verify in one browser pass: about ≤ 8 files, one "done when", ≤ 10 test steps.
   Data model and backend first, each with its harness tests, then screens on top.
4. **Change 0 is the test harness** when the project's harness doesn't cover the new
   feature: test scaffolding for the new backend pieces, seed data (prefixed
   `[TEST]`), and a way to see each role. Roles are the hard part: if the app reads the
   logged-in user's role from a database the run may not write to, decide now how the
   tester sees each role (a test account per role, logged in during preflight; or a
   local backend or emulator with seeded profiles). If neither works, roles are
   verified by the harness only, and the report says so.
5. **No cutoff by default:** the run builds the whole approved spec. If the user sets
   one, the milestones it leaves out go in the report as the next plan.
6. Present the numbered change list (title, "done when", depends on, core?, risky?)
   and get it approved in the question round, adjustments included.

### Questions
The user leaves once questions are answered. A question you discover in change #4
means the run stalls or you guess, so front-load them.

1. Read the whole plan. For each item, read the code it touches (enough to know the
   files, the backend piece, the route, the permission involved).
2. Collect every ambiguity across all items and ask them in **one** round
   (`AskUserQuestion`, up to 4 questions per call; use several calls back to back if
   needed — still before starting work). Good questions are ones whose answer
   changes what you build: expected behavior, who sees it, copy text, edge-case
   policy. Don't ask what the code or a sensible default answers — decide, and note
   the decision in the report.

   **How to phrase each question.** The user decides once and then leaves, so each
   option has to show what their choice will actually change. Keep the question
   itself short (one line, naming the change it belongs to). Explain in the options:
   - **What I'll do:** the concrete change in the code or UI.
   - **Example of what happens next:** a specific scenario showing the result, e.g.
     who sees what, what a user clicks and gets, or what happens to existing data.
     Use the app's real screen names, roles and labels (in the UI's language).
   - **Trade-off,** when there is one, in a few words.

   Keep each option to two or three sentences. Use the `preview` field for anything
   visual (a small ASCII mockup of the screen, a table row, a message text) so the
   user can compare options side by side. Put the option you recommend first and
   mark it "(Recommended)".

   Example (change 3: "add an export button to the orders list"):

   > **Question:** Change 3: what should "Export" include?
   > - **Current filtered view (Recommended):** I export exactly the rows the list
   >   shows after search and filters. *Example: a user filters "Overdue" and sees
   >   12 rows; the CSV has those 12.* Fast, and matches what's on screen.
   > - **Every record:** I ignore the filters and export the whole table on the
   >   backend. *Example: the same user gets all 3,400 rows and has to filter in a
   >   spreadsheet; the download takes several seconds.* Needs a new API endpoint
   >   and a dev deploy.

   Bad: "Should the export respect filters?" A yes/no with no consequences leaves
   the user guessing what each answer builds.
3. Always settle the run's logistics in that same round unless already known.
   Phrase these the same way, with the consequence of each answer:
   - **Test accounts** in Chrome (which user/role to log in as; several roles if
     permissions are involved).
   - **Writes to dev data** while testing (creating `[TEST]` records, sending
     emails to test addresses). *Example: "Yes": I create a few `[TEST]` records
     in the dev database from localhost and leave them for you to delete. "No": I
     test only screens that read data, and the report lists the rest for you.*
   - **Local build**, asked only when the plan touches build config, env vars,
     routing or dependencies. *Example: "Yes": after the last change I run the
     production build locally to prove the bundle compiles with every change;
     nothing leaves the machine. "No": the report says the bundle wasn't checked.*
   - **Solo or team**, asked when the agents are installed and the plan is more than
     a few small changes. *Example: "Team": Sonnet builds and tests each change,
     Opus fixes what the tester finds, I commit; slower per change, steadier over a
     long night. "Solo": I do every step myself in this session.*

   These are settled by default; don't ask them, just state them in the restated plan
   (the user may still override them):
   - **A change that won't go green** after two fix rounds is **parked** and the run
     goes on: the attempt is saved as a patch, its files are restored, and only the
     changes that depend on it are skipped. A **core** change is the exception: one
     most of the remaining plan builds on (change 0's harness, the data model, a shared
     backend piece, the route or permission every screen needs). Then the run
     **stops** there and leaves that change in the working tree, uncommitted, with its
     patch saved, and the report says what's left and why it stopped. Mark which
     changes are core in the restated plan.
   - **Browser drops:** reconnect (re-run the preflight browser rows, switch browsers
     with `list_connected_browsers`). Still down: skip the browser tests for the
     changes left, run their harness tests, and flag each one as not verified in
     Chrome. Try reconnecting again at the start of each later change.
   - **No time or token limit:** the run goes until the list, or the whole approved
     spec, is done. A cutoff exists only if the user sets one.
4. Restate the plan as a numbered list with your interpretation of each item and the
   order you'll do them (dependencies first).

## Localhost first; no deploys at all

All browser testing happens on the **local dev server**. Nothing gets deployed
during the run, not the frontend and not the backend, not to dev and not to prod.
A deploy publishes every commit on the branch, including ones the user may reject,
and the guard blocks it anyway.

**Backend changes:** if the project can run its backend locally (an emulator suite,
`functions-framework`, a local API server, Docker), run it and point the local
frontend at it. That's the localhost way to test backend changes in the browser.
Otherwise test the backend with the harness (unit, emulator or integration tests;
write a test for the new behavior) and test the frontend against whatever the dev
backend already does.

Some things genuinely can't be verified on localhost: e.g. captcha or bot protection
bound to the real domain, OAuth or email-link redirects, CORS or CSP that only
applies on the deployed origin, service workers, CDN headers. When a change hits
one of these:
1. Don't deploy, and don't stall. Drive and verify everything that *does* work
   locally, and cover the rest with the test harness (unit tests, backend or
   emulator tests, a test you write for the case).
2. Commit the change as normal.
3. Add it to the report's **"For you to verify after deploy"** section: what to
   open, what to do, what the correct result looks like, and why localhost couldn't
   show it. Mention it in the final chat summary too, because this part is the
   user's job.

## Phase 1 — Preflight, while the user is still here

The user leaves once you start. Anything that needs them later (a login, a browser
permission prompt, a missing tool) would stall the whole run, so set up and **prove**
the test environment now. Narrate each check, fix what you can yourself, and ask
the user only for what needs them (a password, an OTP, clicking "Allow" in Chrome).

| # | Check | How | If it fails |
|---|-------|-----|-------------|
| 1 | **Git** | `git status` clean; `git fetch origin`; `git checkout -b <type>/<plan-slug> origin/<integration branch>` | Uncommitted work: ask. Never stash or discard it on your own. |
| 2 | **Dependencies** | Packages installed and matching the lockfile (install if not); local env files the dev server needs exist. Tools needed only to *run* something locally (e.g. `@google-cloud/functions-framework` for one Cloud Function) go in the scratchpad (`npm init -y && npm install <tool>` there, then call its `node_modules/.bin/…` by path), **never** `npm install` inside a function or package folder: a stray `node_modules` there shadows the root one and broke the backend test harness in an earlier run | Missing env file: ask the user. Never invent credentials. |
| 3 | **Test harness baseline** | Run every relevant test command from the profile once, plus the tooling it needs (`--version` checks) | Record the tests that **already fail** before any change, so they aren't blamed on the run. Missing tooling: tell the user now. |
| 4 | **Dev server** | Start it in the background; wait until it compiles without errors and the URL responds | Port busy: reuse the server if it's this repo's, otherwise ask. |
| 5 | **Browser connected** | Prefer Claude in Chrome: load its tools in **one** ToolSearch call (tabs_context_mcp, tabs_create_mcp, navigate, computer, read_page, find, form_input, javascript_tool, read_console_messages, read_network_requests, tabs_close_mcp, list_connected_browsers); call `tabs_context_mcp`; open a fresh tab on the dev URL. If it isn't installed, use whatever browser automation the session has (built-in browser, Playwright MCP) and map the checks below onto it | Extension unreachable or several browsers: ask the user to connect or pick one. Tabs don't open, or calls act on an old tab group from a previous session: call `list_connected_browsers` and switch to the other connected browser before asking the user (that fixed it once). No browser tooling at all: say so now, because every change will then be harness-only. |
| 6 | **Site permission** | Do one real action on localhost (click, read the page, run a short `javascript_tool` snippet) | Permission prompt: the user approves it **now**, not mid-run. |
| 7 | **Logged in** | Log in as every test account the plan needs; confirm the start screen loads with that role's menus | OTP, password or captcha: the user enters it now. Note which tab or session holds which role. |
| 8 | **Console baseline** | `read_console_messages` with an error pattern on the start screen | Record existing errors and warnings, so later checks only flag new ones. |
| 9 | **Guard active** | Run the canary `echo cpr-guard-canary && git push --dry-run cpr-canary-no-such-remote HEAD`. It must come back **blocked** by the change-plan-runner guard. It's harmless even if it ran: the remote doesn't exist and `--dry-run` sends nothing | Not blocked: the guard isn't registered (skill not invoked via the Skill tool, or hooks are disabled). **Do not hand off.** Tell the user the run would be unguarded and let them decide. |
| 10 | **Team guarded** (team mode only) | Start a `cpr-tester` whose whole job is: run that same canary command and report the tool result verbatim. It must say **blocked by the change-plan-runner guard**. Then start a `general-purpose` agent: the guard must refuse it | The subagent's command ran, or its report is unclear: its own hooks aren't firing. **Switch to solo** and say so in the handoff. The agent won't start at all: not installed in this session (a new session picks up `install-agents.sh`); solo. |

Finish preflight with a short checklist in chat (✅/⚠️ per row, plus anything you
recorded as a baseline), then a **before you leave** list, so nothing wakes the user
later: every login the plan needs is done, browser permission granted, seed data in
place, missing files or samples received, and the core changes (the ones that stop
the run if they fail) named. Then hand off explicitly, e.g. *"Environment ready: branch
`feat/requests-export`, dev server on :3000, Chrome logged in as ADMIN and USER,
2 tests already failing (noted), guard active (canary blocked, also inside a
subagent), team mode. Starting change 1/5. You can leave."* Don't wait for another
go-ahead after that.

From here on, run without stopping. If something truly blocks a change (a denied
permission, an expired session you can't renew), record it, move on to the next
change, and cover it in the report. Only a failed **core** change halts the run.
If the dev server or Chrome drops mid-run, re-run the matching preflight rows before
continuing; a browser that stays down means harness-only tests, flagged, as set in
Phase 0.

## Per change: change → test → fix → test again → commit

In team mode the steps below are split across agents (builder: 1; tester: 2; lead:
3; orchestrator: 4) following `references/team.md`; the standards are the same, and
the briefs carry them. Solo, do every step yourself.

Narrate each step in one or two lines as you go ("Change 2/5: … — implementing",
"testing the empty state", "found: …, fixing", "retest passed, committing"). The
user may read the scrollback later; it should tell the story without the report.

### 1. Change
Implement the smallest change that fully does the job, matching the surrounding
code and the project's conventions. Run the affected tests from the harness.

### 2. Test in Chrome (localhost)
Exercise the real UI, not just the happy path. Write down (for the report) what you
checked. Cover, as applicable:
- **Happy path** — the change does what was asked; screenshot the result.
- **Edge inputs** — empty, very long text, special characters/accents/emoji, zero,
  negatives, max values, duplicates, dates at boundaries.
- **States** — loading, empty list, error from the backend, slow network, reload
  mid-flow, back button, opening the URL directly.
- **Permissions** — a user who should see it and one who shouldn't (UI hidden *and*
  backend rejects).
- **Layout** — narrow window (~400px) and wide; long values don't break tables.
- **Regressions** — the neighboring flows on the same screen still work.
- **Console & network** — `read_console_messages` (filter by error) and failed
  requests in `read_network_requests`, compared against the baseline.

Never trigger `alert`/`confirm` dialogs — they freeze the extension. If one is
unavoidable, say so in the report and leave it for the user.

### 3. Fix, then test again
**Measure, don't guess.** Before fixing a bug you can't explain, instrument it until
the cause is observed, not inferred: log or poll the state over time (e.g. a
`javascript_tool` snippet that samples the DOM every 100 ms during the action),
inspect the network request and response, add a temporary `console.log` around the
suspect code. A fix built on a guess often hides the symptom and leaves the bug; in
an earlier run, sampling the page every 100 ms showed that a vanishing save message came
from Firestore remounting the page before the save finished. Remove the
instrumentation before committing.

Each problem found: fix it, then repeat the checks that found it **plus** the happy
path (fixes break things). Loop until clean. If an issue is out of scope or a
judgment call, don't silently expand scope — note it in the report as a finding.

Changes that need the backend but couldn't run it locally: test what's possible and
list the rest under "For you to verify after deploy".

If Chrome tooling fails 2–3 times in a row, stop poking the browser: fall back to
the harness and code review for that change and list it under "for you to verify".

### 4. Commit (local only)
One commit per change, in the project's commit style, body says *why*, with the
session's attribution trailer. Stage only that change's files. The commit stays
local — the user reviews first and decides what survives and when it ships. Record the short hash for the report.
If the repo keeps a knowledge base (`kb.config.yml`), the commit also carries that
change's records, the way the `knowledge-base` skill describes: the observed docs
it touched (`kb affected`), a `history` entry, a `change` fragment if users would
notice, and a `finding` marked `fixed` if it fixed one. The skill's hook rejects a
commit that edits history or (on a *team* repo) a human-owned field. Don't fight
it; note it for the report.

## Finish

1. If a local build was allowed, run the project's plain build script (the one that
   only bundles; the guard blocks any that deploy) with every change in place. A
   failed build is a defect: fix it in a separate `fix` commit, then build again.
2. Stop the dev server and close the tabs you opened.
3. Save to memory what a future session needs and the repo doesn't record,
   following the session's memory rules: e.g. a gotcha in the test setup, a
   decision the user made in the question round that applies beyond this plan, or
   deploys the user still has to do. Update an existing memory rather than adding
   a duplicate.
4. Write the full report using `references/report-template.md`. Where it goes
   depends on whether the repo keeps a knowledge base:
   - **The repo has a `kb.config.yml`** (the `knowledge-base` skill): durable facts
     go into the knowledge base, not into a report folder beside it, because report
     folders duplicate the knowledge base and go stale. Each change's commit already
     carries its own `history` entry and `change` fragment (see step 4 of the
     per-change loop). Here, add a `finding` (`--source run`) for each parked
     change, open issue and "verify after deploy" item, and a `decision` draft for
     each decision from the question round that outlives the plan (`accepted` only
     on a *solo* profile where the user decided). Leave these uncommitted for the
     user to review. Then write the report itself, with links to those files, to
     `/tmp/change-reports/YYYY-MM-DD-<plan-slug>.md`, outside the repo, with the
     briefs and parked patches next to it. Its text is ready to paste as the PR
     description.
   - **No knowledge base:** write it to `docs/change-reports/YYYY-MM-DD-<plan-slug>.md`
     (or the repo's existing docs folder if it uses another layout). Leave it
     **uncommitted**, with the briefs and parked patches in the folder next to it.

   For a spec, end with the milestones the cutoff left out, as the next plan.
5. Reply in chat with a short summary: one or two lines per change (what, how,
   commit hash, test verdict), then the **"for you to verify after deploy"** items,
   anything the guard blocked,
   the open findings, and the report path. Keep it short — the report holds the
   detail.
6. Tell the user that nothing has been pushed or deployed, and how to drop a change
   they reject (`git revert <hash>`, or rebase it out locally).
