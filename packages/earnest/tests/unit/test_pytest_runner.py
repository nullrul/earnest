"""Decode pytest phase reports and coverage.py contexts for a single measurement attempt."""

import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from earnest import coverage, evidence, pytest_runner
from earnest.index import Id


_CURRENT = "sha256:" + "a" * 64
_EARLIER = "sha256:" + "b" * 64
_NODE = "tests/test_slots.py::test_full"
_WITH_PIPE = "tests/test_slots.py::test_remaining[5|2]"
_ROOT_NODE = "test_slots.py::test_full"
_PASS = (
    '<testsuites><testsuite tests="1" failures="0" errors="0" skipped="0">'
    '<testcase file="test_slots.py" classname="test_slots" name="test_full"/>'
    "</testsuite></testsuites>"
)


def _phase(node, when, outcome, binding=_CURRENT):
    return json.dumps({"binding": binding, "node": node, "when": when, "outcome": outcome}) + "\n"


def test_outcomes_keep_full_node_ids_and_individual_phase_results(tmp_path):
    report = tmp_path / "outcomes.jsonl"
    report.write_text(
        _phase(_WITH_PIPE, "setup", "passed")
        + _phase(_WITH_PIPE, "call", "passed")
        + _phase(_WITH_PIPE, "teardown", "failed")
        + _phase(_NODE, "setup", "skipped")
        + _phase(_NODE, "teardown", "passed"),
        encoding="utf-8",
    )

    assert pytest_runner.read_outcomes(report, _CURRENT) == (
        evidence.Phase(_WITH_PIPE, "setup", "passed"),
        evidence.Phase(_WITH_PIPE, "call", "passed"),
        evidence.Phase(_WITH_PIPE, "teardown", "failed"),
        evidence.Phase(_NODE, "setup", "skipped"),
        evidence.Phase(_NODE, "teardown", "passed"),
    )


# [utest->earnest-req-33]
def test_a_passing_call_from_an_earlier_attempt_cannot_complete_the_same_case(tmp_path):
    report = tmp_path / "outcomes.jsonl"
    report.write_text(
        _phase(_NODE, "setup", "passed")
        + _phase(_NODE, "call", "passed", _EARLIER)
        + _phase(_NODE, "teardown", "passed"),
        encoding="utf-8",
    )

    with pytest.raises(evidence.EvidenceError):
        pytest_runner.read_outcomes(report, _CURRENT)


@pytest.mark.parametrize("bad_line", ['{"binding":', "{}", _phase(_NODE, "call", None), _phase(_NODE, "run", "passed")])
def test_invalid_phase_records_cannot_be_ignored_after_a_valid_one(tmp_path, bad_line):
    report = tmp_path / "outcomes.jsonl"
    report.write_text(_phase(_NODE, "setup", "passed") + bad_line, encoding="utf-8")
    with pytest.raises(evidence.EvidenceError):
        pytest_runner.read_outcomes(report, _CURRENT)


def test_contexts_keep_pytest_cov_phase_names_and_the_whole_node_between_delimiters(tmp_path):
    report = tmp_path / "coverage.json"
    lines = {
        "executed_lines": [1, 2, 4, 5],
        "missing_lines": [3],
        "contexts": {
            "1": [_CURRENT],
            "2": [f"{_CURRENT}|{_WITH_PIPE}|setup"],
            "4": [f"{_CURRENT}|{_WITH_PIPE}|run", f"{_CURRENT}|{_NODE}|run"],
            "5": [f"{_CURRENT}|{_WITH_PIPE}|teardown"],
        },
    }
    report.write_text(json.dumps({"files": {"slots.py": lines}}), encoding="utf-8")

    measured = pytest_runner.read_contexts(report, _CURRENT)["slots.py"]
    assert measured.statements == (1, 2, 3, 4, 5)
    assert measured.contexts == {
        "1": [""],
        "2": [f"{_WITH_PIPE}|setup"],
        "4": [f"{_WITH_PIPE}|run", f"{_NODE}|run"],
        "5": [f"{_WITH_PIPE}|teardown"],
    }


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "invalid",
    [
        f"{_EARLIER}|{_NODE}|run",
        f"{_NODE}|run",
        f"{_CURRENT}||run",
        f"{_CURRENT}|{_NODE}|call",
        _EARLIER,
    ],
)
def test_a_current_context_does_not_excuse_an_invalid_one_on_the_same_line(tmp_path, invalid):
    report = tmp_path / "coverage.json"
    lines = {"executed_lines": [1], "missing_lines": [], "contexts": {"1": [f"{_CURRENT}|{_NODE}|run", invalid]}}
    report.write_text(json.dumps({"files": {"slots.py": lines}}), encoding="utf-8")
    with pytest.raises(evidence.EvidenceError):
        pytest_runner.read_contexts(report, _CURRENT)


def _run_root_test(tmp_path, monkeypatch, junit, status=0):
    """Supply one bound pass whose only measured line is in the test itself."""
    (tmp_path / "test_slots.py").write_text("def test_full():\n    assert 1 + 1 == 2\n", encoding="utf-8")

    def process(command, root, env):
        if command[1:3] == ["-m", "pytest"]:
            assert "junit_family=xunit1" in command
            report = next(arg.partition("=")[2] for arg in command if arg.startswith("--junitxml="))
            Path(report).write_text(junit, encoding="utf-8")
            phases = "".join(_phase(_ROOT_NODE, when, "passed") for when in ("setup", "call", "teardown"))
            Path(env["PYTEST_EARNEST_OUTCOMES"]).write_text(phases, encoding="utf-8")
            return CompletedProcess(command, status, b"", b"")
        assert command[1:4] == ["-m", "coverage", "json"]
        lines = {"executed_lines": [2], "missing_lines": [], "contexts": {"2": [f"{_CURRENT}|{_ROOT_NODE}|run"]}}
        output = Path(command[command.index("-o") + 1])
        output.write_text(json.dumps({"files": {"test_slots.py": lines}}), encoding="utf-8")
        return CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(evidence, "_process", process)
    return pytest_runner.run(tmp_path, [], _CURRENT)


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "junit",
    [
        pytest.param("<testsuites><testsuite/></testsuites>", id="empty-suite"),
        pytest.param(_PASS.replace(' file="test_slots.py"', ""), id="missing-file"),
        pytest.param(_PASS.replace('file="test_slots.py"', 'file="test_other.py"'), id="unrelated-file"),
        pytest.param('<?xml version="1.0" encoding="invalid-encoding"?>' + _PASS, id="unknown-encoding"),
    ],
)
def test_a_bound_pass_requires_a_readable_junit_report_naming_its_file(tmp_path, monkeypatch, junit):
    with pytest.raises(evidence.EvidenceError):
        _run_root_test(tmp_path, monkeypatch, junit)


# [utest->earnest-req-33]
def test_pytest_failure_exit_with_only_passes_is_not_valid_evidence(tmp_path, monkeypatch):
    with pytest.raises(evidence.EvidenceError):
        _run_root_test(tmp_path, monkeypatch, _PASS, status=pytest.ExitCode.TESTS_FAILED)


# [utest->earnest-req-33]
def test_a_root_test_cannot_count_its_own_lines_as_production(tmp_path, monkeypatch):
    result = _run_root_test(tmp_path, monkeypatch, _PASS)
    assert result.tests == {"test_slots.py"}
    regions, hits = coverage._read_regions(tmp_path, result, {_ROOT_NODE: {Id("slots", "req", 1)}})
    assert regions == []
    assert hits == {_ROOT_NODE: frozenset()}
