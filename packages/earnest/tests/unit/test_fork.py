"""The aidlc_fork gate's helper fails, never skips, and runs the fork in a scrubbed environment."""

import re
import shutil
from pathlib import Path

import pytest

from tests.fork import ENTRY, FORK_ENV, Fork, fork_checkout, run_fork
from tests.sarif import EARNEST, ISOLATED_GIT


def _checkout(tmp_path: Path) -> Path:
    (tmp_path / ENTRY).parent.mkdir(parents=True)
    (tmp_path / ENTRY).write_text("")
    return tmp_path


def test_missing_variable_fails(monkeypatch):
    monkeypatch.delenv(FORK_ENV, raising=False)
    with pytest.raises(pytest.fail.Exception, match=FORK_ENV):
        fork_checkout()


def test_relative_path_fails(monkeypatch):
    monkeypatch.setenv(FORK_ENV, "aidlc-workflows")
    with pytest.raises(pytest.fail.Exception, match="not an AI-DLC fork checkout"):
        fork_checkout()


def test_path_without_the_entry_fails(monkeypatch, tmp_path):
    monkeypatch.setenv(FORK_ENV, str(tmp_path))
    with pytest.raises(pytest.fail.Exception, match="not an AI-DLC fork checkout"):
        fork_checkout()


def test_missing_bun_fails(monkeypatch, tmp_path):
    monkeypatch.setenv(FORK_ENV, str(_checkout(tmp_path / "fork")))
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(pytest.fail.Exception, match="bun"):
        fork_checkout()


def test_found_checkout_and_bun(monkeypatch, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "bun").write_text("#!/bin/sh\n")
    (bin_dir / "bun").chmod(0o755)
    monkeypatch.setenv(FORK_ENV, str(_checkout(tmp_path / "fork")))
    monkeypatch.setenv("PATH", str(bin_dir))
    assert fork_checkout() == (tmp_path / "fork", bin_dir / "bun")


def test_the_gate_never_skips():
    tests = Path(__file__).resolve().parents[1]
    for path in (tests / "fork.py", tests / "steps" / "test_aidlc_fork.py", tests / "features" / "aidlc_fork.feature"):
        assert path.exists(), path  # a Gherkin @skip tag becomes a skip mark, so the feature is scanned too
        assert not re.search(r"\.skip\b|skipif|importorskip|xfail|@skip\b", path.read_text()), path


def test_run_fork_scrubs_and_names_the_repo(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_SESSION_ID", "leak")
    repo = tmp_path / "repo"
    repo.mkdir()
    bun = tmp_path / "bun"
    bun.write_text("#!/bin/sh\nenv\n")
    bun.chmod(0o755)
    fork = Fork(tmp_path, bun, tmp_path / "stage-graph.json")
    first, second = (
        dict(line.split("=", 1) for line in run_fork(repo, fork, "engine").stdout.splitlines()) for _ in range(2)
    )
    expected = {"HOME", "PATH", "AIDLC_PROJECT_DIR", "AIDLC_RUNTIME_PROJECT_DIR", "AIDLC_STAGE_GRAPH", *ISOLATED_GIT}
    assert set(first) - {"PWD", "SHLVL", "_"} == expected  # the shell standing in for bun adds those three
    git = Path(shutil.which("git") or "/usr/bin/git")
    assert first["PATH"].split(":")[:3] == [str(EARNEST.parent), str(tmp_path), str(git.parent)]
    assert first["AIDLC_PROJECT_DIR"] == first["AIDLC_RUNTIME_PROJECT_DIR"] == str(repo)
    assert Path(first["HOME"]).parent == Path(second["HOME"]).parent == tmp_path  # a fresh HOME per call
    assert first["HOME"] != second["HOME"]
