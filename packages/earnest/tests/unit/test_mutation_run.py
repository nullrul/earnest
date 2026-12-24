"""Which mutants a run tries, when it stops, how it is split and how long it may take."""

import contextlib
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from earnest import cli, evidence, mutmut_runner
from earnest.evidence import Change, Mutant, Settings, _Effort, _Lines, _Owner, _Part, _Selection
from earnest.index import Id, Region
from earnest.judge import equivalent
from tests.counts_support import counts
from tests.judge_support import index
from tests.open_changes_support import invoke
from tests.own_package_support import FOLDER
from tests.sarif import write


REQ = "shop-req-1"
PATH = "src/a.py"
OTHER = "src/b.py"
REPLACED = [
    "collect_source_file_mutation_data",
    "_register_mutant_result",
    "print_stats",
    "get_mutant_runner",
    "tests_for_mutant_names",
    "state",
    "config",
]
A, B, C = (f"tests/test_a.py::test_{each}" for each in "abc")
SECONDS = {A: 0.1, B: 0.2, C: 0.4}
SECOND, THIRD = "shop-req-2", "shop-req-3"


@pytest.fixture(autouse=True)
def no_exit(monkeypatch):
    """Fail a test, and do not end pytest, when the runner takes the test's own process for a mutant's fork."""

    def ended(code):
        pytest.fail(f"the runner would have ended this process with {code}")

    monkeypatch.setattr(mutmut_runner, "os", SimpleNamespace(getpid=os.getpid, _exit=ended))


class Mutmut:
    """Run mutants in mutmut's way: one at a time, each with the tests that the runner gives."""

    print_stats = None

    def __init__(self, caught, alone=()):
        """Take the tests that catch each mutant, or an exit code of every run. Those in alone have their own file."""
        self.caught = caught
        self.file = self.made(name for name in caught if name not in alone)
        self.other = self.made(alone)
        self.folder, self.runs, self.result = None, [], None
        self.reaching = {}  # the tests that reach a mutant, if not A and B
        self.failing = {}  # the number of a run without a mutant, from 1, and the plugin's lines if it does not pass
        self.unproven = False  # whether the plugin misses each failure
        self.first = {}  # the exit code of the first run of a mutant, in which no test fails
        self.together = {}  # tests that catch a mutant also when none does alone, if they all run
        self.unfit = []  # sets of tests that do not pass on the unchanged code
        self.limits = []  # the CPU limit and the estimate of each run

    def made(self, names):
        return SimpleNamespace(exit_code_by_key=dict.fromkeys(names))

    def state(self):
        return SimpleNamespace(duration_by_test=SECONDS)

    def config(self):
        return SimpleNamespace(timeout_constant=1.0, timeout_multiplier=10.0)

    def get_mutant_runner(self, workers):
        assert workers == 1
        self.runner = SimpleNamespace(
            submit=self.submit, wait_for_result=lambda: self.result, signal_work_complete=lambda: None
        )
        return self.runner

    def submit(self, name, tests, cpu_limit, seconds):
        total = sum(SECONDS[test] for test in tests)
        assert (cpu_limit, seconds) == (math.ceil((seconds + 1) * 20), min(total, seconds))
        self.limits.append((cpu_limit, seconds))
        first = all(run[0] != name for run in self.runs)
        self.runs.append((name, *tests))
        code = 0
        if name and first and name in self.first:
            code = self.first[name]
        elif name:
            caught, together = self.caught[name], self.together.get(name, ())
            failing = list(tests)
            if not isinstance(caught, int | None):
                failing = [test for test in tests if test in caught]
                if together and set(together) <= set(tests):
                    failing.append(together[-1])
            code = caught if isinstance(caught, int | None) else int(bool(failing))
            if code == 1 and not self.unproven:
                self.note("failures", f"{self.folder.name} {name}\n")
                culprit = min(failing, key=SECONDS.get)  # mutmut runs the fastest first and stops at a failure
                self.note("failed_tests", f"{json.dumps([name, culprit])}\n")
        elif lines := self.failing.get(sum(not run[0] for run in self.runs)):
            code = 1
            self.note("failures", lines)
        elif tuple(tests) in self.unfit:
            code = 1
            self.note("failures", f"plugin {tests[0]}\n")
        else:
            self.note("unchanged", ".")
        self.result = SimpleNamespace(mutant_name=name, exit_code=code, duration=0.5)

    def note(self, name, text):
        with (self.folder / name).open("a") as output:
            output.write(text)

    def collect_source_file_mutation_data(self, *, mutant_names):
        assert not mutant_names  # mutmut then runs the unmutated tests in their configured order
        files = {PATH: self.file, OTHER: self.other}
        return [(file, name, None) for file in files.values() for name in file.exit_code_by_key], files

    def tests_for_mutant_names(self, names):
        (name,) = names
        return set(self.reaching.get(name, (B, A)))

    def _register_mutant_result(self, result, submitted):
        submitted[result.mutant_name].exit_code_by_key[result.mutant_name] = result.exit_code

    def _run(self, names, workers):
        assert workers == 1
        runner = self.get_mutant_runner(workers)
        mutants, files = self.collect_source_file_mutation_data(mutant_names=names)
        assert (mutants, set(files)) == ([], {PATH, OTHER})  # nothing is left for mutmut itself
        runner.signal_work_complete()
        self.print_stats({}, force_output=True)

    @property
    def tried(self):
        """Return the mutants in the order of their first runs."""
        return list(dict.fromkeys(run[0] for run in self.runs if run[0]))

    @property
    def codes(self):
        return self.file.exit_code_by_key | self.other.exit_code_by_key


def linked(**tests):
    """Link test functions to requirements, given by their number."""
    return {f"shop-req-{req[1:]}": {"functions": list(functions), "exact": []} for req, functions in tests.items()}


ONE_OWNER = linked(r1=[A, B])
ONE_TEST = linked(r1=[A])  # nothing to search


