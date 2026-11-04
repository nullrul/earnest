#!/usr/bin/env bash
# M8 demo: TypeScript evidence, against the ts-evidence fixture, StrykerJS and the stub model only.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PKG="$here/../../packages/earnest"
FIXTURE="$PKG/tests/fixtures/ts-evidence"

earnest() { uv run --quiet --project "$PKG" earnest "$@"; }

# Same identity as _IDENTITY in tests/conftest.py; user hooks and signing stay off.
export GIT_AUTHOR_NAME="Earnest Fixture" GIT_AUTHOR_EMAIL="fixture@example.com" GIT_AUTHOR_DATE="2026-09-26T12:00:00+00:00"
export GIT_COMMITTER_NAME="Earnest Fixture" GIT_COMMITTER_EMAIL="fixture@example.com" GIT_COMMITTER_DATE="2026-09-26T12:00:00+00:00"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

command -v node > /dev/null || { echo "demo needs node on the PATH (Node 22 or later)" >&2; exit 2; }
[ -f "$FIXTURE/node_modules/@stryker-mutator/core/package.json" ] \
  || { echo "run npm ci in $FIXTURE first (make test does)" >&2; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/out"
cp -R "$FIXTURE" "$tmp/repo"
# the copy leaves the installed packages, earlier reports and the canned verdicts out; a symlink brings the packages back
rm -rf "$tmp/repo/node_modules" "$tmp/repo/reports" "$tmp/repo/.stryker-tmp" "$tmp/repo/judge-verdicts.json"
ln -s "$FIXTURE/node_modules" "$tmp/repo/node_modules"
cd "$tmp/repo"
git init -q -b main
git add -A
git commit -q --no-verify -m fixture

export EARNEST_JUDGE="stub:$FIXTURE/judge-verdicts.json"

evidence_run() {
  local code=0
  earnest check --evidence > "$tmp/out/sarif.json" 2> "$tmp/out/summary.txt" || code=$?
  echo "check --evidence exit: $code"
}

echo "== 1. The source the check mutates"
grep -n '' src/cart.ts

echo "== 2. The evidence check over the TypeScript repository"
evidence_run
python3 -c '
import json, sys
for r in json.load(open(sys.argv[1]))["runs"][0]["results"]:
    loc = r["locations"][0]["physicalLocation"]
    print(r["ruleId"], loc["artifactLocation"]["uri"] + ":" + str(loc["region"]["startLine"]), r["level"])' "$tmp/out/sarif.json"

echo "== 3. The summary"
cat "$tmp/out/summary.txt"

echo "== 4. Node is not on the PATH"
mkdir "$tmp/bin"
ln -s "$(command -v git)" "$tmp/bin/git"
uv=$(command -v uv)
code=0
PATH="$tmp/bin" "$uv" run --quiet --project "$PKG" earnest check --evidence > "$tmp/out/stdout.txt" 2> "$tmp/out/stderr.txt" || code=$?
cat "$tmp/out/stderr.txt"
echo "check --evidence exit: $code"
echo "stdout bytes: $(wc -c < "$tmp/out/stdout.txt" | tr -d ' ')"

echo "== done"
