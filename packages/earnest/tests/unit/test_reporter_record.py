"""Tests for earnest.reporter: what the log and the summary report, and how the assessment record is read and written."""

import fcntl
import json
import os
import re
from pathlib import Path

import pytest

from earnest import reporter
from earnest.reporter import Finding, Record, RecordError, Run
from tests.sarif import sarif_run


RECORD = ".earnest/assessment.json"
EMPTY = {"judge": {"requirements": {}}, "evidence": {}}
CHANGE = "change:first"
OVERRIDE = "change:first cannot override the assessment version or scopes"
MAIN_VERSION = "mainVersion must be 3 during a selected-first migration"
NOT_A_RECORD = "the file is not a JSON object with a version"


def seed(root, data):
    """Write data, as JSON unless it is text already, to the record under root, and return the file and its bytes."""
    path = root / RECORD
    path.parent.mkdir(parents=True)
    path.write_bytes((data if isinstance(data, str) else json.dumps(data)).encode())
    return path, path.read_bytes()


def scoped(**view):
    """Return a version 4 record whose one change holds view over the empty slots."""
    return {"version": 4, **EMPTY, "changeScopes": {CHANGE: {**EMPTY, **view}}}


# [utest->earnest-req-141]
def test_the_log_lists_the_observations_of_record_in_their_order():
    observations = (
        {"subject": "shop-req-1", "question": "implemented"},
        {"subject": "shop-req-1", "question": "tested"},
        {"subject": "shop-req-2", "question": "implemented"},
    )
    run = Run(model="stub:x", prompt="sha256:p", observations=observations)
    assert sarif_run(reporter.sarif([], {}, run))["properties"]["observations"] == list(observations)


# [utest->earnest-req-41]
# [utest->earnest-req-62]
def test_each_kind_of_note_is_counted_in_the_log_and_at_the_end_of_the_summary():
    findings = [
        Finding("a.md", 1, "earnest/gap", "shop-req-1", "add a test"),
        Finding("a.md", 2, "earnest/pending", "shop-req-2", "not yet"),
        Finding("a.md", 3, "earnest/equivalent", "shop-req-3", "same"),
        Finding("a.md", 4, "earnest/equivalent", "shop-req-4", "same"),
        Finding("a.md", 5, "earnest/unmutable", "shop-req-5", "nothing to mutate"),
    ]
    properties = sarif_run(reporter.sarif(findings, {}, Run()))["properties"]
    assert (properties["pending"], properties["equivalent"], properties["unmutable"]) == (1, 2, 1)
    summary = reporter.summary(findings, {"shop-req-1": "traced"})
    assert summary.splitlines()[-1] == "findings: 5, errors: 1, pending: 1, equivalent: 2, unmutable: 1"


# [utest->earnest-req-34]
@pytest.mark.parametrize("key", ["first", "change:"])
def test_a_record_with_a_key_that_is_no_change_scope_is_refused_by_read_and_write(tmp_path, key):
    path, before = seed(tmp_path, {"version": 4, **EMPTY, "changeScopes": {key: EMPTY}})
    for action in (lambda: reporter.read_record(tmp_path), lambda: reporter.write_record(tmp_path, Record())):
        with pytest.raises(RecordError) as error:
            action()
        assert str(error.value) == f".earnest/assessment.json has an invalid change scope: {key!r}"
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


# [utest->earnest-req-42]
def test_reading_without_a_selection_gives_main_and_nothing_of_a_change(tmp_path):
    main = {"judge": {"requirements": {"shop-req-1": {}}}, "evidence": {"shop-req-1": {"result": "passed"}}}
    change = {"judge": {"requirements": {"shop-req-2": {}}}, "evidence": {"shop-req-2": {"result": "failed"}}}
    seed(tmp_path, {"version": 4, **main, "changeScopes": {CHANGE: change}})
    assert reporter.read_record(tmp_path) == Record(judge=main["judge"], evidence=main["evidence"])
    assert reporter.read_record(tmp_path, CHANGE) == Record(
        judge=change["judge"], evidence=change["evidence"], scope=CHANGE
    )


# [utest->earnest-req-34]
@pytest.mark.parametrize(
    ("data", "reason"),
    [
        pytest.param(
            '{"version": 4, "judge": {}, "evidence": {"shop-req-1": {}, "shop-req-1": {}}}',
            "ValueError: duplicate JSON key",
            id="a key written twice",
        ),
        pytest.param([], f"TypeError: {NOT_A_RECORD}", id="no object"),
        pytest.param(
            {"version": 3, **EMPTY, "changeScopes": {}},
            "TypeError: only version 4 supports scoped history",
            id="scopes before version 4",
        ),
        pytest.param(
            {"version": 4, **EMPTY, "changeScopes": []},
            "TypeError: changeScopes must be a JSON object",
            id="scopes in an array",
        ),
        pytest.param({**scoped(), "mainVersion": 4}, f"TypeError: {MAIN_VERSION}", id="another main version"),
        pytest.param(
            {"version": 4, **EMPTY, "mainVersion": 3}, f"TypeError: {MAIN_VERSION}", id="no change to migrate"
        ),
        pytest.param(
            {"version": 4, **EMPTY, "changeScopes": {CHANGE: []}},
            "TypeError: change:first must be a JSON object",
            id="a change in an array",
        ),
        pytest.param(scoped(version=4), f"TypeError: {OVERRIDE}", id="a change with a version"),
        pytest.param(scoped(mainVersion=3), f"TypeError: {OVERRIDE}", id="a change with a main version"),
        pytest.param({"version": 4, **EMPTY, "judge": []}, "TypeError: judge must be a JSON object", id="judge"),
        pytest.param(
            {"version": 4, **EMPTY, "judge": {"requirements": []}},
            "TypeError: judge.requirements must be a JSON object",
            id="requirements",
        ),
        pytest.param(
            {"version": 4, **EMPTY, "evidence": []}, "TypeError: evidence must be a JSON object", id="evidence"
        ),
    ],
)
def test_an_unusable_record_is_refused_with_its_reason_and_left_as_it_is(tmp_path, data, reason):
    path, before = seed(tmp_path, data)
    for action in (lambda: reporter.read_record(tmp_path), lambda: reporter.write_record(tmp_path, Record())):
        with pytest.raises(RecordError) as error:
            action()
        assert str(error.value) == f".earnest/assessment.json is not an assessment record: {reason}"
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