def tried(tmp_path, caught, *, limit=2, marked=(), lines=None, tests=ONE_OWNER, others=(), tool=Mutmut, **more):
    """Run the runner on numbered mutants.

    marked names those with a mark, and lines the requirements that hold each one, if not the
    first alone. others holds the requirement of each survivor of another worker. The run is not asked to try those in
    unwanted.
    """
    caught = {str(at): each for at, each in enumerate(caught)}
    mutmut = tool(caught, more.get("alone", ()))
    mutmut.folder = tmp_path / "plugin"
    mutmut.folder.mkdir(exist_ok=True)
    (tmp_path / "survivors").write_text("".join(f"{req}\n" for req in others))
    held = {name: (lines or {}).get(name, [REQ]) for name in caught if name not in more.get("unwanted", ())}
    order = {
        "lines": held,
        "counts": {name: [] if name in marked else reqs for name, reqs in held.items()},
        "tests": tests,
        "surviving": [0, 5, 33],
        "killed": [1],
        "unproven": 256,
        "limit": limit,
        "folder": str(mutmut.folder),
        "shared": str(tmp_path),
    }
    mutmut_runner.run(mutmut, order)
    return mutmut


def rows(file):
    return file.read_text().splitlines() if file.exists() else []


def log(tmp_path):
    """Return each try, as the mutant, the numbers of the requirements and the exit code."""
    found = [json.loads(row) for row in rows(tmp_path / "plugin/tries")]
    return [(name, [int(req.rpartition("-")[2]) for req in reqs], code) for name, reqs, code in found]


# [utest->earnest-req-103]
def test_a_run_leaves_out_what_only_a_failed_requirement_holds(tmp_path):
    mutmut = tried(tmp_path, [1, 0, 1, 5, 0, 1])
    assert mutmut.tried == ["0", "1", "2", "3"]
    assert mutmut.codes == {"0": 1, "1": 0, "2": 1, "3": 5, "4": None, "5": None}
    assert rows(tmp_path / "plugin/stopped") == ["4", "5"]


# [utest->earnest-req-103]
def test_a_run_below_the_limit_tries_every_mutant(tmp_path):
    assert tried(tmp_path, [1, 0, 1, 36, 3, None]).tried == ["0", "1", "2", "3", "4", "5"]
    assert not (tmp_path / "plugin/stopped").exists()


# [utest->earnest-req-103]
def test_a_mutant_without_a_test_counts_as_a_survivor(tmp_path):
    mutmut = tried(tmp_path, [0, 0, 1, 1], tool=prepared([], reaching={"0": [], "1": []}))
    assert mutmut.tried == []
    assert mutmut.codes == {"0": 33, "1": 33, "2": None, "3": None}


# [utest->earnest-req-103]
def test_a_marked_mutant_is_always_tried_and_never_counts_toward_the_limit(tmp_path):
    assert tried(tmp_path, [0, 0, 0, 0, 0], marked=["1", "4"]).tried == ["0", "1", "2", "4"]
    assert rows(tmp_path / "survivors") == [REQ, REQ]


# [utest->earnest-req-103]
def test_a_marked_mutant_counts_toward_the_limit_of_no_requirement(tmp_path):
    lines = {name: [REQ, SECOND] for name in "012"}
    tried(tmp_path, [0, 0, 0], marked=["0"], lines=lines)
    assert sorted(rows(tmp_path / "survivors")) == [*[REQ] * 2, *[SECOND] * 2]


# [utest->earnest-req-103]
def test_a_failed_requirement_leaves_the_mutants_of_another_one_tried(tmp_path):
    lines = {"2": [REQ, SECOND], "4": [SECOND]}
    mutmut = tried(tmp_path, [0, 0, 0, 0, 1], lines=lines, tests=linked(r1=[A, B], r2=[A, B]))
    assert mutmut.tried == ["0", "1", "2", "4"]  # only "3" lies in the failed requirement alone
    assert mutmut.codes["4"] == 1
    assert rows(tmp_path / "plugin/stopped") == ["3"]


# [utest->earnest-req-103]
def test_a_searched_mutant_without_a_result_still_runs_when_later_survivors_fail_its_requirement(tmp_path):
    mutmut = tried(tmp_path, [[A], [], [], []], tool=prepared([], first={"0": 1}))
    assert mutmut.codes == {"0": 1, "1": 0, "2": 0, "3": None}


# [utest->earnest-req-103]
def test_a_searched_mutant_without_a_result_reaches_every_requirement_past_the_limit(tmp_path):
    tool = prepared([], first={"0": 1})
    mutmut = tried(tmp_path, [[B], [], [], []], tests=linked(r1=[A], r2=[B]), tool=tool)
    assert mutmut.codes == {"0": 1, "1": 0, "2": 0, "3": None}


# [utest->earnest-req-103]
def test_only_the_named_mutants_are_tried_and_counted(tmp_path):
    assert tried(tmp_path, [0, 0, 1, 0, 0], unwanted=["0", "3"]).tried == ["1", "2", "4"]


# [utest->earnest-req-103]
def test_a_mutant_in_a_file_of_its_own_counts_too(tmp_path):
    assert tried(tmp_path, [0, 0, 0], alone=["1"]).codes == {"0": 0, "2": 0, "1": None}


# [utest->earnest-req-103]
@pytest.mark.parametrize("name", REPLACED)
def test_a_missing_private_function_of_mutmut_is_an_error_before_it_runs(tmp_path, name):
    tool = Mutmut({"0": 0})
    parts = {each: getattr(tool, each) for each in (*REPLACED, "_run") if each != name}
    with pytest.raises(AttributeError, match=name):
        mutmut_runner.run(SimpleNamespace(**parts), {})
    assert tool.tried == []


# [utest->earnest-req-104]
def test_without_a_limit_every_mutant_is_tried(tmp_path):
    assert tried(tmp_path, [0, 0, 0, 0], limit=0).tried == ["0", "1", "2", "3"]


# [utest->earnest-req-105]
def test_the_survivors_of_all_workers_count_together(tmp_path):
    assert tried(tmp_path, [1, 0, 1], others=[REQ, REQ]).tried == []
    assert tried(tmp_path, [0, 0, 1], others=[REQ]).tried == ["0"]
    assert rows(tmp_path / "survivors") == [REQ, REQ]
    assert tried(tmp_path, [0, 1], others=[SECOND, SECOND]).tried == ["0", "1"]


def prepared(made, **values):
    """Make the stand-in with these values, and keep it in made, also when its run raises."""

    def tool(*args):
        made.append(Mutmut(*args))
        vars(made[0]).update(values)
        return made[0]

    return tool


def checked(name, *tests):
    """Return the runs of one mutant alone between the runs on the unchanged code."""
    return [("", *tests), (name, *tests), ("", *tests), ("", *tests)]


# [utest->earnest-req-127]
def test_a_search_finds_the_test_that_then_runs_alone_between_runs_on_the_unchanged_code(tmp_path):
    mutmut = tried(tmp_path, [[B]])
    assert mutmut.runs == [("0", A, B), *checked("0", B)]
    assert log(tmp_path) == [("0", [1], 1)]  # the search is no try
    assert mutmut.codes == {"0": 1}
    assert rows(tmp_path / "caught") == [REQ]


