#!/usr/bin/env bash
# Download Lean 4.37.0, verify it and print nothing else. Sets L in $GITHUB_ENV.
set -eu
URL=https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst
SHA=7b808df6098591a7f3ce1d473e7a6d55043683fc9fb35242db744ce871f25a43
mkdir -p "$RUNNER_TEMP/dl" "$RUNNER_TEMP/lean"
curl -sSfL --retry 3 -o "$RUNNER_TEMP/dl/lean.tar.zst" "$URL"
stat -c 'SIZE %s' "$RUNNER_TEMP/dl/lean.tar.zst"
echo "$SHA  $RUNNER_TEMP/dl/lean.tar.zst" | sha256sum -c -
tar -C "$RUNNER_TEMP/lean" --zstd -xf "$RUNNER_TEMP/dl/lean.tar.zst"
echo "L=$RUNNER_TEMP/lean/lean-4.37.0-linux" >> "$GITHUB_ENV"
