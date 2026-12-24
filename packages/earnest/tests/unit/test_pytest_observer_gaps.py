"""Record what pytest collected with the observer's hooks in this process, and read it as `pytest_runner` does."""

import sys
from types import SimpleNamespace

import pytest

from earnest import pytest_observer, pytest_runner
from earnest.collection import Collected
from tests.sarif import write


BINDING_ID = "sha256:" + "a" * 64


@pytest.fixture
def report(tmp_path, monkeypatch):
    """Point the observer at a project in tmp_path, and return the file that receives the collected cases."""
    path = tmp_path / "collected.jsonl"
    settings = {"BINDING": BINDING_ID, "COLLECTED": path, "HOOKS": tmp_path / "hooks.jsonl", "ROOT": tmp_path}
    for name, value in settings.items():
        monkeypatch.setitem(pytest_observer._SETTINGS, f"PYTEST_EARNEST_{name}", str(value))
    monkeypatch.setattr(pytest_observer, "_COLLECTED", [])
    return path


_CART = """import pytest


@pytest.mark.parametrize("size", [1])
def test_size(size):
    pass


class TestCart:
    def test_add(self):
        pass
"""
# An item of a plugin that keeps the function it checks, which makes it no Python test.
_CHECKER = """import pytest


class Check(pytest.Item):
    function = print

    def runtest(self):
        pass

    def reportinfo(self):
        return self.path, 0, "check"


class Checked(pytest.File):
    def collect(self):
        yield Check.from_parent(self, name="check")


def pytest_collect_file(file_path, parent):
    if file_path.suffix == ".rules":
        return Checked.from_parent(parent, path=file_path)
"""


# [utest->earnest-req-183]
def test_a_python_test_is_recorded_by_its_names_and_another_item_by_its_line(tmp_path, report, monkeypatch):
    for inherited in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):  # of a run by hand, which must not steer the inner one
        monkeypatch.delenv(inherited, raising=False)
    write(tmp_path, "test_observed_cart.py", _CART)
    write(tmp_path, "conftest.py", _CHECKER)
    write(tmp_path, "shop.rules", "total\n")
    write(tmp_path, "pytest.ini", "[pytest]\n")
    options = [
        "--collect-only",
        "-p",
        "no:cacheprovider",
        "-p",
        "no:asyncio",  # it warns about a setting that the inner pytest.ini lacks
        "--import-mode=importlib",
        "-c",
        str(tmp_path / "pytest.ini"),
    ]
    try:
        code = pytest.main([*options, f"--rootdir={tmp_path}", str(tmp_path)], plugins=[pytest_observer])
    finally:
        # mutmut runs a test more than once in one process, and pytest would reuse these from the first project.
        for module in ("conftest", "test_observed_cart"):
            sys.modules.pop(module, None)
    assert code == pytest.ExitCode.OK
    found = {case.node: case for case in pytest_runner.read_collected(report, BINDING_ID)}
    size = found["test_observed_cart.py::test_size[1]"]
    assert (size.names, size.places) == (("test_size",), (("test_observed_cart.py", 4),))
    add = found["test_observed_cart.py::TestCart::test_add"]
    assert (add.names, add.places) == (("TestCart", "test_add"), (("test_observed_cart.py", 10),))
    assert found["shop.rules::check"] == Collected("shop.rules::check", (), (("shop.rules", 1),))


# [utest->earnest-req-183]
@pytest.mark.parametrize(
    ("line", "places"),
    [(None, ()), (-1, ()), (0, (("shop.rules", 1),)), (6, (("shop.rules", 7),))],
    ids=["no line", "-1 for no line", "first line", "later line"],
)
def test_an_item_that_is_no_python_test_is_placed_at_the_line_it_reports(tmp_path, report, line, places):
    write(tmp_path, "shop.rules", "total\n" * 8)
    item = SimpleNamespace(
        nodeid="shop.rules::check",
        path=tmp_path / "shop.rules",
        location=("shop.rules", line, "check"),
        config=SimpleNamespace(rootpath=tmp_path),
    )
    pytest_observer.pytest_collection_finish(SimpleNamespace(items=[item]))
    (case,) = pytest_runner.read_collected(report, BINDING_ID)
    assert case == Collected("shop.rules::check", (), places)
