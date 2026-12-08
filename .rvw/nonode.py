"""Run the TypeScript evidence tests with a PATH that holds only git and uv, so node is not on it."""

import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent / "packages" / "earnest"
BIN = HERE / "nonode-bin"
BIN.mkdir(exist_ok=True)
for tool in ("git", "uv"):
    found = shutil.which(tool)
    assert found, tool
    link = BIN / tool
    if not link.exists():
        link.symlink_to(found)
assert shutil.which("node", path=str(BIN)) is None
env = {**os.environ, "PATH": str(BIN)}
with (HERE / "nonode.txt").open("w") as out:
    code = subprocess.run(
        [
            "uv",
            "run",
            "pytest",
            "-rA",
            "-p",
            "no:cacheprovider",
            "tests/integration/test_typescript_evidence.py",
            "tests/steps/test_typescript_evidence.py",
        ],
        cwd=PKG,
        env=env,
        stdout=out,
        stderr=subprocess.STDOUT,
        check=False,
    ).returncode
print("EXIT", code)
