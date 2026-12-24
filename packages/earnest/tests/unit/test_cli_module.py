"""`python -m earnest.cli` runs the command. Without a `__main__` guard it ran nothing and exited 0."""

import subprocess
import sys

from tests.sarif import child_env


def test_the_cli_module_runs_the_command_it_is_given(tmp_path):
    command = [sys.executable, "-m", "earnest.cli", "lint"]
    done = subprocess.run(command, cwd=tmp_path, env=child_env(), capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr.startswith("earnest: ")
