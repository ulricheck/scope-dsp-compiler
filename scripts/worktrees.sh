#!/usr/bin/env bash
# Run once from a clean, committed, dedicated private checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
[[ "$(git rev-parse --show-toplevel)" = "$root" ]] || exit 2
base=$(git rev-parse --verify HEAD)
[[ -z "$(git status --porcelain)" ]] || { echo 'Commit or resolve changes first'; exit 2; }
dest="$root-workers"
[[ ! -e "$dest" ]] || { echo "Already exists: $dest"; exit 2; }
for role in decoder machine oracle; do
  if git show-ref --verify --quiet "refs/heads/lab/$role"; then echo "Branch exists: lab/$role"; exit 2; fi
done
mkdir -m 700 "$dest"
for role in decoder machine oracle; do
  git worktree add -b "lab/$role" "$dest/$role" "$base"
done
git worktree list
