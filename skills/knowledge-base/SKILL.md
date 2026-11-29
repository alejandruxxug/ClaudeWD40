---
name: knowledge-base
description: Keep a repo's docs/ knowledge base (decisions as ADRs, requirements, findings, build history, changelog, stakeholder intake, specs, and "how the code is" docs) as one small file per entry with YAML frontmatter, generated indexes, and a checker that enforces the rules (history is append-only, intake is verbatim, accepted decisions are immutable, and on team repos an agent never changes the status, priority, scope or acceptance criteria a person owns). Ships `kb`, a no-dependency Python CLI (init, new, check, affected, pending, index, release, adopt, split) plus a commit hook. Use this whenever you finish a change that should be recorded (what changed and why, a user-visible change, a decision, a bug found), when the user asks to write an ADR, log a decision, add a requirement, record stakeholder notes, file a finding, update the changelog or build history, cut a release, see "what's waiting on me", ask "why is it like this", set up or reorganise a docs/ folder, adopt an existing pile of ADRs and logs, or when a repo has a kb.config.yml, even if they never say "knowledge base".
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: 'python3 "${CLAUDE_SKILL_DIR:-$HOME/.claude/skills/knowledge-base}/scripts/kb.py" hook'
---

# Knowledge base

A repo's `docs/` should answer four questions that git cannot: **what is this, how does it
work, why is it this way, and what is waiting on a person.** Git records *what* changed. The
knowledge base records *why*, and keeps it findable a year later by someone who wasn't there,
including the next agent.

Most docs folders decay the same way: one giant log everyone appends to (merge damage), statuses
written as free text (nothing can list them), decisions that were built but never signed off,
"current state" pages that say "as of" a date long past, and rules that live only in a long
CLAUDE.md that agents half-follow. This skill fixes that with two things: **one file per entry,
with frontmatter**, and **a checker that turns the rules into errors**.

The CLI is `scripts/kb.py` (Python 3, standard library only). Call it as
`python3 <skill-dir>/scripts/kb.py <command>`; below it is written `kb`.

## The model in one table

| Type | Folder | What it is | Who may change what |
|---|---|---|---|
| `observed` | `docs/*.md` | How the code **is**: architecture, data model, pipelines. `covers:` lists the code paths it describes | Agents keep it current, in the same commit as the code |
| `decision` | `decisions/ADR-NNNN-*.md` | A choice with consequences, the options rejected, the cost accepted | Agents draft (`proposed`). Once `accepted` it is frozen; change your mind with a new ADR that supersedes it |
| `requirement` | `requirements/R-NNN-*.md` | What should be built, and the evidence for it | *team:* status, priority, Scope and Acceptance criteria are human-owned. Agents may edit Current behaviour, Open questions, Revision log |
| `finding` | `findings/F-NNN-*.md` | A bug, playtest friction, audit result or risk: `open → fixed → verified` | Anyone. `fixed` means a change landed; `verified` means someone saw it work |
| `history` | `history/YYYY-MM-DD-*.md` | What shipped and **why**, linked to what it served | Append-only: never edited, corrected by a newer entry |
| `change` | `changes/*.md` | One changelog line for users, with a category | Compiled into `CHANGELOG.md` by `kb release` and then deleted |
| `intake` | `intake/YYYY-MM-DD-*.md` | What a stakeholder actually said, **verbatim** | *team:* never edited after commit |
| `spec` | `specs/*.md` | A feature broken into a plan before it is built | Anyone |

Statuses are fixed lists so they can be counted and checked. Field-by-field detail, good and bad
examples, and each type's lifecycle are in `references/doc-types.md`. Read it the first time you
write a type you haven't written in this session.

