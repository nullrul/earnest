"""Tests for earnest.specs: the Git reading, `head` and `items_at` (C6)."""

import os
import shutil
import subprocess
from dataclasses import astuple

import pytest

from earnest import specs
from tests.conftest import commit_all, git
from tests.spec_text import HEAD, SPEC, requirement


OTHER = "openspec/specs/b/spec.md"
COMMIT = "a" * 40


def commit_more(repo):
    """Commit the work tree of repo as it is, and return the new commit's id."""
    git(repo, "add", "--all")
    git(repo, "commit", "--message", "more")
    return git(repo, "rev-parse", "HEAD").strip()


def two_commits(files_repo):
    """Return a repository, the commit of its first state and the commit of its second, with a third state unsaved.

    The first state has `shop-req-1` in `a` and `shop-req-2` in `b`. The second changes the steps of `a`. The work
    tree then holds a third state of `a`, with `shop-req-9`, which no commit holds.
    """
    repo = commit_all(files_repo({SPEC: HEAD + requirement(), OTHER: HEAD + requirement("shop-req-2", "shop-scn-2")}))
    first = git(repo, "rev-parse", "HEAD").strip()
    (repo / SPEC).write_text(HEAD + requirement().replace("answers", "refuses"))
    second = commit_more(repo)
    (repo / SPEC).write_text(HEAD + requirement("shop-req-9", "shop-scn-9"))
    return repo, first, second


def shown(found):
    """Return the items of each answer as (ID, path, line, steps), or None."""
    return [None if each is None else [(str(i.id), i.path, i.line, i.steps) for i in each] for each in found]


def watch(monkeypatch):
    """Return the list that records each `git` command that `subprocess.run` starts from now on, with its input."""
    started = []
    real = subprocess.run

    def spy(command, *args, **kwargs):
        started.append((command[1:], kwargs.get("input")))
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", spy)
    return started


def fake_git(monkeypatch, tmp_path, script):
    """Put a `git` that runs script first on the PATH, and give each Git process a tenth of a second.

    The script runs the real Git as `"$REAL"`, so that a fake can give a well-formed answer and still fail or be slow.
    """
    real = shutil.which("git")
    folder = tmp_path / "fake-bin"
    folder.mkdir()
    (folder / "git").write_text(f"#!/bin/sh\nREAL={real}\n{script}\n")
    (folder / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.defpath}")
    monkeypatch.setattr(specs, "GIT_TIMEOUT", 0.1)


def test_head_gives_the_commit_id_of_head_in_a_project_folder_below_the_top_of_the_repository(files_repo):
    repo = commit_all(files_repo({f"proj/{SPEC}": HEAD + requirement()}))
    commit = git(repo, "rev-parse", "HEAD").strip()
    assert len(commit) == 40
    assert specs.head(repo) == specs.head(repo / "proj") == commit


def test_head_and_items_at_take_the_64_digits_of_a_sha_256_repository(files_repo):
    repo = files_repo({SPEC: HEAD + requirement()})
    git(repo, "init", "--object-format=sha256")
    commit = commit_more(repo)
    assert len(commit) == 64
    assert specs.head(repo) == commit
    assert shown(specs.items_at(repo, [(commit, SPEC)])) == [
        [("shop-req-1", SPEC, 9, specs.read(repo).items[0].steps), ("shop-scn-1", SPEC, 15, ())]
    ]


def test_head_gives_none_outside_git_and_before_the_first_commit(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert specs.head(plain) is None
    git(plain, "init")
    assert specs.head(plain) is None


def test_the_git_variables_of_a_run_that_is_already_going_steer_nothing(files_repo, tmp_path, monkeypatch):
    repo, first, second = two_commits(files_repo)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "a.txt").write_text("a\n")
    commit_all(elsewhere)
    monkeypatch.setenv("GIT_DIR", str(elsewhere / ".git"))
    assert specs.head(repo) == second
    assert specs.items_at(repo, [(first, OTHER)])[0] is not None


def test_items_at_gives_the_items_of_each_pair_as_its_commit_holds_them_in_the_order_of_the_pairs(files_repo):
    repo, first, second = two_commits(files_repo)
    pairs = [(second, SPEC), (first, SPEC), (first, OTHER), (second, OTHER), (first, SPEC)]
    answers = shown(specs.items_at(repo, pairs))
    steps = ("- **WHEN** a member acts", "- **THEN** the system answers")
    changed = ("- **WHEN** a member acts", "- **THEN** the system refuses")
    one, two = ("shop-req-1", SPEC, 9, (steps,)), ("shop-scn-1", SPEC, 15, ())
    other = [("shop-req-2", OTHER, 9, (steps,)), ("shop-scn-2", OTHER, 15, ())]
    assert answers == [
        [("shop-req-1", SPEC, 9, (changed,)), two],
        [one, two],
        other,
        other,
        [one, two],
    ]


def test_the_items_of_a_commit_are_read_like_the_items_of_a_work_tree(files_repo):
    repo = commit_all(files_repo({SPEC: HEAD + requirement() + requirement("shop-req-2", "shop-scn-2")}))
    (found,) = specs.items_at(repo, [(specs.head(repo), SPEC)])
    assert [astuple(item) for item in found] == [astuple(item) for item in specs.read(repo).items]


