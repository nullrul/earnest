#!/usr/bin/env bash
# Run the M8 BDD feature with Homebrew's Node 25 first on the PATH.
export PATH=/opt/homebrew/opt/node@25/bin:$PATH
echo "node $(node --version) at $(command -v node)"
cd /Users/rc/Projects/earnest/.claude/worktrees/wf_5b14371f-332-34/packages/earnest
uv run pytest -p no:cacheprovider -q tests/steps/test_typescript_evidence.py > /Users/rc/scratch/earnest-rev-332-34/node25.txt 2>&1
echo "EXIT=$?"
tail -3 /Users/rc/scratch/earnest-rev-332-34/node25.txt
