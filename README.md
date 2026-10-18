# ClaudeWD40

**Claude Web Development 40**: a can of [Claude Code](https://claude.com/claude-code)
skills for everyday web development. Spray on, loosen stuck workflows.

## Skills

| Skill | What it does |
|-------|--------------|
| [`change-plan-runner`](skills/change-plan-runner/SKILL.md) | Hand Claude a list of changes, or a feature spec it breaks into one, and walk away. Runs solo or as an orchestrator over a guarded team: **Sonnet builds and tests, Opus diagnoses and fixes**, one agent at a time. It asks every question up front (each option comes with an example of what happens next), sets up and proves a test environment (test harness, dev server, a connected Chrome, logins) while you're still there, then for each change does **change → test on localhost in Chrome → fix → retest → one local commit**. It ends with a short summary and a full Markdown report, including anything only you can verify after a deploy. Nothing is pushed or deployed. |
| [`pixel-game-studio`](skills/pixel-game-studio/SKILL.md) | Run a small 2D / pixel-art game like a tiny studio. Claude is the producer: an **art** subagent (Opus) draws in Aseprite and mocks every screen in Figma (Figwright), the **user approves the view before any code**, a **builder** (Sonnet) builds it to match, and a **tester** (Sonnet) drives the game through a test backdoor and compares screenshots to the views. Visual bugs loop tester → art (confirms) → builder. Sound is sourced legally (CC0/CC-BY), auditioned by ear, and processed outside the game. Decisions go in a design log in the user's own words. |

## Sandboxed by design

`change-plan-runner` exists so you can walk away, so it doesn't rely on the agent
promising to behave. It ships a guard (`scripts/guard.py`) registered as a
`PreToolUse` hook in the skill's frontmatter. Once the skill runs, the hook stays on
for the rest of the session and **blocks**:

- `git push`, PRs, merges, releases, `npm publish`, image pushes
- every deploy CLI (firebase, gcloud, aws, vercel, netlify, wrangler, fly, heroku,
  terraform, kubectl, …)
- package scripts that deploy: `npm run build:prod` is read from `package.json`, and
  if it ends in `firebase deploy` it's blocked. Anything named
  deploy/release/publish/prod is blocked by name.
- `git reset --hard`, `git clean`, branch deletes, remote changes, `sudo`, database
  drops, recursive deletes outside the project
- writes to `.claude/`, `.git/` or outside the project
- browsing anywhere but localhost (opt-in list in `.claude/change-plan-runner.json`)
- MCP tools named deploy/publish/delete/merge/…, shell commands that touch
  `.claude/agents`, `skills` or `settings`, and every subagent except the run's own
  `cpr-builder`, `cpr-tester` and `cpr-lead`. Those three carry the guard in their own
  frontmatter, the guard refuses one whose installed file doesn't, and preflight
  proves it with a canary run **inside** a subagent.

It fails closed: no Python or no guard script means every tool call is blocked. The
skill's preflight runs a harmless canary and won't hand off unless the guard blocks
it. Run `python3 skills/change-plan-runner/scripts/guard.py --self-test` to see the
full block/allow matrix.

Pushing and deploying stay with you: the run ends with local commits and a report.

## Install

Skills are folders with a `SKILL.md`. Put them in `~/.claude/skills/` for every
project, or in a repo's `.claude/skills/` for that project only.

```bash
git clone https://github.com/alejandruxxug/ClaudeWD40.git
cd ClaudeWD40

# Every project on this machine (symlink, so `git pull` updates it):
ln -s "$PWD/skills/change-plan-runner" ~/.claude/skills/change-plan-runner

# Or a single project:
cp -R skills/change-plan-runner /path/to/project/.claude/skills/
```

For team mode, also install the run's subagents (symlinks in `~/.claude/agents/`):

```bash
skills/change-plan-runner/scripts/install-agents.sh
```

Start a new Claude Code session and the skill shows up. It triggers on its own when
you send a plan ("here's the plan, go through these changes and test each one"), or
you can call it by name.

## Requirements

- [Claude Code](https://claude.com/claude-code)
- For browser testing: [Claude in Chrome](https://claude.com/chrome) (other browser
  automation works as a fallback). Without a browser, changes are verified with the
  project's test harness only, and the report says so.
- A git repo with a dev server that runs locally.
- `python3` (for the guard).
- For `pixel-game-studio`: an Aseprite MCP server (`mcp__aseprite__*`) and Figwright (a Figma plugin + MCP, `mcp__figwright__*`) for the art lane; a game that can be built with a test backdoor (the skill tells the builder how).

## Contributing

Each skill lives in `skills/<name>/` with a `SKILL.md` (YAML frontmatter with `name`
and `description`, then instructions) and optional `references/`, `scripts/` and
`assets/`. Keep skills project-agnostic: they should learn a repo's specifics from its
`CLAUDE.md` and scripts rather than hard-code them.

## License

[MIT](LICENSE)