def test_a_byte_order_mark_and_crlf_line_ends_in_a_commit_move_no_line(files_repo):
    text = HEAD + requirement()
    repo = files_repo({SPEC: text})
    (repo / SPEC).write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    commit_all(repo)
    (found,) = specs.items_at(repo, [(specs.head(repo), SPEC)])
    assert [astuple(item) for item in found] == [astuple(item) for item in specs.read(repo).items]
    assert found[0].line == 9


def test_items_at_reads_below_the_top_of_the_repository_from_the_project_folder(files_repo):
    repo = commit_all(files_repo({f"proj/{SPEC}": HEAD + requirement()}))
    commit = specs.head(repo / "proj")
    assert shown(specs.items_at(repo / "proj", [(commit, SPEC)]))[0][0] == (
        "shop-req-1",
        SPEC,
        9,
        specs.read(repo / "proj").items[0].steps,
    )
    assert specs.items_at(repo, [(commit, SPEC)]) == (None,)  # the path is relative to the folder it is asked in


def test_items_at_starts_one_git_process_for_all_pairs(files_repo, monkeypatch):
    repo, first, second = two_commits(files_repo)
    started = watch(monkeypatch)
    specs.items_at(repo, [(first, SPEC), (second, SPEC), (first, OTHER)])
    names = f"{first}:./{SPEC}\n{second}:./{SPEC}\n{first}:./{OTHER}\n".encode()
    assert started == [(["cat-file", "--batch"], names)]


def test_head_starts_one_git_process(files_repo, monkeypatch):
    repo, _, _ = two_commits(files_repo)
    started = watch(monkeypatch)
    specs.head(repo)
    assert started == [(["rev-parse", "--verify", "HEAD"], b"")]


@pytest.mark.parametrize("pairs", [[], [("HEAD", SPEC)], [(COMMIT, "a\nb")]])
def test_items_at_starts_no_process_while_no_pair_can_be_asked(files_repo, monkeypatch, pairs):
    repo, _, _ = two_commits(files_repo)
    started = watch(monkeypatch)
    assert specs.items_at(repo, pairs) == (None,) * len(pairs)
    assert started == []


@pytest.mark.parametrize(
    ("commit", "path"),
    [
        ("0" * 40, SPEC),  # Git answers `missing`: no such commit
        ("FIRST", "openspec/specs/zzz/spec.md"),  # no such file in the commit
        ("FIRST", "openspec/specs"),  # a folder is no file
        ("FIRST", "openspec/specs/a/spec.md/"),
        ("HEAD", SPEC),
        ("main", SPEC),
        ("FIRST~0", SPEC),
        (COMMIT[:39], SPEC),
        (COMMIT + "a", SPEC),
        ("a" * 63, SPEC),
        ("a" * 65, SPEC),
        ("g" * 40, SPEC),
        ("FIRST\n", SPEC),
        ("FIRST:x", SPEC),
        ("FIRST", "openspec/specs/a\nb/spec.md"),
        ("FIRST", "openspec/specs/a/spec.md\n" + OTHER),
    ],
)
def test_items_at_gives_none_for_a_pair_git_cannot_answer_and_keeps_the_others_in_place(files_repo, commit, path):
    repo, first, _ = two_commits(files_repo)
    good = shown(specs.items_at(repo, [(first, OTHER)]))[0]
    asked = [(first, OTHER), (commit.replace("FIRST", first), path), (first, OTHER)]
    assert shown(specs.items_at(repo, asked)) == [good, None, good]


def test_items_at_gives_none_for_every_pair_in_a_folder_without_git(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert specs.items_at(plain, [(COMMIT, SPEC), (COMMIT, OTHER)]) == (None, None)


def test_items_at_gives_none_for_a_path_that_is_not_utf_8(files_repo):
    repo, first, _ = two_commits(files_repo)
    # `os.walk` hands a folder name that is not UTF-8 over as a surrogate; Git answers `missing` for its bytes
    assert specs.items_at(repo, [(first, "openspec/specs/caf\udce9/spec.md")]) == (None,)


@pytest.mark.parametrize(
    "script",
    [
        '"$REAL" "$@"; exit 1',  # a failed command that printed a good answer
        'sleep 1; exec "$REAL" "$@"',  # a timeout, then a good answer
        "echo 'abc blob 99'",  # an answer shorter than its size
        "printf ''",  # no answer
    ],
)
def test_a_failed_command_a_timeout_and_a_broken_answer_give_none(files_repo, tmp_path, monkeypatch, script):
    repo, first, _ = two_commits(files_repo)
    assert specs.items_at(repo, [(first, SPEC)])[0] is not None  # the real Git answers it, so only the fake can fail
    fake_git(monkeypatch, tmp_path, script)
    assert specs.items_at(repo, [(first, SPEC)]) == (None,)
    assert specs.head(repo) is None


def test_no_git_on_the_path_gives_none(files_repo, tmp_path, monkeypatch):
    repo, first, _ = two_commits(files_repo)
    (tmp_path / "empty").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert specs.items_at(repo, [(first, SPEC)]) == (None,)
    assert specs.head(repo) is None
