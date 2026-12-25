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
echo "### WITH A WRAPPER THAT COVERS MORE"
fresh; cp trial/lean/hostile-proof.lean "$D/Proof.lean"; sed -i "s|@HOME@|$HOME|g; s|@WS@|$GITHUB_WORKSPACE|g" "$D/Proof.lean"
cat > /opt/shim/covered-bwrap <<'W'
#!/bin/bash
# The first three arguments are `--ro-bind / /`. Later binds of the comparator still win.
exec /usr/bin/bwrap "${@:1:3}" --tmpfs /opt --tmpfs /srv --tmpfs /mnt --tmpfs /media "${@:4}"
W
chmod +x /opt/shim/covered-bwrap
ENVI+=("COMPARATOR_BWRAP=/opt/shim/covered-bwrap")
judge "hostile proof, covered"
grep -ao "$C-[a-z]*" "$D/out.json" | sort -u | sed 's/^/still in the report: /'; echo "canaries listed above, if any"
kill $SERVER
