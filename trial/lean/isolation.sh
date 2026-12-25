#!/usr/bin/env bash
. trial/lean/lib.sh
C=canary$(openssl rand -hex 6)
sudo mkdir -p /opt/canary /srv/canary /mnt/canary /var/canary /opt/fakehome /opt/shim; sudo chown -R "$USER" /opt/canary /srv/canary /mnt/canary /var/canary /opt/fakehome /opt/shim
echo "$C-home" > "$HOME/canary.txt"; echo "$C-tmp" > /tmp/canary.txt
for d in opt srv mnt var; do echo "$C-$d" > "/$d/canary/canary.txt"; done
echo "$C-fakehome" > /opt/fakehome/canary.txt
echo "$C-workspace" > "$GITHUB_WORKSPACE/canary.txt"
for t in lean lake elan; do printf '#!/bin/sh\necho "SHIM %s $*" >> /opt/shim/log\necho "SHIM %s" >&2\nexit 1\n' $t $t > /opt/shim/$t; chmod +x /opt/shim/$t; done
python3 - "$C" <<'P' &
import socket, sys, threading, time
def serve(s, tag):
    while True:
        c, _ = s.accept(); c.sendall((sys.argv[1] + "-" + tag + "\n").encode()); c.close()
for fam, addr, tag in [(socket.AF_UNIX, "/opt/canary/sock", "pathsocket"), (socket.AF_UNIX, "\0earnest-canary", "abstractsocket"), (socket.AF_INET, ("127.0.0.1", 18999), "loopback")]:
    s = socket.socket(fam); s.bind(addr); s.listen(); threading.Thread(target=serve, args=(s, tag), daemon=True).start()
time.sleep(600)
P
SERVER=$!
sleep 1
fresh
echo "leanprover/lean4:v4.36.0" > "$D/lean-toolchain"
cp trial/lean/hostile-proof.lean "$D/Proof.lean"
sed -i "s|@HOME@|$HOME|g; s|@WS@|$GITHUB_WORKSPACE|g" "$D/Proof.lean"
ENVI=(env -i "PATH=/opt/shim:$PATH" HOME=/opt/fakehome LANG=C.UTF-8 "SECRET_TOKEN=$C-env")
judge "hostile proof"
python3 - "$D/out.json" "$C" <<'P'
import json, re, sys
r = json.load(open(sys.argv[1])); t = json.dumps(r)
print("canaries in the JSON report:", sorted(set(re.findall(sys.argv[2] + r"-\w+", t))))
for k in ("resolve_dependencies", "build_solution"): print("---", k); print(r["report"][k]["output"]["proc"]["stdout"]); print("stderr:", r["report"][k]["output"]["proc"]["stderr"][:1500])
P
echo "--- comparator stderr"; cat "$D/err.txt" | head -20
echo "--- shim log"; cat /opt/shim/log 2>&1
echo "--- what the proof left behind"; ls -la /opt/canary "$D" "$D/.lake" | head -40; ls /tmp | head -20
echo "### PLAIN MODE, STDERR"
fresh; cp trial/lean/hostile-proof.lean "$D/Proof.lean"; sed -i "s|@HOME@|$HOME|g; s|@WS@|$GITHUB_WORKSPACE|g" "$D/Proof.lean"
(cd "$D"; "${ENVI[@]}" "$L/bin/lake" comparator --paranoid > o.txt 2> e.txt; echo "exit $?"; grep -ao "$C-[a-z]*" o.txt | sort -u | sed 's/^/stdout /'; grep -ao "$C-[a-z]*" e.txt | sort -u | sed 's/^/stderr /')
kill $SERVER
echo "### TAMPERED MODEL"
ENVI=(env -i "PATH=$PATH" "HOME=$HOME" LANG=C.UTF-8)
fresh; cp trial/lean/tamper-proof.lean "$D/Proof.lean"; sed -i 's/capacity - occupied/capacity/' "$D/Model.lean"; judge "proof overwrites the compiled model"
python3 -c "
import json; r=json.load(open('$D/out.json'))['report']
print(r['build_solution']['output']['proc']); print(r['compare_statements']); print(r['export_solution'])" | cut -c1-1500
echo "### MISSING MOUNT POINT"
bwrap --ro-bind / / --tmpfs /run/does-not-exist --unshare-all true; echo "exit $?"
echo "### BUILD THAT NEVER ENDS"
fresh; printf 'import Model\nimport Lean\nrun_cmd IO.sleep 600000\n' > "$D/Proof.lean"
(cd "$D"; timeout -k 5 20 "${ENVI[@]}" "${CMP[@]}" > out.json 2> err.txt; echo "exit $?"; wc -c out.json; sleep 2; pgrep -af 'bwrap|bin/lean' | cut -c1-150 || echo "no process left")
