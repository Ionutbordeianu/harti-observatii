#!/usr/bin/env bash
# salveaza.sh <dosar> : împinge rezultatele pe ramura `rezultate`; reia dacă celălalt job a scris între timp. Fără --force.
set -euo pipefail; cd "$1"; git config user.name "nowcast-proba"; git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A; git diff --cached --quiet && exit 0; git commit -qm "Măsurători ${GITHUB_RUN_ID:-local}"
for i in 1 2 3 4 5; do git push -q origin HEAD:rezultate && exit 0; sleep $((i * 4)); git pull -q --rebase origin rezultate; done; exit 1
