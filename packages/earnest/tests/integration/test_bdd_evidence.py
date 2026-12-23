"""Join real pytest-bdd executions to individual obligations, measured lines and mutation campaigns."""

import configparser
import json
from shutil import copytree, ignore_patterns
from unittest.mock import patch

import pytest

from earnest import adapters, coverage, evidence, judge, specs, structural
from earnest.index import Id, build_index
from tests.bdd_support import pair
from tests.conftest import commit_all
from tests.judge_support import answer
from tests.open_changes_support import invoke
from tests.sarif import located, record, write
from tests.spec_text import SPEC, spec


OWNER, SCENARIO = Id("shop", "req", 1), Id("shop", "scn", 1)
FEATURE = "tests/reading.feature"
BINDING = "tests/test_reading.py"
STEPS = "src/reading_steps.py"
CODE = "src/meter.py"
UNIT = "tests/test_total.py::test_total"
UNRELATED = "tests/test_status.py::test_status"
EAST = f"{BINDING}::test_reading[east]"
WEST = f"{BINDING}::test_reading[west]"
PASSED = [("setup", "passed"), ("call", "passed"), ("teardown", "passed")]

REQUIREMENT = """### Requirement: Read the meters

`shop-req-1`

The meters SHALL read 2 in the east and 5 in the west, with a total of 7.

#### Scenario: Read a meter

`shop-scn-1`

- **WHEN** a member reads a meter
- **THEN** the reading is 2 in the east and 5 in the west
"""
OUTLINE = """Feature: Meters

  @shop-scn-1
  Scenario Outline: Read a meter
    Then the <side> reading is correct

    Examples:
      | side |
      | east |
      | west |
"""
SOURCE = """def read(side):
    if side == "east":
        return 2
    return 5

def total():
    return 7

def status():
    return read("west") > 0
"""
IMPORTED = """import pytest
from meter import read

def verify(side):
    assert read(side) == {"east": 2, "west": 5}[side]
"""
BOUND = """from pytest_bdd import parsers, scenario, then
from reading_steps import verify

then(parsers.parse("the {side} reading is correct"))(verify)

@scenario("reading.feature", "Read a meter")
def test_reading():
    pass
"""


def _phases(measured, node):
    return [(p.when, p.outcome) for p in measured.phases if p.node == node]


def _meters(root, *, feature=OUTLINE, binding=BOUND, steps=IMPORTED):
    write(root, "pytest.ini", "[pytest]\npythonpath = src\nmarkers =\n    shop-scn-1: meter reading\n")
    write(root, SPEC, spec(REQUIREMENT))
    write(root, FEATURE, feature)
    write(root, BINDING, binding)
    write(root, STEPS, steps)
    write(root, CODE, SOURCE)
    write(
        root,
        "tests/test_total.py",
        "from meter import total\n# [utest->shop-req-1]\ndef test_total():\n    assert total() == 7\n",
    )
    # This passing test reaches the west branch even if its BDD example is absent.
    write(root, "tests/test_status.py", "from meter import status\n\ndef test_status():\n    assert status()\n")


def _measure(root, **options):
    _meters(root, **options)
    index = build_index(specs.read(root), adapters.scan(root))
    version = evidence.input_version(root)
    required = evidence.required_cases(root, index)
    measured = coverage.discover(root, index, required, version=version)
    validation = evidence.validate(root, version, required, measured)
    assert _phases(measured, UNIT) == _phases(measured, UNRELATED) == PASSED
    assert measured.hits[UNIT] == {(CODE, 7)}
    return required, measured, validation


def _blocked_at(validation, *lines):
    assert validation.blocked
    assert sorted((f.path, f.line, f.level) for f in validation.findings) == [
        (FEATURE, line, "error") for line in lines
    ]
    assert all(str(SCENARIO) in f.message for f in validation.findings)


