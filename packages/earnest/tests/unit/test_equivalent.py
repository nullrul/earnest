"""Marks of equivalent mutants: what a fingerprint covers, which answers count, and what the record can vouch for."""

import json
from dataclasses import replace
from unittest.mock import patch

import pytest

from earnest import cli, evidence, judge, specs
from earnest.index import build_index
from earnest.judge import claude_code, equivalent
from tests.equivalent_support import (
    CODE,
    LINE,
    REASON,
    REQ,
    SOURCE,
    WHY,
    YES,
    answers,
    confirmed,
    limited,
    mark,
    only,
    run,
)
from tests.sarif import read, record, results, sarif_run, write
from tests.spec_text import HEAD, SPEC, requirement


CHANGE = evidence.Change("limit", 1, SOURCE, SOURCE.replace("> 10", ">= 10"))
FIRST = evidence.Mutant(CODE, LINE, "pkg.limit.x_limit__mutmut_1", 0, REQ, change=CHANGE)
SECOND = replace(FIRST, line=3, change=replace(CHANGE, mutated=SOURCE.replace("return 10", "return 5 + 5")))
NO = {"result": "not-equivalent", "reasoning": "10 differs."}


# [utest->earnest-req-61]
def test_a_fingerprint_follows_a_moved_function_and_changes_with_everything_else():
    assert replace(FIRST, line=LINE + 7, change=replace(CHANGE, first=8)).fingerprint == FIRST.fingerprint
    assert replace(FIRST, key="pkg.limit.x_limit__mutmut_9", subject="shop-req-2").fingerprint == FIRST.fingerprint
    others = [
        replace(FIRST, path="src/pkg/other.py"),
        replace(FIRST, line=3),
        *(replace(FIRST, change=replace(CHANGE, **{name: "x"})) for name in ("name", "original", "mutated")),
    ]
    assert len({FIRST.fingerprint, *(each.fingerprint for each in others)}) == 6
    assert replace(FIRST, change=None).fingerprint == ""


def marked(root, *mutants, extra=""):
    """Return the index of a spec that marks these mutants."""
    lines = "".join(f"Equivalent: {REQ} at {each.fingerprint}, {REASON}\n" for each in mutants)
    write(root, SPEC, HEAD + requirement(statement=f"The system SHALL work.\n\n{lines}{extra}"))
    write(root, CODE, SOURCE)
    return build_index(specs.read(root), [])


def stub(**given):
    return judge.Stub("stub:sha256:1", {}, {}, {REQ: {name.removeprefix("m"): value for name, value in given.items()}})


# [utest->earnest-req-61]
def test_each_mark_settles_its_own_mutant_only(tmp_path):
    index = marked(tmp_path, FIRST)
    settled = equivalent.settle(
        tmp_path, index, [FIRST, SECOND], stub(**{f"m{each.fingerprint}": YES for each in (FIRST, SECOND)}), {}
    )
    assert settled.confirmed == {(REQ, FIRST.fingerprint)}
    found = evidence.settled(evidence.Evidence("mutmut 3.8.0", (), (FIRST, SECOND)), settled)
    assert found.mutants == (SECOND,)
    assert found.equivalents == {REQ: {FIRST.fingerprint: CODE}}


# [utest->earnest-req-61]
def test_a_mark_under_one_requirement_settles_nothing_for_another(tmp_path):
    settled = equivalent.settle(tmp_path, marked(tmp_path, FIRST), [replace(FIRST, subject="shop-req-2")], stub(), {})
    assert not settled.confirmed
    assert [each.rule for each in settled.findings] == ["earnest/equivalent-drift"]


# [utest->earnest-req-61]
def test_a_repeated_mark_is_a_duplicate(tmp_path):
    settled = equivalent.settle(
        tmp_path, marked(tmp_path, FIRST, FIRST), [FIRST], stub(**{f"m{FIRST.fingerprint}": YES}), {}
    )
    assert [(each.rule, each.line) for each in settled.findings] == [
        ("earnest/duplicate", 16),
        ("earnest/equivalent", 15),
    ]


# [utest->earnest-req-61]
def test_a_failed_request_is_not_retried_and_stops_the_other_questions(tmp_path):
    index = marked(tmp_path, FIRST, SECOND)
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")
    with patch.object(claude_code, "_request", side_effect=claude_code.CLIError("request timed out")) as request:
        settled = equivalent.settle(tmp_path, index, [FIRST, SECOND], model, {})
    request.assert_called_once()
    assert not settled.confirmed
    assert settled.slot == {}
    first, second = (settled.doubts[REQ, each.fingerprint] for each in (FIRST, SECOND))
    assert "the judge gave no usable answer: request timed out" in first
    assert "the judge was not asked, because an earlier request failed: request timed out" in second


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "value",
    [
        None,
        "equivalent",
        {},
        {"result": "equivalent"},
        {"result": "equivalent", "reasoning": " "},
        {"result": True, "reasoning": WHY},
        {"result": "Equivalent", "reasoning": WHY},
        {**YES, "location": {}},
        {"result": ["equivalent"], "reasoning": WHY},
    ],
)
def test_a_malformed_answer_confirms_nothing_from_either_judge(tmp_path, value):
    index = marked(tmp_path, FIRST)
    models = [stub(**{f"m{FIRST.fingerprint}": value}), claude_code.ClaudeCode("claude-code:claude-opus-4-6")]
    for model in models:
        with patch.object(claude_code, "_request", return_value=value):
            settled = equivalent.settle(tmp_path, index, [FIRST], model, {})
        assert not settled.confirmed
        assert settled.slot == {}
        assert "gave no usable answer" in settled.doubts[REQ, FIRST.fingerprint]


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "damage",
    [
        lambda row: row.update(model="stub:sha256:2"),
        lambda row: row.update(question="sha256:0"),
        lambda row: row.update(result="satisfied"),
        lambda row: row.update(line="2"),
        lambda row: row.pop("before"),
    ],
)
def test_a_saved_answer_of_another_judge_question_or_shape_is_asked_again(tmp_path, damage):
    index = marked(tmp_path, FIRST)
    first = equivalent.settle(tmp_path, index, [FIRST], stub(**{f"m{FIRST.fingerprint}": YES}), {})
    slot = json.loads(json.dumps(first.slot))
    silent = stub()  # it answers nothing, so only the saved answer can confirm
    assert equivalent.settle(tmp_path, index, [FIRST], silent, slot).confirmed
    damage(slot["equivalents"][REQ][FIRST.fingerprint])
    assert not equivalent.settle(tmp_path, index, [FIRST], silent, slot).confirmed


