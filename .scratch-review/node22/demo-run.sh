#!/usr/bin/env bash
# Inside the container: copy the worktree to /work, install, build the fixture repo as the demo does, run the driver.
set -u
mkdir -p /work
cd /src
tar --exclude='./.scratch-review' --exclude='./packages/earnest/.venv' --exclude='*/node_modules' --exclude='./.git' \
  --exclude='*/__pycache__' -cf - . | tar -C /work -xf -
echo "node $(node --version) $(uname -sm)"
PKG=/work/packages/earnest
FIXTURE=$PKG/tests/fixtures/ts-evidence
(cd "$FIXTURE" && npm ci --no-audit --no-fund > /dev/null 2>&1; echo "NPM_CI_EXIT=$?")
(cd "$PKG" && uv sync > /dev/null 2>&1; echo "UV_SYNC_EXIT=$?")
export GIT_AUTHOR_NAME=f GIT_AUTHOR_EMAIL=f@example.com GIT_COMMITTER_NAME=f GIT_COMMITTER_EMAIL=f@example.com
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
mkdir -p /repo && cp -R "$FIXTURE"/. /repo/
rm -rf /repo/node_modules /repo/judge-verdicts.json
ln -s "$FIXTURE/node_modules" /repo/node_modules
cd /repo && git init -q -b main && git add -A && git commit -q --no-verify -m fixture
export EARNEST_JUDGE="stub:$FIXTURE/judge-verdicts.json"
uv run --quiet --project "$PKG" earnest check --evidence > /tmp/sarif.json 2> /tmp/err.txt
echo "CHECK_EXIT=$?"
cat /tmp/err.txt
if [ "${DRIVER:-1}" = 1 ]; then
  uv run --quiet --project "$PKG" python /src/.scratch-review/node22/driver.py > /dev/null 2> /tmp/drv.txt
  echo "DRIVER_EXIT=$?"
  tail -c 6000 /tmp/drv.txt
fi