# [utest->earnest-req-127]
def test_mutants_that_one_test_catches_share_its_runs_on_the_unchanged_code(tmp_path):
    runs = [("0", A, B), ("1", A, B), ("", B), ("0", B), ("1", B), ("", B)]
    assert tried(tmp_path, [[B], [B]]).runs == runs


# [utest->earnest-req-127]
def test_a_catch_counts_for_the_requirements_of_the_test_that_ran_alone(tmp_path):
    lines = {"0": [REQ, SECOND], "1": [REQ]}
    mutmut = tried(tmp_path, [[A], [B]], lines=lines, tests=linked(r1=[A], r2=[B]))
    assert mutmut.codes == {"0": 1, "1": 1}  # the second one only through a test of a requirement that does not hold it
    pool = [("0", A, B), ("1", A, B), *checked("0", A), *checked("1", B)]
    assert mutmut.runs == [*pool, *checked("0", B)]  # then the second requirement looks for a catch of its own
    assert log(tmp_path) == [("0", [1], 1), ("1", [2], 1), ("0", [2], 0)]
    assert rows(tmp_path / "caught") == [REQ]


# [utest->earnest-req-127]
def test_a_survivor_of_the_search_needs_no_run_of_any_requirement(tmp_path):
    mutmut = tried(tmp_path, [[]], tests=linked(r1=[B], r2=[A], r3=[A, B]))
    assert mutmut.runs == [("0", A, B)]
    assert mutmut.codes == {"0": 0}
    assert log(tmp_path) == [("0", [2, 1, 3], 0)]  # for every requirement, the fastest first
    assert rows(tmp_path / "survivors") == [REQ]


# [utest->earnest-req-127]
def test_requirements_with_the_same_tests_share_the_runs_of_one(tmp_path):
    mutmut = tried(tmp_path, [[A]], lines={"0": [REQ, SECOND]}, tests=linked(r1=[A, B], r2=[A, B]))
    assert mutmut.runs == [("0", A, B), *checked("0", A)]
    assert sorted(rows(tmp_path / "caught")) == [REQ, SECOND]


# [utest->earnest-req-72]
@pytest.mark.parametrize(
    "values",
    [
        {"first": {"0": 1}},  # no test reported a failure
        {"first": {"0": 36}},  # a timeout
        {"together": {"0": (A, B)}},  # the test that failed does not fail alone
        {"unfit": [(B,)]},  # the test that failed does not pass alone on the unchanged code
    ],
)
def test_a_search_without_a_confirmed_catch_runs_the_tests_of_each_requirement(tmp_path, values):
    caught = [[] if "together" in values else [B]]
    mutmut = tried(tmp_path, caught, tool=prepared([], **values))
    assert mutmut.runs[0] == ("0", A, B)
    assert mutmut.runs[-4:] == checked("0", A, B)
    assert mutmut.codes == {"0": 1}
    assert log(tmp_path) == [("0", [1], 1)]


# [utest->earnest-req-106]
def test_only_a_search_is_stopped_early_and_then_each_requirement_runs_its_tests(tmp_path, monkeypatch):
    monkeypatch.setitem(SECONDS, A, 100.0)
    mutmut = tried(tmp_path, [[A]], tool=prepared([], first={"0": -24}))  # mutmut's code of a timeout
    assert mutmut.runs == [("0", A, B), *checked("0", A, B)]
    # the stand-in's limits are (estimate + 1) * 10 of wall time and twice that of CPU
    total = SECONDS[A] + SECONDS[B]
    assert mutmut.limits == [(1200, 59.0), *[(math.ceil((total + 1) * 20), total)] * 4]
    assert mutmut.codes == {"0": 1}


# [utest->earnest-req-106]
def test_a_search_that_ends_is_progress_though_no_test_finished(tmp_path):
    tried(tmp_path, [[]])
    assert (tmp_path / "plugin/finished").exists()


# [utest->earnest-req-72]
def test_a_test_that_fails_alone_on_the_unchanged_code_is_tried_on_no_mutant(tmp_path):
    mutmut = tried(tmp_path, [[B], [B]], tool=prepared([], unfit=[(B,)]))
    assert [run for run in mutmut.runs if run[1:] == (B,)] == [("", B)]
    assert mutmut.codes == {"0": 1, "1": 1}


# [utest->earnest-req-72]
@pytest.mark.parametrize("at", [2, 3])  # the first and the second run after a single mutant
def test_a_test_alone_that_fails_after_its_mutant_counts_nothing(tmp_path, at):
    mutmut = tried(tmp_path, [[B]], tool=prepared([], failing={at: f"plugin {B}\n"}))
    assert mutmut.runs[-4:] == checked("0", A, B)
    assert log(tmp_path) == [("0", [1], 1)]  # the group's catch alone
    assert rows(tmp_path / "caught") == [REQ]


# [utest->earnest-req-72]
def test_a_test_alone_that_fails_after_its_mutants_leaves_all_of_them_to_the_requirements(tmp_path):
    mutmut = tried(tmp_path, [[B], [B]], tool=prepared([], failing={2: f"plugin {B}\n"}))
    assert mutmut.runs[-4:] == [("", A, B), ("0", A, B), ("1", A, B), ("", A, B)]
    assert log(tmp_path) == [("0", [1], 1), ("1", [1], 1)]


# [utest->earnest-req-72]
def test_a_requirements_test_alone_that_fails_after_its_mutant_leaves_the_requirement_to_run_all(tmp_path):
    lines = {"0": [REQ, SECOND]}
    tool = prepared([], reaching={"0": [A, B, C]}, failing={5: f"plugin {C}\n"})
    mutmut = tried(tmp_path, [[A, C]], lines=lines, tests=linked(r1=[A], r2=[B, C]), tool=tool)
    assert mutmut.runs[-4:] == checked("0", B, C)
    assert log(tmp_path) == [("0", [1], 1), ("0", [2], 1)]


# [utest->earnest-req-127]
def test_a_failure_that_needs_the_test_of_another_requirement_counts_nothing(tmp_path):
    lines = {"0": [REQ, SECOND]}
    mutmut = tried(tmp_path, [[]], lines=lines, tests=linked(r1=[A], r2=[B]), tool=prepared([], together={"0": (A, B)}))
    assert mutmut.runs[:2] == [("0", A, B), ("", B)]
    assert mutmut.codes == {"0": 0}
    assert log(tmp_path) == [("0", [1], 0), ("0", [2], 0)]
    assert not (tmp_path / "caught").exists()


