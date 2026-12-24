"""Run disposable pytest-bdd projects through the offline CLI and observe each original measurement."""

import json
from dataclasses import dataclass, replace
from unittest.mock import patch

from pytest_bdd import given, scenarios, then, when

from earnest import coverage, evidence, reporter
from tests.judge_support import answer
from tests.open_changes_support import Result, invoke
from tests.sarif import located, write
from tests.spec_text import SPEC, spec


scenarios("bdd_evidence.feature")

REQ, SCN = "shop-req-1", "shop-scn-1"
CODE = "src/pkg/counter.py"
TAGGED = {"utest": "tests/test_unit.py::test_unit", "itest": "tests/test_integration.py::test_integration"}
FEATURE = "tests/count.feature"
BINDING = "tests/test_count.py"
CASE = f"{BINDING}::test_count"
LEFT, RIGHT = f"{CASE}[left]", f"{CASE}[right]"
CONFIG = "[pytest]\npythonpath = src\nmarkers =\n    shop-scn-1: counter reading\n"

REQUIREMENT = """### Requirement: Count

`shop-req-1`

The counter SHALL return 1 on the left and 2 on the right.

Needs: utest, itest

#### Scenario: Read a counter

`shop-scn-1`

- **WHEN** a member reads a counter
- **THEN** the left counter gives 1 and the right counter gives 2
"""
SINGLE = """Feature: Counters

  @shop-scn-1
  Scenario: Read a counter
    Then read the right counter
"""
OUTLINE = """Feature: Counters

  @shop-scn-1
  Scenario Outline: Read a counter
    Then read the <side> counter

    Examples:
      | side  |
      | left  |
      | right |
"""
STEPS = """import pytest
from pytest_bdd import parsers, scenario, then
from pkg.counter import value


@scenario("count.feature", "Read a counter")
def test_count():
    pass


@then(parsers.parse("read the {side} counter"))
def reading(side):
    if side == "left":
        assert value(True) == 1
    else:
        assert value(False) == 2
"""
RIGHT_CHECK = "assert value(False) == 2"
# The second cell, `a\\\\b`, means the text that pytest-bdd renders for the first, `a\\b`.
BACKSLASHES = (
    OUTLINE.replace("Read a counter", "Read the <side> counter").replace("left ", r"a\\b ").replace("right", r"a\\\\b")
)
BACKSLASH_STEPS = STEPS.replace("Read a counter", "Read the <side> counter").replace('"left"', r'r"a\\b"')
ALTERNATIVES = {
    "skipped": RIGHT_CHECK + "\n        pytest.skip('offline')",
    "failed": "assert value(False) == 1",
    "inconclusive": RIGHT_CHECK + "\n        pytest.xfail('awaiting review')",
    "empty": "assert side == 'right'",
}


def _project(root, feature):
    requirement = REQUIREMENT
    if feature == BACKSLASHES:
        requirement = requirement.replace("Read a counter", "Read the <side> counter")
    source = "def value(left):\n    if left:\n        return 1\n    return 2\n"
    tested = "The test checks the left result."
    if feature != SINGLE:
        requirement = requirement.replace(" and 2 on the right.", ", 2 on the right and 3 in total.", 1)
        source += "\n\ndef total():\n    return 3\n"
        tested = "The test checks the total."
    write(root, SPEC, spec(requirement))
    write(root, CODE, source)
    write(root, "src/pkg/__init__.py", "")
    write(root, FEATURE, feature)
    answers = {
        "implemented": answer(
            file=CODE, line=2 if feature == SINGLE else 8, reasoning="The count matches the requested value."
        ),
        "tested": answer(file="tests/test_unit.py", line=5, reasoning=tested),
    }
    write(root, "stub.json", json.dumps({REQ: answers}))
    return root


@dataclass(frozen=True)
class Check:
    result: Result
    measured: evidence.Measurement
    writes: int


def _check(root, capsys, mode="passing", *, outline=False, absent=None, binding=STEPS):
    """Change only the case under test in this disposable counter project."""
    for kind, node in TAGGED.items():
        path, name = node.split("::")
        function, assertion = ("total", "total() == 3") if outline else ("value", "value(True) == 1")
        test = f"from pkg.counter import {function}\n\n# [{kind}->{REQ}]\ndef {name}():\n    assert {assertion}\n"
        write(root, path, "" if kind == absent else test)
    steps = binding.replace(RIGHT_CHECK, ALTERNATIVES.get(mode, RIGHT_CHECK))
    options = ""
    if mode == "missing" and not outline:
        steps = ""
    elif mode == "deselected":
        options = f"addopts = --deselect={RIGHT if outline else CASE}\n"
    write(root, BINDING, steps)
    write(root, "pytest.ini", CONFIG + options)
    return _invoke(root, capsys, missing_call=outline and mode == "missing")


