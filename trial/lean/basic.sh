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
  echo "### now with a profile for bwrap only"
  sudo tee /etc/apparmor.d/bwrap > /dev/null <<'P'
abi <abi/4.0>,
include <tunables/global>
profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
}
P
  sudo apparmor_parser -r /etc/apparmor.d/bwrap; echo "parser exit $?"
  fresh; judge "with an AppArmor profile"
  sudo apparmor_parser -R /etc/apparmor.d/bwrap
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
