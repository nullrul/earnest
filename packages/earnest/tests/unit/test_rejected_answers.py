"""A question that a judge has rejected is never put to that judge again, and no confirmation of it counts."""

import json
from dataclasses import replace
from unittest.mock import patch

import pytest

from earnest import cli, evidence, reporter
from earnest.index import Region, build_index
from earnest.judge import claude_code, equivalent
from earnest.specs import Specs
from tests.counts_support import FIRST, SECOND
from tests.counts_support import SOURCE as CODE
from tests.equivalent_support import run
from tests.judge_support import GREET_ITEM, PROSE_ID, PROSE_ITEM, REQ_ID, code, index, measured
from tests.sarif import read, record, sarif_run, write
from tests.shared_marks_support import FINGERPRINT, NO, YES, answers, mark, shared_limit, unmark
from tests.unit.test_equivalent_answers import (
    CITED,
    MODEL,
    MUTANT,
    OTHER,
    PROSE,
    REQ,
    VERDICT,
    Model,
    answered,
    mark_of,
    marked,
    nothing_to_mutate,
    unmutable_mark,
)


REFUSED = ("not-satisfied", "it asserts nothing", "tests/a.py", 2)


def levels(found):
    return sarif_run(found.stdout)["properties"]["traceLevels"]


def refuses(root):
    """Check that a run asks nothing and gives the first answer, although the judge would now confirm the mark."""
    found = run(root)
    assert found.asked == []
    assert found.returncode == 1, found.stderr
    assert "the judge answered not-equivalent: It differs at 10." in found.stdout
    assert levels(found) == {FIRST: "judged", SECOND: "judged"}


def rejected(files_repo):
    """Return a project whose judge rejected the mark in the first requirement and would confirm it in the second."""
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=NO, second=YES)
    assert len(run(root).asked) == 1
    unmark(root)
    mark(root, SECOND)
    return root


def save(root, held):
    write(root, reporter.RECORD, json.dumps(held))


# [utest->earnest-req-179]
def test_an_edit_and_its_revert_ask_a_rejected_question_no_second_time(files_repo):
    root = rejected(files_repo)
    before = read(root, CODE)
    write(root, CODE, before + "# more\n")
    other = run(root)
    assert (other.returncode, len(other.asked)) == (0, 1), other.stderr
    write(root, CODE, before)
    refuses(root)


# [utest->earnest-req-179]
def test_another_judge_in_between_asks_a_rejected_question_no_second_time(files_repo):
    root = rejected(files_repo)
    before = read(root, "stub.json")
    answers(root, second=YES)
    other = run(root)
    assert (other.returncode, len(other.asked)) == (0, 1), other.stderr
    write(root, "stub.json", before)
    refuses(root)


# [utest->earnest-req-179]
def test_a_new_rejection_is_saved_beside_an_older_one(files_repo):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=NO)
    assert len(run(root).asked) == 1
    ((model, older),) = record(root)["judge"]["rejections"].items()
    write(root, CODE, read(root, CODE) + "# more\n")
    assert len(run(root).asked) == 1
    both = record(root)["judge"]["rejections"][model]
    assert len(both) == 2
    assert older.items() < both.items()
    refuses(root)


# [utest->earnest-req-179]
def test_the_next_check_keeps_the_rejections_of_an_older_record(files_repo):
    """Older records hold a rejection where the confirmations are, under its requirement and fingerprint."""
    root = rejected(files_repo)
    held = record(root)
    ((model, rows),) = held["judge"].pop("rejections").items()
    ((question, row),) = rows.items()
    gone = {**VERDICT, "result": "not-satisfied"}
    held["judge"] |= {"equivalents": {FIRST: {FINGERPRINT: row}}, "unmutable": {"shop-req-9": {"b" * 12: gone}}}
    save(root, held)
    refuses(root)
    judged = record(root)["judge"]
    assert judged["rejections"] == {model: {question: row}, MODEL: {"sha256:q": gone}}
    assert judged.keys() == {"requirements", "rejections"}


# [utest->earnest-req-179]
def test_a_check_that_runs_no_mutation_keeps_every_rejection(tmp_path):
    no, gone = answered("not-equivalent"), {**VERDICT, "result": "not-satisfied", "question": "sha256:other"}
    older = {"equivalents": {REQ: {"a" * 32: no, "b" * 32: answered()}}, "unmutable": {"shop-req-9": {"b" * 12: gone}}}
    kept = {"rejections": {MODEL: {"sha256:q": no, "sha256:other": gone}}}
    failing = evidence.Evidence("mutmut 3.8.0", ("tests/a.py::test_a",), ())
    for judged, left in ((older, kept), (kept, kept), ({}, {})):
        held = reporter.Record(judge=dict(judged))
        proof, settled = cli._settled(tmp_path, marked(tmp_path), failing, Model({}), held)
        assert (proof, settled.slot, held.judge) == (failing, left, {})


# [utest->earnest-req-179]
def test_lint_credits_no_confirmation_of_a_rejected_question(files_repo):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=YES)
    assert run(root).returncode == 0
    held = record(root)
    row = held["judge"]["equivalents"][SECOND][FINGERPRINT]
    no = {**row, **NO}
    for model, credited in (("stub:another", "evidenced"), (row["model"], "traced")):
        held["judge"]["rejections"] = {model: {row["question"]: {**no, "model": model}}}
        save(root, held)
        assert levels(run(root, "lint", None)) == {FIRST: credited, SECOND: credited}


