set -eu
git init -q && git config user.email tester@example.com && git config user.name Tester
mv .fix /tmp/kb-eval-fix-$$
git add -A && git commit -qm "initial"
cp /tmp/kb-eval-fix-$$/queue.js src/upload/queue.js && rm -rf /tmp/kb-eval-fix-$$
