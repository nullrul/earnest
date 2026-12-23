"""Check Lean observations and the binding between a reviewed contract and its evidence."""

import json
import re
import shutil
import subprocess
from dataclasses import replace
from unittest.mock import Mock

import pytest

from earnest import lean
from earnest.index import digest


VERSION = "Lean (version 4.19.0, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)"
PROGRAM = "#eval decisions\n"
EXPECTED = {"C01": True, "C02": False, "C03": False, "C04": True, "C05": False}
SCENARIOS = tuple(f"capacity-scn-{i}" for i in range(1, 5))


@pytest.fixture
def inputs():
    return lean.Inputs(b"spec\n", b"cases\n", b"contract\n", "capacity-req-1", SCENARIOS)


@pytest.fixture
def decisions():
    return [[True] * 5, [True, False, False, False, True], list(EXPECTED.values())]


def _result(output, *, error="", status=0):
    return subprocess.CompletedProcess(["lean"], status, output, error)


@pytest.fixture
def process(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: "/offline/lean" if name == "lean" else None)
    run = Mock()

    def execute(*args, **kwargs):
        result = run(*args, **kwargs)
        if kwargs.get("check"):
            result.check_returncode()
        return result

    monkeypatch.setattr(subprocess, "run", execute)
    return run


# [utest->earnest-req-31]
# [utest->earnest-req-32]
@pytest.mark.parametrize("count", [1, len(EXPECTED)])
def test_one_bounded_lean_program_supplies_all_three_decisions_per_case(process, decisions, count):
    decisions = [row[:count] for row in decisions]
    process.side_effect = [_result(VERSION + "\n"), _result(json.dumps(decisions))]
    assert lean.run_lean(PROGRAM, count) == decisions
    version, challenge = process.call_args_list
    assert list(version.args[0]) == ["/offline/lean", "--version"]
    assert list(challenge.args[0]) == ["/offline/lean", "--stdin", "-j1", "-DwarningAsError=true"]
    assert challenge.kwargs["input"] == PROGRAM
    for call in (version, challenge):
        assert call.kwargs["capture_output"]
        assert call.kwargs["text"]
        assert call.kwargs["timeout"] > 0


