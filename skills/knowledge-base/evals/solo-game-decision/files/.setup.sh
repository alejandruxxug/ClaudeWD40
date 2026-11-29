set -eu
git init -q && git config user.email tester@example.com && git config user.name Tester
git add -A && git commit -qm "initial"
