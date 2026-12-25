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
  # Fetch beside the target, so that parallel or killed runs never share a half-made clone.
  mkdir -p "${dir%/*}"
  new=$(mktemp -d "$dir.XXXXXX")
  trap 'rm -rf "$new"' EXIT
  git init -q "$new"
  git -C "$new" fetch -q --depth 1 "https://github.com/$repo" "$sha"
  git -C "$new" checkout -q "$sha"
  [ -e "$dir" ] || mv "$new" "$dir"
  [ "$(git -C "$dir" rev-parse HEAD)" = "$sha" ]
fi
echo "$dir"
