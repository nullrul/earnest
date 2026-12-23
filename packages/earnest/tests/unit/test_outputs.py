"""Bind each local validator's decision to the regular file it examined."""

import os
import signal
import sys
from unittest.mock import Mock, call

import pytest

from earnest.outputs import Output, fingerprint, validate_outputs, verify


VALIDATOR = (sys.executable, "check.py", "frame manifest.json")
ATLAS = "atlas.json"


# [utest->earnest-req-44]
def test_an_acceptance_cannot_transfer_to_a_same_size_edit(tmp_path):
    path = tmp_path / ATLAS
    path.write_bytes(b'{"pivot":1}')
    version = fingerprint(path)
    assert version
    assert version == fingerprint(path)

    def validate(argv):
        assert argv == (*VALIDATOR, str(path))
        assert path.read_bytes() == b'{"pivot":1}'
        path.write_bytes(b'{"pivot":2}')
        return 0, b"accepted\n"

    result = verify(tmp_path, (Output(path=ATLAS, validator=VALIDATOR),), validate)[ATLAS]
    assert fingerprint(path) not in (None, version)
    assert result["status"] in {"accepted", "unavailable"}
    if result["status"] == "accepted":
        assert result["version"] == version


@pytest.mark.parametrize(
    "other",
    ["", ".", "../old", "/atlas.json", "a//b", "a/./b", "a/../b", "a\\b", "C:b", "a\nb", 5, ATLAS, f"{ATLAS}/part"],
)
def test_invalid_or_overlapping_declarations_prevent_any_launch(tmp_path, other):
    (tmp_path / ATLAS).write_bytes(b"{}")
    launch = Mock(return_value=(0, b"accepted"))
    with pytest.raises(ValueError, match=r"(?i)output|path|file"):
        verify(tmp_path, tuple(Output(path=name, validator=VALIDATOR) for name in (ATLAS, other)), launch)
    launch.assert_not_called()


# [utest->earnest-req-44]
@pytest.mark.parametrize("validator", [(), list(VALIDATOR), ("python",), (*VALIDATOR, "a\0b"), (*VALIDATOR, 5)])
def test_a_validator_that_is_no_exact_command_is_refused_before_any_launch(tmp_path, validator):
    (tmp_path / ATLAS).write_bytes(b"{}")
    launch = Mock(return_value=(0, b"accepted"))
    with pytest.raises(ValueError, match=r"^Expected output validator arguments with an absolute executable$"):
        verify(tmp_path, (Output(path=ATLAS, validator=validator),), launch)
    launch.assert_not_called()


# [utest->earnest-req-44]
@pytest.mark.parametrize("edited", ["first.json", "second.json"])
def test_a_validator_cannot_replace_the_input_of_another_one(tmp_path, edited):
    names = ("first.json", "second.json")
    for name in names:
        (tmp_path / name).write_text(name)

    def validate(argv):
        if argv[-1] != str(tmp_path / edited):
            (tmp_path / edited).write_text("replaced by the other validator")
        return 0, b"accepted"

    results = verify(tmp_path, tuple(Output(path=name, validator=VALIDATOR) for name in names), validate)
    assert {name: results[name]["status"] for name in names} == dict.fromkeys(names, "accepted") | {
        edited: "unavailable"
    }


# [utest->earnest-req-44]
def test_a_validator_cannot_supply_a_missing_file(tmp_path):
    names = ("first.json", "second.json")
    (tmp_path / "first.json").write_text("first")
    launched = []

    def validate(argv):
        launched.append(argv[-1])
        (tmp_path / "second.json").write_text("written by the validator")
        return 0, b"accepted"

    results = verify(tmp_path, tuple(Output(path=name, validator=VALIDATOR) for name in names), validate)
    assert launched == [str(tmp_path / "first.json")]
    assert results["first.json"]["status"] == "accepted"
    assert results["second.json"] == {"status": "missing", "version": None}


# [utest->earnest-req-44]
def test_an_unreadable_file_is_unavailable_rather_than_missing(tmp_path, monkeypatch):
    (tmp_path / ATLAS).write_bytes(b"{}")
    launch = Mock(return_value=(0, b"accepted"))
    monkeypatch.setattr(os, "open", Mock(side_effect=PermissionError))  # root can read every file
    results = verify(tmp_path, (Output(path=ATLAS, validator=VALIDATOR),), launch)
    monkeypatch.undo()
    assert results == {ATLAS: {"status": "unavailable", "version": None}}
    launch.assert_not_called()


@pytest.mark.parametrize(
    ("left", "right"),
    [
        pytest.param("tiles/atlas.json", "tiles/ATLAS.json", id="case-alias"),
        pytest.param("straße.json", "STRASSE.json", id="full-case-fold"),
        pytest.param("café.json", "cafe\u0301.json", id="unicode-alias"),
        pytest.param("Tiles", "tiles/atlas.json", id="case-parent"),
        pytest.param("cafe\u0301/atlas.json", "café", id="unicode-parent-last"),
    ],
)
def test_portable_output_aliases_are_refused_before_any_launch(tmp_path, left, right):
    (tmp_path / "ready.json").write_bytes(b"{}")
    expected = tuple(Output(path=name, validator=VALIDATOR) for name in ("ready.json", left, right))
    launch = Mock(return_value=(0, b"accepted"))
    with pytest.raises(ValueError, match=r"(?i)output|path|file"):
        verify(tmp_path, expected, launch)
    launch.assert_not_called()
    with pytest.raises(ValueError, match=r"(?i)output|path|file"):
        validate_outputs(expected)


