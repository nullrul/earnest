#!/usr/bin/env bash
set -u
unset CDPATH
cd "$(dirname "$0")/.." || exit 1

lint() {
  echo "=== earnest lint${*:+ $*} ==="
  uv run --project packages/earnest earnest lint "$@" >/dev/null
}

hidden_by_a_change='^openspec/specs/.*: error earnest/(near-miss|no-id|duplicate|other-project|no-statement|no-scenario):'
code=0 found=0
for specs in openspec/changes/*/specs/; do
  [ -n "$(find "$specs" -name spec.md 2>/dev/null)" ] || continue
  found=1
  lint "--change=$(basename "$(dirname "$specs")")" || code=1
done
if [ "$found" = 0 ]; then
  lint || code=1
elif uv run --project packages/earnest earnest lint 2>&1 >/dev/null |
  grep -E "$hidden_by_a_change" >&2; then
  code=1
fi
exit "$code"
