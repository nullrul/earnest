#!/usr/bin/env bash
# Inside the prepared container: run earnest check --evidence on /repo, then the driver that prints failing tool output.
set -u
PKG=/work/packages/earnest
echo "node $(node --version) $(uname -sm)"
ip -o addr 2>/dev/null || cat /proc/net/if_inet6 /proc/net/route 2>/dev/null | head -5
node -e 'require("dns").lookup("localhost", { hints: require("dns").ADDRCONFIG }, (e, a, f) => console.log("lookup localhost ADDRCONFIG:", e ? e.code : a + " family " + f))'
node -e 'require("dns").lookup("localhost", { all: true, hints: require("dns").ADDRCONFIG }, (e, a) => console.log("lookup all ADDRCONFIG:", e ? e.code : JSON.stringify(a)))'
cd /repo
export EARNEST_JUDGE="stub:$PKG/tests/fixtures/ts-evidence/judge-verdicts.json"
uv run --offline --quiet --project "$PKG" earnest check --evidence > /tmp/sarif.json 2> /tmp/err.txt
echo "CHECK_EXIT=$?"
cat /tmp/err.txt
uv run --offline --quiet --project "$PKG" python /src/.scratch-review/node22/driver.py > /dev/null 2> /tmp/drv.txt
echo "DRIVER_EXIT=$?"
tail -c 5000 /tmp/drv.txt
