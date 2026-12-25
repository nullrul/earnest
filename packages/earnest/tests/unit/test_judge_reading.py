"""The judge's inputs: the selector, the file of canned answers, and the confirmed marks that lint shows."""

import hashlib
import json
from unittest.mock import patch

import pytest

from earnest import evidence, judge, specs
from earnest.index import build_index
from earnest.judge import equivalent
from tests.conftest import commit_all
from tests.judge_support import REQS, STATEMENT, TAGGED, answer, ask, files_index, index, one
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, requirement


REQ = "shop-req-1"
WHY = "Both versions agree for every input."
SOURCE = "def limit(n):\n    if n > 10:\n        return 10\n    return n\n"
MUTANT = evidence.Mutant(
    "src/limit.py",
    2,
    "limit.x_limit__mutmut_1",
    0,
    REQ,
    change=evidence.Change("limit", 1, SOURCE, SOURCE.replace("> 10", ">= 10")),
)
PASSING = {"implemented": answer(), "tested": answer(file="tests/a.py")}


def canned(folder, entry, name="verdicts.json"):
    """Write a file of canned answers about one requirement and return its path."""
    path = folder / name
    path.write_text(json.dumps({REQ: entry}), encoding="utf-8")
    return path


def loaded(folder, entry, name="verdicts.json"):
    """Load the stub model of those answers."""
    return judge.load_model(f"stub:{canned(folder, entry, name)}")


# No requirement says that a malformed file of canned answers stops the check, so these carry no tag.
@pytest.mark.parametrize(
    "entry",
    [
        [],
        {"reviewed": answer()},
        {"tested": answer(reasoning=5)},
        {"tested": answer(file=5)},
        {"tested": answer(line=2.5)},
        {"tested": answer(line=True)},
        {"tested": answer(reasoning="  ")},
        {"tested": {**answer(), "note": "x"}},
    ],
    ids=["no object", "unknown question", "reasoning", "file", "part of a line", "boolean line", "blank", "extra key"],
)
def test_answers_with_one_wrong_part_are_refused(tmp_path, entry):
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        loaded(tmp_path, entry)


# [utest->earnest-req-36]
def test_a_stub_selector_names_the_whole_path_after_its_first_colon(tmp_path):
    assert isinstance(loaded(tmp_path, {}, "canned:verdicts.json"), judge.Stub)


# [utest->earnest-req-36]
def test_a_selector_of_another_kind_never_reads_a_file_as_canned_answers(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    canned(tmp_path, {}, "model")
    with pytest.raises(judge.JudgeError, match="set EARNEST_JUDGE"):
        judge.load_model("anthropic:model")


# [utest->earnest-req-2]
def test_a_negative_answer_of_the_file_is_a_warning_at_the_line_that_it_cites(tmp_path):
    negative = answer("not-satisfied", line=1, reasoning="it greets no one")
    model = loaded(tmp_path, {**PASSING, "implemented": negative})
    found = one(ask(index(), model, tmp_path), "earnest/judge-not-satisfied")
    assert (found.level, found.path, found.line) == ("warning", "src/a.py", 1)
    assert "it greets no one" in found.message


# [utest->earnest-req-26]
def test_saved_verdicts_serve_only_the_file_of_answers_that_gave_them(tmp_path):
    first = loaded(tmp_path, PASSING)
    data = (tmp_path / "verdicts.json").read_bytes()
    slot = ask(index(), first, tmp_path).slot
    assert slot["requirements"][REQ]["model"] == f"stub:sha256:{hashlib.sha256(data).hexdigest()}"
    other = loaded(tmp_path, {**PASSING, "tested": answer(file="tests/a.py", reasoning="it still does")}, "other.json")
    with patch.object(judge.Stub, "ask", autospec=True, side_effect=judge.Stub.ask) as asked:
        ask(index(), first, tmp_path, slot)
        assert asked.call_count == 0
        ask(index(), other, tmp_path, slot)
        assert asked.call_count == 2


# [utest->earnest-req-27]
@pytest.mark.parametrize(("demands_more", "verdicts_asked"), [("yes", 2), ("no", 0)])
def test_the_answer_of_the_file_to_the_change_question_decides_the_verdict_questions(
    tmp_path, demands_more, verdicts_asked
):
    model = loaded(tmp_path, {**PASSING, "change": demands_more})
    before = files_index(tmp_path, TAGGED)
    commit_all(tmp_path)
    slot = ask(before, model, tmp_path).slot
    after = files_index(tmp_path, {"openspec/specs/greet/spec.md": REQS.replace(STATEMENT, f"{STATEMENT} Twice.")})
    with patch.object(judge.Stub, "ask", autospec=True, side_effect=judge.Stub.ask) as asked:
        ask(after, model, tmp_path, slot)
    assert asked.call_count == verdicts_asked


def settled_mark(root):
    """Mark MUTANT and settle it with a stub file that answers everything; return the index, the model and the result."""
    mark = f"Equivalent: {REQ} at {MUTANT.fingerprint}, both branches return ten"
    write(root, SPEC, HEAD + requirement(statement=f"The system SHALL work.\n\n{mark}\n"))
    write(root, "src/limit.py", SOURCE)
    confirmed = {MUTANT.fingerprint: {"result": "equivalent", "reasoning": WHY}}
    model = loaded(root, {**PASSING, "change": "no", "equivalent": confirmed})
    found = build_index(specs.read(root), [])
    return found, model, equivalent.settle(root, found, [MUTANT], model, {})


# [utest->earnest-req-61]
def test_a_confirmed_answer_of_the_file_settles_the_marked_mutant(tmp_path):
    _, _, settled = settled_mark(tmp_path)
    assert settled.confirmed == {(REQ, MUTANT.fingerprint)}


# [utest->earnest-req-62]
def test_the_record_shows_a_confirmed_mark_only_while_its_requirement_is_evidenced(tmp_path):
    found, model, settled = settled_mark(tmp_path)
    slot = {**settled.slot, "requirements": {REQ: {"model": model.id}}}
    (note,) = equivalent.recorded(found, {REQ: "evidenced"}, slot)
    assert (note.rule, note.path, note.line, note.subject) == ("earnest/equivalent", SPEC, 15, REQ)
    for part in ("if n > 10:", "if n >= 10:", "src/limit.py:2", "both branches return ten", model.id, WHY):
        assert part in note.message
    assert equivalent.recorded(found, {REQ: "traced"}, slot) == []
    assert equivalent.recorded(found, {REQ: "evidenced"}, {}) == []


# [utest->earnest-req-2]
def test_a_question_named_twice_cannot_let_the_later_answer_replace_the_earlier_one(tmp_path):
    negative, positive = json.dumps(answer("not-satisfied")), json.dumps(answer())
    path = tmp_path / "verdicts.json"
    path.write_text(f'{{"{REQ}": {{"tested": {negative}, "tested": {positive}}}}}', encoding="utf-8")
    with pytest.raises(judge.JudgeError, match="tested more than once"):
        judge.load_model(f"stub:{path}")