def _phases(measured, node):
    return [(p.when, p.outcome) for p in measured.phases if p.node == node]


def _without_right_call(measured):
    """Model an incomplete observation in memory after a fresh successful execution."""
    assert not measured.failing
    for node in (*TAGGED.values(), LEFT, RIGHT):
        assert _phases(measured, node) == [("setup", "passed"), ("call", "passed"), ("teardown", "passed")]
    assert measured.hits[LEFT] == {(CODE, 2), (CODE, 3)}
    assert measured.hits[RIGHT] == {(CODE, 2), (CODE, 4)}
    retained = tuple(p for p in measured.phases if (p.node, p.when) != (RIGHT, "call"))
    assert len(retained) == len(measured.phases) - 1
    return replace(measured, phases=retained)


def _invoke(root, capsys, *, missing_call=False):
    """Observe the real CLI and its measurements without modifying the project."""
    discover = coverage.discover
    measurements = []

    def observe(root, index, required=None, *, binding=None, version=None):
        measured = discover(root, index, required, binding=binding, version=version)
        if missing_call:
            measured = _without_right_call(measured)
        measurements.append(measured)
        return measured

    with (
        patch.object(coverage, "discover", observe),
        patch.object(reporter, "write_record", wraps=reporter.write_record) as writer,
    ):
        result = invoke(root, capsys, "check")
    assert result.measurements == len(measurements) == 1, result.err
    return Check(result, measurements[0], writer.call_count)


def _case(check, node, lines, mode="passing"):
    phases = _phases(check.measured, node)
    if mode in {"missing", "deselected"}:
        assert not phases, (mode, node, phases)
        assert node not in check.measured.hits
        return
    outcome = {"failed": "failed", "skipped": "skipped", "inconclusive": "skipped"}.get(mode, "passed")
    assert phases == [("setup", "passed"), ("call", outcome), ("teardown", "passed")], (mode, node, phases)
    expected = set() if mode == "empty" else {(CODE, n) for n in lines}
    assert check.measured.hits[node] == expected, (mode, node, check.measured.hits)


def _tagged(check, absent=None, *, outline=False):
    for kind, node in TAGGED.items():
        _case(check, node, (8,) if outline else (2, 3), "missing" if kind == absent else "passing")


def _passed(check, *, reused=False):
    run = check.result
    assert run.code == 0, run.err
    assert run.judgements == run.mutations == check.writes == 1
    assert run.levels == {REQ: "evidenced"}
    assert run.after is not None
    questions = [(REQ, "implemented"), (REQ, "tested")]
    assert [(q.subject, q.kind) for q in run.questions] == ([] if reused else questions)
    assert [(obs["subject"], obs["question"]) for obs in run.observations] == questions


def _blocked(check):
    run = check.result
    assert run.code == 1, run.err
    assert run.judgements == run.mutations == 0
    assert not run.questions
    assert not run.observations
    assert run.run["invocations"][0]["properties"]["layers"] == ["trace"]


def _no_credit(check, previous):
    run = check.result
    assert check.writes == 0
    assert run.before == run.after == previous
    assert run.levels[REQ] in {"traced", "untraced"}
    assert run.props["percentages"]["judged"] == run.props["percentages"]["evidenced"] == 0


def _case_errors(check):
    return [
        row
        for row in check.result.results
        if row["level"] == "error" and any(token in row["message"]["text"] for token in (SCN, CASE))
    ]


def _gap(check, tokens):
    assert any(
        row["level"] == "error"
        and row["ruleId"] == "earnest/gap"
        and located(row) == (SPEC, 9)
        and any(token in row["message"]["text"] for token in tokens)
        for row in check.result.results
    ), check.result.err


@given(
    "the coding agent has passing tagged tests, a linked BDD case and a recording offline judge", target_fixture="repo"
)
@given("the maintainer requires unit and integration tests as well as a linked BDD case", target_fixture="repo")
def single_case(tmp_path):
    return _project(tmp_path / "project", SINGLE)


@when("the agent runs earnest check twice without edits", target_fixture="pair")
def repeat(repo, capsys):
    return _check(repo, capsys), _invoke(repo, capsys)


@then("each run measures all three cases and the repeat reuses both verdicts without asking")
def uses_saved_answers(pair):
    first, second = pair
    assert first.result.before is None
    _passed(first)
    _passed(second, reused=True)
    for check in pair:
        _tagged(check)
        _case(check, CASE, (2, 4))
    assert first.result.after == second.result.before
    assert first.result.observations == second.result.observations