def test_each_outline_row_owns_its_node_branch_and_imported_step_source(tmp_path):
    required, measured, validation = _measure(tmp_path)
    assert not validation.blocked
    assert not validation.findings
    assert not validation.empty
    assert [(r.item.id, r.pair.scenario.id, r.example.line) for r in required if r.kind == "bdd"] == [
        (OWNER, SCENARIO, 9),
        (OWNER, SCENARIO, 10),
    ]
    assert _phases(measured, EAST) == _phases(measured, WEST) == PASSED
    assert measured.hits[EAST] == {(CODE, 2), (CODE, 3)}
    assert measured.hits[WEST] == {(CODE, 2), (CODE, 4)}
    nodes = measured.index.bdd_nodes
    assert sorted((n.owner, n.scenario, n.example, n.node) for n in nodes) == [
        (OWNER, SCENARIO, 9, EAST),
        (OWNER, SCENARIO, 10, WEST),
    ]
    for node in nodes:
        assert sorted(node.paths) == [STEPS, BINDING]
    lines = {
        line
        for region in measured.index.regions
        if region.target == OWNER and region.path == CODE
        for line in range(region.first, region.last + 1)
    }
    assert lines & {2, 3, 4, 7, 10} == {2, 3, 4, 7}
    assert all(region.path != STEPS for region in measured.index.regions)


def test_automatic_scenarios_bind_each_row_to_project_sources_only(tmp_path):
    steps = """from pytest_bdd import parsers, scenarios, then
from reading_steps import verify

then(parsers.parse("the {side} reading is correct"))(verify)
"""
    _, measured, validation = _measure(tmp_path, binding=steps + '\nscenarios("reading.feature")\n')
    assert not validation.blocked
    east = f"{BINDING}::test_read_a_meter[east]"
    west = f"{BINDING}::test_read_a_meter[west]"
    assert _phases(measured, east) == _phases(measured, west) == PASSED
    assert measured.hits[east] == {(CODE, 2), (CODE, 3)}
    assert measured.hits[west] == {(CODE, 2), (CODE, 4)}
    owner = measured.index.defined[OWNER.key]
    key = evidence._KeyInputs(tmp_path, measured.index, "mutmut 3.8.0").key(owner)
    assert [(row["example"], row["node"], row["feature"], row["paths"]) for row in key["bdd"]] == [
        (9, east, FEATURE, [STEPS, BINDING]),
        (10, west, FEATURE, [STEPS, BINDING]),
    ]

    # Removing only the project registration invalidates both saved rows.
    write(tmp_path, BINDING, steps)
    changed = evidence._KeyInputs(tmp_path, measured.index, "mutmut 3.8.0").key(owner)
    assert all(a["digest"] != b["digest"] for a, b in zip(key["bdd"], changed["bdd"], strict=True))


def _check_helper_sources(root, helper, *, uses_meter, steps=IMPORTED, binding=BOUND):
    if not uses_meter:
        steps = steps.replace('assert read(side) == {"east": 2, "west": 5}[side]', 'assert side in {"east", "west"}')
    _, measured, validation = _measure(root, steps=steps, binding=binding)
    assert _phases(measured, EAST) == _phases(measured, WEST) == PASSED
    if uses_meter:
        assert not validation.blocked
        assert measured.hits[EAST] == {(CODE, 2), (CODE, 3)}
        assert measured.hits[WEST] == {(CODE, 2), (CODE, 4)}
        key = evidence._KeyInputs(root, measured.index, "mutmut 3.8.0").key(measured.index.defined[OWNER.key])
        assert [(row["node"], row["feature"], row["paths"]) for row in key["bdd"]] == [
            (node, FEATURE, sorted([BINDING, helper, STEPS])) for node in (EAST, WEST)
        ]
    else:
        assert validation.blocked
        assert measured.hits[EAST] == measured.hits[WEST] == frozenset()
        assert all(any(node in gap for gap in validation.empty[OWNER]) for node in (EAST, WEST))
    assert all(region.path not in {BINDING, helper, STEPS} for region in measured.index.regions)