# [utest->earnest-req-61]
def test_a_rejection_is_saved_and_not_asked_again(tmp_path):
    index = marked(tmp_path, FIRST)
    first = equivalent.settle(tmp_path, index, [FIRST], stub(**{f"m{FIRST.fingerprint}": NO}), {})
    again = equivalent.settle(tmp_path, index, [FIRST], stub(), first.slot)
    assert not again.confirmed
    assert "the judge answered not-equivalent: 10 differs." in again.doubts[REQ, FIRST.fingerprint]


def test_the_stub_file_maps_fingerprints_to_answers(tmp_path):
    write(tmp_path, "stub.json", json.dumps({REQ: {"equivalent": [YES]}}))
    with pytest.raises(judge.JudgeError, match="equivalent maps fingerprints"):
        judge.load_model(f"stub:{tmp_path / 'stub.json'}", tmp_path)


# [utest->earnest-req-61]
def test_a_mark_does_not_replace_a_detected_mutation(tmp_path):
    root = limited(tmp_path / "project")
    fingerprint = mark(root)
    answers(root, **{f"m{fingerprint}": YES})
    campaign = evidence._campaign

    def undetected(*args):
        return [each for each in campaign(*args) if each.code == 0]

    with patch.object(evidence, "_campaign", undetected):
        found = run(root)
    assert found.returncode == 0
    assert sarif_run(found.stdout)["properties"]["traceLevels"] == {REQ: "judged"}
    assert REQ not in record(root)["evidence"]


# [utest->earnest-req-61]
def test_a_mark_of_a_mutant_that_a_test_now_kills_is_reported(tmp_path):
    root = tmp_path / "project"
    confirmed(root)
    campaign = evidence._campaign
    with patch.object(evidence, "_campaign", lambda *args: [replace(each, code=1) for each in campaign(*args)]):
        found = run(root)
    assert found.returncode == 0
    assert only(found, "earnest/equivalent-drift")["level"] == "warning"
    assert "equivalents" not in record(root)["judge"]
    assert "equivalents" not in record(root)["evidence"][REQ]["key"]


# [utest->earnest-req-62]
@pytest.mark.parametrize("damage", ["no answer", "rejected", "malformed row", "other mark"])
def test_lint_credits_no_result_whose_mark_the_record_cannot_vouch_for(tmp_path, damage):
    root = tmp_path / "project"
    fingerprint = confirmed(root)
    held = record(root)
    row = held["evidence"][REQ]["key"]["equivalents"][0]
    if damage == "no answer":
        del held["judge"]["equivalents"]
    elif damage == "rejected":
        held["judge"]["equivalents"][REQ][fingerprint]["result"] = "not-equivalent"
    elif damage == "malformed row":
        row["path"] = 3
    else:
        row["mark"] = "0" * 12
    write(root, ".earnest/assessment.json", json.dumps(held))
    found = run(root, "lint", None)
    assert found.returncode == 0
    assert sarif_run(found.stdout)["properties"]["traceLevels"] == {REQ: "traced"}
    assert results(found) == []


# [utest->earnest-req-62]
def test_a_supervised_check_names_the_confirmed_marks_and_leaves_an_open_one_undecided(tmp_path, monkeypatch, capsys):
    root = tmp_path / "project"
    confirmed(root)
    monkeypatch.chdir(root)
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    capsys.readouterr()
    assert cli.observe_check("first") == 0
    facts = json.loads(capsys.readouterr().out)
    assert facts["mutations"] == {REQ: "passed"}
    (note,) = facts["equivalents"]
    assert REASON in note
    with patch.object(equivalent, "settle", side_effect=evidence.EvidenceError("stopped")):
        assert cli.observe_check("second") == 2
    facts = json.loads(capsys.readouterr().out)
    assert (facts["mutations"], facts["equivalents"]) == ({}, [])


# [utest->earnest-req-61]
def test_a_mark_changes_no_judged_text_and_saves_the_verdicts(tmp_path):
    root = limited(tmp_path / "project")
    run(root)
    before = record(root)["judge"]["requirements"][REQ]
    mark(root)
    assert "Equivalent:" in read(root, SPEC)
    with patch.object(judge.Stub, "ask", side_effect=AssertionError("asked again")):
        assert run(root).returncode == 1
    assert record(root)["judge"]["requirements"][REQ] == before
