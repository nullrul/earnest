#!/usr/bin/env bash
. trial/lean/lib.sh
echo "### SANDBOX STATE"
grep PRETTY /etc/os-release; sysctl kernel.apparmor_restrict_unprivileged_userns kernel.unprivileged_userns_clone user.max_user_namespaces
which bwrap && { bwrap --version; ls -l "$(which bwrap)"; dpkg -S "$(which bwrap)"; }
ls /etc/apparmor.d | grep -iE 'bwrap|unpriv'; dpkg -S /etc/apparmor.d/bwrap-userns-restrict
if ! which bwrap; then sudo apt-get update -qq; sudo apt-get install -y -qq bubblewrap 2>&1 | tail -3; fi
bwrap --unshare-all --ro-bind / / true; echo "plain bwrap exit $?"
if [ "${1:-}" = state ]; then
  fresh; judge "before any system change" full
  echo "### now with the sysctl"
  sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
  fresh; judge "after kernel.apparmor_restrict_unprivileged_userns=0"
  exit 0
fi
echo "### MANIFEST AS LAKE WRITES IT"
fresh; rm "$D/lake-manifest.json"; (cd "$D"; "$L/bin/lake" build Model 2>&1; echo "exit $?"; cat lake-manifest.json; ls -A)
echo "### NO MANIFEST"; fresh; rm "$D/lake-manifest.json"; judge "no manifest" full
fresh; judge sound full
for c in sorry native axiom missing statement wrong nokernel; do fresh; cp "trial/lean/cases/$c.lean" "$D/Proof.lean"; judge "$c" full; done
echo "### BWRAP HIDDEN"
fresh; mkdir "$D/bin"; for t in git env which; do ln -s "$(which $t)" "$D/bin/$t"; done
(cd "$D"; env -i "PATH=$D/bin" "HOME=$HOME" "${CMP[@]}"; echo "exit $?")
echo "### USER NAMESPACES OFF"
sudo sysctl -w user.max_user_namespaces=0
fresh; judge "user namespaces off" full
sudo sysctl -w user.max_user_namespaces=58121
echo "### AS ROOT, THEN UNPRIVILEGED"
fresh; chmod 755 "$D"
sudo chown -R 65534:65534 "$D"
sudo env -i "PATH=$PATH" HOME=/nonexistent bash -c "id -u; cd $D; time setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs $L/bin/lake comparator --paranoid --json > /tmp/asroot.json; echo setpriv exit \$?"
steps /tmp/asroot.json; cat /tmp/asroot.json | head -30
sudo rm -rf "$D/.lake"
sudo env -i "PATH=$PATH" bash -c "cd $D; runuser -u nobody -- $L/bin/lake comparator --paranoid --json > /tmp/asroot2.json; echo runuser exit \$?"
steps /tmp/asroot2.json
echo "### SOURCES"
cd "$L/src/lean"
cat lake/Lake/Check/Compare.lean lake/Lake/Check/Axioms.lean
grep -n -A6 'def addDeclCore\|opaque whnf\|opaque isDefEq\|def importModules\|def writeModule\|def setMainModule\|def mkEmptyEnvironment\|unsafe def evalConst\|structure Import ' Lean/Environment.lean Lean/Setup.lean
grep -rn 'lean_kernel_whnf\|lean_kernel_is_def_eq\|lean_eval_const' Lean | head
grep -n -B2 -A8 'def compileDecl' Lean/Compiler/*.lean Lean/*.lean | head -40
grep -n 'instance' Init/Data/Int/Basic.lean | head -20
grep -n -B3 -A12 '^structure String\b' Init/Prelude.lean
