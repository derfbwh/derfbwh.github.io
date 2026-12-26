#!/usr/bin/env bash
# Run from a full checkout. Only the dedicated weather-archive ref is updated.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
source_commit=$(git rev-parse HEAD)
work=$(mktemp -d)
out="$work/station-archive.json"
if git show-ref --verify --quiet refs/remotes/origin/weather-archive; then
    git worktree add --detach "$work" refs/remotes/origin/weather-archive
    trap 'git worktree remove --force "$work"' EXIT
    python3 weather/build_archive.py --incremental --output "$out" --since-commit "$(cat "$work/source-commit")"
    if git -C "$work" diff --quiet -- station-archive.json; then
        echo "Archive already current"
        exit 0
    fi
else
    git worktree add --detach "$work" HEAD
    trap 'git worktree remove --force "$work"' EXIT
    git -C "$work" switch --orphan weather-archive
    cp weather/station-archive.json "$out"
    python3 weather/build_archive.py --incremental --output "$out" --since-commit "$(git log -1 --format=%H -- weather/station-archive.json)"
fi
echo "$source_commit" > "$work/source-commit"
git -C "$work" add -- station-archive.json source-commit
git -C "$work" commit -m "Archive station readings through $source_commit"
git -C "$work" push origin HEAD:refs/heads/weather-archive
