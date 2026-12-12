#!/usr/bin/env bash
# Best effort: a generator without --json just leaves the catalog empty.
set -euo pipefail

if [ -f "$GENERATOR" ] && python "$GENERATOR" --json > "$RUNNER_TEMP/assets.json" 2>/dev/null; then
  echo "path=$RUNNER_TEMP/assets.json" >> "$GITHUB_OUTPUT"
else
  rm -f "$RUNNER_TEMP/assets.json"
fi
