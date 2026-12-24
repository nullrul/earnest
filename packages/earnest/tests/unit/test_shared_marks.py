"""One mark of an equivalent mutant counts for every requirement that measures it, and is asked about only once."""

import json
from dataclasses import replace
from unittest.mock import patch

import pytest

from earnest import evidence
from earnest.index import Mark
from earnest.judge import claude_code, equivalent
from tests.counts_support import FIRST, SECOND
from tests.equivalent_support import only, run
from tests.judge_support import PROSE_ID, REQ_ID, SPEC
from tests.sarif import record, results, sarif_run, write
from tests.shared_marks_support import EXACT, FINGERPRINT, NOTHING, YES, answers, mark, shared_limit
from tests.unit.test_equivalent_answers import CHANGE, MODEL, MUTANT, PROSE, REASON, REQ, Model, mark_of, marked


BOTH = [MUTANT, replace(MUTANT, subject=PROSE)]
NAME = MUTANT.fingerprint
IN_FIRST, IN_SECOND = mark_of(MUTANT), replace(mark_of(MUTANT, 27), target=PROSE_ID, reason="nobody can see it")
CONFIRM, REJECT = ("equivalent", "no input differs"), ("not-equivalent", "zero differs")


def levels(found):
    return sarif_run(found.stdout)["properties"]["traceLevels"]


# [utest->earnest-req-171]
def test_one_answer_settles_the_mutant_for_each_requirement_that_measures_it(tmp_path):
    model = Model({REQ: CONFIRM})
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), BOTH, model, {})
    assert [(req, name) for req, name, _ in model.asked] == [(REQ, NAME)]
    assert settled.confirmed == {(REQ, NAME), (PROSE, NAME)}
    assert [(each.rule, each.line) for each in settled.findings] == [("earnest/equivalent", 15)]
    found = evidence.settled(evidence.Evidence("mutmut 3.8.0", (), tuple(BOTH)), settled)
    assert found.mutants == ()
    assert found.equivalents == {REQ: {NAME: MUTANT.path}, PROSE: {NAME: MUTANT.path}}
    rows = settled.slot["equivalents"]
    assert rows[REQ] == rows[PROSE]


# [utest->earnest-req-171]
def test_a_mark_counts_where_its_own_requirement_does_not_measure_the_mutant(tmp_path):
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), BOTH[1:], Model({REQ: CONFIRM}), {})
    assert settled.confirmed == {(PROSE, NAME)}
    assert [each.rule for each in settled.findings] == ["earnest/equivalent"]


# [utest->earnest-req-171]
def test_marks_of_no_survivor_of_any_requirement_are_each_reported(tmp_path):
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST, IN_SECOND), [], Model({}), {})
    assert [(each.rule, each.subject, each.line) for each in settled.findings] == [
        ("earnest/equivalent-drift", REQ, 15),
        ("earnest/equivalent-drift", PROSE, 27),
    ]


# [utest->earnest-req-171]
def test_an_unusable_answer_leaves_the_mutant_counting_for_each_requirement(tmp_path):
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), BOTH, Model({}), {})
    assert (settled.confirmed, settled.slot, settled.findings) == (frozenset(), {}, ())
    why = f"its mark at {SPEC}:15 does not count: the judge gave no usable answer: no canned answer"
    assert settled.doubts == {(REQ, NAME): why, (PROSE, NAME): why}


# [utest->earnest-req-171]
def test_a_requirement_with_a_mark_of_its_own_is_pointed_to_that_one(tmp_path):
    found = marked(tmp_path, IN_FIRST, IN_SECOND)
    doubts = equivalent.settle(tmp_path, found, BOTH, Model({REQ: REJECT}), {}).doubts
    assert doubts[REQ, NAME].startswith(f"its mark at {SPEC}:15 does not count: the judge answered not-equivalent")
    assert doubts[PROSE, NAME].startswith(f"its mark at {SPEC}:27 does not count: the judge answered not-equivalent")


# [utest->earnest-req-171]
def test_different_changes_in_two_requirements_with_one_fingerprint_are_named_by_no_mark(tmp_path):
    twin = replace(MUTANT, line=4, change=replace(CHANGE, first=3), subject=PROSE)
    assert twin.fingerprint == NAME
    model = Model({REQ: CONFIRM, PROSE: CONFIRM})
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), [MUTANT, twin], model, {})
    assert model.asked == []
    assert not settled.confirmed
    assert settled.doubts.keys() == {(REQ, NAME), (PROSE, NAME)}
    assert all("2 different changes share this fingerprint" in why for why in settled.doubts.values())