@pytest.mark.parametrize(
    "decorator",
    [
        """import logging
from functools import wraps

def logged(function):
    @wraps(function)
    def report(*args, **kwargs):
        logging.info("Checking the meter")
        return function(*args, **kwargs)
    return report
""",
        """import logging

def logged(function):
    def report(side):
        logging.info("Checking the meter")
        return function(side)
    return report
""",
    ],
    ids=["wraps", "plain-closure"],
)
@pytest.mark.parametrize("uses_meter", [True, False], ids=["reads-meter", "helper-only"])
def test_decorated_steps_keep_both_sources_without_earning_production_hits(tmp_path, decorator, *, uses_meter):
    wrapper = "src/step_log.py"
    write(tmp_path, wrapper, decorator)
    steps = IMPORTED.replace("def verify", "from step_log import logged\n\n@logged\ndef verify")
    _check_helper_sources(tmp_path, wrapper, steps=steps, uses_meter=uses_meter)


@pytest.mark.parametrize("uses_meter", [True, False], ids=["reads-meter", "helper-only"])
def test_imported_scenario_callback_is_evidence_without_earning_production_hits(tmp_path, *, uses_meter):
    callback = "src/reading_check.py"
    write(tmp_path, callback, "def check_reading():\n    expected = 7\n    assert expected == 7\n")
    binding = BOUND.partition("@scenario(")[0] + (
        "from reading_check import check_reading\n\n"
        'test_reading = scenario("reading.feature", "Read a meter")(check_reading)\n'
    )
    _check_helper_sources(tmp_path, callback, binding=binding, uses_meter=uses_meter)


@pytest.mark.parametrize(
    "binding",
    [
        "",
        """import pytest
from meter import read

@pytest.mark.parametrize("side", ["east", "west"])
def test_reading(side):
    assert read(side) == {"east": 2, "west": 5}[side]
""",
    ],
    ids=["absent", "ordinary-passes-without-bdd-hooks"],
)
def test_unrelated_passes_cannot_replace_the_outline_binding(tmp_path, binding):
    _, measured, validation = _measure(tmp_path, binding=binding)
    assert _phases(measured, EAST) == _phases(measured, WEST) == (PASSED if binding else [])
    assert measured.index.bdd_nodes == ()
    _blocked_at(validation, 9, 10)


def test_a_skipped_example_with_hits_cannot_borrow_the_other_pass(tmp_path):
    steps = IMPORTED + '    if side == "west":\n        pytest.skip("meter offline")\n'
    _, measured, validation = _measure(tmp_path, steps=steps)
    assert _phases(measured, EAST) == PASSED
    assert _phases(measured, WEST) == [("setup", "passed"), ("call", "skipped"), ("teardown", "passed")]
    assert measured.hits[WEST] == {(CODE, 2), (CODE, 4)}
    _blocked_at(validation, 10)


@pytest.mark.parametrize(
    ("outcome", "action"), [("skipped", 'pytest.skip("meter offline")'), ("failed", "assert read(side) == 4")]
)
def test_incomplete_step_reports_the_actual_phase_without_crediting_its_branch(
    tmp_path, capsys, monkeypatch, outcome, action
):
    _meters(tmp_path, steps=IMPORTED + f'    if side == "west":\n        {action}\n')
    write(tmp_path, "stub.json", _verdicts("tests/test_total.py", 7))
    discover = coverage.discover
    measurements = []

    def observe(*args, **kwargs):
        measured = discover(*args, **kwargs)
        measurements.append(measured)
        return measured

    monkeypatch.setattr(coverage, "discover", observe)
    result = invoke(tmp_path, capsys, "check")
    (measured,) = measurements
    assert _phases(measured, EAST) == PASSED
    assert _phases(measured, WEST) == [("setup", "passed"), ("call", outcome), ("teardown", "passed")]
    assert measured.hits[WEST] == {(CODE, 2), (CODE, 4)}
    assert [row.node for row in measured.index.bdd_nodes] == [EAST]
    lines = {
        line
        for region in measured.index.regions
        if region.target == OWNER and region.path == CODE
        for line in range(region.first, region.last + 1)
    }
    assert lines & {2, 3, 4, 7} == {2, 3, 7}
    assert result.code == 1, result.err
    assert result.judgements == result.mutations == 0
    assert result.before is result.after is None
    (finding,) = [row for row in result.results if located(row) == (FEATURE, 10)]
    assert finding["level"] == "error"
    message = finding["message"]["text"]
    assert str(SCENARIO) in message
    assert WEST in message
    assert f"call {outcome}" in message


