"""Call the hooks of `mutmut_observer` in this process, and read what they leave for Earnest."""

import io
import json
import os
from types import SimpleNamespace

import pytest

from earnest import evidence, mutmut_observer


NAME = "earnest_observer_0"
MUTANT = "shop.x_add__mutmut_1"


@pytest.fixture
def plugin(tmp_path, monkeypatch):
    """Place the plugin as `evidence` does, in a folder of its own name, with an environment of its own.

    The real environment stays: mutmut reads it to choose the mutant that runs.
    """
    folder = tmp_path / NAME
    folder.mkdir()
    environ = {}
    monkeypatch.setattr(mutmut_observer, "__file__", str(folder / f"{NAME}.py"))
    monkeypatch.setattr(mutmut_observer, "__name__", NAME)
    monkeypatch.setattr(mutmut_observer, "os", SimpleNamespace(environ=environ))
    monkeypatch.setattr(mutmut_observer, "_RUN", {"mutant": ""})
    return SimpleNamespace(folder=folder, environ=environ)


def _report(node, *, failed):
    mutmut_observer.pytest_runtest_logreport(SimpleNamespace(nodeid=node, failed=failed))


def _killed(key):
    return evidence.Mutant("shop.py", 2, key, 1, "shop-req-1")  # exit 1: mutmut calls it killed


# [utest->earnest-req-72]
def test_a_failed_test_proves_the_mutant_of_its_run(plugin):
    plugin.environ["MUTANT_UNDER_TEST"] = MUTANT
    mutmut_observer.pytest_addoption()
    plugin.environ.clear()  # a test may replace os.environ
    _report("test_a.py::test_a", failed=False)
    assert not (plugin.folder / "failures").exists()
    _report("test_a.py::test_a", failed=True)
    mutmut_observer.pytest_sessionfinish(0)
    other = _killed("shop.x_add__mutmut_2")
    proven, unproven = evidence._proven([_killed(MUTANT), other], plugin.folder)
    assert proven.code == 1
    assert unproven.code == evidence._NO_FAILURE
    assert not (plugin.folder / "unchanged").exists()


# [utest->earnest-req-127]
def test_a_search_learns_which_test_failed_for_which_mutant(plugin):
    plugin.environ["MUTANT_UNDER_TEST"] = MUTANT
    mutmut_observer.pytest_addoption()
    _report("test_a.py::test_a", failed=False)
    _report("test_a.py::test_a[two words]", failed=True)
    (row,) = (plugin.folder / "failed_tests").read_text(encoding="utf-8").splitlines()
    assert json.loads(row) == [MUTANT, "test_a.py::test_a[two words]"]


# [utest->earnest-req-72]
def test_a_failed_test_without_a_mutant_is_named(plugin):
    mutmut_observer.pytest_addoption()
    _report("test_a.py::test_a", failed=True)
    _report("test_a.py::test_b", failed=True)
    mutmut_observer.pytest_sessionfinish(1)
    rows = (plugin.folder / "failures").read_text(encoding="utf-8").splitlines()
    assert rows == [f"{NAME} test_a.py::test_a", f"{NAME} test_a.py::test_b"]
    assert not (plugin.folder / "failed_tests").exists()
    assert not (plugin.folder / "unchanged").exists()


# [utest->earnest-req-72]
def test_each_passing_run_without_a_mutant_adds_to_the_record_of_passes(plugin):
    mutmut_observer.pytest_addoption()
    sizes = []
    for _ in range(2):
        mutmut_observer.pytest_sessionfinish(0)
        sizes.append((plugin.folder / "unchanged").stat().st_size)
    assert 0 < sizes[0] < sizes[1]


# [utest->earnest-req-72]
def test_a_failure_is_recorded_as_utf_8_in_any_locale(plugin, monkeypatch):
    monkeypatch.setattr(io, "text_encoding", lambda encoding, *_: encoding or "latin-1")
    mutmut_observer.pytest_addoption()
    _report("test_é.py::test_é", failed=True)
    assert (plugin.folder / "failures").read_bytes() == f"{NAME} test_é.py::test_é{os.linesep}".encode()


def _refuse_default(encoding, *_):
    if encoding is None:
        msg = "'encoding' argument not specified"
        raise EncodingWarning(msg)
    return encoding


# [utest->earnest-req-72]
def test_a_passing_run_is_recorded_when_a_default_encoding_is_an_error(plugin, monkeypatch):
    mutmut_observer.pytest_addoption()
    with monkeypatch.context() as strict:  # as under PYTHONWARNDEFAULTENCODING with warnings as errors
        strict.setattr(io, "text_encoding", _refuse_default)
        mutmut_observer.pytest_sessionfinish(0)
    assert (plugin.folder / "unchanged").stat().st_size > 0


# [utest->earnest-req-106]
def test_each_finished_test_updates_the_mark_of_progress(plugin):
    mark = plugin.folder / "finished"
    mutmut_observer.pytest_runtest_logfinish()
    os.utime(mark, ns=(0, 0))
    mutmut_observer.pytest_runtest_logfinish()
    assert mark.stat().st_mtime_ns > 0


# [utest->earnest-req-106]
def test_a_mark_of_progress_that_cannot_be_written_ends_no_run(plugin):
    plugin.folder.rmdir()
    mutmut_observer.pytest_runtest_logfinish()
    assert not plugin.folder.exists()
