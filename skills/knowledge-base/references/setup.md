# Setup, config and adoption

Contents: [Config](#config) · [CLAUDE.md](#claudemd) · [Hooks](#hooks) ·
[Adopting an existing docs folder](#adopting-an-existing-docs-folder) · [Obsidian](#obsidian) ·
[Troubleshooting](#troubleshooting)

## Config

`kb.config.yml` at the repo root (also found at `docs/kb.config.yml` or `.kb.yml`). Everything has a
default; a minimal file is just `profile: solo`.

```yaml
profile: team                # solo | team
docs: docs                   # root of the knowledge base
index: docs/README.md        # gets the generated tables between <!-- kb:index --> markers
changelog: CHANGELOG.md
paths:                       # map types to folders; point these at an existing layout when adopting
  decisions: docs/decisions
  requirements: docs/requirements
  intake: docs/requirements/intake   # nested inside requirements is fine: the longest match wins
  findings: docs/findings
  history: docs/history
  changes: docs/changes
  specs: docs/specs
prefixes: {decision: ADR, requirement: R, finding: F}
id_digits: {decision: 4, requirement: 3, finding: 3}
human_owned:                 # agent-mode only; frontmatter keys, or "## Heading" for a body section
  requirement: [status, priority, "## Scope", "## Acceptance criteria"]
  decision: [status]
rules:                       # profile defaults shown for team
  history_append_only: true
  intake_immutable: true
  accepted_decisions_immutable: true
  agent_respects_human_owned: true     # false on solo
```

The YAML reader is a small built-in subset (mappings, `[inline, lists]`, `- block` lists, quoted
strings, comments), so `kb` needs no packages. Keep the config that simple.

## CLAUDE.md

Add this to the project's CLAUDE.md so every session, with or without the skill loaded, knows the
knowledge base exists. Keep it short; the skill holds the procedure.

```markdown
## Knowledge base

`docs/` is the project's memory, managed with the `knowledge-base` skill (`kb.config.yml`).
Read `docs/README.md` first. After a change, record it in the same commit: update the observed
docs it touches (`kb affected`), add a `history` entry for anything notable, a `change` fragment
for anything users notice, a `decision` for anything with lasting consequences, and a `finding`
for any problem you are not fixing now. Run `kb check` before committing. History and intake are
never edited; accepted decisions are superseded, not rewritten.
<!-- team profile only: -->
Requirement status, priority, scope and acceptance criteria, and decision status, belong to
people: propose changes in your reply and add an open question instead of editing them.
```

When a CLAUDE.md has grown long with history ("on 2026-03-14 this broke because…"), move the story
into an ADR or history entry and leave the rule plus a link. Rules are loaded every session;
stories don't need to be.

## Hooks

**Agent commits** are covered by the skill's own `PreToolUse` hook once the skill has been used in
the session. To cover every session in a repo, even ones that never load the skill, add it to the
project's `.claude/settings.json` (ask the user first, since it is their settings file):

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash",
        "hooks": [{ "type": "command",
                    "command": "python3 \"$HOME/.claude/skills/knowledge-base/scripts/kb.py\" hook" }] }
    ]
  }
}
```

**Human commits:** `kb install-git-hook` adds `kb check --staged` to `.git/hooks/pre-commit`. It
applies schema, append-only and immutability rules but not ownership rules (people own those
fields). Git hooks are per clone, so each person runs it once. If the repo has CI, run
`kb check --base origin/main --strict` there instead; that is the one gate nobody forgets.

## Adopting an existing docs folder

Do it on its own branch, as its own commit or PR, with nothing else in it. It touches every
document, and reviewers need to see that only frontmatter was added.

1. **Map the layout.** Write `kb.config.yml` with `paths:` pointing at the folders that already
   exist (`decisions: docs/adr`, `intake: docs/requirements/intake`, …). Don't move files to
   match the defaults; moving breaks every link people have.
2. **Dry run.** `kb adopt --dry-run`. For each ADR / requirement / intake / spec without
   frontmatter it shows the inferred `id`, `status`, `built`, `priority`, `date` and `relates`,
   read from the usual `| **Status** | … |` tables or `Status:` lines.
3. **Review statuses with the user.** Free-text statuses map to their first keyword:
   "Proposed — implemented on dev, awaiting a decision" becomes `proposed` + `built: yes`, which is
   right; "Accepted — draft for a meeting" becomes `accepted`, which may not be. Show the list and
   let a person correct it. On *team*, statuses are theirs.
4. **Adopt.** `kb adopt`. Adding frontmatter is allowed even on intake and history; the checker
   only rejects changes to the content.
5. **Split the big log.** `kb split docs/build-history.md` writes one `history/` file per
   `## YYYY-MM-DD — Title` entry (month-only and ranged headings work too), keeps `**Who:**` and
   requirement IDs as fields, and rewrites relative links for the new folder. It leaves the
   original untouched and lists sections that weren't entries (intros, contributor lists). Then
   replace the original's log with a one-line pointer **in the same commit**, so there is one record.
   Do the same for a long `CHANGELOG [Unreleased]` only if it is actively conflicting; released
   sections stay as they are.
6. **Check and index.** `kb check` will surface real problems: references to IDs that live on
   another branch, docs citing deleted files. Report them; don't rewrite history to hide them.
   `kb index` builds the tables.
7. **Update CLAUDE.md** with the snippet above, and trim rules that the checker now enforces.

## Obsidian

Frontmatter shows as Obsidian properties, and relative markdown links work in both GitHub and
Obsidian. If `docs/` is symlinked into a vault, everything here works unchanged. Prefer
`[text](relative/path.md)` over `[[wikilinks]]` so links also work on GitHub.

## Troubleshooting

- *"no kb config found"*: run from inside the repo, or `kb init`.
- *"cannot parse YAML line"*: the frontmatter uses something beyond the subset (multi-line
  strings, anchors). Quote the value or simplify it.
- *A cited path warning on shorthand like `upload/queue.ts`*: `kb` resolves shorthand by suffix
  against tracked files, so this means no tracked file ends with that path. Usually it was
  renamed or deleted.
- *The hook blocked a legitimate commit*: read the message; it names the rule. If the rule is
  wrong for the repo, change `rules:` in the config, and tell the user, since that config is
  theirs.
