"""Name the reason for each refused output declaration, and let a validator that cannot start decide nothing."""

import sys
from unittest.mock import Mock

import pytest

from earnest.outputs import Output, fingerprint, verify


VALIDATOR = (sys.executable, "check.py")


def _declared(*paths):
    return tuple(Output(path=path, validator=VALIDATOR) for path in paths)


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    ("expected", "reason"),
    [
        pytest.param((), "Declare at least one output", id="none-declared"),
        pytest.param(("atlas.json",), "Invalid output declaration", id="bare-name"),
        pytest.param(_declared("../atlas.json"), "Expected a canonical relative output path", id="outside"),
        pytest.param(_declared("tiles", "tiles/atlas.json"), "Duplicate or overlapping output paths", id="inside"),
    ],
)
def test_a_refused_declaration_names_its_reason_before_any_launch(tmp_path, expected, reason):
    launch = Mock(return_value=(0, b"accepted"))
    with pytest.raises(ValueError, match=f"^{reason}$"):
        verify(tmp_path, expected, launch)
    launch.assert_not_called()


# [utest->earnest-req-45]
def test_a_validator_that_cannot_start_gives_no_verdict_and_the_next_one_still_runs(tmp_path):
    names = ("first.json", "second.json")
    for name in names:
        (tmp_path / name).write_text(name)
    launch = Mock(side_effect=[FileNotFoundError, (0, b"rejected\n")])
    results = verify(tmp_path, _declared(*names), launch)
    assert results == {
        "first.json": {"status": "unavailable", "version": fingerprint(tmp_path / "first.json")},
        "second.json": {"status": "rejected", "version": fingerprint(tmp_path / "second.json")},
    }
