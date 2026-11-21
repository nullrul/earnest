"""The aidlc_fork gate's helper fails, never skips, and runs the fork in a scrubbed environment."""

import re
from pathlib import Path

import pytest

from tests.fork import ENTRY, FORK_ENV, Fork, fork_checkout, fork_env, run_fork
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
        if path.exists():  # a Gherkin @skip tag becomes a skip mark, so the feature is scanned too
            assert not re.search(r"\.skip\b|skipif|importorskip|xfail|@skip\b", path.read_text()), path


def test_environment_is_scrubbed(monkeypatch):
    monkeypatch.setenv("CLAUDE_SESSION_ID", "leak")
    env = fork_env(Path("/opt/bun/bin/bun"), Path("/tmp/home"), AIDLC_PROJECT_DIR="/repo")
    assert set(env) == {"HOME", "PATH", "AIDLC_PROJECT_DIR", *ISOLATED_GIT}
    assert env["PATH"].split(":")[:2] == [str(EARNEST.parent), "/opt/bun/bin"]
    assert env["HOME"] == "/tmp/home"


def test_run_fork_scrubs_and_names_the_repo(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_SESSION_ID", "leak")
    bun = tmp_path / "bun"
    bun.write_text("#!/bin/sh\nenv\n")
    bun.chmod(0o755)
    fork = Fork(tmp_path, bun, tmp_path / "stage-graph.json", tmp_path / "home")
    seen = dict(line.split("=", 1) for line in run_fork(tmp_path, fork, "engine").stdout.splitlines())
    assert seen["AIDLC_PROJECT_DIR"] == seen["AIDLC_RUNTIME_PROJECT_DIR"] == str(tmp_path)
    assert seen["HOME"] == str(tmp_path / "home")
    assert "CLAUDE_SESSION_ID" not in seen