# [utest->earnest-req-179]
def test_a_malformed_saved_rejection_speaks_against_nothing():
    row = answered("not-equivalent")
    bad = [{**row, "line": "2"}, {**row, "reasoning": " "}, {**row, "result": "maybe"}, "not-equivalent", None]
    rows = {str(number): each for number, each in enumerate(bad)}
    assert equivalent.rejections({"rejections": {MODEL: rows, "other": []}}) == {}


# [utest->earnest-req-179]
def test_a_rejection_before_a_failed_request_is_saved(tmp_path):
    found = marked(tmp_path, mark_of(MUTANT), mark_of(OTHER, 16))
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")
    given = [NO, claude_code.CLIError("timed out")]
    with patch.object(claude_code, "_request", side_effect=given):
        settled = equivalent.settle(tmp_path, found, [MUTANT, OTHER], model, {})
    assert settled.failure == "timed out"
    ((question, row),) = settled.slot["rejections"][model.id].items()
    assert (row["question"], row["result"]) == (question, "not-equivalent")


def ask(tmp_path, found, given, slot, errors=(REQ,)):
    """Settle the `Unmutable` marks, and return what came of it with the requirements that the judge was asked about."""
    model = Model(given)
    settled = equivalent.settle_unmutable(
        tmp_path, found, [nothing_to_mutate(req) for req in errors], model, slot, failure=""
    )
    return settled, [subject for subject, *_ in model.asked]


# [utest->earnest-req-179]
def test_a_rejected_unmutable_mark_outlives_another_statement_and_a_removed_requirement(tmp_path):
    found = marked(tmp_path, unmutable_mark(tmp_path))
    first, asked = ask(tmp_path, found, {REQ: REFUSED}, {})
    assert (asked, first.cleared) == ([REQ], frozenset())
    assert first.slot.keys() == {"rejections"}

    item = replace(GREET_ITEM, marks=(unmutable_mark(tmp_path),), statement="The system SHALL greet by name.")
    other, asked = ask(tmp_path, index(items=(item, PROSE_ITEM)), {REQ: CITED}, first.slot)
    assert (asked, other.cleared) == ([REQ], {REQ})

    without, _ = ask(tmp_path, index(items=(PROSE_ITEM,)), {}, other.slot, errors=())
    assert without.slot == first.slot

    for slot in (other.slot, without.slot):
        again, asked = ask(tmp_path, found, {REQ: CITED}, slot)
        assert (asked, again.cleared) == ([], frozenset())
        assert "the judge answered not-satisfied: it asserts nothing" in again.errors[0].message


# [utest->earnest-req-179]
@pytest.mark.parametrize(
    ("first", "second", "asked"),
    [(REFUSED, CITED, [REQ]), (CITED, REFUSED, [REQ, PROSE])],
    ids=["rejected first", "rejected last"],
)
def test_requirements_that_share_an_unmutable_question_share_its_rejection(tmp_path, first, second, asked):
    own = unmutable_mark(tmp_path)
    for folder in ("src", "tests"):
        write(tmp_path, f"{folder}/b.py", read(tmp_path, f"{folder}/a.py"))
    twin = replace(GREET_ITEM, id=PROSE_ID, line=21, marks=(replace(own, target=PROSE_ID),))
    tests = [code("tests/a.py", "utest->shop-req-1", 4), code("tests/b.py", "utest->shop-req-2", 4)]
    found = measured(
        build_index(Specs(items=(replace(GREET_ITEM, marks=(own,)), twin), project="shop"), tests),
        [Region(REQ_ID, "src/a.py", 1, 5), Region(PROSE_ID, "src/b.py", 1, 5)],
    )
    second = (*second[:2], "tests/b.py", 2)
    settled, subjects = ask(tmp_path, found, {REQ: first, PROSE: second}, {}, errors=(REQ, PROSE))
    assert subjects == asked
    assert not settled.cleared
    assert ["does not count: the judge answered not-satisfied" in each.message for each in settled.errors] == [True] * 2
    assert settled.slot.keys() == {"rejections"}


# [utest->earnest-req-179]
def test_a_check_that_ends_later_keeps_the_rejections_that_another_saved_meanwhile(tmp_path):
    rows = {name: {**answered("not-equivalent"), "question": name} for name in ("one", "two", "three")}
    late = reporter.Record(judge={"requirements": {}, "rejections": {MODEL: {"two": rows["two"]}}})
    held = {MODEL: {"one": rows["one"]}, "stub:another": {"three": rows["three"]}}
    reporter.write_record(tmp_path, reporter.Record(judge={"requirements": {}, "rejections": held}))
    reporter.write_record(tmp_path, late)
    both = {MODEL: {"one": rows["one"], "two": rows["two"]}, "stub:another": {"three": rows["three"]}}
    assert reporter.read_record(tmp_path).judge == {"requirements": {}, "rejections": both}
    preview = reporter.Record(judge={"requirements": {}}, scope="change:first")
    reporter.write_record(tmp_path, preview)
    assert reporter.read_record(tmp_path, "change:first") == preview
