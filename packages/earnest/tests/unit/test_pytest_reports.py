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


def _case(**changes):
    """Return the row of one scenario whose steps all passed, as the observer writes it."""
    return {
        "node": _CASE,
        "source": _SOURCE,
        "callbacks": [],
        "path": _FEATURE,
        "line": 1,
        "title": "Read left",
        "tags": ["shop-scn-1"],
        "expected": [_FIRST, _SECOND],
        "helpers": [[_STEPS], [_STEPS]],
        "passed": [_FIRST, _SECOND],
    } | changes


def _read_bdd(tmp_path, rows, *folder):
    report = tmp_path / "bdd.jsonl"
    report.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return pytest_runner.read_bdd(report, *folder)


# [utest->earnest-req-33]
def test_a_complete_case_is_read_with_its_rendered_identity_steps_and_sources(tmp_path):
    assert _read_bdd(tmp_path, [_case()]) == (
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
    executions = _read_bdd(tmp_path, [_case(), _case(node=other)])
    assert [(execution.node, execution.complete) for execution in executions] == [(_CASE, True), (other, True)]


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"helpers": [[_STEPS]], "passed": [_FIRST]}, id="a-step-short"),
        pytest.param({"helpers": []}, id="never-attempted"),
        pytest.param({"passed": [_SECOND, _FIRST]}, id="out-of-order"),
        pytest.param({"helpers": [], "passed": []}, id="nothing-ran"),
        pytest.param({"expected": [], "helpers": [], "passed": []}, id="no-steps-declared"),
        pytest.param({"passed": [_FIRST]}, id="attempted-and-not-passed"),
        pytest.param({"helpers": [[_STEPS], [_STEPS], [_STEPS]]}, id="one-attempt-too-many"),
    ],
)
def test_a_case_is_complete_only_when_each_step_was_attempted_and_passed_in_order(tmp_path, changes):
    (execution,) = _read_bdd(tmp_path, [_case(**changes)])
    assert execution.complete is False


_UNKNOWN = f"missing or external source of {_CASE}"
_BDD_FAULTS = {
    "no feature file": ([_case(path=None)], _UNKNOWN),
    "no binding file": ([_case(source=None)], _UNKNOWN),
    "no callback sources": ([_case(callbacks=None)], _UNKNOWN),
    "step of an unknown source": ([_case(helpers=[[_STEPS], None])], _UNKNOWN),
    "step without a source": ([_case(helpers=[[_STEPS], []])], _UNKNOWN),
    "node of another file": (
        [_case(node="tests/other.py::test_count")],
        f"tests/other.py::test_count is not bound in {_SOURCE}",
    ),
    "a case twice": ([_case(), _case()], "repeated execution of one case"),
    "node that is not text": ([_case(node=1)], "'int' object has no attribute 'startswith'"),
    "row without its steps": ([{"node": _CASE}], "'path'"),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize(("rows", "fault"), _BDD_FAULTS.values(), ids=_BDD_FAULTS)
def test_a_faulty_bdd_report_is_refused_with_its_fault(tmp_path, rows, fault):
    _refused(lambda: _read_bdd(tmp_path, rows), f"coverage: cannot read pytest-bdd executions: {fault}")


# [utest->earnest-req-33]
def test_in_the_root_folder_a_case_must_name_its_binding_exactly_as_written(tmp_path):
    _refused(
        lambda: _read_bdd(tmp_path, [_case(node=f"./{_CASE}")]),
        f"coverage: cannot read pytest-bdd executions: ./{_CASE} is not bound in {_SOURCE}",
    )


# [utest->earnest-req-60]
def test_a_folder_names_a_case_from_the_root_and_keeps_its_parameters(tmp_path):
    row = _case(node="test_count.py::test_count[http://left]", source="pkg/test_count.py")
    (execution,) = _read_bdd(tmp_path, [row], "pkg")
    assert execution.node == "pkg/test_count.py::test_count[http://left]"


def _read_phase(tmp_path, when="call", outcome="passed"):
    report = tmp_path / "outcomes.jsonl"
    report.write_text(json.dumps([_NODE, when, outcome, "tests/helpers.py"]) + "\n", encoding="utf-8")
    return pytest_runner.read_outcomes(report)


# [utest->earnest-req-33]
@pytest.mark.parametrize("when", ["setup", "call", "teardown"])
@pytest.mark.parametrize("outcome", ["passed", "failed", "skipped"])
def test_every_phase_and_outcome_of_pytest_is_read(tmp_path, when, outcome):
    assert _read_phase(tmp_path, when, outcome) == (evidence.Phase(_NODE, when, outcome, "tests/helpers.py"),)


# [utest->earnest-req-33]
@pytest.mark.parametrize(("when", "outcome"), [("run", "passed"), ("call", "errored"), ("call", "rerun")])
def test_a_phase_or_outcome_that_is_no_single_result_is_refused(tmp_path, when, outcome):
    _refused(
        lambda: _read_phase(tmp_path, when, outcome), "coverage: cannot read pytest outcomes: invalid pytest phase"
    )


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


# [utest->earnest-req-71]
def test_a_hook_row_without_its_hook_is_refused(tmp_path):
    report = tmp_path / "hooks.jsonl"
    report.write_text('["a"]\n', encoding="utf-8")
    with pytest.raises(evidence.EvidenceError, match="cannot read the project's pytest hooks"):
        pytest_runner._refuse_hooks(report)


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
