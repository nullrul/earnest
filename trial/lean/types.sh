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
echo "### COMPILED ANSWERS, PLAIN LEAN"
cat > Eval.lean <<'P'
import Types
#eval impl_changes.model 5
#eval impl_same.model 5
#eval extern_changes.model (5, 7)
#eval csimp_changes.model 5
#eval part.model 5
#print axioms csimp_changes.model
P
LEAN_PATH="$M" lean Eval.lean
grep -n -B3 -A12 'enableInitializersExecution' "$L/src/lean/Lean/ImportingFlag.lean" "$L/src/lean/Lean/Environment.lean" | head -60
