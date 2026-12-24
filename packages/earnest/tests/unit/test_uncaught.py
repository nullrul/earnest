"""`scripts/uncaught.py`, which lists the mutants of one file that no linked test catches."""

import runpy
import sys

import pytest

from tests.counts_support import SOURCE, counts
from tests.jest_support import REPOSITORY
from tests.sarif import write


HALF, EXACT = "assert count(1) > 1", "assert count(1) == 2"


@pytest.fixture
def listed(files_repo, monkeypatch, capsys):
    """Run the script in a project with these tests of two requirements for one line."""

    def run(second, path=SOURCE):
        cases = [("One", "One SHALL be.", HALF, HALF), ("Two", "Two SHALL be.", second, HALF)]
        root = counts(files_repo, "def count(n):\n    return n + 1\n\n\ndef other(n):\n    return n + 1\n", cases)
        write(root, "tests/test_free.py", f"from pkg.counts import count\n\ndef test_free():\n    {EXACT}\n")
        monkeypatch.chdir(root)
        monkeypatch.delenv("EARNEST_JUDGE", raising=False)
        monkeypatch.setattr(sys, "argv", ["uncaught.py", path])
        code = runpy.run_path(str(REPOSITORY / "scripts/uncaught.py"))["main"]()
        assert not (root / ".earnest").exists()
        return code, *capsys.readouterr()

    return run


def test_it_lists_a_mutant_that_only_an_untagged_test_catches_and_saves_nothing(listed):
    code, out, err = listed(HALF)
    assert code == 0
    assert out == f"{SOURCE}:2: x_count__mutmut_2 turns `return n + 1` into `return n + 2`\n"
    assert err == f"1 of 2 measured mutants in {SOURCE} are uncaught. This is no evidence.\n"


def test_a_test_of_any_requirement_takes_a_mutant_from_the_list(listed):
    code, out, err = listed(EXACT)
    assert (code, out) == (0, "")
    assert err.startswith("0 of 2 measured mutants")


def test_a_test_that_fails_without_a_mutant_is_an_error(listed):
    code, out, err = listed("assert count(1) == 3")
    assert (code, out) == (2, "")
    assert "tests/test_counter_2.py::test_count" in err


def test_a_file_that_no_linked_test_runs_is_an_error(listed):
    code, out, err = listed(EXACT, "src/pkg/none.py")
    assert (code, out) == (2, "")
    assert "no linked test runs src/pkg/none.py" in err
