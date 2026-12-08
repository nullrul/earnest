f=/Users/rc/Projects/earnest/.claude/worktrees/wf_5b14371f-332-34/.scratch-review/out22b/summary.txt
seen=""
while true; do
  for k in TS_TESTS_EXIT MAKE_TEST_EXIT; do
    if grep -q "$k" "$f" 2>/dev/null && ! echo "$seen" | grep -q "$k"; then
      grep -A6 "$k" "$f"
      seen="$seen $k"
    fi
  done
  echo "$seen" | grep -q MAKE_TEST_EXIT && exit 0
  docker ps -q --filter ancestor=earnest-node22-probe:332 | grep -q . || { echo "container gone"; cat "$f"; exit 0; }
  sleep 10
done
