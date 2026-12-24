#!/usr/bin/env bash
# Prints the folder that holds a plugin marketplace at the commit that .claude/settings.json pins.
# Usage: fetch.sh ponytail|cursor-plugins
set -euo pipefail
settings=$(dirname "$0")/../../settings.json
source=".extraKnownMarketplaces[\"$1\"].source"
repo=$(jq -er "$source.repo" "$settings")
sha=$(jq -er "$source.ref" "$settings")
dir=$HOME/.cache/earnest-plugins/$1-$sha
if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" != "$sha" ]; then
  git init -q "$dir"
  git -C "$dir" fetch -q --depth 1 "https://github.com/$repo" "$sha"
  git -C "$dir" checkout -qf "$sha"
fi
echo "$dir"