# [utest->earnest-req-127]
def test_a_test_belongs_to_a_requirement_by_its_function_or_as_an_exact_example(tmp_path, monkeypatch):
    one, two = "tests/[a].py::test_x[1]", "tests/[a].py::test_x[2]"
    monkeypatch.setitem(SECONDS, one, 0.1)
    monkeypatch.setitem(SECONDS, two, 0.1)
    tests = {
        REQ: {"functions": [], "exact": [two]},
        SECOND: {"functions": ["tests/[a].py::test_x"], "exact": []},
    }
    tried(tmp_path, [[one], [two]], tests=tests, tool=prepared([], reaching={"0": [one, two], "1": [one, two]}))
    assert log(tmp_path) == [("0", [2], 1), ("1", [1, 2], 1)]


# [utest->earnest-req-128]
def test_a_requirement_finds_its_own_catch_by_a_search_and_its_test_alone(tmp_path):
    lines = {"0": [REQ, SECOND]}
    mutmut = tried(
        tmp_path, [[A, C]], lines=lines, tests=linked(r1=[A], r2=[B, C]), tool=prepared([], reaching={"0": [A, B, C]})
    )
    assert mutmut.runs == [("0", A, B, C), *checked("0", A), ("0", B, C), *checked("0", C)]
    assert log(tmp_path) == [("0", [1], 1), ("0", [2], 1)]
    assert rows(tmp_path / "caught") == [REQ, SECOND]


# [utest->earnest-req-128]
def test_a_search_of_a_requirements_own_tests_can_show_that_they_catch_nothing(tmp_path):
    lines = {"0": [REQ, SECOND]}
    mutmut = tried(
        tmp_path, [[A]], lines=lines, tests=linked(r1=[A], r2=[B, C]), tool=prepared([], reaching={"0": [A, B, C]})
    )
    assert mutmut.runs == [("0", A, B, C), *checked("0", A), ("0", B, C)]
    assert log(tmp_path) == [("0", [1], 1), ("0", [2], 0)]


# [utest->earnest-req-128]
def test_a_requirements_own_tests_run_together_when_its_search_confirms_nothing(tmp_path):
    lines = {"0": [REQ, SECOND]}
    tool = prepared([], reaching={"0": [A, B, C]}, together={"0": (B, C)})
    mutmut = tried(tmp_path, [[A]], lines=lines, tests=linked(r1=[A], r2=[B, C]), tool=tool)
    assert mutmut.runs[-4:] == checked("0", B, C)
    assert log(tmp_path) == [("0", [1], 1), ("0", [2], 1)]


# [utest->earnest-req-128]
def test_a_requirement_without_a_catch_tries_caught_mutants_of_its_own_lines_until_it_has_one(tmp_path):
    tests = linked(r1=[A], r2=[B])
    lines = {"0": [REQ], "1": [REQ, SECOND], "2": [SECOND], "3": [SECOND], "4": [SECOND]}
    caught = [[A, B], [A], [A, B], [A, B], [A, B]]
    tried(tmp_path, caught, lines=lines, tests=tests)
    # never "0", which it does not hold, and nothing after "2"
    assert [each for each in log(tmp_path) if each[1] == [2]] == [("1", [2], 0), ("2", [2], 1)]


# [utest->earnest-req-128]
@pytest.mark.parametrize("limit", [0, 2])
def test_a_requirement_whose_tests_catch_nothing_tries_all_with_or_without_a_limit(tmp_path, limit):
    both = {name: [REQ, SECOND] for name in "01234"}
    tried(tmp_path, [[A]] * 5, lines=both, tests=linked(r1=[A], r2=[B]), limit=limit)
    assert [each for each in log(tmp_path) if each[1] == [2]] == [(name, [2], 0) for name in "01234"]


# [utest->earnest-req-128]
def test_a_requirement_with_a_survivor_looks_for_no_catch_of_its_own(tmp_path):
    tried(tmp_path, [[A], []], lines={"0": [REQ, SECOND], "1": [SECOND]}, tests=linked(r1=[A], r2=[B]))
    assert log(tmp_path) == [("1", [1, 2], 0), ("0", [1], 1)]


# [utest->earnest-req-128]
def test_a_requirement_whose_tests_never_reach_a_caught_mutant_leaves_a_try_without_tests(tmp_path):
    tool = prepared([], reaching={"0": [A]})
    assert tried(tmp_path, [[A]], lines={"0": [REQ, SECOND]}, tests=linked(r1=[A], r2=[B]), tool=tool).tried == ["0"]
    assert log(tmp_path) == [("0", [1], 1), ("0", [2], 33)]


# [utest->earnest-req-72]
def test_a_failed_run_in_which_the_plugin_saw_no_failure_is_no_catch(tmp_path):
    mutmut = tried(tmp_path, [1], tool=prepared([], unproven=True))
    assert mutmut.codes == {"0": 256}
    assert log(tmp_path) == [("0", [1], 256)]
    assert not (tmp_path / "caught").exists()


# [utest->earnest-req-72]
def test_a_failure_in_an_earlier_run_of_the_same_mutant_proves_nothing(tmp_path):
    write(tmp_path, "plugin/failures", "plugin 0\n")
    assert tried(tmp_path, [1], tool=prepared([], unproven=True)).codes == {"0": 256}


# [utest->earnest-req-72]
def test_mutants_with_the_same_tests_run_together_between_two_runs_on_the_unchanged_code(tmp_path):
    tool = prepared([], reaching={"1": [A], "2": [A, B]})  # "2" has the tests of "0" and "3" in another order
    assert tried(tmp_path, [1, 1, 1, 1], tool=tool).runs == [
        *checked("1", A),  # twice after a single mutant
        *(("0", A, B), ("2", A, B), ("3", A, B)),  # the search, which needs no run on the unchanged code
        *(("", A), ("0", A), ("2", A), ("3", A), ("", A)),
    ]


# [utest->earnest-req-72]
def test_tests_that_return_after_others_run_on_the_unchanged_code_again(tmp_path):
    tool = prepared([], reaching={"0": [A], "1": [B], "2": [A, C]})
    assert tried(tmp_path, [1, 1, 1], tool=tool, tests=linked(r1=[A], r2=[B], r3=[C])).runs == [
        *checked("0", A),
        *checked("1", B),
        ("2", A, C),
        *checked("2", A),
    ]


