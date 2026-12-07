#!/usr/bin/env bash
# Commit the refreshed README on the automation branch WITHOUT ever overwriting remote history.
#  - Remote branch absent: create it with a plain push.
#  - Remote branch present: build the commit on top of it (fast-forward) and plain-push.
#  - Any non-fast-forward / race / error: the plain push is rejected and this script exits non-zero.
# Never uses --force or --force-with-lease. Usage: push_refresh_branch.sh <branch> [remote]
set -euo pipefail
BRANCH="${1:?branch name required}"
REMOTE="${2:-origin}"

if git diff --quiet -- README.md; then
  echo "No changes; nothing to push."
  exit 0
fi

tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
cp README.md "$tmp"

if git ls-remote --exit-code --heads "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
  git fetch --no-tags "$REMOTE" "$BRANCH"
  git checkout -f -B "$BRANCH" FETCH_HEAD
else
  git checkout -B "$BRANCH"
fi
cp "$tmp" README.md

if git diff --quiet -- README.md; then
  echo "Branch $BRANCH already contains this refresh; nothing to push."
  exit 0
fi
git add README.md
git commit -m "chore: refresh verified projects block"
git push "$REMOTE" "refs/heads/$BRANCH:refs/heads/$BRANCH"
echo "pushed:$BRANCH"
