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
    twin_without_record = shutil.copytree(repo, tmp_path / "twin")
    installed = subprocess.run([EARNEST, command], cwd=repo, capture_output=True, text=True, check=False)
    here = run_earnest(twin_without_record, command)
    assert installed.returncode == 1, installed.stderr
    assert (installed.returncode, installed.stdout, installed.stderr) == (here.returncode, here.stdout, here.stderr)