# [utest->earnest-req-171]
@pytest.mark.parametrize("pause", [False, True], ids=["at once", "after a check without the mark"])
@pytest.mark.parametrize("survivors", [BOTH, BOTH[1:]], ids=["shared", "second only"])
def test_a_rejection_is_not_asked_again_in_the_text_of_another_requirement(tmp_path, survivors, pause):
    slot = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), [MUTANT], Model({REQ: REJECT}), {}).slot
    if pause:
        slot = equivalent.settle(tmp_path, marked(tmp_path), survivors, Model({}), slot).slot
    model = Model({REQ: CONFIRM, PROSE: CONFIRM})
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_SECOND), survivors, model, slot)
    assert model.asked == []
    assert not settled.confirmed
    assert "the judge answered not-equivalent: zero differs" in settled.doubts[PROSE, NAME]


def disagreeing(tmp_path, first, second):
    """Return an old record in which each requirement got an answer of its own, whatever it said."""
    rows = {}
    for req, given in ((REQ, first), (PROSE, second)):
        slot = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST), [MUTANT], Model({REQ: given}), {}).slot
        kept = slot.get("equivalents", {}).get(REQ) or next(iter(slot["rejections"].values()))
        rows[req] = dict(zip([NAME], kept.values(), strict=True))
    return {"equivalents": rows, "requirements": {req: {"model": MODEL} for req in rows}}


# [utest->earnest-req-171]
@pytest.mark.parametrize("given", [(CONFIRM, REJECT), (REJECT, CONFIRM)], ids=["second rejects", "first rejects"])
def test_a_saved_rejection_outweighs_a_saved_confirmation(tmp_path, given):
    slot = disagreeing(tmp_path, *given)
    model = Model({})
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_FIRST, IN_SECOND), BOTH, model, slot)
    assert model.asked == []
    assert not settled.confirmed
    assert settled.slot.keys() == {"rejections"}
    assert [equivalent.confirmed(slot, req, NAME) for req in (REQ, PROSE)] == [None, None]


# [utest->earnest-req-171]
@pytest.mark.parametrize("key", ["model", "question"])
def test_a_rejection_by_another_judge_or_of_other_text_outweighs_nothing(tmp_path, key):
    slot = disagreeing(tmp_path, REJECT, CONFIRM)
    slot["equivalents"][REQ][NAME][key] = "sha256:other"
    assert equivalent.confirmed(slot, PROSE, NAME) is not None
    settled = equivalent.settle(tmp_path, marked(tmp_path, IN_SECOND), BOTH, Model({}), slot)
    assert settled.confirmed == {(REQ, NAME), (PROSE, NAME)}


# [utest->earnest-req-62]
def test_two_confirmations_in_other_words_both_stand(tmp_path):
    slot = disagreeing(tmp_path, CONFIRM, ("equivalent", "said otherwise"))
    assert [equivalent.confirmed(slot, req, NAME)["reasoning"] for req in (REQ, PROSE)] == [
        "no input differs",
        "said otherwise",
    ]


# [utest->earnest-req-62]
def test_a_change_with_two_marks_has_one_note_with_both_reasons(tmp_path):
    found = marked(tmp_path, IN_FIRST, IN_SECOND)
    model = Model({REQ: CONFIRM, PROSE: CONFIRM})
    settled = equivalent.settle(tmp_path, found, BOTH, model, {})
    assert len(model.asked) == 1
    (note,) = settled.findings
    assert (note.line, note.subject) == (15, REQ)
    assert f"marked here because: {REASON}; `{PROSE}` marks it too at {SPEC}:27 because: nobody can see" in note.message
    assert [(row["author"], row["subject"], row["reasoning"]) for row in note.observations] == [
        ("maintainer", REQ, REASON),
        ("maintainer", PROSE, "nobody can see it"),
        ("judge", REQ, CONFIRM[1]),
    ]


