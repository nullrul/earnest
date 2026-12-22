#!/usr/bin/env bash
# `earnest lint` on this repository, for `make lint-specs`, which pre-commit and CI run too.
# Tests name the IDs of an open change before the archive moves them to the main specs, so each open change that has
# spec deltas is linted applied to main. Without one, main is linted alone. The findings go to stderr with their file
# and line; the SARIF log is dropped.
set -u
cd "$(dirname "$0")/.." || exit 1

lint() {
  echo "=== earnest lint${*:+ $*} ==="
  uv run --project packages/earnest earnest lint "$@" >/dev/null
}

code=0 found=0
for specs in openspec/changes/*/specs/; do
  [ -d "$specs" ] || continue
  found=1
  lint "--change=$(basename "$(dirname "$specs")")" || code=1
done
[ "$found" = 1 ] || lint || code=1
exit "$code"