# [utest->earnest-req-72]
def test_a_mutant_left_out_costs_no_run_and_the_last_tests_are_still_checked(tmp_path):
    tool = prepared([], reaching={"0": [A], "1": [A], "2": [B]})
    runs = [("", A), ("0", A), ("1", A), ("", A)]
    assert tried(tmp_path, [0, 0, 1], tool=tool).runs == runs


# [utest->earnest-req-72]
@pytest.mark.parametrize(("at", "when"), [(1, "before their first mutant"), (2, "after their last mutant")])
@pytest.mark.parametrize(
    ("lines", "culprit"),
    [
        (f"plugin m.x_f__mutmut_1\nplugin fail\nplugin {B}\nplugin {A}\n", B),
        ("plugin fail\n", "a run of the linked tests"),
    ],
)
def test_a_run_on_the_unchanged_code_that_does_not_pass_is_an_error(tmp_path, at, when, lines, culprit):
    made = []
    with pytest.raises(SystemExit) as caught:
        tried(tmp_path, [1, 1], tests=ONE_TEST, tool=prepared(made, failing={at: lines}))
    assert str(caught.value).startswith(f"{culprit} does not pass on the unchanged code (exit 1) {when}")
    assert made[0].tried == [[], ["0", "1"]][at - 1]


# [utest->earnest-req-72]
def test_the_second_run_after_a_single_mutant_must_pass_too(tmp_path):
    made = []
    with pytest.raises(SystemExit, match="after their last mutant"):
        tried(tmp_path, [1], tests=ONE_TEST, tool=prepared(made, failing={3: f"plugin {A}\n"}))
    assert made[0].runs == checked("0", A)


# [utest->earnest-req-72]
def test_a_run_that_ends_before_the_plugin_says_so_did_not_pass(tmp_path):
    class Ended(Mutmut):
        def submit(self, name, *_):
            self.result = SimpleNamespace(mutant_name=name, exit_code=0)  # as after os._exit(0) in a test

    with pytest.raises(SystemExit, match="a run of the linked tests does not pass on the unchanged code"):
        tried(tmp_path, [1], tests=ONE_TEST, tool=Ended)


def mutant(line, code=None, *, path=PATH, subject=REQ, changed="2"):
    change = Change("f", 1, "def f():\n    return 1", f"def f():\n    return {changed}")
    return Mutant(path, line, f"a.x_f__mutmut_{line}", code, subject, change)


def finished(tmp_path, codes, *, names, stopped=(), text="made"):
    """Leave one part's results as mutmut does, and return the part."""
    write(tmp_path, f"mutants/{PATH}", text)
    write(tmp_path, f"mutants/{PATH}.meta", json.dumps({"exit_code_by_key": codes}))
    if stopped:
        write(tmp_path, "stopped", "".join(f"{name}\n" for name in stopped))
    return _Part(tmp_path, tmp_path, frozenset(names), [], {})


ONE, TWO = mutant(1).key, mutant(2).key
TARGETS = {PATH: ("made", [mutant(1), mutant(2)])}


# [utest->earnest-req-103]
@pytest.mark.parametrize(("stopped", "missing"), [([TWO], evidence._UNTRIED), ([], None), (["m.x_g__mutmut_1"], None)])
def test_only_the_runners_own_word_explains_a_missing_result(tmp_path, stopped, missing):
    part = finished(tmp_path, {ONE: 0, TWO: None}, names=[ONE, TWO], stopped=stopped)
    found = evidence._tried(part, TARGETS)
    assert [each.code for each in found] == [0, missing]
    if missing is not None:
        assert evidence._surviving(found) == [mutant(1, 0)]
    else:
        with pytest.raises(evidence.EvidenceError, match=r"a\.x_f__mutmut_2 at src/a\.py:2 not checked.*incomplete"):
            evidence._surviving(found)


# [utest->earnest-req-103]
@pytest.mark.parametrize("code", [36, 3, 2, 37, evidence._NO_FAILURE])
def test_a_stop_never_hides_an_inconclusive_result(code):
    with pytest.raises(evidence.EvidenceError, match="incomplete"):
        evidence._surviving([mutant(1, 0), mutant(2, code), mutant(3, evidence._UNTRIED)])


# [utest->earnest-req-103]
@pytest.mark.parametrize("fault", ["result outside the selection", "other text", "missing name", "left out but tried"])
def test_results_that_do_not_fit_the_selection_are_incomplete(tmp_path, fault):
    codes = {ONE: 1, TWO: 1 if fault == "result outside the selection" else None}
    left = [ONE] if fault == "left out but tried" else []
    if fault == "missing name":
        del codes[TWO]
    part = finished(tmp_path, codes, names=[ONE], stopped=left, text="other" if fault == "other text" else "made")
    with pytest.raises(evidence.EvidenceError, match=r"src/a\.py do not match the expected variants.*incomplete"):
        evidence._tried(part, TARGETS)


# [utest->earnest-req-103]
def test_only_mutants_of_the_measured_lines_of_their_own_file_are_inside():
    regions = [Region(Id("shop", "req", 1), PATH, 2, 3), Region(Id("shop", "req", 1), "src/b.py", 9, 9)]
    assert [line for line in range(1, 10) if evidence._inside(mutant(line), regions)] == [2, 3]


# [utest->earnest-req-103]
def test_a_stopped_run_fails_even_when_the_judge_confirms_every_survivor(tmp_path):
    found = index()
    survivor, left = mutant(1, 0), mutant(4, evidence._UNTRIED)
    proof = evidence.Evidence("mutmut 3.8.0", (), (survivor, mutant(2, 1), left, replace(left, line=3)))
    proof = evidence.settled(proof, equivalent.Settled(confirmed=frozenset({(REQ, survivor.fingerprint)})))
    (finding,) = evidence.evidence_failed(tmp_path, found, proof)
    assert (finding.path, finding.line, finding.rule, finding.subject) == (PATH, 3, "earnest/evidence-failed", REQ)
    assert "2 measured mutants not tried" in finding.message
    write(tmp_path, PATH, "\n" * 5)
    write(tmp_path, "tests/a.py", "\n" * 4)
    assert evidence.entries(tmp_path, found, {REQ: "judged"}, proof, [finding])[REQ]["result"] == "failed"


