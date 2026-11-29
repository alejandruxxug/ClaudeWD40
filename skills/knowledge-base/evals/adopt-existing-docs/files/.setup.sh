set -eu
git init -q -b main && git config user.email tester@example.com && git config user.name Tester
git add -A && git commit -qm "initial"
git checkout -qb dev
