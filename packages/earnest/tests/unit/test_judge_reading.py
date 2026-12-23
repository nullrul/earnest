"""The judge's inputs: the selector, the file of canned answers, and the confirmed marks that lint shows."""

import hashlib
import json

import pytest

from earnest import evidence, judge, specs
from earnest.index import build_index
from earnest.judge import equivalent
from tests.judge_support import GREET_ITEM, answer
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, requirement


REQ = "shop-req-1"
WHY = "Both versions agree for every input."
EVERY_ANSWER = {
    "implemented": answer("not-satisfied", file="src/a.py", line=1, reasoning="it greets no one"),
    "tested": answer(file="tests/a.py", line=2, reasoning="it checks the greeting"),
    "change": "yes",
    "equivalent": {"0123": {"result": "equivalent", "reasoning": WHY}},
}


def canned(folder, text, name="verdicts.json"):
    """Write a file of canned answers and return its path."""
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def refused(folder, entry):
    """Load a file whose one requirement holds entry, which the stub model must refuse."""
    path = canned(folder, json.dumps({REQ: entry}))
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        judge.load_model(f"stub:{path}", folder)


# [utest->earnest-req-36]
def test_a_stub_selector_names_the_whole_path_after_its_first_colon(tmp_path):
    path = canned(tmp_path, "{}", "canned:verdicts.json")
    assert isinstance(judge.load_model(f"stub:{path}", tmp_path), judge.Stub)


# [utest->earnest-req-36]
def test_a_selector_of_another_kind_never_reads_a_file_as_canned_answers(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    canned(tmp_path, "{}", "model")
    with pytest.raises(judge.JudgeError, match="set EARNEST_JUDGE"):
        judge.load_model("anthropic:model", tmp_path)


# [utest->earnest-req-2]
# [utest->earnest-req-26]
# [utest->earnest-req-27]
# [utest->earnest-req-61]
def test_the_stub_gives_each_answer_that_its_file_holds_and_is_named_after_the_file(tmp_path):
    path = canned(tmp_path, json.dumps({REQ: EVERY_ANSWER}))
    model = judge.load_model(f"stub:{path}", tmp_path)
    assert model.id == f"stub:sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"
    assert model.ask(judge.Question(GREET_ITEM, "implemented", {})) == judge.Verdict(
        "not-satisfied", "it greets no one", "src/a.py", 1
    )
    assert model.ask(judge.Question(GREET_ITEM, "tested", {})) == judge.Verdict(
        "satisfied", "it checks the greeting", "tests/a.py", 2
    )
    assert model.change(GREET_ITEM, GREET_ITEM) is True
    assert model.equivalent(REQ, "0123", "") == ("equivalent", WHY)


# [utest->earnest-req-2]
def test_a_question_named_twice_cannot_let_the_later_answer_replace_the_earlier_one(tmp_path):
    negative, positive = json.dumps(answer("not-satisfied")), json.dumps(answer())
    path = canned(tmp_path, f'{{"{REQ}": {{"tested": {negative}, "tested": {positive}}}}}')
    with pytest.raises(judge.JudgeError, match="tested more than once"):
        judge.load_model(f"stub:{path}", tmp_path)


# [utest->earnest-req-2]
@pytest.mark.parametrize("entry", [[], {"reviewed": answer()}], ids=["no object", "unknown question"])
def test_an_entry_that_is_not_the_answers_to_known_questions_is_refused(tmp_path, entry):
    refused(tmp_path, entry)


# [utest->earnest-req-2]
@pytest.mark.parametrize(
    "damage",
    [
        {"result": "maybe"},
        {"reasoning": 5},
        {"location": ["src/a.py", 3]},
        {"location": {"file": 5, "line": 3}},
        {"location": {"file": "src/a.py", "line": "3"}},
        {"location": {"file": "src/a.py", "line": 2.5}},
        {"location": {"file": "src/a.py", "line": True}},
        {"location": {"file": "src/a.py", "line": 0}},
    ],
    ids=["result", "reasoning", "location", "file", "text line", "part of a line", "boolean line", "line zero"],
)
def test_a_verdict_with_one_wrong_part_is_refused(tmp_path, damage):
    refused(tmp_path, {"tested": answer() | damage})


def settled_mark(root):
    """Settle one marked mutant with the stub; return the index and the judge slot that a check would save."""
    source = "def limit(n):\n    if n > 10:\n        return 10\n    return n\n"
    change = evidence.Change("limit", 1, source, source.replace("> 10", ">= 10"))
    mutant = evidence.Mutant("src/limit.py", 2, "limit.x_limit__mutmut_1", 0, REQ, change=change)
    mark = f"Equivalent: {REQ} at {mutant.fingerprint}, both branches return ten"
    write(root, SPEC, HEAD + requirement(statement=f"The system SHALL work.\n\n{mark}\n"))
    write(root, "src/limit.py", source)
    index = build_index(specs.read(root), [])
    model = judge.Stub("stub:sha256:1", {}, {}, {REQ: {mutant.fingerprint: {"result": "equivalent", "reasoning": WHY}}})
    found = equivalent.settle(root, index, [mutant], model, {})
    return index, {**found.slot, "requirements": {REQ: {"model": model.id}}}


# [utest->earnest-req-62]
def test_the_record_shows_a_confirmed_mark_only_while_its_requirement_is_evidenced(tmp_path):
    index, slot = settled_mark(tmp_path)
    (note,) = equivalent.recorded(index, {REQ: "evidenced"}, slot)
    assert (note.rule, note.path, note.subject) == ("earnest/equivalent", SPEC, REQ)
    for part in ("if n > 10:", "if n >= 10:", "src/limit.py:2", "both branches return ten", "stub:sha256:1", WHY):
        assert part in note.message
    assert equivalent.recorded(index, {REQ: "traced"}, slot) == []
    assert equivalent.recorded(index, {REQ: "evidenced"}, {}) == []