def test_absent_lean_cannot_supply_a_verdict(process, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(lean.ValidationError):
        lean.run_lean(PROGRAM, 1)
    process.assert_not_called()


@pytest.mark.parametrize(
    "failure",
    [
        _result(VERSION.replace("4.19.0", "4.19.1")),
        _result(VERSION.replace("6caaee842e94", "6caaee842e95")),
        _result(VERSION, error="warning"),
        _result(VERSION, status=1),
        FileNotFoundError(),
        subprocess.TimeoutExpired("lean", 1),
    ],
)
def test_a_failed_or_stale_build_check_stops_before_challenges(process, failure):
    process.side_effect = [failure]
    with pytest.raises(lean.ValidationError):
        lean.run_lean(PROGRAM, 1)
    assert process.call_count == 1


@pytest.mark.parametrize(
    "failure",
    [
        _result("[[true],[false],[true]]", status=1),
        _result("[[true],[false],[true]]", error="warning"),
        subprocess.TimeoutExpired("lean", 1),
        _result("unreadable"),
        _result("[[true],[false],[true]] trailing"),
        _result("[[true],[false]]"),
        _result("[[true],[false],[true],[false]]"),
        _result("[[true],[false],[]]"),
        _result("[[true],[false,true],[true]]"),
        _result("[[true],false,[true]]"),
        _result("[[1],[false],[true]]"),
        _result('[[true],["false"],[true]]'),
    ],
)
def test_only_a_complete_boolean_matrix_from_a_clean_run_counts(process, failure):
    process.side_effect = [_result(VERSION), failure]
    with pytest.raises(lean.ValidationError):
        lean.run_lean(PROGRAM, 1)


# [utest->earnest-req-31]
# [utest->earnest-req-32]
def test_a_run_over_no_cases_supplies_no_fresh_decisions(process):
    """A run over no cases compares nothing, so three empty rows are not an observation."""
    process.side_effect = [_result(VERSION), _result("[[],[],[]]")]
    with pytest.raises(lean.CheckerUnavailableError):
        lean.run_lean(PROGRAM, 0)


# [utest->earnest-req-31]
def test_all_disagreements_are_listed_in_case_order(inputs, decisions):
    evidence = lean.validate(inputs, EXPECTED, decisions)
    assert evidence["rejected"] == {"weak": ["C02", "C03", "C05"], "overstrict": ["C04", "C05"], "candidate": []}


# [utest->earnest-req-31]
def test_failure_lists_all_disagreements_by_translation(inputs, decisions):
    decisions[2][0] = False  # The candidate wrongly excludes C01.
    with pytest.raises(lean.ValidationError) as failure:
        lean.validate(inputs, EXPECTED, decisions)

    parts = re.split(r"\b(weak|overstrict|candidate)\b", str(failure.value), flags=re.IGNORECASE)
    reported = {
        name.lower(): set(re.findall(r"\bC\d+\b", detail))
        for name, detail in zip(parts[1::2], parts[2::2], strict=True)
    }
    assert reported == {"weak": {"C02", "C03", "C05"}, "overstrict": {"C04", "C05"}, "candidate": {"C01"}}


@pytest.mark.parametrize(("row", "case"), [(0, "C02"), (1, "C04"), (2, "C01"), (2, "C05")])
def test_other_disagreements_cannot_replace_either_witness_or_excuse_a_wrong_candidate(inputs, decisions, row, case):
    column = list(EXPECTED).index(case)
    decisions[row][column] = not decisions[row][column]
    with pytest.raises(lean.ValidationError):
        lean.validate(inputs, EXPECTED, decisions)


@pytest.fixture
def reviewed(inputs, decisions):
    evidence = lean.validate(inputs, EXPECTED, decisions)
    pin = lean.fingerprint(evidence)
    return evidence, pin, lean.record(evidence, pin)


# [utest->earnest-req-32]
def test_the_review_covers_exact_inputs_build_and_repeatable_observations(inputs, reviewed, decisions):
    evidence, pin, record = reviewed
    fresh = lean.validate(inputs, EXPECTED, decisions)
    assert fresh == evidence
    assert lean.fingerprint(fresh) == pin
    assert lean.record(fresh, pin) == record
    assert pin in json.dumps(json.loads(record))
    serialized = json.dumps(fresh)
    for data in (inputs.spec, inputs.cases, inputs.contract):
        assert digest(data) in serialized
    for name in (inputs.requirement, *SCENARIOS, *EXPECTED, "4.19.0", "6caaee842e94"):
        assert name in serialized
    assert lean.verify(inputs, fresh, pin, inputs.contract, record) is None


# [utest->earnest-req-32]
@pytest.mark.parametrize(
    "change",
    [
        {"spec": b"spec\r\n"},
        {"cases": b"cases\r\n"},
        {"contract": b"contract\r\n"},
        {"requirement": "capacity-req-2"},
        {"scenarios": (*SCENARIOS[:-1], "capacity-scn-5")},
    ],
)
def test_old_evidence_cannot_certify_a_different_input(inputs, reviewed, decisions, change):
    evidence, pin, record = reviewed
    edited = replace(inputs, **change)
    assert lean.fingerprint(lean.validate(edited, EXPECTED, decisions)) != pin
    stale = r"^Stale validation evidence for the current inputs or Lean build$"
    with pytest.raises(lean.ValidationError, match=stale):
        lean.verify(edited, evidence, pin, inputs.contract, record)


def test_a_changed_observation_needs_fresh_review_even_when_both_witnesses_remain(inputs, reviewed, decisions):
    evidence, pin, record = reviewed
    decisions = [row.copy() for row in decisions]
    decisions[0][2] = False
    fresh = lean.validate(inputs, EXPECTED, decisions)
    other_pin = lean.fingerprint(fresh)
    assert other_pin != pin
    with pytest.raises(lean.ValidationError):
        lean.record(fresh, pin)
    with pytest.raises(lean.ValidationError):
        lean.verify(inputs, fresh, pin, inputs.contract, record)
    with pytest.raises(lean.ValidationError):
        lean.verify(inputs, evidence, other_pin, inputs.contract, record)


def test_missing_or_edited_frozen_bytes_never_verify(inputs, reviewed):
    evidence, pin, record = reviewed
    contract = inputs.contract
    for source, stored in [(b"", record), (contract, b""), (contract + b" ", record), (contract, record + b" ")]:
        with pytest.raises(lean.ValidationError):
            lean.verify(inputs, evidence, pin, source, stored)
