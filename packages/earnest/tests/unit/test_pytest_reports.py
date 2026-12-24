"""Refuse a faulty report of a pytest run and name its fault, and read a sound one as it was written."""

import json

import pytest

from earnest import evidence, pytest_runner


_BINDING = "sha256:" + "a" * 64
_NODE = "tests/test_slots.py::test_full"
_SOURCE = "tests/test_count.py"
_CASE = f"{_SOURCE}::test_count[left-1]"
_FEATURE = "tests/count.feature"
_STEPS = "tests/count_steps.py"
_FIRST, _SECOND = [1, "a counter"], [8, "left returns 1"]


def _refused(read, message):
    with pytest.raises(evidence.EvidenceError) as caught:
        read()
    assert str(caught.value) == message


def _case(event, **changes):
    """Return the start or end row of one scenario, as the observer writes it."""
    return {
        "binding": _BINDING,
        "event": event,
        "node": _CASE,
        "source": _SOURCE,
        "callbacks": [],
        "path": _FEATURE,
        "line": 1,
        "title": "Read left",
        "tags": ["shop-scn-1"],
        "expected": [_FIRST, _SECOND],
    } | changes


def _step(event, step, **changes):
    row = _case(event, step=step, helpers=[_STEPS]) | changes
    del row["expected"]
    return row


def _done(step, **changes):
    return [_step("attempt", step, **changes), _step("passed", step, **changes)]


def _rows(**changes):
    return [_case("start", **changes), *_done(_FIRST, **changes), *_done(_SECOND, **changes), _case("end", **changes)]


def _read_bdd(tmp_path, rows, *folder):
    report = tmp_path / "bdd.jsonl"
    report.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return pytest_runner.read_bdd(report, _BINDING, *folder)


# [utest->earnest-req-33]
def test_a_complete_case_is_read_with_its_rendered_identity_steps_and_sources(tmp_path):
    assert _read_bdd(tmp_path, _rows()) == (
        pytest_runner.BddExecution(
            _CASE,
            _FEATURE,
            1,
            ("shop-scn-1",),
            "Read left",
            ("a counter", "left returns 1"),
            (_STEPS, _SOURCE),
            True,
        ),
    )


# [utest->earnest-req-33]
def test_each_case_of_a_report_is_read_as_its_own(tmp_path):
    other = f"{_SOURCE}::test_count[right-2]"
    executions = _read_bdd(tmp_path, _rows() + _rows(node=other))
    assert [(execution.node, execution.complete) for execution in executions] == [(_CASE, True), (other, True)]


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "rows",
    [
        pytest.param([_case("start"), *_done(_FIRST), _case("end")], id="a-step-short"),
        pytest.param(
            [_case("start"), _step("passed", _FIRST), _step("passed", _SECOND), _case("end")], id="never-attempted"
        ),
        pytest.param([_case("start"), *_done(_SECOND), *_done(_FIRST), _case("end")], id="out-of-order"),
        pytest.param([_case("start"), _case("end")], id="nothing-ran"),
        pytest.param([_case("start", expected=[]), _case("end", expected=[])], id="no-steps-declared"),
        pytest.param(
            [
                _case("start"),
                _step("attempt", _FIRST, helpers=["tests/other.py"]),
                _step("passed", _FIRST),
                *_done(_SECOND),
                _case("end"),
            ],
            id="passed-by-another-function-than-attempted",
        ),
    ],
)
def test_a_case_is_complete_only_when_each_step_was_attempted_and_passed_in_order(tmp_path, rows):
    (execution,) = _read_bdd(tmp_path, rows)
    assert execution.complete is False


