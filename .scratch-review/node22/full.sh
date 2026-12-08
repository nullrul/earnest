#!/usr/bin/env bash
# Inside the container: copy the worktree to /work as a fresh Git repo and run `make test` from its root.
set -u
mkdir -p /work
cd /src
tar --exclude='./.scratch-review' --exclude='./packages/earnest/.venv' --exclude='*/node_modules' --exclude='./.git' \
  --exclude='*/__pycache__' --exclude='*/.pytest_cache' --exclude='*/.mypy_cache' --exclude='*/.ruff_cache' -cf - . | tar -C /work -xf -
cd /work
export GIT_CONFIG_GLOBAL=/tmp/gitconfig
git config --global user.name probe && git config --global user.email probe@example.com && git config --global init.defaultBranch main
git init -q && git add -A && git commit -q --no-verify -m snapshot
echo "node $(node --version) npm $(npm --version) $(uname -sm) jq $(jq --version)"
make test > /out/maketest.txt 2>&1
echo "MAKE_TEST_EXIT=$?"
grep -E '^(FAILED|ERROR)|passed|failed|FAIL' /out/maketest.txt | tail -20
