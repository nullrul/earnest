#!/usr/bin/env bash
# Runs inside the container: copy the read-only worktree to /work, install, run the TS evidence tests, then make test.
set -u
mkdir -p /work
cd /src
tar --exclude='./.scratch-review' --exclude='./packages/earnest/.venv' --exclude='*/node_modules' --exclude='./.git' \
  --exclude='*/__pycache__' --exclude='*/.pytest_cache' --exclude='*/.mypy_cache' --exclude='*/.ruff_cache' -cf - . | tar -C /work -xf -
cd /work
export GIT_CONFIG_GLOBAL=/tmp/gitconfig
git config --global user.name probe && git config --global user.email probe@example.com && git config --global init.defaultBranch main
git init -q && git add -A && git commit -q --no-verify -m snapshot
echo "node $(node --version) npm $(npm --version) uv $(uv --version) $(uname -sm)"
cd /work/packages/earnest
(cd tests/fixtures/ts-evidence && npm ci --no-audit --no-fund > /out/npmci.txt 2>&1; echo "NPM_CI_EXIT=$?")
uv sync > /out/uvsync.txt 2>&1; echo "UV_SYNC_EXIT=$?"
uv run python --version
uv run pytest -p no:cacheprovider tests/steps/test_typescript_evidence.py tests/integration/test_typescript_evidence.py > /out/ts-tests.txt 2>&1
echo "TS_TESTS_EXIT=$?"
tail -5 /out/ts-tests.txt
if [ "${FULL:-0}" = 1 ]; then
  cd /work && make test > /out/maketest.txt 2>&1; echo "MAKE_TEST_EXIT=$?"; tail -5 /out/maketest.txt
fi