def test_a_passing_step_with_no_production_hits_leaves_a_named_gap(tmp_path):
    steps = IMPORTED.replace("assert read(side)", 'if side == "west":\n        return\n    assert read(side)')
    _, measured, validation = _measure(tmp_path, steps=steps)
    assert _phases(measured, EAST) == _phases(measured, WEST) == PASSED
    assert measured.hits[WEST] == frozenset()
    assert validation.blocked
    levels = structural.traced(measured.index)
    (gap,) = structural.measured(measured.index, levels, validation.empty)
    assert (gap.rule, gap.path, gap.line, gap.subject) == ("earnest/gap", SPEC, 9, str(OWNER))
    assert WEST in gap.message
    assert levels[str(OWNER)] == "untraced"


def test_two_passing_bindings_for_one_row_are_ambiguous(tmp_path):
    binding = BOUND + '\n@scenario("reading.feature", "Read a meter")\ndef test_again():\n    pass\n'
    _, measured, validation = _measure(tmp_path, binding=binding)
    for node in (EAST, WEST):
        assert _phases(measured, node) == _phases(measured, node.replace("test_reading[", "test_again[")) == PASSED
    assert measured.index.bdd_nodes == ()
    _blocked_at(validation, 9, 10)


def test_identical_rendered_examples_cannot_be_distinguished_by_run_order(tmp_path):
    feature = OUTLINE.replace("| west |", "| east |")
    _, measured, validation = _measure(tmp_path, feature=feature)
    passes = [p for p in measured.phases if p.node.startswith(f"{BINDING}::") and p.when == "call"]
    assert [p.outcome for p in passes] == ["passed", "passed"]
    assert measured.index.bdd_nodes == ()
    _blocked_at(validation, 4)


def _verdicts(test, line):
    return json.dumps({str(OWNER): {"implemented": answer(file=CODE, line=line), "tested": answer(file=test, line=4)}})


def test_mutmut_runs_both_exact_outline_nodes_and_only_linked_tests(tmp_path, capsys, monkeypatch):
    _meters(tmp_path)
    write(tmp_path, "stub.json", _verdicts("tests/test_total.py", 7))
    campaign = evidence._campaign
    runs = []

    def observe(copy, owners, tests):
        found = campaign(copy, owners, tests)
        (req,) = owners
        config = configparser.ConfigParser()
        config.read(copy / "setup.cfg")
        selected = config["mutmut"]["pytest_add_cli_args_test_selection"].strip().splitlines()
        stats = json.loads((copy / "mutants/mutmut-stats.json").read_bytes())
        runs.append((req, sorted(selected), sorted(stats["duration_by_test"]), found))
        return found

    monkeypatch.setattr(evidence, "_campaign", observe)
    checked = invoke(tmp_path, capsys, "check")
    assert checked.code == 0, checked.err
    assert checked.levels == {str(OWNER): "evidenced"}
    ((owner, selected, executed, found),) = runs
    assert owner == str(OWNER)
    assert selected == [f"./{EAST}", f"./{WEST}", f"./{UNIT}"]
    assert executed == [EAST, WEST, UNIT]
    for line in (3, 4, 7):
        codes = {m.code for m in found.mutants if (m.subject, m.path, m.line) == (owner, CODE, line)}
        assert codes == {1}