**Observed vs interpreted** is the distinction that matters most. Observed docs (how the code
is, a requirement's *Current behaviour*) are facts with a source, and an agent should keep them
true. Interpreted docs (requirements, proposed decisions) are someone's reading of where things
should go, and an agent cannot make them true by reasoning harder. Only a person talking to
another person can. Write inference as inference ("inferred from `upload.ts`, not confirmed").

## Profiles

`kb.config.yml` at the repo root picks one:

- **`solo`**: one developer who is also the stakeholder. Decisions, findings, history,
  changes, specs, observed docs. No intake, no human-owned fields. When the developer says "go
  with option B", you may record the decision as `accepted` yourself.
- **`team`**: several people, outside stakeholders, a release that matters. Adds requirements,
  verbatim intake, and **human-owned fields**: in agent mode the checker rejects any change to a
  requirement's status, priority, Scope or Acceptance criteria, or a decision's status. Agents
  cannot manufacture agreement, so they propose it in their reply and add an open question.

If you are not sure which one fits, ask: "Is anyone besides you deciding what gets built?"

## What to write, by what just happened

This is the core of the skill. After any piece of work, walk this table and write what applies,
**in the same commit as the code** so review sees code and docs together.

| What just happened | Write |
|---|---|
| Code changed what an observed doc describes | Update that doc and bump its `last_verified`. `kb affected` lists them from the diff |
| Anything notable shipped (a feature, a fix with a story, a migration, an incident) | `kb new history "<title>" --relates R-003` and say **why**, what surprised you, what you left undone, how it was verified |
| Someone using the product would notice | `kb new change "<one line, user's words>" --category added\|changed\|fixed\|removed\|security\|breaking` |
| A choice with lasting consequences was made or is needed (a library, a data shape, dropping a platform, a number that drives behaviour) | `kb new decision "<title>"`. Fill in the options **and the cost accepted**. Leave it `proposed` unless a person decided (or *solo* and the developer said so) |
| A decision was built before anyone signed it off | Set `built: yes` on it so it shows up in `kb pending` as "needs a sign-off" |
| You found a bug, risk, playtest friction or audit issue you are not fixing right now | `kb new finding "<title>" --severity high\|medium\|low --source playtest\|audit\|bug\|review` |
| You fixed a finding | Status → `fixed`, fill **Fix** with the commit. Only set `verified` when someone saw it work |
| A stakeholder said something new (*team*) | `kb new intake "<title>" --source "<who, where>"` and paste it **verbatim**. Then update requirements from it, never the other way round |
| You think a requirement is wrong, or scope should change (*team*) | Say so in your reply and add a dated open question to the requirement. Do not edit its scope or status |
| A feature is about to be built from a brief or mockups | `kb new spec "<title>"`, with the plan as small testable changes |
| You are about to release | `kb release <version>` compiles the change fragments into `CHANGELOG.md` |

Trivial changes (a typo, a dependency patch nobody notices) need none of this. The test is: *would
someone six months from now want to know this happened, or why?*

## Commands

```bash
kb init --profile solo|team [--docs docs]   # config, folders, index, CHANGELOG (never overwrites)
kb new <type> "<title>" [--relates ID,ID] [--category C] [--severity S] [--source S]
kb check                    # schema, statuses, links, cited files, staleness, and the diff rules
kb check --staged --agent   # what the commit hook runs: the diff rules plus human-owned fields
kb affected                 # observed docs the current diff touches, and whether they were updated
kb pending                  # everything waiting on a person: decisions to make or sign off,
                            #   provisional requirements, findings to verify, open questions
kb index                    # regenerate the tables in docs/README.md between the kb:index markers
kb show ADR-0012            # a document's fields and everything that references it
kb release 1.4.0            # CHANGELOG section from the fragments
kb adopt [--dry-run]        # add frontmatter to existing ADR / requirement / intake files
kb split <log.md>           # split a monolithic "## YYYY-MM-DD — Title" log into history files
kb install-git-hook         # run `kb check --staged` before every human commit too
kb self-test                # prove the rules work on this machine
```

`kb new` prints the path it created. Open the file and write it properly: a template with its
placeholder text still in it is worse than no file.

Run `kb check` before you commit docs, and `kb index` after adding or changing statuses. Commit the
regenerated index with the change.

## The commit hook

This skill registers a `PreToolUse` hook on Bash. When you run `git commit` in a repo that has a
`kb.config.yml`, it runs `kb check --staged --agent` over the staged docs and **blocks the commit**
if it breaks a rule: an edited history entry, edited intake, an edited accepted decision, or (on
*team*) a human-owned field you changed. The message says what to do instead. Don't work around it
(amending, unstaging, `--no-verify`, editing the config). The rule exists because a person or a
release depends on it. If you think a rule is wrong for this repo, tell the user.

It is a linter, not a sandbox: it does nothing in repos without a config, and lets the commit
through if anything unexpected goes wrong. A git pre-commit hook (`kb install-git-hook`) applies
the same rules to people, minus the ownership rules, since people own those fields.

## Setting up

**New repo:** `kb init --profile <solo|team>`, then add the snippet from
`references/setup.md` § CLAUDE.md to the project's CLAUDE.md so every session knows the knowledge
base exists. Seed one observed doc for the main moving part of the code, with real `covers:`.

**Existing docs folder:** do this on its own branch, as its own commit, never mixed with feature
work. `references/setup.md` § Adopting has the steps: map the existing folders in `kb.config.yml`,
`kb adopt --dry-run`, review every inferred status with the user (free-text statuses are mapped to
their first keyword, and only a person knows if that is right), `kb split` the big log, replace
the old log's body with a pointer, `kb check`, `kb index`. Expect `check` to surface real problems
(dangling references, cited files that were deleted). List them for the user rather than fixing
history.

## Answering "why is it like this?"

Search before you guess: `decisions/` (including superseded ones, since the reason something was
abandoned is often the answer), then `history/` by date or `relates:`, then `kb show <ID>` for
everything linked. Quote the document and give its path. If nothing records it, say so and offer
to write the decision down once the user tells you the reason.

## Working with other skills

Skills that produce findings or run reports (test runners, playtests, audits, overnight change
runs) should write into the knowledge base when a repo has one, instead of dropping a separate
report file into `docs/`. Report folders duplicate the knowledge base and go stale beside it:

- each problem → a `finding` (with `--source playtest|audit|run`), fixed or not;
- the work done → one `history` entry per run or per notable change, plus `change` fragments;
- decisions taken in a question round → `decision` drafts (or `accepted` on *solo* when the user decided);
- new requirements the user dictated → an `intake` file (*team*).

The run's own summary then fits in the reply or the PR description and points at those files.

## Writing well here

- **Absolute dates, always** (`2026-03-14`, never "last week"). The reader is in the future.
- **Cite symbols over line numbers** (`UploadQueue.retry` in `src/upload/queue.ts`). Line numbers
  go stale with the next edit. `kb check` warns when a cited file is gone.
- **Quote people, don't paraphrase them.** Paraphrase is where requirements drift.
- **Name the cost** in every decision. A decision with no downside wasn't a decision.
- **Link, don't restate.** Two copies of a fact drift apart; one copy plus a link stays true.
- **Prefer adding a file to editing a shared one.** Several people and agents work concurrently;
  new files merge cleanly and rewritten paragraphs don't.
- **Write for someone who wasn't there**, in plain words. Spell out the acronym once.
