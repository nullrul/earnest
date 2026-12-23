"""Exercise pytest-bdd's public callback contract with a private stream per disposable project."""

from dataclasses import dataclass
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest

from earnest import evidence, pytest_observer, pytest_runner
from tests.sarif import write


CURRENT = "sha256:" + "a" * 64
EARLIER = "sha256:" + "b" * 64
FEATURE = "tests/count.feature"
BINDING = "tests/test_count.py"
STEPS = "tests/count_steps.py"
NODE = f"{BINDING}::test_count[left-1]"
BACKGROUND, READING = "a counter", "left returns 1"


@dataclass
class Callbacks:
    report: Path
    request: SimpleNamespace
    feature: SimpleNamespace
    scenario: SimpleNamespace
    functions: list

    def begin(self):
        pytest_observer.pytest_bdd_before_scenario(self.request, self.feature, self.scenario)

    def success(self, index, *, attempted=True):
        if attempted:
            pytest_observer.pytest_bdd_before_step(
                self.request, self.feature, self.scenario, self.scenario.steps[index], self.functions[index]
            )
        pytest_observer.pytest_bdd_after_step(
            self.request, self.feature, self.scenario, self.scenario.steps[index], self.functions[index]
        )

    def finish(self):
        pytest_observer.pytest_bdd_after_scenario(self.request, self.feature, self.scenario)

    def execute(self, order=(0, 1)):
        self.begin()
        for index in order:
            self.success(index)
        self.finish()

    def read(self):
        return pytest_runner.read_bdd(self.report, CURRENT)


@pytest.fixture
def callbacks(tmp_path, monkeypatch):
    root = tmp_path / "counter"
    write(
        root,
        FEATURE,
        """@shop-scn-99
Feature: Counters
  Background:
    Given a counter

  @shop-scn-1
  Scenario Outline: Read <side>
    Then <side> returns <count>
    Examples:
      | side | count |
      | left | 1     |
""",
    )
    write(
        root,
        BINDING,
        "from pytest_bdd import scenario\n\n@scenario('count.feature', 'Read <side>')\ndef test_count():\n    pass\n",
    )
    write(
        root,
        STEPS,
        "def counter():\n    return 1\n\ndef reading(side, count):\n    assert side == 'left' and count == 1\n",
    )
    # Use functions backed by a real project file, separate from the scenario binding.
    module = spec_from_file_location("count_steps", root / STEPS)
    assert module is not None
    assert module.loader is not None
    functions = module_from_spec(module)
    module.loader.exec_module(functions)
    report = tmp_path / "bdd.jsonl"
    report.touch()
    monkeypatch.chdir(root)
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BINDING", CURRENT)
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BDD", str(report))
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_ROOT", str(root))
    request = SimpleNamespace(node=SimpleNamespace(nodeid=NODE, path=root / BINDING), function=functions.counter)
    feature = SimpleNamespace(filename=str(root / FEATURE), tags={"shop-scn-99"})
    scenario = SimpleNamespace(
        feature=feature,
        line_number=7,
        name="Read left",
        tags={"shop-scn-1"},
        steps=[SimpleNamespace(name=BACKGROUND, line_number=4), SimpleNamespace(name=READING, line_number=8)],
    )
    return Callbacks(report, request, feature, scenario, [functions.counter, functions.reading])


def test_callbacks_retain_one_rendered_row_its_background_and_both_source_files(callbacks):
    callbacks.execute()
    (execution,) = callbacks.read()
    assert execution.complete is True
    assert (execution.node, execution.path, execution.line) == (NODE, FEATURE, 7)
    assert execution.tags == ("shop-scn-1",)
    assert execution.title == "Read left"
    assert execution.steps == (BACKGROUND, READING)
    assert sorted(execution.paths) == sorted([BINDING, STEPS])


def test_no_callbacks_give_no_bdd_credit_even_with_an_otherwise_valid_runner_result(callbacks):
    assert callbacks.read() == ()
    assert pytest_runner.RunnerResult((), {}, (), set()).bdd == ()


@pytest.mark.parametrize("order", [(), (0,), (1,), (1, 0), (0, 1, 1)])
def test_only_the_full_ordered_sequence_of_successful_steps_can_complete_a_case(callbacks, order):
    callbacks.execute(order)
    (execution,) = callbacks.read()
    assert execution.complete is False


