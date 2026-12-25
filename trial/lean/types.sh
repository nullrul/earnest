#!/usr/bin/env bash
. trial/lean/lib.sh
export PATH="$L/bin:$PATH"
M=$(mktemp -d); cp trial/lean/Types.lean trial/lean/Earnest.lean "$M/"; cd "$M"
lean -o Types.olean Types.lean 2>&1; echo "types compile exit $?"
ulimit -v 14000000
for p in $(grep -oE '^namespace \w+' Types.lean | cut -d' ' -f2); do
  echo "=== $p"
  LEAN_PATH="$M" timeout 60 lean --run Earnest.lean types Types "$p" 2>&1 | cut -c1-600 | head -40; echo "    exit ${PIPESTATUS[0]}"
done