def split(tmp_path, wanted, *, marks=frozenset(), **effort):
    """Split the mutants below the test folder of a small tree, and return the parts with their orders."""
    tree = tmp_path / "tree"
    write(tree, f"{FOLDER}/{PATH}", "x\n")
    write(tree, "data.txt", "shared\n")
    paths = (str(tree / FOLDER / "mutants/src"), "/elsewhere")
    tests = _Selection((A, f"{B}[1]"), frozenset({f"{B}[1]"}))
    owners = {REQ: _Owner((Region(Id("shop", "req", 1), PATH, 1, 99),), tests)}
    effort = _Effort(FOLDER, marks=marks, **effort)
    held = _Lines.of(wanted, owners, effort)
    parts = evidence._parts(tree, "plugin", wanted, (owners, held), replace(tests, pythonpath=paths, effort=effort))
    return parts, [json.loads((part.observer / "order.json").read_text()) for part in parts]


# [utest->earnest-req-105]
def test_each_worker_gets_its_own_tree_and_an_even_share(tmp_path):
    parts, orders = split(tmp_path, [mutant(line) for line in range(1, 6)], workers=2, limit=20)
    assert [[int(name.rpartition("_")[2]) for name in order["lines"]] for order in orders] == [[1, 2, 3], [4, 5]]
    assert [set(order["lines"]) for order in orders] == [part.names for part in parts]
    assert {order["shared"] for order in orders} == {str(parts[0].observer)}
    assert [order["folder"] for order in orders] == [str(part.observer) for part in parts]
    assert orders[0]["tests"] == orders[1]["tests"] == {REQ: {"functions": [A], "exact": [f"{B}[1]"]}}
    for part in parts:
        tree = part.copy.parents[1]
        assert (part.copy / PATH).read_text() == "x\n"
        assert (tree / "data.txt").read_text() == "shared\n"
        observer, source, other = part.env["PYTHONPATH"].split(os.pathsep)
        assert (observer, source, other) == (str(part.observer), str(part.copy / "mutants/src"), "/elsewhere")
        assert (part.copy / "mutants/src").is_dir()
        assert not part.observer.is_relative_to(tree)


# [utest->earnest-req-105]
def test_the_mutants_of_a_function_stay_together_unless_they_outgrow_a_share():
    def function(name, count):
        return [replace(mutant(1), key=f"a.x_{name}__mutmut_{at}") for at in range(count)]

    one, two, three = function("one", 3), function("two", 2), function("three", 1)
    assert evidence._shares([*one, *two, *three], 2) == [one, [*two, *three]]
    assert [len(share) for share in evidence._shares([*function("big", 7), *three], 2)] == [4, 4]


# [utest->earnest-req-105]
def test_one_worker_keeps_the_temporary_folder_and_no_worker_stays_idle(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", "/given")
    (part,), _ = split(tmp_path / "one", [mutant(1), mutant(2)])
    mutate([part._replace(command=[sys.executable, "-c", SEEN])])
    assert (part.copy / "tmpdir").read_text() == "/given"
    assert len(split(tmp_path / "many", [mutant(1), mutant(2)], workers=9)[0]) == 2


# [utest->earnest-req-103]
def test_a_run_knows_its_marked_mutants_by_their_path_from_the_top_folder(tmp_path):
    marks = frozenset({mutant(2, path=f"{FOLDER}/{PATH}").fingerprint, mutant(3).fingerprint})
    _, (order,) = split(tmp_path, [mutant(line) for line in range(1, 4)], marks=marks, limit=20)
    assert [name for name, reqs in order["counts"].items() if reqs != order["lines"][name]] == [TWO]
    assert order["limit"] == 20


# The checks of what a finished run left behind.

THREE = mutant(3).key
BOTH = [REQ, SECOND]


def held(**lines):
    """Give the numbered mutants of f these requirements, all of them without a mark."""
    reqs = {f"a.x_f__mutmut_{name[1:]}": each for name, each in lines.items()}
    return _Lines(reqs, reqs)


# [utest->earnest-req-103]
def test_a_mutant_may_be_left_out_only_if_every_requirement_that_holds_it_has_failed():
    found = [mutant(1, 0), mutant(2, 0), mutant(3, evidence._UNTRIED)]
    evidence._require_reasons(found, held(m1=BOTH, m2=BOTH, m3=BOTH), 2)
    evidence._require_reasons(found[:2], held(m1=BOTH, m2=[REQ]), 0)
    marked = replace(held(m1=BOTH, m2=BOTH, m3=BOTH), counts={ONE: BOTH, TWO: BOTH, THREE: []})
    for lines, limit in [
        (held(m1=BOTH, m2=[REQ], m3=BOTH), 2),
        (held(m1=BOTH, m2=BOTH, m3=BOTH), 3),
        (held(m1=BOTH, m2=BOTH, m3=BOTH), 0),
        (marked, 2),
    ]:
        with pytest.raises(evidence.EvidenceError, match=rf"left out {THREE} at .* had not failed yet.*incomplete"):
            evidence._require_reasons(found, lines, limit)


def tries(*found):
    return [evidence._Try(mutant(line).key, frozenset(reqs), code) for line, reqs, code in found]


# [utest->earnest-req-128]
def test_only_a_catch_by_its_own_tests_in_its_own_lines_is_a_requirements_own():
    found = [mutant(1, 1), mutant(2, 1)]
    lines = held(m1=BOTH, m2=[SECOND])
    seen = tries((1, [REQ], 0), (1, [SECOND], 1), (2, [REQ], 1), (2, [SECOND], 0))
    assert evidence._own(found, seen, lines) == {SECOND: True, REQ: False}


# [utest->earnest-req-128]
def test_a_requirement_with_a_survivor_is_left_open():
    found = [mutant(1, 1), mutant(2, 0)]
    lines = held(m1=BOTH, m2=[SECOND])
    seen = tries((1, [REQ], 1), (2, [REQ], 0), (2, [SECOND], 0))
    assert evidence._own(found, seen, lines) == {REQ: True}


# [utest->earnest-req-128]
@pytest.mark.parametrize(
    ("code", "seen", "message"),
    [
        (1, tries((1, [REQ], 1)), "own tests of shop-req-2 did not run on"),
        (1, [], "do not fit mutmut's results"),
        (0, tries((1, BOTH, 1)), "do not fit mutmut's results"),
        (1, tries((1, [REQ], 1), (1, [SECOND], 36)), "timeout"),
        (1, tries((1, [REQ], 1), (1, [SECOND], evidence._NO_FAILURE)), "no test reported a failure"),
    ],
)
def test_a_missing_or_unclear_try_is_incomplete(code, seen, message):
    with pytest.raises(evidence.EvidenceError, match=rf"{message}.*incomplete"):
        evidence._own([mutant(1, code)], seen, held(m1=BOTH))


# [utest->earnest-req-127]
def test_each_requirement_gets_every_mutant_in_its_lines_and_no_other():
    def owner(number, first, last):
        return _Owner((Region(Id("shop", "req", number), PATH, first, last),), _Selection((A,), frozenset()))

    lines = _Lines.of([mutant(line) for line in (1, 2, 3)], {REQ: owner(1, 1, 2), SECOND: owner(2, 2, 2)}, _Effort())
    assert lines.lines == {ONE: [REQ], TWO: BOTH, THREE: []}


# [utest->earnest-req-105]
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", Settings(".", 1, 14400)),
        ("[mutation]\n", Settings(".", 1, 14400)),
        ("[mutation]\nworkers = 4\n", Settings(".", 4, 14400)),
        ('[pytest]\nfolder = "."\n[mutation]\ntime_limit = 60\n', Settings(".", 1, 60)),
    ],
)
def test_the_mutation_settings_default_to_one_worker_and_four_hours(tmp_path, text, expected):
    write(tmp_path, "earnest.toml", text)
    assert evidence.settings(tmp_path) == expected


