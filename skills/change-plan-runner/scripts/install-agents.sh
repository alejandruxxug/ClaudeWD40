#!/usr/bin/env bash
# Installs the run's subagents (cpr-builder, cpr-tester, cpr-lead) for every
# project, as symlinks so a `git pull` of the skill updates them. Run it once,
# outside a run: during a run the guard blocks writes to ~/.claude/.
#
# Each agent carries the guard in its own frontmatter hooks; the guard refuses to
# start one whose installed file doesn't.
set -euo pipefail

src="$(cd "$(dirname "$0")/../agents" && pwd)"
dest="$HOME/.claude/agents"
mkdir -p "$dest"

for f in "$src"/cpr-*.md; do
  name="$(basename "$f")"
  if [ -e "$dest/$name" ] && [ ! -L "$dest/$name" ]; then
    echo "skip $name: $dest/$name exists and isn't our symlink" >&2
    continue
  fi
  ln -sfn "$f" "$dest/$name"
  echo "linked $dest/$name -> $f"
done
echo "Start a new Claude Code session for the agents to load."
