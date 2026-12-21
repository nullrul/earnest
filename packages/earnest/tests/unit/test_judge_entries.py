"""Unit tests for the judge: the entry of each requirement in the record and what changed since it was written."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from earnest import judge, specs
from earnest.judge.change import Part, text_digest
from tests.judge_support import (
    GREET,
    GREET_ITEM,
    PROSE_ITEM,
    SPEC,
    STATEMENT,
    TAGGED,
    Counting,
    answer,
    ask,
    at,
    files_index,
    index,
    one,
    over,
    overridden,
    stub,
)


BOTH = [("shop-req-1", "implemented"), ("shop-req-1", "tested")]
HEAD, OLD = "a" * 40, "b" * 40
REWORDED = STATEMENT.replace("greet a member", "greet a member by name")
NEW_TEXT = replace(GREET_ITEM, statement=REWORDED)
OTHER_TEXT = replace(GREET_ITEM, statement="The system SHALL greet nobody.")
SCENARIOS = replace(GREET_ITEM, steps=(("a",), ("b",)))
EDITED_CODE = "line 1\nline 2\nchanged\nline 4\nline 5\n"
CODE_DIFF = "@@ -1,5 +1,5 @@\n line 1\n line 2\n-line 3\n+changed\n line 4\n line 5"


@pytest.fixture
def git(monkeypatch):
    """Stand for Git as the judge reads it, and keep what it was asked.

    `specs.head` gives `git.head`. `specs.items_at` gives the items that `git.files` holds for a commit and a spec path,
    and none for a pair that it does not hold.
    """
    seen = SimpleNamespace(head=None, files={}, heads=0, reads=[])

    def head(_root):
        seen.heads += 1
        return seen.head

    def items_at(_root, pairs):
        seen.reads.append(list(pairs))
        return tuple(seen.files.get(pair) for pair in pairs)

    monkeypatch.setattr(specs, "head", head)
    monkeypatch.setattr(specs, "items_at", items_at)
    return seen


def first(tmp_path, git, item=GREET_ITEM):
    """Judge `shop-req-1` while HEAD holds its text, so that its entry names HEAD; return the stub and the run."""
    git.head, git.files = HEAD, {(HEAD, SPEC): (item, PROSE_ITEM)}
    model = stub(tmp_path, {"shop-req-1": GREET})
    return model, ask(index(items=(item, PROSE_ITEM)), model, tmp_path)


def again(tmp_path, model, slot, item=GREET_ITEM, says=False):
    """Judge again from a slot with the item and the files as they are now; return the counting model and the run."""
    counted = Counting(model, says)
    return counted, ask(index(items=(item, PROSE_ITEM)), counted, tmp_path, slot)


def entry_of(slot):
    return slot["requirements"]["shop-req-1"]


def edited_slot(run, **changes):
    """Return a copy of the slot of a run with the entry of `shop-req-1` changed."""
    slot = deepcopy(run.slot)
    entry_of(slot).update(changes)
    return slot


def test_the_entry_holds_its_commit_text_model_prompt_regions_and_verdicts(tmp_path, git):
    model, run = first(tmp_path, git)
    assert run.slot == {
        "requirements": {
            "shop-req-1": {
                "commit": HEAD,
                "text": text_digest(GREET_ITEM),
                "model": model.id,
                "prompt": judge.PROMPT_HASH,
                "regions": [
                    {
                        "type": "impl",
                        "path": "src/a.py",
                        "first": 1,
                        "last": 5,
                        "text": "line 1\nline 2\nline 3\nline 4\nline 5",
                    },
                    {
                        "type": "utest",
                        "path": "tests/a.py",
                        "first": 1,
                        "last": 4,
                        "text": "line 1\nline 2\nline 3\nline 4",
                    },
                ],
                "verdicts": {
                    "implemented": {
                        "result": "satisfied",
                        "reasoning": "it does",
                        "location": {"file": "src/a.py", "line": 3},
                    },
                    "tested": {
                        "result": "satisfied",
                        "reasoning": "it does",
                        "location": {"file": "tests/a.py", "line": 3},
                    },
                },
            }
        }
    }


def test_the_slot_holds_an_entry_for_each_judged_requirement_and_no_other(tmp_path):
    stale = {"shop-req-9": {"commit": None}}
    run = ask(index(), stub(tmp_path, {"shop-req-1": GREET}), tmp_path, {"requirements": stale})
    assert list(run.slot["requirements"]) == ["shop-req-1"]


def test_the_entry_keeps_the_location_the_model_gave_and_the_finding_sits_at_the_heading(tmp_path):
    stray = answer("not-satisfied", file="/etc/passwd", line=3)
    run = ask(index(), stub(tmp_path, {"shop-req-1": {"implemented": stray, "tested": GREET["tested"]}}), tmp_path)
    assert entry_of(run.slot)["verdicts"]["implemented"]["location"] == {"file": "/etc/passwd", "line": 3}
    assert (one(run, "earnest/judge-not-satisfied").path, one(run, "earnest/judge-not-satisfied").line) == (SPEC, 9)


@pytest.mark.parametrize("removed", [False, True], ids=["the text is the same", "only a scenario was removed"])
def test_changed_code_asks_both_questions_with_the_changed_region_as_a_diff(tmp_path, git, removed):
    model, run = first(tmp_path, git, SCENARIOS)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    item = replace(SCENARIOS, steps=(("a",),)) if removed else SCENARIOS
    counted, _ = again(tmp_path, model, run.slot, item)
    assert counted.asked == BOTH
    assert counted.changes == []
    assert all(question.diffs == (Part("impl", "src/a.py", 1, 5, CODE_DIFF),) for question in counted.questions)


def no_entry(run):
    return {"requirements": {}}


def another_prompt(run):
    return edited_slot(run, prompt="sha256:" + "0" * 64)


def no_digest(run):
    slot = edited_slot(run)
    del entry_of(slot)["text"]
    return slot


def not_an_object(run):
    return {"requirements": {"shop-req-1": "junk"}}


def no_regions_list(run):
    return edited_slot(run, regions="junk")


@pytest.mark.parametrize(
    "slot_of",
    [no_entry, another_prompt, no_digest, not_an_object, no_regions_list],
    ids=["no entry", "another prompt", "no text digest", "an entry that is no object", "regions that are no list"],
)
def test_no_usable_entry_asks_both_questions_in_full_and_no_change_question(tmp_path, git, slot_of):
    model, run = first(tmp_path, git)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, _ = again(tmp_path, model, slot_of(run), NEW_TEXT)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)


def test_an_entry_of_another_model_is_no_usable_entry(tmp_path, git):
    _, run = first(tmp_path, git)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    other = stub(tmp_path, {"shop-req-1": GREET, "shop-req-4": {}})
    counted, _ = again(tmp_path, other, run.slot, NEW_TEXT)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)


def test_a_question_with_no_saved_verdict_is_asked_in_full_beside_one_asked_from_a_diff(tmp_path, git):
    git.head, git.files = HEAD, {(HEAD, SPEC): (GREET_ITEM, PROSE_ITEM)}
    model = stub(tmp_path, {"shop-req-1": GREET})
    run = ask(overridden(over("implemented", at(tmp_path), "the gateway greets")), model, tmp_path)
    assert list(entry_of(run.slot)["verdicts"]) == ["tested"]
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, _ = again(tmp_path, model, run.slot)
    implemented, tested = counted.questions
    assert (implemented.kind, implemented.diffs) == ("implemented", ())
    assert (tested.kind, tested.diffs) == ("tested", (Part("impl", "src/a.py", 1, 5, CODE_DIFF),))


def test_a_region_that_is_gone_is_sent_as_a_diff_that_removes_each_line(tmp_path, git):
    model, run = first(tmp_path, git)
    gone = {"type": "utest", "path": "tests/old.py", "first": 1, "last": 2, "text": "one\ntwo"}
    counted, _ = again(tmp_path, model, edited_slot(run, regions=[*entry_of(run.slot)["regions"], gone]))
    assert counted.asked == BOTH
    removal = (Part("utest", "tests/old.py", 1, 2, "@@ -1,2 +1,0 @@\n-one\n-two"),)
    assert all(question.gone == removal and question.diffs == () for question in counted.questions)


def test_a_retagged_region_is_sent_in_full_and_its_old_tag_as_a_diff_after_it(tmp_path, git):
    model, run = first(tmp_path, git)
    old = [
        {**region, "type": "itest"} if region["type"] == "utest" else region for region in entry_of(run.slot)["regions"]
    ]
    counted, _ = again(tmp_path, model, edited_slot(run, regions=old))
    text = judge.question_text(tmp_path, counted.questions[1])
    lines, gone = "line 1\nline 2\nline 3\nline 4", "@@ -1,4 +1,0 @@\n-line 1\n-line 2\n-line 3\n-line 4"
    tests = text.split("Test regions:\n")[1]
    assert tests.startswith(f"BEGIN {judge.digest(lines.encode())[7:23]} tests/a.py:1-4\n{lines}\nEND ")
    assert tests.endswith(
        f"BEGIN {judge.digest(gone.encode())[7:23]} tests/a.py:1-4 diff\n{gone}\nEND {judge.digest(gone.encode())[7:23]}\n"
    )


def test_a_saved_verdict_line_moves_with_its_region(tmp_path):
    found = files_index(tmp_path, TAGGED)
    model = stub(tmp_path, {"shop-req-1": {"implemented": answer(file="src/a.py", line=5), "tested": GREET["tested"]}})
    run = ask(found, model, tmp_path)
    moved = "import os\nimport sys\n\n\n" + TAGGED["src/a.py"].removeprefix("import os\n\n")
    counted = Counting(model)
    second = ask(
        files_index(tmp_path, {"src/a.py": moved}, [("src/a.py", 6, 7), ("src/b.py", 1, 2)]),
        counted,
        tmp_path,
        run.slot,
    )
    assert counted.asked == []
    assert entry_of(second.slot)["verdicts"]["implemented"]["location"] == {"file": "src/a.py", "line": 7}
    assert second.observations[0]["location"]["region"] == {"startLine": 7}


@pytest.mark.parametrize(
    ("entry", "current", "head", "files", "commit"),
    [
        (OLD, GREET_ITEM, HEAD, {(HEAD, SPEC): (GREET_ITEM,)}, HEAD),
        (OLD, GREET_ITEM, HEAD, {(HEAD, SPEC): (OTHER_TEXT,)}, OLD),
        (OLD, NEW_TEXT, HEAD, {(OLD, SPEC): (GREET_ITEM,), (HEAD, SPEC): (GREET_ITEM,)}, None),
        (OLD, NEW_TEXT, HEAD, {(OLD, SPEC): (GREET_ITEM,), (HEAD, SPEC): (NEW_TEXT,)}, HEAD),
        (OLD, GREET_ITEM, None, {}, OLD),
        (None, GREET_ITEM, HEAD, {(HEAD, SPEC): (GREET_ITEM,)}, HEAD),
        (None, GREET_ITEM, HEAD, {(HEAD, SPEC): (OTHER_TEXT,)}, None),
    ],
    ids=[
        "HEAD holds the judged text",
        "the old commit holds it and HEAD does not",
        "the text changed and neither commit holds it",
        "the text changed and HEAD holds it",
        "no Git, so the old commit stays",
        "no commit yet and HEAD holds the text",
        "no commit yet and HEAD holds another text",
    ],
)
def test_the_new_entry_names_head_when_it_holds_the_judged_text_else_the_old_commit_while_it_holds_it_else_none(
    tmp_path, git, *, entry, current, head, files, commit
):
    model, run = first(tmp_path, git)
    git.head, git.files = head, files
    _, second = again(tmp_path, model, edited_slot(run, commit=entry), current)
    assert entry_of(second.slot)["commit"] == commit


def test_a_check_reads_the_head_once_and_every_old_text_in_one_call(tmp_path, git):
    both = (GREET_ITEM, replace(PROSE_ITEM, shall=True))
    git.head, git.files = HEAD, {(HEAD, SPEC): both}
    model = stub(tmp_path, {"shop-req-1": GREET, "shop-req-2": {kind: answer(file="src/b.py") for kind in GREET}})
    run = ask(index(items=both), model, tmp_path)
    assert (git.heads, git.reads) == (1, [[(HEAD, SPEC)]])  # HEAD for the two new entries, one pair for their file
    ask(index(items=both), Counting(model), tmp_path, run.slot)
    assert (git.heads, len(git.reads)) == (2, 1)  # nothing changed, so no old text is read
    edited = (NEW_TEXT, replace(both[1], statement="Members SHALL get greeted by name."))
    ask(index(items=edited), Counting(model), tmp_path, run.slot)
    assert (git.heads, git.reads[1:]) == (3, [[(HEAD, SPEC)]])  # two changed texts, one commit and file, one read


def test_the_stub_answers_the_change_question_from_the_change_key(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"change": "yes"}, "shop-req-2": {"change": "no"}})
    assert (model.change(GREET_ITEM, NEW_TEXT), model.change(PROSE_ITEM, PROSE_ITEM)) == (True, False)


def test_a_stub_with_no_change_key_cannot_answer_the_change_question(tmp_path):
    model = stub(tmp_path, {"shop-req-1": GREET})
    with pytest.raises(judge.JudgeError, match="shop-req-1` change"):
        model.change(GREET_ITEM, NEW_TEXT)


def test_a_judge_slot_without_requirements_asks_every_question(tmp_path, git):
    model, _ = first(tmp_path, git)
    counted, _ = again(tmp_path, model, {"cache": {"old": 1}})
    assert counted.asked == BOTH


# [utest->earnest-req-26]
def test_the_same_text_and_the_same_regions_ask_nothing(tmp_path, git):
    model, run = first(tmp_path, git)
    counted, second = again(tmp_path, model, run.slot)
    assert (counted.asked, counted.changes) == ([], [])
    assert (second.slot, second.observations) == (run.slot, run.observations)


def test_only_the_test_changed_so_the_judge_gets_its_diff_once(tmp_path, git):
    model, run = first(tmp_path, git, SCENARIOS)
    (tmp_path / "tests/a.py").write_text("line 1\nnew check\nline 3\nline 4\n")
    counted, second = again(tmp_path, model, run.slot, SCENARIOS)
    assert (counted.asked, counted.changes) == (BOTH, [])
    change = Part("utest", "tests/a.py", 1, 4, "@@ -1,4 +1,4 @@\n line 1\n-line 2\n+new check\n line 3\n line 4")
    assert all(question.diffs == (change,) for question in counted.questions)

    repeated, third = again(tmp_path, model, second.slot, SCENARIOS)
    assert (repeated.asked, repeated.changes) == ([], [])
    assert (third.slot, third.observations) == (second.slot, second.observations)


# [utest->earnest-req-27]
def test_only_a_scenario_removed_with_the_same_code_asks_nothing_and_keeps_the_verdicts(tmp_path, git):
    model, run = first(tmp_path, git, SCENARIOS)
    item = replace(SCENARIOS, steps=(("a",),))
    counted, second = again(tmp_path, model, run.slot, item)
    assert (counted.asked, counted.changes) == ([], [])
    assert second.observations == run.observations
    assert entry_of(second.slot)["text"] == text_digest(item)
    assert entry_of(second.slot)["verdicts"] == entry_of(run.slot)["verdicts"]


def test_a_changed_statement_answered_no_with_the_same_code_asks_only_the_change_question(tmp_path, git):
    model, run = first(tmp_path, git)
    counted, second = again(tmp_path, model, run.slot, NEW_TEXT)
    assert counted.asked == []
    assert counted.changes == [(GREET_ITEM, NEW_TEXT)]
    assert second.observations == run.observations
    assert entry_of(second.slot)["text"] == text_digest(NEW_TEXT)
    assert entry_of(second.slot)["verdicts"] == entry_of(run.slot)["verdicts"]


@pytest.mark.parametrize(
    ("steps", "demand_changed"),
    [
        ((("WHEN entering", "THEN welcome"),), False),
        ((("WHEN entering", "THEN greet"), ("WHEN returning", "THEN greet by name")), True),
    ],
    ids=["reworded step", "added scenario"],
)
def test_a_scenario_edit_first_asks_about_only_the_old_and_new_text(tmp_path, git, steps, *, demand_changed):
    old = replace(GREET_ITEM, steps=(("WHEN entering", "THEN greet"),))
    new = replace(old, steps=steps)
    model, run = first(tmp_path, git, old)

    class ChangeFirst(Counting):
        def change(self, before, after):
            assert not self.asked
            return super().change(before, after)

    counted = ChangeFirst(model, demand_changed)
    second = ask(index(items=(new, PROSE_ITEM)), counted, tmp_path, run.slot)
    assert counted.changes == [(old, new)]
    assert counted.asked == (BOTH if demand_changed else [])
    if not demand_changed:
        assert second.observations == run.observations
    before, after = judge.change_text(*counted.changes[0]).split("Old text:\n")[1].split("New text:\n")
    for section, item in ((before, old), (after, new)):
        assert section.splitlines()[1:-1] == [
            STATEMENT,
            "",
            *"\n\n".join("\n".join(step) for step in item.steps).splitlines(),
        ]


# [utest->earnest-req-30]
@pytest.mark.parametrize(
    ("commit", "files"),
    [
        (None, {(HEAD, SPEC): (GREET_ITEM,)}),
        (HEAD, {}),
        (HEAD, {(HEAD, SPEC): (OTHER_TEXT,)}),
        (HEAD, {(HEAD, SPEC): (PROSE_ITEM,)}),
    ],
    ids=[
        "the entry has no commit",
        "Git cannot give the file",
        "the old text has another digest",
        "no old item has its id",
    ],
)
def test_a_changed_statement_with_no_old_text_is_judged_in_full_and_asks_no_change_question(
    tmp_path, git, commit, files
):
    model, run = first(tmp_path, git)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    git.files = files
    counted, _ = again(tmp_path, model, edited_slot(run, commit=commit), NEW_TEXT)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)


def test_old_steps_come_from_the_recorded_commit_even_when_head_has_the_new_steps(tmp_path, git):
    model, run = first(tmp_path, git, SCENARIOS)
    current = replace(SCENARIOS, steps=(("updated",), ("b",)))
    git.head = "c" * 40
    git.files[git.head, SPEC] = (current, PROSE_ITEM)
    counted, second = again(tmp_path, model, run.slot, current)
    assert counted.changes == [(SCENARIOS, current)]
    assert counted.asked == []
    assert entry_of(second.slot)["commit"] == git.head
    assert entry_of(second.slot)["text"] == text_digest(current)


# [utest->earnest-req-29]
@pytest.mark.parametrize("edited", [False, True], ids=["the code is the same", "the code changed"])
def test_a_changed_statement_answered_yes_asks_both_questions_with_every_region_in_full(tmp_path, git, edited):
    model, run = first(tmp_path, git)
    if edited:
        (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, _ = again(tmp_path, model, run.slot, NEW_TEXT, says=True)
    assert counted.changes == [(GREET_ITEM, NEW_TEXT)]
    assert counted.asked == BOTH
    assert all(question.diffs == () and question.item.statement == REWORDED for question in counted.questions)
    for question in counted.questions:
        text = judge.question_text(tmp_path, question)
        assert f"Statement:\n{REWORDED}\n" in text
        for path, last in (("src/a.py", 5), ("tests/a.py", 4)):
            current = (tmp_path / path).read_text().rstrip("\n")
            assert f" {path}:1-{last}\n{current}\nEND " in text


# [utest->earnest-req-28]
def test_a_changed_statement_answered_no_with_changed_code_asks_the_change_question_then_both_from_diffs(tmp_path, git):
    model, run = first(tmp_path, git)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, second = again(tmp_path, model, run.slot, NEW_TEXT)
    assert counted.changes == [(GREET_ITEM, NEW_TEXT)]
    assert counted.asked == BOTH
    assert all(question.diffs == (Part("impl", "src/a.py", 1, 5, CODE_DIFF),) for question in counted.questions)
    for question in counted.questions:
        text = judge.question_text(tmp_path, question)
        assert f"Statement:\n{REWORDED}\n" in text
        assert f" src/a.py:1-5 diff\n{CODE_DIFF}\nEND " in text
    saved = {part["path"]: part["text"] for part in entry_of(second.slot)["regions"]}
    assert saved["src/a.py"] == EDITED_CODE.rstrip("\n")


@pytest.mark.parametrize(
    ("edited", "diffs"),
    [(False, ()), (True, (Part("impl", "src/a.py", 1, 5, CODE_DIFF),))],
    ids=["the code is the same", "the code changed"],
)
def test_a_region_with_no_old_text_is_sent_in_full_and_counts_as_a_change(tmp_path, git, edited, diffs):
    model, run = first(tmp_path, git)
    held = [region for region in entry_of(run.slot)["regions"] if region["type"] != "utest"]
    if edited:
        (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, _ = again(tmp_path, model, edited_slot(run, regions=held))
    assert counted.asked == BOTH
    assert all(question.diffs == diffs for question in counted.questions)
    for question in counted.questions:
        text = judge.question_text(tmp_path, question)
        assert " tests/a.py:1-4\nline 1\nline 2\nline 3\nline 4\nEND " in text