# [utest->earnest-req-105]
@pytest.mark.parametrize("value", ["0", "-1", "1.5", "true", '"2"', "[2]"])
@pytest.mark.parametrize("name", ["workers", "time_limit"])
def test_a_mutation_setting_must_be_a_positive_whole_number(tmp_path, name, value):
    write(tmp_path, "earnest.toml", f"[mutation]\n{name} = {value}\n")
    with pytest.raises(evidence.EvidenceError, match=rf"earnest\.toml: `{name}` must be a whole number of 1 or more"):
        evidence.settings(tmp_path)


# Each script stands for mutmut: it saves a result every tenth of a second, as many times as its argument says.
SAVING = """
import sys, time
from pathlib import Path
for at in range(int(sys.argv[1])):
    time.sleep(0.1)
    Path("mutants/src/a.py.meta").write_text(str(at))
"""
CHILD = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).wait()"


def process(tmp_path, name, script, *args):
    copy = tmp_path / name
    (copy / "mutants/src").mkdir(parents=True)
    return _Part(copy, copy, frozenset(), [sys.executable, "-c", script, *args], dict(os.environ))


def mutate(parts, time_limit=30.0):
    evidence._mutate(parts, REQ, [PATH], time_limit)


@pytest.fixture
def started(monkeypatch):
    """Shorten the waits, and keep each process that starts."""
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 0.6)
    monkeypatch.setattr(evidence, "_POLL", 0.05)
    children, popen = [], subprocess.Popen

    def start(*args, **kwargs):
        children.append(popen(*args, **kwargs))
        return children[-1]

    monkeypatch.setattr(subprocess, "Popen", start)
    return children


