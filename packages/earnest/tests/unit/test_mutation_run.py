"""Which mutants a run tries, when it stops, how it is split and how long it may take."""

import contextlib
import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from earnest import cli, evidence, mutmut_runner
from earnest.evidence import Change, Mutant, Settings, _Effort, _Part, _Selection
from earnest.index import Id, Region
from earnest.judge import equivalent
from tests.judge_support import index
from tests.own_package_support import FOLDER
from tests.sarif import write


REQ = "shop-req-1"
PATH = "src/a.py"
OTHER = "src/b.py"
REPLACED = [
    "collect_source_file_mutation_data",
    "_register_mutant_result",
    "estimated_worst_case_time",
    "print_stats",
    "get_mutant_runner",
    "tests_for_mutant_names",
]
TESTS = ["tests/test_a.py::test_b", "tests/test_a.py::test_a"]


class Mutmut:
    """Try mutants in mutmut's way: by estimated time, and without registering those that have no test."""

    print_stats = None

    def __init__(self, codes, alone=()):  # noqa: D107
        self.codes, self.file = (
            codes,
            SimpleNamespace(exit_code_by_key={name: None for name in codes if name not in alone}),
        )
        self.other = SimpleNamespace(exit_code_by_key=dict.fromkeys(alone))
        self.tried, self.stopped = [], False
        self.runs, self.results, self.folder = [], [], None
        self.selections = {}  # the tests of a mutant, if not all
        self.failing = {}  # the number of a run without a mutant, from 1, and the plugin's lines if it does not pass

    def get_mutant_runner(self, workers):
        assert workers == 1
        return SimpleNamespace(submit=self.submit, wait_for_result=self.wait_for_result)

    def wait_for_result(self):
        return self.results.pop()

    def submit(self, name, tests, cpu_limit, estimated):
        assert (cpu_limit, estimated) == (7, 0.5)
        self.runs.append((name, *tests))
        at = sum(not run[0] for run in self.runs)
        if not name and at in self.failing:
            write(self.folder, "failures", self.failing[at])
        elif not name:
            with (self.folder / "unchanged").open("a") as output:
                output.write(".")
        self.results = [SimpleNamespace(name=name, exit_code=1 if not name and at in self.failing else 0)]

    def collect_source_file_mutation_data(self, *, mutant_names):
        assert not mutant_names  # mutmut then runs the unmutated tests in their configured order
        files = {PATH: self.file, OTHER: self.other}
        return [(file, name, None) for file in files.values() for name in file.exit_code_by_key], files

    def estimated_worst_case_time(self, name):
        return float(name)

    def tests_for_mutant_names(self, names):
        (name,) = names
        return set() if self.codes[name] == 33 else set(self.selections.get(name, TESTS))

    def _register_mutant_result(self, result, submitted):
        submitted[result.name].exit_code_by_key[result.name] = result.code

    def _run(self, names, workers):
        assert workers == 1
        mutants, _ = self.collect_source_file_mutation_data(mutant_names=names)
        self.print_stats({}, force_output=True)
        runner = self.get_mutant_runner(workers)
        submitted = {}
        try:
            for file, name, _ in sorted(mutants, key=lambda each: self.estimated_worst_case_time(each[1])):
                self.tried.append(name)
                if self.codes[name] == 33:
                    file.exit_code_by_key[name] = 33
                    continue
                submitted[name] = file
                runner.submit(name, self.selections.get(name, TESTS), 7, 0.5)
                assert runner.wait_for_result().name == name
                self._register_mutant_result(SimpleNamespace(name=name, code=self.codes[name]), submitted)
        except KeyboardInterrupt:
            self.stopped = True


def tried(tmp_path, codes, *, limit=2, marked=(), others=0, tool=Mutmut, alone=(), unwanted=()):
    """Run the runner on numbered mutants with these codes, and check that its marker tells whether it stopped.

    The mutants in alone are in a file of their own. The run is not asked to try those in unwanted.
    """
    mutmut = tool({str(at): code for at, code in enumerate(codes)}, alone)
    mutmut.folder = tmp_path
    (tmp_path / "tally").write_text("." * others)
    names = [name for name in mutmut.codes if name not in unwanted]
    order = {"names": names, "marked": list(marked), "surviving": [0, 5, 33], "limit": limit}
    mutmut_runner.run(mutmut, order | {"tally": str(tmp_path / "tally"), "stopped": str(tmp_path / "stopped")})
    assert (tmp_path / "stopped").exists() is mutmut.stopped
    return mutmut


# [utest->earnest-req-103]
def test_a_run_stops_at_the_survivor_that_reaches_the_limit(tmp_path):
    mutmut = tried(tmp_path, [1, 0, 1, 5, 0, 1])
    assert mutmut.tried == ["0", "1", "2", "3"]
    assert mutmut.file.exit_code_by_key == {"0": 1, "1": 0, "2": 1, "3": 5, "4": None, "5": None}