# [utest->earnest-req-62]
def test_lint_shows_a_mark_while_any_requirement_that_rests_on_it_is_evidenced(tmp_path):
    found = marked(tmp_path, IN_FIRST)
    checked = equivalent.settle(tmp_path, found, BOTH, Model({REQ: CONFIRM}), {})
    slot = {**checked.slot, "requirements": {req: {"model": MODEL} for req in (REQ, PROSE)}}
    assert equivalent.recorded(found, {REQ: "judged", PROSE: "evidenced"}, slot) == list(checked.findings)
    assert equivalent.recorded(found, {REQ: "evidenced", PROSE: "evidenced"}, slot) == list(checked.findings)
    assert equivalent.recorded(found, {REQ: "judged", PROSE: "judged"}, slot) == []
    assert equivalent.recorded(marked(tmp_path), {PROSE: "evidenced"}, slot) == []


# [utest->earnest-req-123]
def test_a_mark_of_code_with_nothing_to_mutate_names_no_mutant(tmp_path):
    unmutable = Mark(REQ_ID, "a" * 32, REASON, SPEC, 16, unmutable=True)
    assert equivalent.fingerprints(marked(tmp_path, IN_SECOND, unmutable)) == {NAME}


# [utest->earnest-req-62]
@pytest.mark.parametrize(
    ("damage", "left"),
    [
        (lambda rows: rows.pop(SECOND), {FIRST: "evidenced", SECOND: "traced"}),
        (lambda rows: rows.clear(), {FIRST: "traced", SECOND: "traced"}),
        (lambda rows: rows[FIRST][FINGERPRINT].update(result="not-equivalent"), {FIRST: "traced", SECOND: "traced"}),
    ],
    ids=["its answer goes", "all answers go", "the other answer is a rejection"],
)
def test_lint_withdraws_the_credit_of_a_requirement_without_a_mark_of_its_own(files_repo, damage, left):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=YES)
    assert run(root).returncode == 0
    assert levels(run(root, "lint", None)) == {FIRST: "evidenced", SECOND: "evidenced"}
    held = record(root)
    damage(held["judge"]["equivalents"])
    write(root, ".earnest/assessment.json", json.dumps(held))
    assert levels(run(root, "lint", None)) == left


# [utest->earnest-req-128]
def test_a_mark_of_another_requirement_replaces_no_detection_by_the_own_tests(files_repo):
    root = shared_limit(files_repo, NOTHING, EXACT)
    mark(root, SECOND)
    answers(root, second=YES)
    found = run(root)
    assert found.returncode == 1, found.stderr
    error = only(found, "earnest/evidence-failed")["message"]["text"]
    assert f"`{FIRST}`" in error
    assert "its own linked tests catch none of the" in error
    assert levels(found) == {FIRST: "judged", SECOND: "evidenced"}


FAR = "\n\ndef far(n: int) -> int:\n    n = n + 1\n    n = n + 2\n    return n + 3\n"
TEXT = FAR.strip()
LAST = evidence.Mutant(
    "src/pkg/counts.py", 10, "", 0, "", evidence.Change("far", 7, TEXT, TEXT.replace("n + 3", "n - 3"))
).fingerprint


# [utest->earnest-req-103]
@pytest.mark.parametrize("marks", [True, False], ids=["marked", "unmarked"])
def test_a_run_never_leaves_out_a_mutant_that_only_another_requirement_marks(files_repo, monkeypatch, marks):
    """Only the second requirement runs `far`, and it has failed before the last change there is due."""
    monkeypatch.setattr(evidence, "SURVIVOR_LIMIT", 1)
    root = shared_limit(files_repo, EXACT, "assert (limit(3), far(1) is None) == (3, False)", FAR)
    if marks:
        mark(root, FIRST, LAST)
        answers(root, LAST, first=YES)
    found = run(root)
    assert found.returncode == 1, found.stderr
    rules = [row["ruleId"] for row in results(found)]
    assert rules.count("earnest/equivalent") == marks
    assert "earnest/equivalent-drift" not in rules
    assert "measured mutants not tried" in found.stdout


# [utest->earnest-req-171]
def test_a_request_that_fails_is_not_sent_again_for_the_next_requirement(tmp_path):
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")
    found = marked(tmp_path, IN_FIRST, IN_SECOND)
    with patch.object(claude_code, "_request", side_effect=claude_code.CLIError("timed out")) as request:
        settled = equivalent.settle(tmp_path, found, BOTH, model, {})
    request.assert_called_once()
    assert not settled.confirmed
    assert settled.doubts.keys() == {(REQ, NAME), (PROSE, NAME)}
