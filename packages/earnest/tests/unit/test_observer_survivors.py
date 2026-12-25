import sys

import pytest

from earnest import pytest_observer, pytest_runner
from tests.sarif import write


MODULE = "test_observed_survivors"
WRAPPED = """import functools


def check():
    pass


test_total = functools.update_wrapper(functools.partial(check), check)
"""
PATCHED = """import unittest.mock


@unittest.mock.patch.dict("os.environ", {})
def test_total():
    pass
"""
INHERITED = """class Contract:
    def test_cart(self):
        pass


class TestCart(Contract):
    def test_own(self):
        pass
"""


def recorded(root, monkeypatch, source):
    for name in ("FOLDER", "ROOT"):
        monkeypatch.setitem(pytest_observer._SETTINGS, f"PYTEST_EARNEST_{name}", str(root))
    monkeypatch.setattr(pytest_observer, "_COLLECTED", [])
    for inherited in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        monkeypatch.delenv(inherited, raising=False)
    write(root, f"{MODULE}.py", source)
    write(root, "pytest.ini", "[pytest]\n")
    options = ["--collect-only", "-p", "no:cacheprovider", "-p", "no:asyncio", "--import-mode=importlib"]
    options += ["-c", str(root / "pytest.ini"), f"--rootdir={root}", str(root)]
    try:
        code = pytest.main(options, plugins=[pytest_observer])
    finally:
        sys.modules.pop(MODULE, None)
    assert code == pytest.ExitCode.OK
    return {case.node.partition("::")[2]: case for case in pytest_runner.read_collected(root / "collected.jsonl")}


# [utest->earnest-req-183]
@pytest.mark.parametrize(
    ("source", "line"),
    [("def test_total():\n    pass\n", 1), (WRAPPED, 4), (PATCHED, 4)],
    ids=["on the first line", "wrapped by an object without code", "wrapped by code outside the project"],
)
def test_a_test_is_placed_only_where_its_code_is_in_the_project(tmp_path, monkeypatch, source, line):
    case = recorded(tmp_path, monkeypatch, source)["test_total"]
    assert case.places == ((f"{MODULE}.py", line),)


# [utest->earnest-req-183]
def test_only_a_test_that_a_class_takes_from_its_base_is_recorded_as_inherited(tmp_path, monkeypatch):
    cases = recorded(tmp_path, monkeypatch, INHERITED)
    assert {name: case.inherited for name, case in cases.items()} == {
        "TestCart::test_cart": True,
        "TestCart::test_own": False,
    }
