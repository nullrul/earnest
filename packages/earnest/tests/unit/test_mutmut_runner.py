"""Which tests and mutants the mutmut runner handles when names, files and process ends are unusual."""

import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from mutmut.utils.format_utils import get_mutant_name, mangled_name_from_mutant_name

from earnest import mutmut_runner
from tests.unit.test_mutation_run import ONE_TEST, REQ, SECONDS, Mutmut, linked, log, prepared, tried


FUNCTION = "tests/test_a.py::test_x"


class Exited(Exception):  # noqa: N818 - not an error: the process would have ended here
    """Stand for `os._exit`, which would end the test's own process."""


@pytest.fixture(autouse=True)
def process(monkeypatch):
    """Give the runner a process id that a test can change, and an exit that it can see."""
    ids = SimpleNamespace(current=1)

    def ended(code):
        raise Exited(code)

    monkeypatch.setattr(mutmut_runner, "os", SimpleNamespace(getpid=lambda: ids.current, _exit=ended))
    return ids


class Faithful(Mutmut):
    """Also do what mutmut 3.8 does with the names that it gets and with the results that it is given."""

    def _run(self, names, workers):
        assert not list(names)  # mutmut goes through them before its first mutant
        super()._run(names, workers)

    def _register_mutant_result(self, result, submitted):
        assert hasattr(result, "duration")  # mutmut writes it beside the exit code
        super()._register_mutant_result(result, submitted)

    def note(self, name, text):
        with (self.folder / name).open("a", encoding="utf-8") as output:  # as the observer writes
            output.write(text)


# [utest->earnest-req-72]
@pytest.mark.parametrize("culprit", ["tests/test_a.py::test_a[two words]", "tests/test_a.py::test_größe"])
def test_the_whole_name_of_a_test_that_does_not_pass_is_given(tmp_path, monkeypatch, culprit):
    def tool(*args):
        mutmut = Faithful(*args)
        mutmut.failing = {1: f"plugin {culprit}\n"}
        return mutmut

    with monkeypatch.context() as locale:  # as in a locale whose encoding is not UTF-8
        locale.setattr(io, "text_encoding", lambda encoding, *_: encoding or "ascii")
        with pytest.raises(SystemExit) as caught:
            tried(tmp_path, [1], tests=ONE_TEST, tool=tool)
    assert str(caught.value) == (
        f"{culprit} does not pass on the unchanged code (exit 1) before their first mutant, with the tests and the order"
        " of a mutation run, so a failure there detects nothing. mutmut runs only the tests that reach the changed"
        " function, the fastest first. Let each test pass alone, in any order and after a failed run"
    )


# [utest->earnest-req-103]
def test_a_run_hands_mutmut_what_it_reads(tmp_path):
    mutmut = tried(tmp_path, [1, 0], tool=Faithful)
    assert mutmut.codes == {"0": 1, "1": 0}


class Untouched(Faithful):
    """Start with a shared folder as Earnest leaves it: without a file of survivors or of catches."""

    def get_mutant_runner(self, workers):
        (self.folder.parent / "survivors").unlink()
        return super().get_mutant_runner(workers)


# [utest->earnest-req-103]
def test_every_mutant_is_tried_while_no_survivor_has_been_counted(tmp_path):
    assert tried(tmp_path, [1, 0], tool=Untouched).tried == ["0", "1"]


class Forked(Faithful):
    """Come back from the run as the fork of a mutant does after an interrupt that mutmut took for its own."""

    def __init__(self, caught, alone, ids):
        """Keep the fixture's process id, to change it."""
        super().__init__(caught, alone)
        self.ids = ids

    def _run(self, names, workers):
        super()._run(names, workers)
        self.ids.current = 2


# [utest->earnest-req-103]
def test_an_interrupted_fork_of_a_mutant_ends_as_an_interrupted_test_run(tmp_path, process):
    with pytest.raises(Exited) as ended:
        tried(tmp_path, [0], tool=lambda *args: Forked(*args, process))
    assert ended.value.args == (2,)


# [utest->earnest-req-103]
def test_the_runners_own_process_returns_after_its_run(tmp_path):
    assert tried(tmp_path, [0], tool=Faithful).codes == {"0": 0}  # `Exited` would have left `tried`


class ByName(Faithful):
    """Know the tests of a mutant by its module and function, as mutmut 3.8 does, and none by another name."""

    def tests_for_mutant_names(self, names):
        (name,) = names
        return set({"pkg.my__init__.x_f": [FUNCTION]}.get(mangled_name_from_mutant_name(name), []))


# [utest->earnest-req-127]
def test_a_mutant_of_a_module_whose_name_ends_in_init_runs_with_the_tests_that_reach_it(tmp_path, monkeypatch):
    monkeypatch.setitem(SECONDS, FUNCTION, 0.1)
    name = get_mutant_name(Path("src/pkg/my__init__.py"), "x_f__mutmut_1")
    mutmut_runner.run(*_order(tmp_path, ByName({name: [FUNCTION]})))
    assert log(tmp_path) == [(name, [1], 1)]


def _order(tmp_path, mutmut):
    """Return the stand-in with the order that tries its mutants for one requirement, which holds them all."""
    mutmut.folder = tmp_path / "plugin"
    mutmut.folder.mkdir()
    held = {name: [REQ] for name in mutmut.caught}
    order = {
        "lines": held,
        "counts": held,
        "tests": linked(r1=[FUNCTION]),
        "surviving": [0, 5, 33],
        "killed": [1],
        "unproven": 256,
        "limit": 0,
        "folder": str(mutmut.folder),
        "shared": str(tmp_path),
    }
    return mutmut, order


# [utest->earnest-req-127]
@pytest.mark.parametrize("case", ["a::b", "[1]"])
def test_every_example_of_a_linked_function_counts_whatever_its_parameter_is(tmp_path, monkeypatch, case):
    test = f"{FUNCTION}[{case}]"
    monkeypatch.setitem(SECONDS, test, 0.1)
    tool = prepared([], reaching={"0": [test]})
    mutmut = tried(tmp_path, [[test]], tests=linked(r1=[FUNCTION]), tool=tool)
    assert mutmut.codes == {"0": 1}


# [utest->earnest-req-127]
def test_a_test_whose_name_only_starts_like_a_linked_one_does_not_count(tmp_path, monkeypatch):
    other = f"{FUNCTION}[old] copy"  # a name that a `conftest.py` can give an item of its own: no parameter case
    monkeypatch.setitem(SECONDS, other, 0.1)
    tool = prepared([], reaching={"0": [other]})
    mutmut = tried(tmp_path, [[other]], tests=linked(r1=[FUNCTION]), tool=tool)
    assert mutmut.tried == []
    assert mutmut.codes == {"0": 33}  # no linked test reaches it
