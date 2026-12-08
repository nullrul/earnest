#!/usr/bin/env bash
# Inside a networked container: copy the worktree to /work, install, and build /repo from the fixture as the demo does.
set -eu
mkdir -p /work
cd /src
tar --exclude='./.scratch-review' --exclude='./packages/earnest/.venv' --exclude='*/node_modules' --exclude='./.git' \
  --exclude='*/__pycache__' -cf - . | tar -C /work -xf -
PKG=/work/packages/earnest
FIXTURE=$PKG/tests/fixtures/ts-evidence
(cd "$FIXTURE" && npm ci --no-audit --no-fund > /dev/null 2>&1)
(cd "$PKG" && uv sync > /dev/null 2>&1)
export GIT_AUTHOR_NAME=f GIT_AUTHOR_EMAIL=f@example.com GIT_COMMITTER_NAME=f GIT_COMMITTER_EMAIL=f@example.com
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
mkdir -p /repo && cp -R "$FIXTURE"/. /repo/
rm -rf /repo/node_modules /repo/judge-verdicts.json
ln -s "$FIXTURE/node_modules" /repo/node_modules
cd /repo && git init -q -b main && git add -A && git commit -q --no-verify -m fixture
echo prep-done