def ended(child):
    """Return whether nothing is left of the process group, apart from a zombie that waits for its new parent."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        rows = subprocess.run(["ps", "-eo", "pgid=,stat="], capture_output=True, text=True, check=True).stdout.split(
            "\n"
        )
        if not [row for row in map(str.split, rows) if row and row[0] == str(child.pid) and row[1][0] != "Z"]:
            return True
        time.sleep(0.05)
    return False


# [utest->earnest-req-106]
def test_a_run_that_keeps_finishing_mutants_may_take_longer_than_the_wait_for_one(tmp_path, started, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 2)
    began = time.monotonic()
    mutate([process(tmp_path, "one", SAVING, "25")])
    assert time.monotonic() - began > 2


# [utest->earnest-req-106]
@pytest.mark.parametrize("name", ["unchanged", "finished"])
def test_a_finished_test_or_run_on_the_unchanged_code_is_progress(tmp_path, started, monkeypatch, name):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 2)
    began = time.monotonic()
    mutate([process(tmp_path, "one", SAVING.replace("mutants/src/a.py.meta", name), "25")])
    assert time.monotonic() - began > 2


# [utest->earnest-req-106]
def test_a_run_that_finishes_no_mutant_is_stopped_with_all_its_processes(tmp_path, started):
    with pytest.raises(
        evidence.EvidenceError, match=rf"timed out for {REQ}: it finished no test and no mutant for 0\.6 s"
    ):
        mutate([process(tmp_path, "one", CHILD)])
    assert ended(started[0])


# [utest->earnest-req-106]
def test_a_run_that_always_finishes_another_mutant_is_stopped_at_the_total_limit(tmp_path, started, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 20)
    with pytest.raises(evidence.EvidenceError, match=r"it took more than 1 s in total.*`time_limit`"):
        mutate([process(tmp_path, "one", SAVING, "600")], time_limit=1)
    assert ended(started[0])


# [utest->earnest-req-106]
def test_one_stuck_worker_stops_the_others(tmp_path, started):
    with pytest.raises(evidence.EvidenceError, match="it finished no test and no mutant"):
        mutate([process(tmp_path, "one", SAVING, "600"), process(tmp_path, "two", CHILD)])
    assert len(started) == 2
    assert all(map(ended, tuple(started)))


# [utest->earnest-req-106]
@pytest.mark.parametrize("code", [0, 3])
def test_an_ended_run_leaves_no_process_behind(tmp_path, started, code):
    script = f"{CHILD.removesuffix('.wait()')}; raise SystemExit({code})"
    refused = pytest.raises(evidence.EvidenceError, match="exited with 3") if code else contextlib.nullcontext()
    with refused:
        mutate([process(tmp_path, "one", script)])
    assert ended(started[0])


# Stands for mutmut: it notes the temporary folder that it was given.
SEEN = 'import os; from pathlib import Path; Path("tmpdir").write_text(os.environ["TMPDIR"])'
# Stands for mutmut: it notes its temporary folder, and fails if the folder goes while it still runs.
NOTING = """
import os, sys, time
from pathlib import Path
folder = Path(os.environ["PYTEST_DEBUG_TEMPROOT"])
assert os.environ["TMPDIR"] == str(folder)  # several workers: each has one folder for both
Path("temproot").write_text(str(folder))
time.sleep(float(sys.argv[1]))
sys.exit(0 if folder.is_dir() else 3)
"""


# [utest->earnest-req-73]
def test_each_worker_has_a_private_folder_for_pytest_until_it_ends(tmp_path, started):
    parts = [process(tmp_path, "one", NOTING, "0"), process(tmp_path, "two", NOTING, "0.3")]
    mutate(parts)
    one, two = (Path((part.copy / "temproot").read_text()) for part in parts)
    assert one != two
    assert {one.name[:2], two.name[:2]} == {evidence.CAMPAIGN_PREFIX}
    assert not one.exists()
    assert not two.exists()


# [utest->earnest-req-73]
def test_the_workers_end_before_their_folders_are_deleted(tmp_path, started, monkeypatch):
    folder, running = evidence.PrivateFolder, []

    @contextlib.contextmanager
    def watched(prefix):
        with folder(prefix) as path:
            try:
                yield path
            finally:
                running.append([child.pid for child in started if child.returncode is None])

    monkeypatch.setattr(evidence, "PrivateFolder", watched)
    with pytest.raises(evidence.EvidenceError, match="exited with 3"):
        mutate([process(tmp_path, "one", SAVING, "600"), process(tmp_path, "two", "raise SystemExit(3)")])
    assert running == [[], []]


# [utest->earnest-req-105]
def test_one_failed_worker_fails_the_run_and_stops_the_others(tmp_path, started):
    with pytest.raises(evidence.EvidenceError, match=rf"mutmut exited with 3 for {REQ}, so its run is incomplete"):
        mutate([process(tmp_path, "one", SAVING, "600"), process(tmp_path, "two", "raise SystemExit(3)")])
    assert all(map(ended, tuple(started)))


# [utest->earnest-req-106]
def test_a_failed_run_quotes_the_last_lines_that_it_wrote(tmp_path, started):
    script = (
        "import sys; print('early ' * 999); print('\\n'.join(map(str, range(20))), flush=True); sys.exit('why\\x1b[2J')"
    )
    with pytest.raises(evidence.EvidenceError) as caught:
        mutate([process(tmp_path, "one", script)])
    first, *quoted = str(caught.value).split("\n")
    assert first.endswith("so its run is incomplete:")
    assert quoted == [*(f"  {at}" for at in range(11, 20)), "  why\\x1b[2J"]
    assert "early" not in str(caught.value)


# [utest->earnest-req-104]
@pytest.mark.parametrize("observed", [False, True])
@pytest.mark.parametrize("every", [False, True])
def test_the_option_for_all_mutants_reaches_the_check(monkeypatch, every, observed):
    seen = []

    def check(*_, **options):
        seen.append(options)
        return cli._Result("", "", 0)

    monkeypatch.setattr(cli, "_check", check)
    observation = {} if observed else None
    assert cli.main(["check", *["--all-mutants"][: int(every)]], _observation=observation) == 0
    assert seen == [{"every": every}]


# [utest->earnest-req-104]
def test_lint_has_no_option_for_mutants(capsys):
    with pytest.raises(SystemExit):
        cli.main(["lint", "--all-mutants"])
    assert "unrecognized arguments: --all-mutants" in capsys.readouterr().err


# Whole checks with two requirements for one line with two mutants, `n - 1` and `n + 2`.

NEXT = "def count(n):\n    return n + 1\n"
HALF = "assert count(1) > 1"  # misses `n + 2`


def pair_of_requirements(files_repo, first=HALF, second=HALF):
    names = [("First count", "The first count SHALL be one more."), ("Next count", "The next count SHALL be one more.")]
    cases = [(*name, unit, HALF) for name, unit in zip(names, (first, second), strict=True)]
    return counts(files_repo, NEXT, cases)


# [utest->earnest-req-127]
@pytest.mark.parametrize("code", [34, 1, 77])
@pytest.mark.parametrize("ending", ["first", "second"])
def test_a_test_that_ends_the_process_under_a_mutant_never_settles_it(files_repo, capsys, code, ending):
    text = f"import os\n    if count(1) == 3:\n        os._exit({code})\n    {HALF}"
    root = pair_of_requirements(files_repo, **{ending: text})
    run = invoke(root, capsys, "check")
    assert run.code == 2, run.err
    assert "x_count__mutmut_2" in run.err
    assert "incomplete" in run.err or "no test reported a failure" in run.err
    assert run.after is None


# [utest->earnest-req-127]
def test_a_real_run_searches_all_tests_of_a_mutant_and_then_runs_the_failed_one_alone(files_repo, capsys, tmp_path):
    root = pair_of_requirements(files_repo, first="assert count(1) == 2")
    seen = tmp_path / "seen"
    write(
        root,
        "tests/conftest.py",
        "import json, os\n\n\ndef pytest_collection_modifyitems(items):\n"
        f"    with open({str(seen)!r}, 'a') as output:\n"
        "        names = [item.nodeid for item in items]\n"
        "        output.write(json.dumps([os.environ.get('MUTANT_UNDER_TEST', ''), names]) + '\\n')\n",
    )
    assert invoke(root, capsys, "check").code == 0
    runs = [json.loads(row) for row in rows(seen)]
    for number in (1, 2):
        sizes = [len(names) for mutant, names in runs if mutant.endswith(f"x_count__mutmut_{number}")]
        assert sizes[:2] == [4, 1], runs  # no requirement's two tests between the search and the lone test


# [utest->earnest-req-103]
def test_a_mutant_that_the_runner_left_out_without_a_reason_stops_the_check(files_repo, capsys, monkeypatch):
    launch = evidence._mutate

    def leave_out(parts, *args):
        launch(parts, *args)
        (part,) = parts
        meta = part.copy / "mutants/src/pkg/counts.py.meta"
        results = json.loads(meta.read_text())
        (name,) = [name for name, code in results["exit_code_by_key"].items() if code == 0]
        results["exit_code_by_key"][name] = None
        meta.write_text(json.dumps(results))
        (part.observer / "stopped").write_text(f"{name}\n")

    monkeypatch.setattr(evidence, "_mutate", leave_out)
    run = invoke(pair_of_requirements(files_repo), capsys, "check")
    assert run.code == 2, run.err
    assert "left out pkg.counts.x_count__mutmut_2" in run.err
    assert run.after is None


# [utest->earnest-req-106]
def test_the_total_limit_grows_with_the_requirements_in_the_run(files_repo, capsys, monkeypatch):
    launch, limits = evidence._mutate, []

    def observe(parts, label, files, time_limit):
        limits.append(time_limit)
        launch(parts, label, files, time_limit)

    monkeypatch.setattr(evidence, "_mutate", observe)
    root = pair_of_requirements(files_repo)
    write(root, "earnest.toml", "[mutation]\ntime_limit = 50\n")
    assert invoke(root, capsys, "check").code == 1
    assert limits == [100]