def test_portable_output_siblings_retain_their_declared_names_and_versions(tmp_path):
    names = ("Café/atlas.json", "CAFE\u0301/frames.json")
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(name)
    expected = tuple(Output(path=name, validator=VALIDATOR) for name in names)
    launch = Mock(return_value=(0, b"accepted"))
    results = verify(tmp_path, expected, launch)
    assert launch.call_count == len(names)
    launch.assert_has_calls([call((*VALIDATOR, str(tmp_path / name))) for name in names], any_order=True)
    for name in names:
        assert results[name]["status"] == "accepted"
        assert results[name]["version"] == fingerprint(tmp_path / name)
    assert results[names[0]]["version"] != results[names[1]]["version"]


def _unusable(folder, name):
    launch = Mock(return_value=(0, b"accepted"))
    result = verify(folder, (Output(path=name, validator=VALIDATOR),), launch)[name]
    launch.assert_not_called()
    assert result["status"] in {"missing", "unavailable"}
    assert result["version"] is None


@pytest.mark.parametrize("redirect", ["root", "parent", "file", "hardlink"])
def test_no_redirect_can_supply_an_earlier_attempts_file(tmp_path, redirect):
    old, folder = tmp_path / "old", tmp_path / "out"
    (old / "tiles").mkdir(parents=True)
    name = "tiles/atlas.json"
    (old / name).write_bytes(b"{}")
    if redirect == "root":
        folder.symlink_to(old, target_is_directory=True)
    elif redirect == "parent":
        folder.mkdir()
        (folder / "tiles").symlink_to(old / "tiles", target_is_directory=True)
    else:
        (folder / "tiles").mkdir(parents=True)
        if redirect == "file":
            (folder / name).symlink_to(old / name)
        else:
            (folder / name).hardlink_to(old / name)
        assert fingerprint(folder / name) is None
    _unusable(folder, name)


def test_a_directory_has_no_artifact_version(tmp_path):
    (tmp_path / ATLAS).mkdir()
    assert fingerprint(tmp_path / ATLAS) is None
    _unusable(tmp_path, ATLAS)


@pytest.mark.skipif(os.name == "nt", reason="POSIX pipes")
def test_a_pipe_is_ignored_without_waiting_for_a_writer(tmp_path):
    os.mkfifo(tmp_path / ATLAS)
    previous = signal.signal(signal.SIGALRM, lambda *_: pytest.fail("waited for a pipe writer"))
    signal.alarm(5)
    try:
        assert fingerprint(tmp_path / ATLAS) is None
        _unusable(tmp_path, ATLAS)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


# [utest->earnest-req-45]
@pytest.mark.parametrize(
    ("code", "reply", "status"),
    [
        (0, b"accepted\n", "accepted"),
        (0, b"rejected", "rejected"),
        (None, b"accepted", "unavailable"),
        (1, b"rejected", "unavailable"),
        (-9, b"accepted", "unavailable"),
        (0, b"", "unavailable"),
        (0, b"accepted\nrejected\n", "unavailable"),
        (0, b"rejected: bad pivot", "unavailable"),
        (0, b"accepted\xff", "unavailable"),
    ],
)
def test_only_a_clean_exit_with_one_decision_supplies_a_verdict(tmp_path, code, reply, status):
    path = tmp_path / ATLAS
    path.write_bytes(b"{}")
    version = fingerprint(path)
    assert version
    launch = Mock(return_value=(code, reply))
    result = verify(tmp_path, (Output(path=ATLAS, validator=VALIDATOR),), launch)[ATLAS]
    launch.assert_called_once_with((*VALIDATOR, str(path)))
    assert (result["status"], result["version"]) == (status, version)


# [utest->earnest-req-45]
def test_a_missing_file_cannot_hide_a_rejection_or_prevent_other_checks(tmp_path):
    names = ("absent.json", "tiles/wrong.json", "tiles/right.json")
    (tmp_path / "tiles").mkdir()
    (tmp_path / names[1]).write_bytes(b"wrong")
    (tmp_path / names[2]).write_bytes(b"right")
    expected = tuple(Output(path=name, validator=(*VALIDATOR, name)) for name in names)
    replies = {names[1]: b"rejected\n", names[2]: b"accepted\n"}
    launch = Mock(side_effect=lambda argv: (0, replies[argv[-2]]))
    results = verify(tmp_path, expected, launch)
    assert set(results) == set(names)
    assert [results[name]["status"] for name in names] == ["missing", "rejected", "accepted"]
    assert fingerprint(tmp_path / names[0]) is None
    assert results[names[0]]["version"] is None
    assert launch.call_count == len(replies)
    launch.assert_has_calls([call((*VALIDATOR, name, str(tmp_path / name))) for name in replies], any_order=True)
    for name in replies:
        assert results[name]["version"]
        assert results[name]["version"] == fingerprint(tmp_path / name)