EAST_SPEC = """### Requirement: Read a meter

`shop-req-1`

The meter SHALL report the reading of the requested side.

#### Scenario: Read east

`shop-scn-1`

- **WHEN** a member reads the east meter
- **THEN** the result is 2
"""
WEST_SPEC = """
#### Scenario: Read west

`shop-scn-2`

- **WHEN** a member reads the west meter
- **THEN** the result is 5
"""
TAGGED = "tests/test_east.py"


def _paired_meters(files_repo, *, shared):
    root = files_repo(
        {
            "pytest.ini": "[pytest]\npythonpath = src\n",
            SPEC: spec(EAST_SPEC, WEST_SPEC),
            CODE: "def read(west):\n    if west:\n        return 5\n    return 2\n",
            TAGGED: "from meter import read\n# [utest->shop-req-1]\ndef test_east():\n    assert read(False) == 2\n",
            "stub.json": _verdicts(TAGGED, 4),
        }
    )
    east = "assert read(False) == 2" + ("\nassert read(True) == 5" if shared else "")
    pair(root, "shop-scn-1", "Read east", imports="from meter import read", assertion=east)
    pair(root, "shop-scn-2", "Read west", imports="from meter import read", assertion="assert read(True) == 5")
    return commit_all(root)


def _checked_pair(root, capsys):
    with patch.object(judge.Stub, "change", autospec=True, side_effect=judge.Stub.change) as changed:
        run = invoke(root, capsys, "check")
    changed.assert_not_called()
    assert run.code == 0, run.err
    assert run.measurements == run.judgements == run.mutations == 1
    assert run.levels == {str(OWNER): "evidenced"}
    assert [row["question"] for row in run.observations] == ["implemented", "tested"]
    return run, record(root)["judge"]["requirements"][str(OWNER)]


@pytest.mark.parametrize("shared", [False, True], ids=["branch-lost", "branch-retained"])
def test_removing_a_pair_reasks_both_verdicts_only_when_measured_code_changes(files_repo, capsys, *, shared):
    original = _paired_meters(files_repo, shared=shared)
    first, saved = _checked_pair(original, capsys)
    assert saved["commit"]
    assert saved["scenario_ids"] == ["shop-scn-1", "shop-scn-2"]
    assert [q.kind for q in first.questions] == ["implemented", "tested"]
    for question in first.questions:
        text = judge.question_text(original, question)
        assert "return 5" in text
        assert "assert read(False) == 2" in text
        assert "shop-scn-2 holds" not in text
        assert "def assert_shop_scn_" not in text

    remaining = copytree(
        original, original.parent / "east", ignore=ignore_patterns("shop_scn_2.feature", "test_shop_scn_2.py")
    )
    write(remaining, SPEC, spec(EAST_SPEC))
    last, current = _checked_pair(remaining, capsys)
    assert last.before == first.after
    assert current["scenario_ids"] == ["shop-scn-1"]
    assert (original / CODE).read_bytes() == (remaining / CODE).read_bytes()
    assert (original / TAGGED).read_bytes() == (remaining / TAGGED).read_bytes()
    if shared:
        assert current["regions"] == saved["regions"]
        assert last.questions == []
        assert last.observations == first.observations
        return

    assert [q.kind for q in last.questions] == ["implemented", "tested"]
    for question in last.questions:
        assert question.tagged["tested"] == first.questions[0].tagged["tested"]
        assert {r.path for r in question.tagged["tested"]} == {TAGGED}
        assert {p.path for p in (*question.diffs, *question.gone)} == {CODE}
        assert all(not (r.first <= 3 <= r.last) for r in question.tagged["implemented"])
        text = judge.question_text(remaining, question)
        assert "-        return 5" in text
        assert "assert read(False) == 2" in text
        assert "the west meter" not in text
        assert "shop-scn-1 holds" not in text
        assert "def assert_shop_scn_" not in text
