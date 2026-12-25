#!/usr/bin/env bash
. trial/lean/lib.sh
sudo cp -r "$L" /opt/lean; B=/opt/lean/bin/lake
for how in "setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs" "runuser -u nobody --"; do
  fresh; sudo chown -R 65534:65534 "$D"
  sudo env -i "PATH=$PATH" HOME=/nonexistent bash -c "id -u; cd $D; $how $B comparator --paranoid --json > /tmp/r.json 2> /tmp/r.err; echo \"$how: exit \$?\""
  steps /tmp/r.json; head -5 /tmp/r.err; sudo ls -la "$D/.lake" | head -5
done
echo "### PLAIN ROOT"; fresh; sudo env -i "PATH=$PATH" HOME=/root bash -c "cd $D; $B comparator --paranoid --json > /tmp/r2.json; echo exit \$?"; steps /tmp/r2.json; grep -o "bwrap: .*" /tmp/r2.json
echo "### PRIVATE FOLDER OF ROOT, MODE 700"; fresh; sudo chown -R root:root "$D"
sudo bash -c "cd $D; setpriv --reuid=65534 --regid=65534 --clear-groups $B comparator --json; echo exit \$?"
echo "### TOOLCHAIN BELOW A CLOSED HOME"; ls -ld "$HOME"; namei -m "$L/bin/lake" | head
echo "### TIMINGS"; nproc; grep -m1 'model name' /proc/cpuinfo; for i in 1 2 3; do fresh; judge "sound, run $i"; done | grep '#####'
CMP=("$L/bin/lake" comparator --json); fresh; judge "sound, without --paranoid" | grep '#####'
for i in 1 2 3; do M=$(mktemp -d); cp trial/lean/project/Model.lean trial/lean/Earnest.lean "$M"; ( cd "$M"; export PATH="$L/bin:$PATH" LEAN_PATH="$M"; time (lean -o Model.olean Model.lean; lean --run Earnest.lean model > /dev/null) ) 2>&1 | grep real; done
M=$(mktemp -d); cp trial/lean/project/Model.lean trial/lean/Earnest.lean "$M"; cd "$M"; export PATH="$L/bin:$PATH" LEAN_PATH="$M"; lean -o Model.olean Model.lean; /usr/bin/time -v lean --run Earnest.lean model 2>&1 | grep -E 'Maximum|Elapsed'
