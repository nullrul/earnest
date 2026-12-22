#!/usr/bin/env bash
# `earnest lint` on this repository, for `make lint-specs`, which pre-commit and CI run too.
# Tests name the IDs of an open change before the archive moves them to the main specs, so each open change that has
# spec deltas is linted applied to main. Without one, main is linted alone. With one, main alone is linted too, for the
# faults that applying a change can hide. The findings go to stderr with their file and line; the SARIF log is dropped.
set -u
unset CDPATH
cd "$(dirname "$0")/.." || exit 1

lint() {
  echo "=== earnest lint${*:+ $*} ==="
  uv run --project packages/earnest earnest lint "$@" >/dev/null
}

code=0 found=0
for specs in openspec/changes/*/specs/; do
  [ -n "$(find "$specs" -name spec.md 2>/dev/null)" ] || continue
  found=1
  lint "--change=$(basename "$(dirname "$specs")")" || code=1
done
if [ "$found" = 0 ]; then
  lint || code=1
elif uv run --project packages/earnest earnest lint 2>&1 >/dev/null |
  grep -E '^openspec/specs/.*: error earnest/(near-miss|no-id|duplicate|other-project|no-statement|no-scenario):' >&2; then
  code=1 # an applied change can replace main's broken block and hide it
fi
exit "$code"
