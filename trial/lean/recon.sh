#!/usr/bin/env bash
# Throwaway reconnaissance: digest of the release and the shipped sources.
set -u
export TERM=dumb
id
cat /etc/os-release | head -3
uname -r
echo "ImageVersion=${ImageVersion:-}"
sysctl kernel.unprivileged_userns_clone kernel.apparmor_restrict_unprivileged_userns user.max_user_namespaces
which bwrap git zstd elan lean lake env setpriv runuser
git --version
URL=https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst
mkdir -p "$RUNNER_TEMP/dl" "$RUNNER_TEMP/lean"
curl -sSfIL "$URL" | grep -iE '^(HTTP|content-length|last-modified|location)' | cut -c1-120
time curl -sSfL -o "$RUNNER_TEMP/dl/lean.tar.zst" "$URL"
stat -c 'SIZE %s' "$RUNNER_TEMP/dl/lean.tar.zst"
sha256sum "$RUNNER_TEMP/dl/lean.tar.zst"
time tar -C "$RUNNER_TEMP/lean" --zstd -xf "$RUNNER_TEMP/dl/lean.tar.zst"
ls "$RUNNER_TEMP/lean"
L=$(echo "$RUNNER_TEMP"/lean/*)
du -sh "$L"
ls "$L/bin"
"$L/bin/lean" --version
"$L/bin/lake" --version
"$L/bin/lake" comparator --help
echo "=== exit $?"
S="$L/src/lean/lake/Lake"
ls "$S" "$S/CLI"
grep -rln -i 'comparator\|bwrap' "$L/src/lean/lake" "$L/src/lean/Lean" | head -40
for f in $(grep -rl -i 'bwrap' "$L/src/lean/lake"); do echo "=====FILE $f"; cat "$f"; done