@when(
    "the agent checks a missing, skipped, deselected, failing, inconclusive or empty BDD case with and without saved verdicts",
    target_fixture="incomplete",
)
def incomplete_cases(tmp_path, repo, capsys):
    cold = _project(tmp_path / "fresh", SINGLE)
    return {
        mode: (_check(cold, capsys, mode), _check(repo, capsys, mode))
        for mode in ("missing", "skipped", "deselected", "failed", "inconclusive", "empty")
    }


@then("each check names the unmet scenario before judgement, reuse or mutation")
def unmet_case(incomplete):
    for mode, checks in incomplete.items():
        for check in checks:
            _tagged(check)
            _case(check, CASE, (2, 4), mode)
            _blocked(check)
            assert _case_errors(check), (mode, check.result.err)


@then("none writes an assessment or credits the requirement as judged or evidenced")
def no_credit(incomplete, pair):
    for cold, warm in incomplete.values():
        _no_credit(cold, None)
        _no_credit(warm, pair[1].result.after)


@when("the agent checks a passing BDD case with each tagged test absent in turn", target_fixture="absences")
def absent_kinds(repo, capsys):
    return {kind: _check(repo, capsys, absent=kind) for kind in TAGGED}


@then("each check reports the missing kind at the requirement")
def needs_both(absences):
    for kind, check in absences.items():
        _tagged(check, absent=kind)
        _case(check, CASE, (2, 4))
        _gap(check, (kind,))


@when("both tagged tests exercise the code but the passing BDD case runs none", target_fixture="empty")
def empty_step(repo, capsys):
    return _check(repo, capsys, "empty")


@then("the gap names the empty case at the requirement")
def empty_gap(empty):
    _tagged(empty)
    _case(empty, CASE, (2, 4), "empty")
    _gap(empty, (SCN, CASE))


@then("all three checks exit 1 before judgement, reuse, mutation or a write")
def no_substitution(absences, empty):
    for check in (*absences.values(), empty):
        _blocked(check)
        _no_credit(check, None)


@given("the maintainer has a linked outline with two examples on different branches", target_fixture="repo")
def outline_project(tmp_path):
    return _project(tmp_path / "project", OUTLINE)


@when("the agent runs earnest check with both examples passing", target_fixture="complete")
def both_examples(repo, capsys):
    return _check(repo, capsys, outline=True)


@then("each example measures the shared line and only its own branch")
def branches(complete):
    _passed(complete)
    _tagged(complete, outline=True)
    _case(complete, LEFT, (2, 3))
    _case(complete, RIGHT, (2, 4))


@then("the parent requirement includes the lines of both branches")
def attributed(complete):
    lines = {
        n
        for region in complete.measured.index.regions
        if str(region.target) == REQ and region.path == CODE
        for n in range(region.first, region.last + 1)
    }
    assert {2, 3, 4, 8} <= lines
    for line, owner in ((3, LEFT), (4, RIGHT)):
        assert {node for node, hits in complete.measured.hits.items() if (CODE, line) in hits} == {owner}


@when(
    "the agent checks the second example with a missing call phase, a skip, deselection, failure or no hits",
    target_fixture="outcomes",
)
def partial_outline(repo, capsys):
    return {
        mode: _check(repo, capsys, mode, outline=True)
        for mode in ("missing", "skipped", "deselected", "failed", "empty")
    }


@then("each check measures the first example and names the unmet second example before crediting any evidence")
def missing_example(complete, outcomes):
    for mode, check in outcomes.items():
        _tagged(check, outline=True)
        _case(check, LEFT, (2, 3))
        if mode == "missing":
            assert _phases(check.measured, RIGHT) == [("setup", "passed"), ("teardown", "passed")]
            assert check.measured.hits[RIGHT] == {(CODE, 2), (CODE, 4)}
        else:
            _case(check, RIGHT, (2, 4), mode)
        _blocked(check)
        _no_credit(check, complete.result.after)
        assert any(
            located(row) == (FEATURE, 10)
            or any(token in row["message"]["text"] for token in ("right", f"{FEATURE}:10", "example 2"))
            for row in _case_errors(check)
        ), (mode, check.result.err)


@given("the maintainer has a linked outline whose two examples differ only in their backslashes", target_fixture="repo")
def backslash_project(tmp_path):
    return _project(tmp_path / "project", BACKSLASHES)


@when("the agent runs earnest check on both backslash examples", target_fixture="backslashes")
def backslash_examples(repo, capsys):
    return _check(repo, capsys, outline=True, binding=BACKSLASH_STEPS)


@then("the check measures each backslash example on its own branch")
def backslash_branches(backslashes):
    _passed(backslashes)
    matched = {bound.example: bound.node for bound in backslashes.measured.index.bdd_nodes}
    assert sorted(matched) == [9, 10]
    assert backslashes.measured.hits[matched[9]] == {(CODE, 2), (CODE, 3)}
    assert backslashes.measured.hits[matched[10]] == {(CODE, 2), (CODE, 4)}
