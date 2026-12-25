# Shared by the trial scripts.
set -u
ENVI=(env -i "PATH=$PATH" "HOME=$HOME" LANG=C.UTF-8)
CMP=("$L/bin/lake" comparator --paranoid --json)
fresh() { D=$(mktemp -d); cp trial/lean/project/* "$D/"; }
steps() { python3 - "$1" <<'P'
import json, sys
try: r = json.load(open(sys.argv[1]))
except Exception as e: print("NO REPORT", e); sys.exit()
s = r["report"]
print("judgement", r["judgement"], "sandboxed", r.get("sandboxed"), "version", r["version"])
for k in ["resolve_dependencies","build_challenge","export_challenge","build_solution","export_solution","compare_statements","check_axioms"]:
    print("  ", k, s[k]["judgement"])
for k, v in s["kernel_reports"].items(): print("   kernel", k, v["judgement"])
P
}
judge() { # judge <label> [full] : run in $D
  local s=$(date +%s.%N)
  (cd "$D" && "${ENVI[@]}" "${CMP[@]}" > "$D/out.json" 2> "$D/err.txt"); RC=$?
  echo "##### CASE $1: exit $RC, $(echo "$(date +%s.%N) - $s" | bc) s"
  steps "$D/out.json"
  if [ "${2:-}" = full ]; then echo "--- json"; cat "$D/out.json"; echo "--- stderr"; cat "$D/err.txt"; fi
}