# [utest->earnest-req-103]
def test_a_run_below_the_limit_tries_every_mutant(tmp_path):
    assert tried(tmp_path, [1, 0, 1, 36, 3, None]).tried == ["0", "1", "2", "3", "4", "5"]


# [utest->earnest-req-103]
def test_a_mutant_without_a_test_counts_as_a_survivor(tmp_path):
    assert tried(tmp_path, [33, 33, 1, 1]).tried == ["0", "1", "2"]


# [utest->earnest-req-103]
def test_a_marked_mutant_is_tried_first_and_never_counts_toward_the_limit(tmp_path):
    assert tried(tmp_path, [0, 0, 0, 0, 0], marked=["3", "4"]).tried == ["3", "4", "0", "1"]


# [utest->earnest-req-103]
def test_a_run_never_stops_before_its_last_marked_mutant(tmp_path):
    class Unsorted(Mutmut):
        estimated_worst_case_time = None  # so the runner cannot move the marked mutant to the front

        def _run(self, names, workers):
            self.estimated_worst_case_time = float
            super()._run(names, workers)

    assert tried(tmp_path, [0, 0, 0, 0, 0], marked=["3"], tool=Unsorted).tried == ["0", "1", "2", "3"]


# [utest->earnest-req-103]
def test_a_marked_mutant_without_a_test_in_a_file_of_its_own_does_not_hold_up_the_stop(tmp_path):
    assert tried(tmp_path, [0, 0, 0, 33], marked=["3"], alone=["3"]).tried == ["3", "0", "1"]


# [utest->earnest-req-103]
def test_only_the_named_mutants_are_tried_and_counted(tmp_path):
    assert tried(tmp_path, [0, 0, 1, 0, 0], unwanted=["0", "3"]).tried == ["1", "2", "4"]


# [utest->earnest-req-103]
@pytest.mark.parametrize(
    "name",
    REPLACED,
)
def test_a_missing_private_function_of_mutmut_is_an_error_before_it_runs(tmp_path, name):
    tool = Mutmut({"0": 0})
    parts = {each: getattr(tool, each) for each in (*REPLACED, "_run") if each != name}
    order = {"names": ["0"], "marked": [], "surviving": [0], "limit": 2, "tally": str(tmp_path), "stopped": ""}
    with pytest.raises(AttributeError, match=name):
        mutmut_runner.run(SimpleNamespace(**parts), order)
    assert tool.tried == []


# [utest->earnest-req-104]
def test_without_a_limit_every_mutant_is_tried(tmp_path):
    assert tried(tmp_path, [0, 0, 0, 0], limit=0).tried == ["0", "1", "2", "3"]


# [utest->earnest-req-105]
def test_the_survivors_of_all_workers_count_together(tmp_path):
    assert tried(tmp_path, [1, 0, 1], others=2).tried == ["0"]
    assert (tmp_path / "tally").read_text() == ".."
    (tmp_path / "stopped").unlink()
    assert tried(tmp_path, [0, 0, 1], others=1).tried == ["0"]
    assert (tmp_path / "tally").read_text() == ".."


A, B = sorted(TESTS)


def prepared(made, **values):
    """Make the stand-in with these values, and keep it in made, also when its run raises."""

    def tool(*args):
        made.append(Mutmut(*args))
        vars(made[0]).update(values)
        return made[0]

    return tool


# [utest->earnest-req-72]
def test_mutants_with_the_same_tests_run_together_between_two_runs_on_the_unchanged_code(tmp_path):
    tool = prepared([], selections={"1": [A], "2": [A, B]})  # "2" has the tests of "0" and "3" in another order
    assert tried(tmp_path, [1, 1, 1, 1], tool=tool).runs == [
        *(("", A, B), ("0", A, B), ("2", A, B), ("3", A, B), ("", A, B)),
        *(("", A), ("1", A), ("", A), ("", A)),  # twice after a single mutant
    ]


# [utest->earnest-req-72]
def test_tests_that_return_after_others_run_on_the_unchanged_code_again(tmp_path):
    tool = prepared([], selections={"1": [A]})
    assert tried(tmp_path, [1, 1, 1], tool=tool, marked=["0", "1"]).runs == [
        *(("", A, B), ("0", A, B), ("", A, B), ("", A, B)),
        *(("", A), ("1", A), ("", A), ("", A)),
        *(("", A, B), ("2", A, B), ("", A, B), ("", A, B)),
    ]


# [utest->earnest-req-72]
def test_a_stopped_run_ends_without_another_run_on_the_unchanged_code(tmp_path):
    assert tried(tmp_path, [0, 0, 1]).runs == [("", A, B), ("0", A, B), ("1", A, B)]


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
        tried(tmp_path, [1, 1], tool=prepared(made, failing={at: lines}))
    assert str(caught.value).startswith(f"{culprit} does not pass on the unchanged code (exit 1) {when}")
    assert made[0].tried == [["0"], ["0", "1"]][at - 1]  # the first one was next