# [utest->earnest-req-34]
def test_a_judge_without_any_cached_requirement_is_read_as_a_miss(tmp_path):
    path, before = seed(tmp_path, {"version": 4, "judge": {}, "evidence": {}})
    assert reporter.read_record(tmp_path) == Record(judge={})
    assert path.read_bytes() == before


# [utest->earnest-req-34]
def test_a_version_4_record_keeps_extensions_named_like_the_parts_that_version_1_had(tmp_path):
    extensions = {"runs": [1], "bodies": [2], "coverage": [3], "calibration": [4]}
    path, _ = seed(tmp_path, {"version": 4, **EMPTY, **extensions})
    record = reporter.read_record(tmp_path)
    assert record.extra == extensions
    reporter.write_record(tmp_path, record)
    assert json.loads(path.read_bytes()) == {"version": 4, **EMPTY, **extensions}


# [utest->earnest-req-34]
def test_a_write_stages_the_whole_record_in_a_temporary_file_beside_the_old_one(tmp_path, monkeypatch):
    path, before = seed(tmp_path, {"version": 3, **EMPTY})
    replace = Path.replace
    staged = []

    def watch(source, target):
        staged.append((source, json.loads(source.read_bytes()), path.read_bytes()))
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", watch)
    reporter.write_record(tmp_path, Record())
    ((source, content, old),) = staged
    assert source.parent == path.parent
    assert re.fullmatch(r"assessment\.\w+\.tmp", source.name)
    assert content == {"version": 4, **EMPTY}
    assert old == before


# [utest->earnest-req-34]
def test_an_interrupt_right_after_the_replacement_stays_an_interrupt(tmp_path, monkeypatch):
    path, _ = seed(tmp_path, {"version": 3, **EMPTY})
    replace = Path.replace

    def interrupt(source, target):
        replace(source, target)
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "replace", interrupt)
    with pytest.raises(KeyboardInterrupt):
        reporter.write_record(tmp_path, Record())
    assert json.loads(path.read_bytes()) == {"version": 4, **EMPTY}
    assert list(path.parent.iterdir()) == [path]


# [utest->earnest-req-155]
@pytest.mark.parametrize("swapped_in", ["a link to a folder", "a file"])
def test_a_write_locks_only_the_record_folder_itself_even_if_it_is_swapped(tmp_path, monkeypatch, swapped_in):
    repo = tmp_path / "repo"
    _, before = seed(repo, {"version": 4, **EMPTY})
    folder, moved, outside = repo / ".earnest", tmp_path / "moved", tmp_path / "outside"
    if swapped_in == "a file":
        outside.write_bytes(b"not a folder")
    else:
        outside.mkdir()
    mkdir = Path.mkdir

    def swap(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if path == folder:  # after the symlink check, before the lock
            folder.rename(moved)
            if swapped_in == "a file":
                outside.rename(folder)
            else:
                folder.symlink_to(outside)

    held = os.open(outside, os.O_RDONLY)
    try:
        fcntl.flock(held, fcntl.LOCK_EX)  # a writer that locked what was swapped in would find it busy
        monkeypatch.setattr(Path, "mkdir", swap)
        with pytest.raises(OSError, match=r"\.earnest") as error:
            reporter.write_record(repo, Record(extra={"n": 1}))
    finally:
        os.close(held)
    assert not isinstance(error.value, BlockingIOError)
    assert (moved / "assessment.json").read_bytes() == before
    if swapped_in == "a file":
        assert folder.read_bytes() == b"not a folder"
    else:
        assert list(outside.iterdir()) == []


# [utest->earnest-req-155]
@pytest.mark.parametrize("linked", [".earnest", RECORD])
def test_a_symlinked_record_folder_or_record_is_refused_by_read_and_write(tmp_path, linked):
    path, before = seed(tmp_path / "outside", {"version": 4, **EMPTY})
    repo = tmp_path / "repo"
    (repo / linked).parent.mkdir(parents=True)
    (repo / linked).symlink_to(tmp_path / "outside" / linked)
    for action in (lambda: reporter.read_record(repo), lambda: reporter.write_record(repo, Record(extra={"n": 1}))):
        with pytest.raises(OSError, match="is a symlink") as error:
            action()
        assert str(error.value) == f"{linked} is a symlink; the record must lie in the repository"
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]
