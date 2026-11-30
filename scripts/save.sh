#!/bin/sh
# Commit and push downloaded files.
[ -d archive ] || exit 0
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add archive
git diff --cached --quiet || git commit -qm "Save archive download progress"
git pull -q --rebase && git push -q
