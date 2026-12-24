"""`scripts/idle_links.py`, which fails CI on a linked test that runs no implementation code."""

import runpy
import sys

import pytest
from coverage import CoverageData

from tests.jest_support import REPOSITORY
from tests.sarif import write


SPEC = """## Requirements

### Requirement: Count
`shop-req-1`

The shop SHALL count.

#### Scenario: One more
`shop-scn-1`

- **WHEN** a number is counted
- **THEN** it is one more
"""
TESTS = """import pytest


def test_plain():
    pass


# [utest->shop-req-1]
def test_runs_code():
    pass


@pytest.mark.parametrize("n", [1, 2])
def test_each_case(n):
    pass
"""


UNCOLLECTED = """

class TestBuilt:
    def __init__(self):
        pass

    # [utest->shop-req-1]
    def test_built(self):
        pass
"""


@pytest.fixture
def listed(tmp_path, monkeypatch, capsys):
    """Run the script on a project whose coverage data holds the given test contexts for one line."""

    def run(*contexts, tests=TESTS):
        write(tmp_path, "openspec/specs/orders/spec.md", SPEC)
        write(tmp_path, "tests/test_count.py", tests)
        data = CoverageData(str(tmp_path / ".coverage"))
        for context in contexts:
            data.set_context(context)
            data.add_lines({str(tmp_path / "src/count.py"): [1]})
        data.write()
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(sys, "argv", ["idle_links.py", ".coverage"])
        code = runpy.run_path(str(REPOSITORY / "scripts/idle_links.py"))["main"]()
        return code, *capsys.readouterr()

    return run


def test_linked_tests_that_each_ran_code_pass(listed):
    ran = (f"tests/test_count.py::{name}|run" for name in ("test_runs_code", "test_each_case[1]"))
    assert listed(*ran, "tests/test_count.py::test_each_case[2]|setup") == (0, "", "")


def test_it_names_each_linked_case_that_ran_no_code_and_leaves_an_unlinked_test_alone(listed):
    code, out, err = listed("", "tests/test_count.py::test_each_case[1]|run")
    assert code == 1
    assert out.splitlines() == [
        f"tests/test_count.py::{name}: this linked test ran no implementation code, or did not run"
        for name in ("test_runs_code", "test_each_case[2]")
    ]
    assert "leaves such a requirement untraced" in err


def test_data_without_test_contexts_is_an_error(listed):
    code, out, err = listed("")
    assert (code, out) == (2, "")
    assert "holds no test contexts" in err


def test_it_lists_a_linked_test_that_pytest_does_not_collect(listed, monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-v")  # which must not change what the script reads
    cases = ("test_runs_code", "test_each_case[1]", "test_each_case[2]")
    ran = (f"tests/test_count.py::{name}|run" for name in cases)
    code, out, _ = listed(*ran, tests=TESTS + UNCOLLECTED)
    assert code == 1
    assert (
        out
        == "tests/test_count.py::TestBuilt::test_built: this linked test ran no implementation code, or did not run\n"
    )
