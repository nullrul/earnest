"""Unit tests for the judge: the entry of each requirement in the record and what changed since it was written."""

import json
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from earnest import cli, coverage, evidence, judge, reporter, specs
from earnest.judge.change import Part, text_digest
from earnest.reporter import Record
from tests.bdd_support import pair
from tests.judge_support import (
    GREET,
    GREET_ITEM,
    LEVELS,
    PROSE_ITEM,
    SPEC,
    STATEMENT,
    TAGGED,
    Counting,
    answer,
    ask,
    at,
    cli_result,
    compared,
    fake_claude,
    files_index,
    index,
    one,
    over,
    overridden,
    stub,
    write_code,
)
from tests.sarif import sarif_run


BOTH = [("shop-req-1", "implemented"), ("shop-req-1", "tested")]
HEAD, OLD = "a" * 40, "b" * 40
REWORDED = STATEMENT.replace("greet a member", "greet a member by name")
NEW_TEXT = replace(GREET_ITEM, statement=REWORDED)
OTHER_TEXT = replace(GREET_ITEM, statement="The system SHALL greet nobody.")
SCENARIO_IDS = ("shop-scn-3", "shop-scn-1")
STATEMENT_ONLY_PROMPT = "sha256:f4c650a3cecf976ad0e78dc9f873b9ed6b33b653e8199a6639cf9315208c6d10"
EDITED_CODE = "line 1\nline 2\nchanged\nline 4\nline 5\n"
CODE_DIFF = "@@ -1,5 +1,5 @@\n line 1\n line 2\n-line 3\n+changed\n line 4\n line 5"
SELECTOR = "claude-code:claude-sonnet-4-5-20250929"
OTHER_SELECTOR = "claude-code:claude-haiku-4-5-20251001"
SDK_SELECTOR = "anthropic:claude-sonnet-4-5-20250929"


@pytest.fixture
def scenarios():
    return replace(GREET_ITEM, steps=(("a",), ("b",)), scenario_ids=SCENARIO_IDS)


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


def assert_requirement(text, item):
    payload = item.statement + "".join("\n\n" + "\n".join(steps) for steps in item.steps)
    tag = judge.digest(payload.encode())[7:23]
    assert f"\nRequirement:\nBEGIN {tag} requirement\n{payload}\nEND {tag}\nCode regions:\n" in text


def assert_full_questions(tmp_path, counted, item):
    assert counted.asked == BOTH
    for question in counted.questions:
        assert question.diffs == question.gone == ()
        text = judge.question_text(tmp_path, question)
        assert_requirement(text, item)
        for path, last in (("src/a.py", 5), ("tests/a.py", 4)):
            current = (tmp_path / path).read_text().rstrip("\n")
            assert f" {path}:1-{last}\n{current}\nEND " in text


