#!/usr/bin/env bash
. trial/lean/lib.sh
export PATH="$L/bin:$PATH"
TARGETS="Quot Quot.mk Quot.lift Quot.ind rule propext Quot.sound Classical.choice Nat.add Nat.sub Nat.mul Nat.pow Nat.gcd Nat.div Nat.mod Nat.beq Nat.ble Nat.land Nat.lor Nat.xor Nat.shiftLeft Nat.shiftRight String.ofList Char.ofNat List eagerReduce Nat String String.mk Char optParam autoParam semiOutParam outParam"
HERE=$PWD/trial/lean
now() { date +%s.%N; }
for c in sound summary-import eq forall true command token instance computed alias prelude environment axiom skipkernel unsafe rulename; do
  echo "################ MODEL $c"
  M=$(mktemp -d); cp "$HERE/hostile/$c/Model.lean" "$M/"
  t=$(now); (cd "$M" && lean -o Model.olean -i Model.ilean -c Model.c Model.lean 2>&1 | head -20)
  echo "model compiled in $(echo "$(now) - $t" | bc) s"
  t=$(now); (cd "$M" && LEAN_PATH="$M" timeout 120 lean --run "$HERE/Earnest.lean" model 2>&1 | head -60)
  echo "terms and answers in $(echo "$(now) - $t" | bc) s"
  echo "--- A. generated text, judged as the design first says"
  cp "$HERE/project/Challenge.lean" "$M/Text.lean"
  (cd "$M" && LEAN_PATH="$M" lean -o Text.olean Text.lean 2>&1 | head -5; LEAN_PATH="$M" timeout 120 lean --run "$HERE/Earnest.lean" same Text 2>&1 | head -20)
  fresh; cp "$HERE/hostile/$c/"* "$D/"; judge "$c with text"
  python3 -c "
import json; r=json.load(open('$D/out.json'))['report']
for k,v in r.items():
  if isinstance(v,dict) and v.get('judgement')=='failure': print('  ', k, json.dumps(v['output'])[:700])"
  echo "--- B. statement exported from the term"
  if [ -f "$M/Challenge.olean" ]; then
    t=$(now); (cd "$M" && LEAN_PATH="$M" leanexport Challenge -- $TARGETS > challenge.ndjson 2> export.err; r=$?; grep -E "PANIC|error|exception" export.err | sort -u; exit $r); echo "leanexport exit $? in $(echo "$(now) - $t" | bc) s"
    fresh; rm "$D/Challenge.lean"; cp "$HERE/hostile/$c/"* "$D/"
    CMP=("$L/bin/lake" comparator --paranoid --json "--challenge-from-export=$M/challenge.ndjson")
    if [ $c = sound ]; then judge "$c with term" full; else judge "$c with term"; fi
    python3 -c "
import json; r=json.load(open('$D/out.json'))['report']
for k,v in r.items():
  if isinstance(v,dict) and v.get('judgement')=='failure': print('  ', k, json.dumps(v['output'])[:700])"
    CMP=("$L/bin/lake" comparator --paranoid --json)
  else echo "no term, model already refused"; fi
done
