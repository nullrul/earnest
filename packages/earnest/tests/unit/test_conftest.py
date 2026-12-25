"""Tests for the conftest helpers that build fixture projects."""

import os
import subprocess
import sys
from unittest.mock import MagicMock

import pytest

import tests.conftest
from earnest import specs
from earnest.adapters import typescript
from tests.sarif import write


@pytest.mark.parametrize("send", ["kill", "killpg"])
@pytest.mark.parametrize("pid", [MagicMock().pid, True, 1, 0, -1], ids=["mock", "true", "init", "own-group", "all"])
def test_no_test_can_signal_init_its_own_group_or_a_mock_process(monkeypatch, send, pid):
    monkeypatch.undo()
    with pytest.raises(AssertionError, match="must not signal"):
        getattr(os, send)(pid, 0)  # signal 0 harms nothing if the guard is gone


def test_a_signal_to_a_real_process_still_goes_through():
    os.kill(os.getpid(), 0)
    with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE, start_new_session=True) as child:
        os.killpg(child.pid, 0)  # pytest's own group can be 0 or 1, as in a container without an init
        child.communicate(b"\n")


@pytest.mark.parametrize(
    ("owner", "name", "read"),
    [
        (typescript._Lexer, "emit", lambda: typescript.scan("a")),
        (specs, "_line_end", lambda: specs._shown_lines([specs.Line(1, "<!-- a -->")], frozenset())),
    ],
    ids=["typescript", "specs"],
)
def test_a_reader_that_stands_still_fails_its_test_and_only_one_call_counts(monkeypatch, owner, name, read):
    monkeypatch.setattr(tests.conftest, "_TURNS", 100)
    for _ in range(200):
        read()
    monkeypatch.setattr(owner, name, lambda *_: 0)
    with pytest.raises(pytest.fail.Exception, match="does not end: it took more than 100 turns"):
        read()


def test_a_fixture_copy_and_an_overlay_hold_the_project_s_files_alone(tmp_path, monkeypatch, fixture_repo):
    fixture = tmp_path / "fixtures" / "fx"
    for path in ("src/a.py", "override/src/b.py", "judge-verdicts.json"):
        write(fixture, path, "x = 1\n")
    for path in ("src", "override/src"):
        (fixture / path / "__pycache__").mkdir()
        (fixture / path / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\0")
    monkeypatch.setattr(tests.conftest, "FIXTURES", fixture.parent)

    def held(repo):
        return sorted(path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file())

    repo = fixture_repo("fx")
    assert held(repo) == ["src/a.py"]
    assert held(tests.conftest.lay_over(repo, "fx", "override")) == ["src/a.py", "src/b.py"]


def test_commit_all_puts_a_fixture_copy_in_a_new_repository_with_one_commit_and_a_clean_work_tree(files_repo):
    repo = files_repo({"a.txt": "a\n", "dir/b.txt": "b\n"})

    assert tests.conftest.commit_all(repo) == repo

    assert tests.conftest.git(repo, "rev-list", "--count", "HEAD").strip() == "1"
    assert tests.conftest.git(repo, "ls-files").split() == ["a.txt", "dir/b.txt"]
    assert tests.conftest.git(repo, "status", "--porcelain") == ""


def test_commit_all_gives_the_commit_a_fixed_author_and_date_whatever_the_user_s_git_configuration(
    files_repo, tmp_path, monkeypatch
):
    hostile = tmp_path / "hostile-gitconfig"
    hostile.write_text(
        "[user]\n\tname = Intruder\n\temail = intruder@example.com\n[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(hostile))
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Intruder")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:00:00+00:00")
    repo = tests.conftest.commit_all(files_repo({"a.txt": "a\n"}))

    log = tests.conftest.git(repo, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%at|%ct")
    author = "earnest-tests <tests@earnest.invalid>"
    assert log.strip() == f"{author}|{author}|946684800|946684800"


def test_commit_all_makes_its_own_repository_when_the_environment_names_another_git_directory(
    files_repo, tmp_path, monkeypatch
):
    elsewhere = tmp_path / "elsewhere"
    monkeypatch.setenv("GIT_DIR", str(elsewhere))
    repo = tests.conftest.commit_all(files_repo({"a.txt": "a\n"}))

    assert (repo / ".git").is_dir()
    assert not elsewhere.exists()