def test_the_entry_holds_its_commit_text_model_prompt_regions_and_verdicts(tmp_path, git):
    model, run = first(tmp_path, git)
    assert run.slot == {
        "requirements": {
            "shop-req-1": {
                "commit": HEAD,
                "text": text_digest(GREET_ITEM),
                "model": model.id,
                "prompt": judge.PROMPT_HASH,
                "schema": judge.SCHEMA_HASH,
                "scope": "main",
                "scenario_ids": [],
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


@pytest.fixture
def version_three(tmp_path):
    """Build the original six-field entry without relying on the current writer or its digest rules."""
    write_code(tmp_path)
    model = stub(tmp_path, {"shop-req-1": GREET})
    entry = {
        "commit": OLD,
        "text": judge.digest(f"{STATEMENT}\n\na\n\nb".encode()),
        "model": model.id,
        "prompt": "sha256:668751f9f5b601ac28b0d1f46457972a6e1b63ef0ba828dc0d90638387388f53",
        "regions": [
            {"type": kind, "path": path, "first": 1, "last": last, "text": (tmp_path / path).read_text().rstrip("\n")}
            for kind, path, last in (("impl", "src/a.py", 5), ("utest", "tests/a.py", 4))
        ],
        "verdicts": deepcopy(GREET),
    }
    return Counting(model), Record(version=3, judge={"requirements": {"shop-req-1": entry}})


# [utest->earnest-req-34]
def test_version_three_verifies_ids_at_the_saved_commit_and_version_four_then_needs_no_git(
    tmp_path, git, scenarios, version_three
):
    assert judge.SCHEMA_HASH == "sha256:67a07a2758603e802bfb48e7d7263547fbe87d9b84de7b152f5335e066542f16"
    counted, record = version_three
    entry_of(record.judge)["review"] = {"scenario": SCENARIO_IDS[0]}
    git.head, git.files = OLD, {(OLD, SPEC): (scenarios,)}
    migrated = judge.judge(index(items=(scenarios, PROSE_ITEM)), LEVELS, counted, tmp_path, record)
    assert git.reads == [[(OLD, SPEC)]]
    assert (counted.asked, counted.changes) == ([], [])
    assert [each["question"] for each in migrated.observations] == ["implemented", "tested"]
    assert entry_of(migrated.slot) == {
        **entry_of(record.judge),
        "scope": "main",
        "schema": judge.SCHEMA_HASH,
        "scenario_ids": list(SCENARIO_IDS),
    }

    git.head, git.files, git.reads = None, {}, []
    repeated, run = again(tmp_path, counted.model, migrated.slot, scenarios)
    assert (repeated.asked, repeated.changes, git.reads) == ([], [], [])
    assert (run.slot, run.observations) == (migrated.slot, migrated.observations)


@pytest.mark.parametrize(
    ("commit", "historical"),
    [
        pytest.param(None, None, id="no saved commit"),
        pytest.param(OLD, None, id="missing file"),
        pytest.param(OLD, {"id": PROSE_ITEM.id}, id="another requirement"),
        pytest.param(OLD, {"statement": REWORDED}, id="wrong digest"),
        pytest.param(OLD, {"scenario_ids": ("shop-scn-4", "shop-scn-1")}, id="same text but another ID"),
    ],
)
def test_version_three_cannot_infer_ids_from_a_matching_current_head(
    tmp_path, git, scenarios, version_three, *, commit, historical
):
    counted, record = version_three
    entry_of(record.judge)["commit"] = commit
    git.head, git.files = HEAD, {(HEAD, SPEC): (scenarios,)}
    if historical is not None:
        git.files[OLD, SPEC] = (replace(scenarios, **historical),)
    run = judge.judge(index(items=(scenarios, PROSE_ITEM)), LEVELS, counted, tmp_path, record)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)
    assert entry_of(run.slot)["scenario_ids"] == list(SCENARIO_IDS)


def test_version_three_cannot_inherit_a_new_answer_schema(tmp_path, git, scenarios, version_three, monkeypatch):
    counted, record = version_three
    git.head, git.files = OLD, {(OLD, SPEC): (scenarios,)}
    monkeypatch.setattr(judge, "SCHEMA_HASH", judge.digest(b"another schema"))
    judge.judge(index(items=(scenarios, PROSE_ITEM)), LEVELS, counted, tmp_path, record)
    assert (counted.asked, counted.changes) == (BOTH, [])


# [utest->earnest-req-26]
@pytest.mark.parametrize("version", [3, 4])
def test_statement_only_prompt_forces_full_judgement_once(tmp_path, git, scenarios, version_three, version):
    counted, record = version_three
    git.head, git.files = OLD, {(OLD, SPEC): (scenarios,)}
    found = index(items=(scenarios, PROSE_ITEM))
    if version == 4:
        migrated = judge.judge(found, LEVELS, counted, tmp_path, record)
        record = Record(version=4, judge=migrated.slot)

    # Prove this exact entry would otherwise be reusable, including the recovered version 3 IDs.
    compatible = judge.judge(found, LEVELS, counted, tmp_path, record)
    assert (counted.asked, counted.changes) == ([], [])
    assert entry_of(compatible.slot)["verdicts"] == GREET

    entry_of(record.judge)["prompt"] = STATEMENT_ONLY_PROMPT
    refreshed = judge.judge(found, LEVELS, counted, tmp_path, record)
    assert counted.changes == []
    assert_full_questions(tmp_path, counted, scenarios)
    assert entry_of(refreshed.slot)["prompt"] == judge.PROMPT_HASH != STATEMENT_ONLY_PROMPT

    repeated, cached = again(tmp_path, counted.model, refreshed.slot, scenarios)
    assert (repeated.asked, repeated.changes) == ([], [])
    assert (cached.slot, cached.observations) == (refreshed.slot, refreshed.observations)


@pytest.mark.parametrize("key", ["scope", "schema", "scenario_ids", "prompt", "model", "regions"])
def test_a_version_four_entry_missing_a_key_cannot_use_version_three_defaults(tmp_path, git, scenarios, key):
    model, run = first(tmp_path, git, scenarios)
    slot = edited_slot(run)
    del entry_of(slot)[key]
    counted, _ = again(tmp_path, model, slot, scenarios)
    assert (counted.asked, counted.changes) == (BOTH, [])


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"scope": "another-change"}, id="scope"),
        pytest.param({"schema": judge.digest(b"another schema")}, id="schema"),
        pytest.param({"scenario_ids": ["shop-scn-4", "shop-scn-1"]}, id="replaced scenario"),
        pytest.param({"scenario_ids": list(reversed(SCENARIO_IDS))}, id="IDs exchanged between steps"),
    ],
)
@pytest.mark.parametrize("edited", [False, True], ids=["unchanged regions", "diff available"])
def test_incompatible_history_forces_full_questions(tmp_path, git, scenarios, changes, *, edited):
    model, run = first(tmp_path, git, scenarios)
    if edited:
        (tmp_path / "src/a.py").write_text(EDITED_CODE)
    counted, second = again(tmp_path, model, edited_slot(run, **changes), scenarios)
    assert counted.changes == []
    assert_full_questions(tmp_path, counted, scenarios)
    assert entry_of(second.slot)["scenario_ids"] == list(SCENARIO_IDS)


# [utest->earnest-req-26]
def test_exchanging_scenario_ids_requires_full_judgement_despite_a_wording_edit(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    wording = STATEMENT.replace("greet a member", "say hello to a member")
    assert wording != STATEMENT
    current = replace(scenarios, statement=wording, scenario_ids=SCENARIO_IDS[::-1])
    counted, second = again(tmp_path, model, run.slot, current, says=False)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)
    assert entry_of(second.slot)["scenario_ids"] == list(current.scenario_ids)


