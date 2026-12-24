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


def _phase(node, when, outcome, binding=_CURRENT, **fields):
    return json.dumps({"binding": binding, "node": node, "when": when, "outcome": outcome, **fields}) + "\n"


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


def test_the_coverage_report_does_not_repeat_the_contexts_for_each_function_and_class(tmp_path, monkeypatch):
    (tmp_path / "slots.py").write_text("class Slots:\n    def free(self):\n        return 1\n", encoding="utf-8")
    (tmp_path / "test_slots.py").write_text(
        "from slots import Slots\n\n\ndef test_free():\n    assert Slots().free() == 1\n", encoding="utf-8"
    )
    reports, read = [], pytest_runner.read_contexts

    def keep(path, binding):
        reports.append(json.loads(path.read_text(encoding="utf-8"))["files"]["slots.py"])
        return read(path, binding)

    monkeypatch.setattr(pytest_runner, "read_contexts", keep)
    found = pytest_runner.run(tmp_path, [], _CURRENT)
    (report,) = reports
    assert not {"functions", "classes"} & report.keys()
    assert found.files["slots.py"].contexts["3"] == ["test_slots.py::test_free|run"]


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


def _run_root_test(tmp_path, monkeypatch, junit, status=0, *, call="passed", call_file="test_slots.py"):
    """Supply one bound case whose only measured line is in the test itself."""
    (tmp_path / "test_slots.py").write_text("def test_full():\n    assert 1 + 1 == 2\n", encoding="utf-8")

    def process(command, root, env, *over):
        if command[1:3] == ["-m", "pytest"]:
            assert "junit_family=xunit1" in command
            report = next(arg.partition("=")[2] for arg in command if arg.startswith("--junitxml="))
            Path(report).write_text(junit, encoding="utf-8")
            phases = (
                _phase(_ROOT_NODE, "setup", "passed", location="test_slots.py")
                + _phase(_ROOT_NODE, "call", call, location=call_file)
                + _phase(_ROOT_NODE, "teardown", "passed", location="test_slots.py")
            )
            Path(env["PYTEST_EARNEST_OUTCOMES"]).write_text(phases, encoding="utf-8")
            row = {"binding": _CURRENT, "node": _ROOT_NODE, "names": ["test_full"], "places": [], "inherited": False}
            Path(env["PYTEST_EARNEST_COLLECTED"]).write_text(json.dumps(row | {"feature": None}), encoding="utf-8")
            return CompletedProcess(command, status, b"", b"")
        assert command[2:4] == [pytest_runner._REPORT, "json"]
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
        pytest.param(_PASS.replace('tests="1"', 'tests="2"'), id="wrong-total"),
        pytest.param(_PASS.replace('skipped="0"', 'skipped="1"'), id="wrong-skips"),
        pytest.param(_PASS.replace('name="test_full"', 'name="test_empty"'), id="wrong-case-in-file"),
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
def test_one_node_cannot_change_source_files_between_phases(tmp_path, monkeypatch):
    with pytest.raises(evidence.EvidenceError, match="inconsistent pytest source locations"):
        _run_root_test(tmp_path, monkeypatch, _PASS, call_file="test_other.py")


# [utest->earnest-req-33]
def test_success_exit_cannot_hide_a_matching_failed_call_and_report(tmp_path, monkeypatch):
    failed = _PASS.replace('failures="0"', 'failures="1"').replace("/>", "><failure/></testcase>")
    with pytest.raises(evidence.EvidenceError, match="pytest exited 0"):
        _run_root_test(tmp_path, monkeypatch, failed, call="failed")


# [utest->earnest-req-33]
def test_split_junit_call_and_teardown_failures_keep_both_phases_for_one_node(tmp_path):
    (tmp_path / "test_slots.py").write_text(
        "import pytest\n"
        "@pytest.fixture\n"
        "def slots():\n"
        "    yield 5\n"
        "    pytest.fail('cleanup failed')\n"
        "def test_full(slots):\n"
        "    assert slots == 0\n"
    )
    result = pytest_runner.run(tmp_path, [], _CURRENT)
    assert result.failing == (_ROOT_NODE,)
    assert [(p.node, p.when) for p in result.phases if p.outcome == "failed"] == [
        (_ROOT_NODE, "call"),
        (_ROOT_NODE, "teardown"),
    ]


# [utest->earnest-req-33]
def test_a_root_test_cannot_count_its_own_lines_as_production(tmp_path, monkeypatch):
    result = _run_root_test(tmp_path, monkeypatch, _PASS)
    assert result.tests == {"test_slots.py"}
    regions, hits = coverage._read_regions(tmp_path, result, {_ROOT_NODE: {Id("slots", "req", 1)}})
    assert regions == []
    assert hits == {_ROOT_NODE: frozenset()}


# [utest->earnest-req-33]
def test_project_junit_prefix_preserves_the_original_case(tmp_path):
    (tmp_path / "test_slots.py").write_text("def test_full():\n    assert 5 == 5\n")
    result = pytest_runner.run(tmp_path, ["--junit-prefix=ci"], _CURRENT)
    assert result.tests == {"test_slots.py"}
    assert [(phase.node, phase.outcome) for phase in result.phases if phase.when == "call"] == [(_ROOT_NODE, "passed")]


# [utest->earnest-req-33]
def test_optional_teardown_skip_keeps_both_the_pass_and_the_skip(tmp_path):
    (tmp_path / "test_slots.py").write_text(
        "import pytest\n"
        "@pytest.fixture\n"
        "def optional():\n"
        "    yield\n"
        "    pytest.skip('optional cleanup')\n"
        "def test_extra(optional):\n"
        "    assert 1 + 1 == 2\n"
        "def test_full():\n"
        "    assert 5 == 5\n"
    )
    result = pytest_runner.run(tmp_path, [], _CURRENT)
    assert not result.failing
    assert [(phase.when, phase.outcome) for phase in result.phases if phase.node == "test_slots.py::test_extra"] == [
        ("setup", "passed"),
        ("call", "passed"),
        ("teardown", "skipped"),
    ]
    assert [phase.outcome for phase in result.phases if phase.node == _ROOT_NODE] == ["passed"] * 3


# [utest->earnest-req-33]
def test_generated_bdd_case_excludes_its_wrapper_and_step_file(tmp_path):
    (tmp_path / "slots.feature").write_text("Feature: Slots\n  Scenario: Full\n    Then the slots are full\n")
    (tmp_path / "test_slots.py").write_text(
        "from pytest_bdd import scenarios, then\n"
        "scenarios('slots.feature')\n"
        "@then('the slots are full')\n"
        "def full():\n"
        "    assert 2 + 3 == 5\n"
    )
    result = pytest_runner.run(tmp_path, [], _CURRENT)
    assert not result.failing
    assert [phase.outcome for phase in result.phases if phase.node == _ROOT_NODE] == ["passed"] * 3
    assert "test_slots.py" in result.tests
    assert any(path.endswith("pytest_bdd/scenario.py") for path in result.tests)
    regions, hits = coverage._read_regions(tmp_path, result, {_ROOT_NODE: {Id("slots", "req", 1)}})
    assert regions == []
    assert hits == {_ROOT_NODE: frozenset()}