# [utest->earnest-req-72]
def test_the_second_run_after_a_single_mutant_must_pass_too(tmp_path):
    made = []
    with pytest.raises(SystemExit, match="after their last mutant"):
        tried(tmp_path, [1], tool=prepared(made, failing={3: f"plugin {A}\n"}))
    assert made[0].runs == [("", A, B), ("0", A, B), ("", A, B), ("", A, B)]


# [utest->earnest-req-72]
def test_a_run_that_ends_before_the_plugin_says_so_did_not_pass(tmp_path):
    class Ended(Mutmut):
        def submit(self, name, *_):
            self.results = [SimpleNamespace(name=name, exit_code=0)]  # as after os._exit(0) in a test

    with pytest.raises(SystemExit, match="a run of the linked tests does not pass on the unchanged code"):
        tried(tmp_path, [1], tool=Ended)


def mutant(line, code=None, *, path=PATH, subject=REQ, changed="2"):
    change = Change("f", 1, "def f():\n    return 1", f"def f():\n    return {changed}")
    return Mutant(path, line, f"a.x_f__mutmut_{line}", code, subject, change)


def finished(tmp_path, codes, *, names, stopped=False, text="made"):
    """Leave one part's results as mutmut does, and return the part."""
    write(tmp_path, f"mutants/{PATH}", text)
    write(tmp_path, f"mutants/{PATH}.meta", json.dumps({"exit_code_by_key": codes}))
    if stopped:
        write(tmp_path, "stopped", "")
    return _Part(tmp_path, tmp_path, frozenset(names), [], {})


ONE, TWO = mutant(1).key, mutant(2).key
TARGETS = {PATH: ("made", [mutant(1), mutant(2)])}


# [utest->earnest-req-103]
@pytest.mark.parametrize(("stopped", "missing"), [(True, evidence._UNTRIED), (False, None)])
def test_only_the_runners_own_stop_explains_a_missing_result(tmp_path, stopped, missing):
    part = finished(tmp_path, {ONE: 0, TWO: None}, names=[ONE, TWO], stopped=stopped)
    found = evidence._tried(part, TARGETS)
    assert [each.code for each in found] == [0, missing]
    if stopped:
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
@pytest.mark.parametrize("fault", ["result outside the selection", "other text", "missing name"])
def test_results_that_do_not_fit_the_selection_are_incomplete(tmp_path, fault):
    codes = {ONE: 1, TWO: 1 if fault == "result outside the selection" else None}
    if fault == "missing name":
        del codes[TWO]
    part = finished(tmp_path, codes, names=[ONE], text="other" if fault == "other text" else "made")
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


def split(tmp_path, wanted, **effort):
    """Split the mutants below the test folder of a small tree, and return the parts with their orders."""
    tree = tmp_path / "tree"
    write(tree, f"{FOLDER}/{PATH}", "x\n")
    write(tree, "data.txt", "shared\n")
    paths = (str(tree / FOLDER / "mutants/src"), "/elsewhere")
    selection = _Selection((), frozenset(), paths, _Effort(FOLDER, **effort))
    parts = evidence._parts(tree, "plugin", wanted, selection)
    return parts, [json.loads((part.observer / "order.json").read_text()) for part in parts]


# [utest->earnest-req-105]
def test_each_worker_gets_its_own_tree_and_every_nth_mutant(tmp_path):
    parts, orders = split(tmp_path, [mutant(line) for line in range(1, 6)], workers=2, limit=20)
    assert [[int(name.rpartition("_")[2]) for name in order["names"]] for order in orders] == [[1, 3, 5], [2, 4]]
    assert [set(order["names"]) for order in orders] == [part.names for part in parts]
    assert len({order["tally"] for order in orders}) == 1
    assert len({order["stopped"] for order in orders}) == 2
    for part in parts:
        tree = part.copy.parents[1]
        assert (part.copy / PATH).read_text() == "x\n"
        assert (tree / "data.txt").read_text() == "shared\n"
        observer, source, other = part.env["PYTHONPATH"].split(os.pathsep)
        assert (observer, source, other) == (str(part.observer), str(part.copy / "mutants/src"), "/elsewhere")
        assert (part.copy / "mutants/src").is_dir()
        assert not part.observer.is_relative_to(tree)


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
    assert order["marked"] == [TWO]
    assert order["limit"] == 20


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
def test_a_finished_run_on_the_unchanged_code_is_progress(tmp_path, started, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 2)
    began = time.monotonic()
    mutate([process(tmp_path, "one", SAVING.replace("mutants/src/a.py.meta", "unchanged"), "25")])
    assert time.monotonic() - began > 2


# [utest->earnest-req-106]
def test_a_run_that_finishes_no_mutant_is_stopped_with_all_its_processes(tmp_path, started):
    with pytest.raises(evidence.EvidenceError, match=rf"timed out for {REQ}: it finished no mutant for 0\.6 s"):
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
    with pytest.raises(evidence.EvidenceError, match="it finished no mutant"):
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