_BDD_FAULTS = {
    "blank title": (_rows(title="  "), "missing or invalid BDD text"),
    "title with a NUL": (_rows(title="Read\0left"), "missing or invalid BDD text"),
    "title that is no text": (_rows(title=5), "missing or invalid BDD text"),
    "line zero": (_rows(line=0), "invalid BDD line"),
    "line that is no number": (_rows(line="1"), "invalid BDD line"),
    "no feature file": (_rows(path=None), "missing or external .feature source"),
    "no binding file": (_rows(source=None), "missing or external .py source"),
    "absolute path": (_rows(path="/count.feature"), "invalid project-relative BDD path"),
    "path that leaves the project": (_rows(path="../count.feature"), "invalid project-relative BDD path"),
    "path with another suffix": (_rows(path="tests/count.txt"), "invalid project-relative BDD path"),
    "path written loosely": (_rows(path="tests//count.feature"), "invalid project-relative BDD path"),
    "tags that are no list": (_rows(tags="shop"), "invalid BDD tags or binding"),
    "node of another file": (_rows(node="tests/other.py::test_count"), "invalid BDD tags or binding"),
    "steps that are no list": (_rows(expected="a counter"), "invalid BDD scenario steps"),
    "step that is no list": (_rows(expected=["a counter"]), "invalid BDD step"),
    "no callback list": (_rows(callbacks="tests/test_count.py"), "missing or external BDD callback source"),
    "step without a source": (
        [_case("start"), _step("attempt", _FIRST, helpers=[]), _case("end")],
        "missing or external BDD callback source",
    ),
    "sources out of order": (
        [_case("start"), _step("attempt", _FIRST, helpers=["b.py", "a.py"]), _case("end")],
        "inconsistent BDD callback sources",
    ),
    "a source named twice": (_rows(callbacks=["a.py", "a.py"]), "inconsistent BDD callback sources"),
    "no start": (_rows()[1:], "missing BDD scenario start or end"),
    "no end": (_rows()[:-1], "missing BDD scenario start or end"),
    "other steps at the end": (
        [*_rows()[:-1], _case("end", expected=[_FIRST])],
        "inconsistent BDD scenario identity",
    ),
    "other title in the first step": (
        [_case("start"), _step("attempt", _FIRST, title="Read right"), _case("end")],
        "inconsistent BDD scenario identity",
    ),
    "unknown event": (
        [_case("start"), _step("skipped", _FIRST), _case("end")],
        "unexpected BDD event or repeated execution",
    ),
    "row of another attempt": (_rows(binding="sha256:" + "b" * 64), "invalid event or event from another attempt"),
    "row that is no object": ([[]], "invalid event or event from another attempt"),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize(("rows", "fault"), _BDD_FAULTS.values(), ids=_BDD_FAULTS)
def test_a_faulty_bdd_report_is_refused_with_its_fault(tmp_path, rows, fault):
    _refused(lambda: _read_bdd(tmp_path, rows), f"coverage: cannot read pytest-bdd executions: {fault}")


# [utest->earnest-req-33]
def test_in_the_root_folder_a_case_must_name_its_binding_exactly_as_written(tmp_path):
    _refused(
        lambda: _read_bdd(tmp_path, _rows(node=f"./{_CASE}")),
        "coverage: cannot read pytest-bdd executions: invalid BDD tags or binding",
    )


# [utest->earnest-req-60]
def test_a_folder_names_a_case_from_the_root_and_keeps_its_parameters(tmp_path):
    rows = _rows(node="test_count.py::test_count[http://left]", source="pkg/test_count.py")
    (execution,) = _read_bdd(tmp_path, rows, "pkg")
    assert execution.node == "pkg/test_count.py::test_count[http://left]"


def _read_phase(tmp_path, **changes):
    row = {"binding": _BINDING, "node": _NODE, "when": "call", "outcome": "passed"} | changes
    report = tmp_path / "outcomes.jsonl"
    report.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return pytest_runner.read_outcomes(report, _BINDING)


# [utest->earnest-req-33]
def test_a_phase_is_read_with_or_without_the_location_of_its_case(tmp_path):
    assert _read_phase(tmp_path) == (evidence.Phase(_NODE, "call", "passed"),)
    located = _read_phase(tmp_path, location="tests/helpers.py")
    assert located == (evidence.Phase(_NODE, "call", "passed", "tests/helpers.py"),)


# [utest->earnest-req-33]
@pytest.mark.parametrize("when", ["setup", "call", "teardown"])
@pytest.mark.parametrize("outcome", ["passed", "failed", "skipped"])
def test_every_phase_and_outcome_of_pytest_is_read(tmp_path, when, outcome):
    assert _read_phase(tmp_path, when=when, outcome=outcome) == (evidence.Phase(_NODE, when, outcome),)


_PHASE_FAULTS = {
    "another attempt": ({"binding": "sha256:" + "b" * 64}, "phase belongs to another attempt"),
    "node that is no text": ({"node": 5}, "invalid pytest phase"),
    "empty node": ({"node": ""}, "invalid pytest phase"),
    "empty location": ({"location": ""}, "invalid pytest phase"),
    "location that is no text": ({"location": 5}, "invalid pytest phase"),
    "location that is null": ({"location": None}, "invalid pytest phase"),
    "unknown phase": ({"when": "run"}, "invalid pytest phase"),
    "unknown outcome": ({"outcome": "errored"}, "invalid pytest phase"),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize(("changes", "fault"), _PHASE_FAULTS.values(), ids=_PHASE_FAULTS)
def test_a_faulty_phase_is_refused_with_its_fault(tmp_path, changes, fault):
    _refused(lambda: _read_phase(tmp_path, **changes), f"coverage: cannot read pytest outcomes: {fault}")


_LINES = {"executed_lines": [1], "missing_lines": [], "contexts": {}}
_CONTEXT_FAULTS = {
    "line zero": ({"executed_lines": [0]}, "invalid statement line numbers"),
    "lines that are no list": ({"missing_lines": {}}, "invalid statement line numbers"),
    "no context map": ({"contexts": []}, "missing per-line test contexts"),
    "line that is no number": ({"contexts": {"x": []}}, "invalid per-line test contexts"),
    "contexts that are no list": ({"contexts": {"1": ""}}, "invalid per-line test contexts"),
    "context that is no text": ({"contexts": {"1": [5]}}, "invalid per-line test contexts"),
    "context of another attempt": ({"contexts": {"1": ["other"]}}, "invalid test context or mismatched attempt"),
    "case of another attempt": ({"contexts": {"1": ["other|node|run"]}}, "invalid test context or mismatched attempt"),
    "context without a case": ({"contexts": {"1": [f"{_BINDING}||run"]}}, "invalid test context or mismatched attempt"),
    "context of an unknown phase": (
        {"contexts": {"1": [f"{_BINDING}|{_NODE}|call"]}},
        "invalid test context or mismatched attempt",
    ),
}


def _read_contexts(tmp_path, changes):
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps({"files": {"slots.py": _LINES | changes}}), encoding="utf-8")
    return pytest_runner.read_contexts(report, _BINDING)


# [utest->earnest-req-33]
@pytest.mark.parametrize(("changes", "fault"), _CONTEXT_FAULTS.values(), ids=_CONTEXT_FAULTS)
def test_a_faulty_coverage_report_is_refused_with_its_fault(tmp_path, changes, fault):
    _refused(lambda: _read_contexts(tmp_path, changes), f"coverage: cannot read coverage report: {fault}")


# [utest->earnest-req-33]
def test_a_coverage_report_is_read_by_line_case_and_phase(tmp_path):
    piped = f"{_NODE}[5|2]"
    changes = {
        "executed_lines": [4, 1, 2],
        "missing_lines": [3],
        "contexts": {
            "1": [_BINDING],
            "2": [f"{_BINDING}|{piped}|setup"],
            "4": [f"{_BINDING}|{piped}|run", f"{_BINDING}|{_NODE}|teardown"],
        },
    }
    assert _read_contexts(tmp_path, changes) == {
        "slots.py": pytest_runner.FileCoverage(
            (1, 2, 3, 4),
            frozenset({1, 2, 4}),
            {"1": [""], "2": [f"{piped}|setup"], "4": [f"{piped}|run", f"{_NODE}|teardown"]},
        )
    }


# [utest->earnest-req-71]
def test_hooks_that_cannot_be_read_are_refused_as_such(tmp_path):
    report = tmp_path / "hooks.jsonl"
    _refused(
        lambda: pytest_runner._refuse_hooks(report),
        f"coverage: cannot read the project's pytest hooks: [Errno 2] No such file or directory: '{report}'",
    )


# [utest->earnest-req-33]
def test_a_line_that_is_both_run_and_missed_is_refused_with_its_file(tmp_path):
    _refused(
        lambda: _read_contexts(tmp_path, {"missing_lines": [1]}),
        "coverage: inconsistent coverage report for slots.py: same line executed and missing",
    )


_CASE_XML = '<testcase file="test_slots.py" classname="test_slots.TestSlots" name="test_full"/>'


def _junit(tmp_path, cases, count):
    report = tmp_path / "junit.xml"
    report.write_text(
        f'<testsuite tests="{count}" failures="0" errors="0" skipped="0">{cases}</testsuite>', encoding="utf-8"
    )
    return report


def _passes(location=None):
    return tuple(
        evidence.Phase("test_slots.py::TestSlots::test_full", when, "passed", location)
        for when in ("setup", "call", "teardown")
    )


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("cases", "count"),
    [
        pytest.param("", 0, id="no-case"),
        pytest.param(_CASE_XML.replace(' file="test_slots.py"', ""), 1, id="case-without-a-file"),
        pytest.param(_CASE_XML, 2, id="wrong-total"),
    ],
)
def test_an_incomplete_junit_report_is_refused_as_such(tmp_path, cases, count):
    report = _junit(tmp_path, cases, count)
    _refused(
        lambda: pytest_runner._collected_files(report, _passes()),
        "coverage: cannot read collected test paths: incomplete or inconsistent JUnit summary",
    )


# [utest->earnest-req-33]
def test_a_junit_report_of_other_cases_is_refused_as_such(tmp_path):
    report = _junit(tmp_path, _CASE_XML.replace("test_full", "test_empty"), 1)
    _refused(
        lambda: pytest_runner._collected_files(report, _passes()),
        "coverage: JUnit test cases do not match the current pytest outcomes",
    )


# [utest->earnest-req-33]
def test_a_case_without_a_location_counts_as_part_of_the_file_of_its_node(tmp_path):
    report = _junit(tmp_path, _CASE_XML, 1)
    assert pytest_runner._collected_files(report, _passes()) == {"test_slots.py"}


# [utest->earnest-req-33]
def test_phases_of_one_case_from_two_files_are_refused_as_such(tmp_path):
    report = _junit(tmp_path, _CASE_XML, 1)
    phases = (*_passes()[:2], _passes("test_other.py")[2])
    _refused(
        lambda: pytest_runner._collected_files(report, phases),
        "coverage: inconsistent pytest source locations for the same case",
    )