def test_a_report_missing_all_attempts_cannot_supply_a_complete_execution(callbacks):
    callbacks.begin()
    callbacks.success(0, attempted=False)
    callbacks.success(1, attempted=False)
    callbacks.finish()
    (execution,) = callbacks.read()
    assert execution.complete is False


def test_a_step_that_skips_can_identify_its_source_without_supplying_a_success(callbacks):
    callbacks.begin()
    pytest_observer.pytest_bdd_before_step(
        callbacks.request, callbacks.feature, callbacks.scenario, callbacks.scenario.steps[0], callbacks.functions[0]
    )
    callbacks.finish()
    (execution,) = callbacks.read()
    assert execution.complete is False
    assert sorted(execution.paths) == sorted([BINDING, STEPS])


def test_a_case_without_any_declared_steps_cannot_pass_vacuously(callbacks):
    callbacks.scenario.steps = []
    callbacks.execute(())
    (execution,) = callbacks.read()
    assert execution.complete is False


@pytest.mark.parametrize("without", ["start", "end"])
def test_missing_lifecycle_events_are_an_inconsistent_attempt(callbacks, without):
    if without != "start":
        callbacks.begin()
    callbacks.success(0)
    callbacks.success(1)
    if without != "end":
        callbacks.finish()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


def test_a_second_complete_execution_of_the_same_full_node_is_ambiguous(callbacks):
    callbacks.execute()
    callbacks.execute()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


@pytest.mark.parametrize("field", ["node", "title", "line", "tags"])
def test_a_different_identity_cannot_finish_a_started_case(callbacks, field):
    callbacks.begin()
    callbacks.success(0)
    callbacks.success(1)
    if field == "node":
        callbacks.request.node.nodeid = f"{BINDING}::test_count[right-2]"
    elif field == "title":
        callbacks.scenario.name = "Read right"
    elif field == "line":
        callbacks.scenario.line_number = 17
    else:
        callbacks.scenario.tags = {"shop-scn-2"}
    callbacks.finish()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


@pytest.mark.parametrize("origin", ["feature", "binding", "step", "unknown"])
def test_missing_or_external_sources_cannot_be_credited_to_a_project(callbacks, origin):
    if origin == "feature":
        outside = callbacks.report.parent / "other.feature"
        outside.write_text("Feature: Another project\n", encoding="utf-8")
        callbacks.feature.filename = str(outside)
    elif origin == "binding":
        callbacks.request.node.path = Path(__file__)
    else:
        callbacks.functions[1] = write if origin == "step" else len
    callbacks.execute()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


@pytest.mark.parametrize("origin", ["missing", "none", "external"])
def test_a_project_node_needs_a_project_binding_callback(callbacks, origin):
    if origin == "missing":
        del callbacks.request.function
    else:
        callbacks.request.function = None if origin == "none" else write
    callbacks.execute()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


def test_a_cycle_in_a_step_decorator_cannot_supply_a_source(callbacks):
    step = callbacks.functions[1]
    step.__wrapped__ = step
    callbacks.execute()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


def test_a_boolean_is_not_a_valid_heading_line(callbacks):
    callbacks.scenario.line_number = True
    callbacks.execute()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


def test_one_successful_step_from_another_attempt_cannot_complete_the_current_row(callbacks, monkeypatch):
    callbacks.begin()
    callbacks.success(0)
    with monkeypatch.context() as earlier:
        earlier.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BINDING", EARLIER)
        callbacks.success(1)
    callbacks.finish()
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        callbacks.read()


@pytest.mark.parametrize("bad", ["{", "null", "[]", "{}"])
def test_a_malformed_event_after_a_valid_case_invalidates_the_stream(callbacks, bad):
    callbacks.execute()
    invalid = callbacks.report.with_name("invalid.jsonl")
    invalid.write_text(callbacks.report.read_text(encoding="utf-8") + bad + "\n", encoding="utf-8")
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        pytest_runner.read_bdd(invalid, CURRENT)


def test_an_unavailable_callback_stream_cannot_masquerade_as_a_run_without_bdd(tmp_path):
    with pytest.raises(evidence.EvidenceError, match=r"(?i)bdd"):
        pytest_runner.read_bdd(tmp_path / "missing.jsonl", CURRENT)