def test_rewording_a_third_scenario_cannot_hide_two_exchanged_bodies(tmp_path, git, scenarios):
    original = replace(scenarios, steps=(*scenarios.steps, ("THEN greet",)), scenario_ids=(*SCENARIO_IDS, "shop-scn-2"))
    model, run = first(tmp_path, git, original)
    current = replace(original, steps=(*scenarios.steps[::-1], ("THEN say hello",)))
    counted, second = again(tmp_path, model, run.slot, current, says=False)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)
    assert entry_of(second.slot)["text"] == text_digest(current)


def test_unchanged_duplicates_cannot_hide_exchanged_scenario_bodies(tmp_path, git, scenarios):
    original = replace(scenarios, steps=scenarios.steps * 2, scenario_ids=(*SCENARIO_IDS, "shop-scn-2", "shop-scn-4"))
    model, run = first(tmp_path, git, original)
    current = replace(original, steps=scenarios.steps[::-1] + scenarios.steps)
    counted, second = again(tmp_path, model, run.slot, current, says=False)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert all(question.diffs == () for question in counted.questions)
    assert entry_of(second.slot)["text"] == text_digest(current)


def test_a_replacement_scenario_cannot_inherit_the_old_entry_extension(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    slot = edited_slot(run, review={"scenario": SCENARIO_IDS[0]})
    current = replace(scenarios, scenario_ids=("shop-scn-4", SCENARIO_IDS[1]))
    counted, second = again(tmp_path, model, slot, current)
    assert (counted.asked, counted.changes) == (BOTH, [])
    assert entry_of(second.slot)["scenario_ids"] == list(current.scenario_ids)
    assert "review" not in entry_of(second.slot)


def test_rewording_and_reordering_keep_a_compatible_entry_extension(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    review = {"scenario": SCENARIO_IDS[0]}
    current = replace(scenarios, statement=REWORDED, steps=scenarios.steps[::-1], scenario_ids=SCENARIO_IDS[::-1])
    counted, second = again(tmp_path, model, edited_slot(run, review=review), current, says=False)
    assert (counted.asked, counted.changes) == ([], [compared(scenarios, current)])
    assert entry_of(second.slot)["review"] == review


def test_reordering_scenarios_with_their_ids_keeps_the_verdicts(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    current = replace(scenarios, steps=scenarios.steps[::-1], scenario_ids=SCENARIO_IDS[::-1])
    counted, second = again(tmp_path, model, run.slot, current, says=False)
    assert counted.asked == []
    assert second.observations == run.observations
    assert entry_of(second.slot)["scenario_ids"] == list(current.scenario_ids)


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
def test_changed_code_asks_both_questions_with_the_changed_region_as_a_diff(tmp_path, git, scenarios, removed):
    model, run = first(tmp_path, git, scenarios)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    item = replace(scenarios, steps=(("a",),), scenario_ids=SCENARIO_IDS[:1]) if removed else scenarios
    counted, _ = again(tmp_path, model, run.slot, item)
    assert counted.asked == BOTH
    assert counted.changes == []
    assert all(question.diffs == (Part("impl", "src/a.py", 1, 5, CODE_DIFF),) for question in counted.questions)
    for question in counted.questions:
        assert_requirement(judge.question_text(tmp_path, question), item)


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
    assert (model.change("shop-req-1", ""), model.change("shop-req-2", "")) == (True, False)


def test_a_stub_with_no_change_key_cannot_answer_the_change_question(tmp_path):
    model = stub(tmp_path, {"shop-req-1": GREET})
    with pytest.raises(judge.JudgeError, match="shop-req-1` change"):
        model.change("shop-req-1", "")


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


def test_only_the_test_changed_so_the_judge_gets_its_diff_once(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    (tmp_path / "tests/a.py").write_text("line 1\nnew check\nline 3\nline 4\n")
    counted, second = again(tmp_path, model, run.slot, scenarios)
    assert (counted.asked, counted.changes) == (BOTH, [])
    change = Part("utest", "tests/a.py", 1, 4, "@@ -1,4 +1,4 @@\n line 1\n-line 2\n+new check\n line 3\n line 4")
    assert all(question.diffs == (change,) for question in counted.questions)

    repeated, third = again(tmp_path, model, second.slot, scenarios)
    assert (repeated.asked, repeated.changes) == ([], [])
    assert (third.slot, third.observations) == (second.slot, second.observations)


# [utest->earnest-req-27]
def test_only_a_scenario_removed_with_the_same_code_asks_nothing_and_keeps_the_verdicts(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    item = replace(scenarios, steps=(("a",),), scenario_ids=SCENARIO_IDS[:1])
    counted, second = again(tmp_path, model, run.slot, item)
    assert (counted.asked, counted.changes) == ([], [])
    assert second.observations == run.observations
    assert entry_of(second.slot)["text"] == text_digest(item)
    assert entry_of(second.slot)["scenario_ids"] == list(SCENARIO_IDS[:1])
    assert entry_of(second.slot)["verdicts"] == entry_of(run.slot)["verdicts"]


# [utest->earnest-req-27]
@pytest.mark.parametrize(("kind", "path"), [("implemented", "src/a.py"), ("tested", "tests/a.py")])
def test_negative_verdict_survives_an_unchanged_run_and_verified_scenario_removal(tmp_path, git, scenarios, kind, path):
    git.head, git.files = HEAD, {(HEAD, SPEC): (scenarios,)}
    verdicts = {**GREET, kind: answer("not-satisfied", file=path, reasoning="missing greeting")}
    model = stub(tmp_path, {"shop-req-1": verdicts})
    original = ask(index(items=(scenarios, PROSE_ITEM)), model, tmp_path)
    assert one(original, "earnest/judge-not-satisfied").path == path
    git.reads.clear()

    unchanged, same = again(tmp_path, model, original.slot, scenarios)
    assert (unchanged.asked, unchanged.changes, git.reads) == ([], [], [])
    current = replace(scenarios, steps=scenarios.steps[:1], scenario_ids=SCENARIO_IDS[:1])
    removed, reduced = again(tmp_path, model, same.slot, current)
    assert (removed.asked, removed.changes, git.reads) == ([], [], [[(HEAD, SPEC)]])
    for run in (same, reduced):
        assert entry_of(run.slot)["verdicts"] == verdicts
        assert run.observations == original.observations
        assert run.findings == original.findings
        assert run.levels["shop-req-1"] == "traced"


@pytest.mark.parametrize("version", [3, 4])
def test_scenario_removal_keeps_verdicts_but_drops_the_removed_scenario_review(
    tmp_path, git, scenarios, version_three, version
):
    counted, record = version_three
    git.head, git.files = OLD, {(OLD, SPEC): (scenarios,)}
    if version == 4:
        migrated = judge.judge(index(items=(scenarios, PROSE_ITEM)), LEVELS, counted, tmp_path, record)
        record = Record(version=4, judge=migrated.slot)
        git.reads.clear()
    entry_of(record.judge)["review"] = {"scenario": SCENARIO_IDS[1]}
    current = replace(scenarios, steps=scenarios.steps[:1], scenario_ids=SCENARIO_IDS[:1])
    run = judge.judge(index(items=(current, PROSE_ITEM)), LEVELS, counted, tmp_path, record)
    assert git.reads == [[(OLD, SPEC)]]
    assert (counted.asked, counted.changes) == ([], [])
    assert entry_of(run.slot)["scenario_ids"] == list(current.scenario_ids)
    assert entry_of(run.slot)["verdicts"] == entry_of(record.judge)["verdicts"]
    assert "review" not in entry_of(run.slot)


def test_removing_a_scenario_and_transferring_its_steps_to_a_survivor_requires_a_change_question(
    tmp_path, git, scenarios
):
    model, run = first(tmp_path, git, scenarios)
    current = replace(scenarios, steps=(("a",),), scenario_ids=SCENARIO_IDS[1:])
    counted, _ = again(tmp_path, model, run.slot, current, says=True)
    assert counted.changes == [compared(scenarios, current)]
    assert counted.asked == BOTH


def test_a_changed_statement_answered_no_with_the_same_code_asks_only_the_change_question(tmp_path, git):
    model, run = first(tmp_path, git)
    counted, second = again(tmp_path, model, run.slot, NEW_TEXT)
    assert counted.asked == []
    assert counted.changes == [compared(GREET_ITEM, NEW_TEXT)]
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
    old = replace(GREET_ITEM, steps=(("WHEN entering", "THEN greet"),), scenario_ids=SCENARIO_IDS[:1])
    new = replace(old, steps=steps, scenario_ids=SCENARIO_IDS[: len(steps)])
    model, run = first(tmp_path, git, old)

    class ChangeFirst(Counting):
        def change(self, subject, text):
            assert not self.asked
            return super().change(subject, text)

    counted = ChangeFirst(model, demand_changed)
    second = ask(index(items=(new, PROSE_ITEM)), counted, tmp_path, run.slot)
    assert counted.changes == [compared(old, new)]
    assert counted.asked == (BOTH if demand_changed else [])
    if demand_changed:
        assert_full_questions(tmp_path, counted, new)
    else:
        assert second.observations == run.observations
    before, after = counted.changes[0][1].split("Old text:\n")[1].split("New text:\n")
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
    assert counted.changes == []
    assert_full_questions(tmp_path, counted, NEW_TEXT)


def test_old_steps_come_from_the_recorded_commit_even_when_head_has_the_new_steps(tmp_path, git, scenarios):
    model, run = first(tmp_path, git, scenarios)
    current = replace(scenarios, steps=(("updated",), ("b",)))
    git.head = "c" * 40
    git.files[git.head, SPEC] = (current, PROSE_ITEM)
    counted, second = again(tmp_path, model, run.slot, current)
    assert counted.changes == [compared(scenarios, current)]
    assert counted.asked == []
    assert entry_of(second.slot)["commit"] == git.head
    assert entry_of(second.slot)["text"] == text_digest(current)


# [utest->earnest-req-29]
@pytest.mark.parametrize("edited", [False, True], ids=["the code is the same", "the code changed"])
def test_a_changed_statement_answered_yes_asks_both_questions_with_every_region_in_full(
    tmp_path, git, scenarios, edited
):
    model, run = first(tmp_path, git, scenarios)
    if edited:
        (tmp_path / "src/a.py").write_text(EDITED_CODE)
    current = replace(scenarios, statement=REWORDED)
    counted, _ = again(tmp_path, model, run.slot, current, says=True)
    assert counted.changes == [compared(scenarios, current)]
    assert_full_questions(tmp_path, counted, current)


# [utest->earnest-req-28]
def test_a_changed_statement_answered_no_with_changed_code_asks_the_change_question_then_both_from_diffs(
    tmp_path, git, scenarios
):
    model, run = first(tmp_path, git, scenarios)
    (tmp_path / "src/a.py").write_text(EDITED_CODE)
    current = replace(scenarios, statement=REWORDED)
    counted, second = again(tmp_path, model, run.slot, current)
    assert counted.changes == [compared(scenarios, current)]
    assert counted.asked == BOTH
    assert all(question.diffs == (Part("impl", "src/a.py", 1, 5, CODE_DIFF),) for question in counted.questions)
    for question in counted.questions:
        text = judge.question_text(tmp_path, question)
        assert_requirement(text, current)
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


@pytest.fixture
def offline_cli(tmp_path, monkeypatch, git):
    fake = fake_claude(tmp_path, monkeypatch)
    root = tmp_path / "project"
    root.mkdir()
    model = judge.load_model(SELECTOR)
    assert fake.calls == []
    yield fake, root, model
    fake.sdk.assert_not_called()


def single_request(calls, *keys):
    assert [call["kind"] for call in calls] == ["status", "print"]
    request = calls[1]
    args = request["argv"]
    schema = json.loads(args[args.index("--json-schema") + 1])
    assert set(schema["required"]) == schema["properties"].keys() == set(keys)
    for kind in GREET:
        assert request["stdin"].count(f"\nQuestion: {kind}\n") == int(kind in keys)
    return request["stdin"]


@pytest.fixture
def cli_history(offline_cli, git, scenarios):
    fake, root, model = offline_cli
    git.head, git.files = HEAD, {(HEAD, SPEC): (scenarios, PROSE_ITEM)}
    fake.configure(cli_result(GREET))
    run = ask(index(items=(scenarios, PROSE_ITEM)), model, root)
    single_request(fake.calls, "implemented", "tested")
    entry = entry_of(run.slot)
    assert entry["model"] == SELECTOR
    assert entry["schema"] == judge.CLI_SCHEMA_HASH != judge.SCHEMA_HASH
    assert entry["verdicts"] == GREET
    return run


# [utest->earnest-req-35]
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"model": OTHER_SELECTOR}, id="different requested model"),
        pytest.param({"model": SDK_SELECTOR, "schema": judge.SCHEMA_HASH}, id="retired SDK"),
        pytest.param({"model": "stub:sha256:" + "a" * 64, "schema": judge.SCHEMA_HASH}, id="stub"),
        pytest.param({"schema": judge.SCHEMA_HASH}, id="offline schema on a CLI entry"),
        pytest.param({"prompt": STATEMENT_ONLY_PROMPT}, id="old prompt"),
        pytest.param({"scope": "another-change"}, id="different scope"),
        pytest.param({"scenario_ids": list(reversed(SCENARIO_IDS))}, id="exchanged IDs"),
    ],
)
def test_incompatible_cli_history_requires_one_full_pair_even_when_a_diff_exists(
    offline_cli, cli_history, scenarios, changes
):
    fake, root, model = offline_cli
    found = index(items=(scenarios, PROSE_ITEM))
    (root / "src/a.py").write_text(EDITED_CODE)
    slot = edited_slot(cli_history, review={"untrusted": True}, **changes)
    run = ask(found, model, root, slot)
    prompt = single_request(fake.calls[2:], "implemented", "tested")
    for question in judge.questions(found, LEVELS):
        assert judge.question_text(root, question) in prompt
    assert CODE_DIFF not in prompt
    entry = entry_of(run.slot)
    assert "review" not in entry
    assert entry["model"] == SELECTOR
    assert entry["schema"] == judge.CLI_SCHEMA_HASH
    assert entry["scenario_ids"] == list(SCENARIO_IDS)
    assert ask(found, model, root, run.slot).observations == run.observations
    assert len(fake.calls) == 4


# [utest->earnest-req-35]
def test_verified_version_three_text_cannot_supply_cli_verdicts_even_with_the_requested_selector(
    offline_cli, git, scenarios, version_three
):
    fake, root, model = offline_cli
    _, record = version_three
    entry_of(record.judge)["model"] = SELECTOR
    git.head, git.files = OLD, {(OLD, SPEC): (scenarios,)}
    write_code(root)
    fake.configure(cli_result(GREET))
    found = index(items=(scenarios, PROSE_ITEM))
    run = judge.judge(found, LEVELS, model, root, record)
    prompt = single_request(fake.calls, "implemented", "tested")
    for question in judge.questions(found, LEVELS):
        assert judge.question_text(root, question) in prompt
    assert entry_of(run.slot)["schema"] == judge.CLI_SCHEMA_HASH


# [utest->earnest-req-5]
def test_read_only_lint_credits_version_four_cli_history_only_with_the_matching_route_marker(
    offline_cli, monkeypatch, capsys
):
    fake, root, model = offline_cli
    pair(root, "shop-scn-1", "A member logs in", imports="from src.a import greet", assertion="assert greet() == 1")
    files = {
        SPEC: TAGGED[SPEC].partition("### Requirement: Prose")[0],
        "src/a.py": TAGGED["src/a.py"],
        "tests/test_a.py": "from src.a import greet\n\n# [utest->shop-req-1]\ndef test_greet():\n    assert greet() == 1\n",
    }
    inputs = files_index(root, files, covered=[])
    required = evidence.required_cases(root, inputs)
    measured = coverage.discover(root, inputs, required)
    assert not evidence.validate(root, evidence.input_version(root), required, measured).blocked
    found = measured.index
    assert [str(case.scenario) for case in found.bdd_nodes] == ["shop-scn-1"]
    fake.configure(cli_result({"implemented": answer(line=5), "tested": answer(file="tests/test_a.py", line=5)}))
    run = ask(found, model, root)
    single_request(fake.calls, "implemented", "tested")
    key = evidence._KeyInputs(root, found, evidence.tool()).key(found.defined[GREET_ITEM.id.key])
    held = {"shop-req-1": {"result": "passed", "key": key}}
    monkeypatch.chdir(root)
    monkeypatch.setattr(judge, "load_model", lambda *_: pytest.fail("lint loaded a model"))
    for changes, expected in (
        ({}, "evidenced"),
        ({"schema": judge.SCHEMA_HASH}, "traced"),
        ({"model": SDK_SELECTOR}, "traced"),
        ({"model": "stub:sha256:" + "a" * 64}, "traced"),
        ({"prompt": STATEMENT_ONLY_PROMPT}, "traced"),
        ({"scope": "another-change"}, "traced"),
        ({"scenario_ids": ["shop-scn-99"]}, "traced"),
    ):
        reporter.write_record(root, Record(judge=edited_slot(run, **changes), evidence=held))
        path = root / reporter.RECORD
        before = path.read_bytes()
        assert reporter.read_record(root).version == 4
        status = cli.main(["lint"])
        output = capsys.readouterr()
        assert status == 0, output.err
        assert sarif_run(output.out)["properties"]["traceLevels"]["shop-req-1"] == expected, changes
        assert path.read_bytes() == before
        assert len(fake.calls) == 2


# [utest->earnest-req-35]
def test_cli_negative_citations_move_with_their_own_regions_without_a_request(offline_cli):
    fake, root, model = offline_cli
    found = files_index(root, TAGGED)
    negative = {
        "implemented": answer("not-satisfied", line=5, reasoning="returns a number"),
        "tested": answer("not-satisfied", file="tests/a.py", line=2, reasoning="no assertion"),
    }
    fake.configure(cli_result(negative))
    run = ask(found, model, root)
    single_request(fake.calls, "implemented", "tested")
    moved = files_index(
        root,
        {"src/a.py": "\n\n" + TAGGED["src/a.py"], "tests/a.py": "\n" * 7 + TAGGED["tests/a.py"]},
        [("src/a.py", 6, 7), ("src/b.py", 1, 2)],
    )
    second = ask(moved, model, root, run.slot)
    assert len(fake.calls) == 2
    assert second.levels["shop-req-1"] == "traced"
    assert {(f.path, f.line) for f in second.findings} == {("src/a.py", 7), ("tests/a.py", 9)}
    for kind, line in (("implemented", 7), ("tested", 9)):
        saved = negative[kind]
        assert entry_of(second.slot)["verdicts"][kind] == {**saved, "location": {**saved["location"], "line": line}}


# [utest->earnest-req-35]
@pytest.mark.parametrize("kind", ["implemented", "tested"])
@pytest.mark.parametrize(
    "fault",
    [
        "blank reason",
        "extra field",
        "extra location field",
        "wrong kind",
        "Boolean line",
        "outside old",
        "outside current",
        "zero first",
        "zero first with correct width",
        "Boolean first",
        "inconsistent width",
    ],
)
def test_only_the_unusable_cli_verdict_needs_a_full_question(offline_cli, cli_history, scenarios, kind, fault):
    fake, root, model = offline_cli
    slot = edited_slot(cli_history)
    entry = entry_of(slot)
    saved = entry["verdicts"][kind]
    location = saved["location"]
    region = next(part for part in entry["regions"] if part["path"] == location["file"])
    if fault == "blank reason":
        saved["reasoning"] = " \t\n"
    elif fault == "extra field":
        saved["extra"] = True
    elif fault == "extra location field":
        location["extra"] = True
    elif fault == "wrong kind":
        location["file"] = "tests/a.py" if kind == "implemented" else "src/a.py"
    elif fault == "Boolean line":
        location["line"] = True
    elif fault == "outside old":
        # A citation inside the current region cannot justify a line outside the original.
        region["first"] += 10
        region["last"] += 10
    elif fault == "outside current":
        # The saved span claims an extra line. Its last line cannot translate to a current line.
        region["first"] += 10
        region["last"] += 11
        location["line"] = region["last"]
    else:
        # Line 3 remains in the saved span and its translation still lands inside the current one.
        bad_bounds = {
            "zero first": {"first": 0},
            "zero first with correct width": {"first": 0, "last": region["last"] - 1},
            "Boolean first": {"first": True},
            "inconsistent width": {"first": 2},
        }
        region.update(bad_bounds[fault])
    # A region that Earnest could not have saved voids the whole entry, not only the verdict that cites it.
    voided = fault in (
        "outside current",
        "zero first",
        "zero first with correct width",
        "Boolean first",
        "inconsistent width",
    )
    asked = ("implemented", "tested") if voided else (kind,)
    updated = {each: {**GREET[each], "reasoning": "checked again"} for each in asked}
    fake.configure(cli_result(updated))
    found = index(items=(scenarios, PROSE_ITEM))
    run = ask(found, model, root, slot)
    prompt = single_request(fake.calls[2:], *asked)
    for question in judge.questions(found, LEVELS):
        assert (judge.question_text(root, question) in prompt) == (question.kind in asked)
    assert {o["question"]: o["location"]["region"]["startLine"] for o in run.observations} == {
        "implemented": 3,
        "tested": 3,
    }
    assert entry_of(run.slot)["regions"] == entry_of(cli_history.slot)["regions"]
    assert entry_of(run.slot)["verdicts"] == {**GREET, **updated}


# [utest->earnest-req-35]
@pytest.mark.parametrize("invalid", ["implemented", "tested"])
def test_one_cli_request_can_include_a_full_question_beside_a_diff(offline_cli, cli_history, scenarios, invalid):
    fake, root, model = offline_cli
    slot = edited_slot(cli_history)
    entry_of(slot)["verdicts"][invalid]["reasoning"] = " "
    (root / "src/a.py").write_text(EDITED_CODE)
    found = index(items=(scenarios, PROSE_ITEM))
    run = ask(found, model, root, slot)
    prompt = single_request(fake.calls[2:], "implemented", "tested")
    for question in judge.questions(found, LEVELS):
        diffs = () if question.kind == invalid else (Part("impl", "src/a.py", 1, 5, CODE_DIFF),)
        assert judge.question_text(root, replace(question, diffs=diffs)) in prompt
    assert entry_of(run.slot)["verdicts"] == GREET


# [utest->earnest-req-35]
@pytest.mark.parametrize(
    ("state", "damage"),
    [
        pytest.param("changed", {"first": 0, "last": 4}, id="changed-zero-start"),
        pytest.param("changed", {"first": True}, id="changed-boolean-start"),
        pytest.param("changed", {"last": 6}, id="changed-wrong-width"),
        pytest.param("changed", {"text": "old\ud800\n2\n3\n4\n5"}, id="changed-invalid-text"),
        pytest.param("removed", {"first": 0, "last": 4}, id="removed-zero-start"),
        pytest.param("removed", {"text": "old\ud800\n2\n3\n4\n5"}, id="removed-invalid-text"),
        pytest.param("removed", {"path": "src/retired\ud800.py"}, id="removed-invalid-path"),
        pytest.param("removed", {"path": ""}, id="removed-empty-path"),
        pytest.param("removed", {"path": "/src/retired.py"}, id="removed-absolute-path"),
        pytest.param("removed", {"path": "src/../retired.py"}, id="removed-parent-component"),
        pytest.param("removed", {"type": "unknown"}, id="removed-unknown-type"),
    ],
)
def test_malformed_cli_history_during_a_code_edit_requires_both_questions_in_full(
    offline_cli, cli_history, scenarios, state, damage
):
    fake, root, model = offline_cli
    slot = edited_slot(cli_history)
    regions = entry_of(slot)["regions"]
    old = next(part for part in regions if part["path"] == "src/a.py")
    if state == "removed":
        # Leave a valid edit alongside a malformed deletion that neither verdict cites.
        old = {**old, "path": "src/retired.py"}
        regions.append(old)
    old.update(damage)
    (root / "src/a.py").write_text(EDITED_CODE)
    found = index(items=(scenarios, PROSE_ITEM))
    refreshed = {kind: {**saved, "reasoning": f"rechecked {kind}"} for kind, saved in GREET.items()}
    fake.configure(cli_result(refreshed))

    run = ask(found, model, root, slot)
    prompt = single_request(fake.calls[2:], "implemented", "tested")
    for question in judge.questions(found, LEVELS):
        assert judge.question_text(root, question) in prompt
    assert " diff\n" not in prompt
    assert "src/retired" not in prompt
    assert entry_of(run.slot)["verdicts"] == refreshed
    assert ask(found, model, root, run.slot).observations == run.observations
    assert len(fake.calls) == 4


# [utest->earnest-req-35]
@pytest.mark.parametrize("edited", [False, True], ids=["unchanged", "diff available"])
def test_unexpected_cli_verdict_key_requires_a_fresh_full_pair(offline_cli, cli_history, scenarios, edited):
    fake, root, model = offline_cli
    slot = edited_slot(cli_history)
    entry_of(slot)["verdicts"]["change"] = answer()
    if edited:
        (root / "src/a.py").write_text(EDITED_CODE)
    found = index(items=(scenarios, PROSE_ITEM))
    refreshed = {kind: {**saved, "reasoning": f"rechecked {kind}"} for kind, saved in GREET.items()}
    fake.configure(cli_result(refreshed))

    run = ask(found, model, root, slot)
    prompt = single_request(fake.calls[2:], "implemented", "tested")
    for question in judge.questions(found, LEVELS):
        assert judge.question_text(root, question) in prompt
    assert " diff\n" not in prompt
    assert entry_of(run.slot)["verdicts"] == refreshed
    assert ask(found, model, root, run.slot).observations == run.observations
    assert len(fake.calls) == 4


# [utest->earnest-req-35]
@pytest.mark.parametrize(("missing", "kept"), [("implemented", "tested"), ("tested", "implemented")])
def test_single_cli_verdict_survives_a_matching_override_and_its_removal(
    offline_cli, cli_history, scenarios, missing, kept
):
    fake, root, model = offline_cli
    fingerprint = at(root) if missing == "implemented" else at(root, "tests/a.py", 4)
    approved = replace(scenarios, overrides=(over(missing, fingerprint, "checked by maintainer"),))
    found = index(items=(approved, PROSE_ITEM))
    run = ask(found, model, root, cli_history.slot)
    assert entry_of(run.slot)["verdicts"] == {kept: GREET[kept]}
    repeat = ask(found, model, root, run.slot)
    assert repeat.observations == run.observations
    assert entry_of(repeat.slot)["verdicts"] == {kept: GREET[kept]}
    assert len(fake.calls) == 2

    current = index(items=(scenarios, PROSE_ITEM))
    refreshed = {missing: {**GREET[missing], "reasoning": "override removed"}}
    fake.configure(cli_result(refreshed))
    restored = ask(current, model, root, repeat.slot)
    prompt = single_request(fake.calls[2:], missing)
    question = next(q for q in judge.questions(current, LEVELS) if q.kind == missing)
    assert judge.question_text(root, question) in prompt
    assert entry_of(restored.slot)["verdicts"] == {**GREET, **refreshed}
    assert ask(current, model, root, restored.slot).observations == restored.observations
    assert len(fake.calls) == 4


def matching_overrides(root, item):
    overrides = (
        over("implemented", at(root), "gateway greets"),
        over("tested", at(root, "tests/a.py", 4), "gateway checks", 15),
    )
    return index(items=(replace(item, overrides=overrides), PROSE_ITEM))


def assert_only_maintainer(run):
    assert [(o["question"], o["author"], o["reasoning"]) for o in run.observations] == [
        ("implemented", "maintainer", "gateway greets"),
        ("tested", "maintainer", "gateway checks"),
    ]
    assert entry_of(run.slot)["verdicts"] == {}


# [utest->earnest-req-35]
def test_a_matching_override_settles_an_invalid_saved_answer_and_keeps_only_the_other_judge_answer(
    offline_cli, cli_history, scenarios
):
    fake, root, model = offline_cli
    slot = edited_slot(cli_history)
    entry_of(slot)["verdicts"]["implemented"]["reasoning"] = " "
    approved = replace(scenarios, overrides=(over("implemented", at(root), "gateway greets"),))
    run = ask(index(items=(approved, PROSE_ITEM)), model, root, slot)
    assert len(fake.calls) == 2
    assert [(o["question"], o["author"]) for o in run.observations] == [
        ("implemented", "maintainer"),
        ("tested", "judge"),
    ]
    assert entry_of(run.slot)["verdicts"] == {"tested": GREET["tested"]}


# [utest->earnest-req-35]
@pytest.mark.parametrize(
    "edit", [{"statement": REWORDED}, {"steps": (("a",), ("new step",))}], ids=["statement", "step"]
)
def test_matching_overrides_keep_the_verified_comparison_but_suppress_both_verdict_requests(
    offline_cli, cli_history, git, scenarios, edit
):
    fake, root, model = offline_cli
    current = replace(scenarios, **edit)
    git.reads.clear()
    fake.configure(cli_result({"answer": "yes", "reasoning": "The demand changed."}))
    run = ask(matching_overrides(root, current), model, root, cli_history.slot)
    assert git.reads == [[(HEAD, SPEC)]]
    assert single_request(fake.calls[2:], "answer", "reasoning") == judge.change_text(scenarios, current)
    assert_only_maintainer(run)
    assert entry_of(run.slot)["text"] == text_digest(current)


# [utest->earnest-req-35]
@pytest.mark.parametrize("changes", [{}, {"model": OTHER_SELECTOR}, {"schema": judge.SCHEMA_HASH}, {"scope": "other"}])
def test_matching_overrides_need_no_verdicts_and_cannot_preserve_incompatible_extensions(
    offline_cli, cli_history, scenarios, changes
):
    fake, root, model = offline_cli
    review = {"scenario": SCENARIO_IDS[0]}
    slot = edited_slot(cli_history, review=review, **changes)
    current = replace(scenarios, statement=REWORDED) if changes else scenarios
    run = ask(matching_overrides(root, current), model, root, slot)
    assert len(fake.calls) == 2
    assert_only_maintainer(run)
    entry = entry_of(run.slot)
    if changes:
        assert "review" not in entry
    else:
        assert entry["review"] == review
