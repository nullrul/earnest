#!/usr/bin/env bash
set -euo pipefail

ROOT="${TMPDIR:-/tmp}"; ROOT="${ROOT%/}/verify-earnest"
MARK=.verify-earnest-scratch
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=$(cd "$here/../../../../packages/earnest/tests/fixtures/seeded-change" && pwd)

if [ "${1:-}" = "--clean" ]; then
  # Resolve both sides physically (symlinks, ..): on macOS /var is /private/var, so one side alone breaks.
  root=$(cd -P "$ROOT" 2>/dev/null && pwd -P) || { echo "refusing: $ROOT does not exist" >&2; exit 1; }
  scratch=$(cd -P "$(dirname "${2:?usage: --clean <repo-path>}")" 2>/dev/null && pwd -P) || { echo "refusing: cannot resolve the parent of $2" >&2; exit 1; }
  rest=${scratch#"$root"/}
  case "$rest" in scratch.*/*) rest= ;; scratch.*) ;; *) rest= ;; esac
  [ -n "$rest" ] || { echo "refusing: $scratch is not a scratch dir of this skill" >&2; exit 1; }
  [ -f "$scratch/$MARK" ] || { echo "refusing: no $MARK in $scratch" >&2; exit 1; }
  rm -rf "$scratch"; echo "removed $scratch"; exit 0
fi

for overlay in "$@"; do [ -d "$SRC/$overlay" ] || { echo "no overlay $overlay" >&2; exit 2; }; done

mkdir -p "$ROOT"
scratch=$(mktemp -d "$ROOT/scratch.XXXXXX")
touch "$scratch/$MARK"
repo="$scratch/seeded-change"

EXCL=(--exclude=/override --exclude=/override-change --exclude=/evidence
      --exclude=/judge-verdicts.json --exclude=/evidence-verdicts.json --exclude=__pycache__ --exclude='*.pyc')
rsync -a "${EXCL[@]}" "$SRC/" "$repo/"

for overlay in "$@"; do
  rsync -a --exclude=__pycache__ --exclude='*.pyc' "$SRC/$overlay/" "$repo/"
done
echo "$repo"
