"""Integration: the installed `earnest` command, a child process, gives what `run_earnest` gives in this process."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import lay_over, verdicts_file
from tests.sarif import run_earnest


EARNEST = Path(sys.executable).with_name("earnest")


@pytest.mark.parametrize("command", ["lint", "check"])
def test_the_installed_command_matches_the_call_in_this_process(fixture_repo, tmp_path, monkeypatch, command):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file('seeded-change')}")
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    twin = shutil.copytree(repo, tmp_path / "twin")  # `check` writes a record, which the second run would reuse
    installed = subprocess.run([EARNEST, command], cwd=repo, capture_output=True, text=True, check=False)
    here = run_earnest(twin, command)
    assert installed.returncode == 1, installed.stderr
    assert (installed.returncode, installed.stdout, installed.stderr) == (here.returncode, here.stdout, here.stderr)
