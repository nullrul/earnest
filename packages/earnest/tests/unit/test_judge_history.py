"""Which saved verdicts the judge still trusts: the record's protocol, the saved regions and the history in Git."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from types import SimpleNamespace

import pytest

from earnest import judge, specs
from earnest.index import Region, build_index
from earnest.judge import claude_code
from earnest.judge.change import Comparison, Pair, Part, compare, text_digest
from earnest.reporter import VERSION, Record
from earnest.specs import Specs
from tests.judge_support import (
    GREET,
    GREET_ITEM,
    LEVELS,
    REQ_ID,
    SPEC,
    STATEMENT,
    Counting,
    answer,
    code,
    measured,
    stub,
    write_code,
)


REQ = "shop-req-1"
SELECTOR = "claude-code:claude-sonnet-4-5-20250929"
HEAD, OLD = "a" * 40, "b" * 40
BOTH = ["implemented", "tested"]
TWO = replace(GREET_ITEM, steps=(("a",), ("b",)), scenario_ids=("shop-scn-3", "shop-scn-1"))
REWORDED = replace(GREET_ITEM, statement=STATEMENT.replace("a member", "a member by name"))
GONE = {"type": "impl", "path": "src/gone.py", "first": 1, "last": 1, "text": "old"}


@dataclass(frozen=True)
class Recorded(claude_code.ClaudeCode):
    """The Claude Code judge with the two requests of `judge.judge` replaced by recording doubles."""

    answers: dict[str, object] = field(default_factory=lambda: deepcopy(GREET))
    failure: str = ""
    requests: list[dict[str, tuple[str, tuple[Region, ...]]]] = field(default_factory=list)
    compared: list[str] = field(default_factory=list)

    def verdicts(self, rendered):
        if not rendered:
            return {}
        if self.failure:
            raise claude_code.CLIError(self.failure)
        self.requests.append(dict(rendered))
        return {
            kind: claude_code.validated_verdict(self.answers[kind], regions) for kind, (_, regions) in rendered.items()
        }

    def change(self, text):
        self.compared.append(text)
        return False


@pytest.fixture
def history(tmp_path, monkeypatch):
    """Write the tagged files and stand for Git: HEAD holds the requirement unless a test says otherwise."""
    seen = SimpleNamespace(head=HEAD, files={(HEAD, SPEC): (GREET_ITEM,)})
    monkeypatch.setattr(specs, "head", lambda _root: seen.head)
    monkeypatch.setattr(specs, "items_at", lambda _root, pairs: tuple(seen.files.get(pair) for pair in pairs))
    write_code(tmp_path)
    return seen


def found(*spans, item=GREET_ITEM):
    """Return the index of one requirement with its tagged test and the given code regions."""
    base = build_index(Specs(items=(item,), project="shop"), [code("tests/a.py", "utest->shop-req-1", 4)])
    return measured(base, [Region(REQ_ID, *span) for span in spans or [("src/a.py", 1, 5)]])


def run(root, model, slot=None, *, at=None, version=VERSION):
    record = Record(version=version, judge=deepcopy(slot) if slot else {"requirements": {}})
    return judge.judge(at or found(), LEVELS, model, root, record)


def entry_of(slot):
    return slot["requirements"][REQ]


def edit_code(root, path="src/a.py"):
    (root / path).write_text((root / path).read_text().replace("line 2\n", "line two\n"))


def full_and_diffed(model):
    """Return the kinds that the one request asked in full, and those that it asked from a diff."""
    (request,) = model.requests
    diffed = [kind for kind, (text, _) in request.items() if " diff\n" in text]
    return [kind for kind in request if kind not in diffed], diffed


# [utest->earnest-req-35]
def test_the_one_request_holds_each_question_and_its_regions(tmp_path, history):
    model = Recorded(SELECTOR)
    run(tmp_path, model)
    asked = judge.questions(found(), LEVELS)
    assert model.requests == [{each.kind: (judge.question_text(tmp_path, each), each.regions) for each in asked}]


# [utest->earnest-req-26]
def test_an_unchanged_requirement_keeps_both_claude_code_verdicts_without_a_request(tmp_path, history):
    first = run(tmp_path, Recorded(SELECTOR))
    model = Recorded(SELECTOR)
    second = run(tmp_path, model, first.slot)
    assert model.requests == []
    assert second.observations == first.observations


# [utest->earnest-req-37]
def test_a_failed_request_stops_the_judge_with_the_diagnostic_of_the_client(tmp_path, history):
    with pytest.raises(judge.JudgeError) as error:
        run(tmp_path, Recorded(SELECTOR, failure="Claude Code did not answer in time"))
    assert str(error.value) == "Claude Code did not answer in time"


# [utest->earnest-req-27]
def test_claude_code_gets_the_old_and_the_new_text_as_its_change_question(tmp_path, history):
    first = run(tmp_path, Recorded(SELECTOR))
    model = Recorded(SELECTOR)
    run(tmp_path, model, first.slot, at=found(item=REWORDED))
    assert model.compared == [judge.change_text(GREET_ITEM, REWORDED)]
    assert model.requests == []


# [utest->earnest-req-28]
def test_a_diff_counts_its_lines_from_the_old_and_the_new_place_of_the_region(tmp_path, history):
    (tmp_path / "src/a.py").write_text("top\ntop\nline 1\nline 2\nline 3\nline 4\nline 5\n")
    first = run(tmp_path, Recorded(SELECTOR), at=found(("src/a.py", 3, 7)))
    (tmp_path / "src/a.py").write_text("top\ntop\ntop\ntop\nline 1\nline two\nline 3\nline 4\nline 5\n")
    model = Recorded(SELECTOR, answers={**GREET, "implemented": answer(line=5)})
    run(tmp_path, model, first.slot, at=found(("src/a.py", 5, 9)))
    assert "@@ -3,5 +5,5 @@" in model.requests[0]["implemented"][0]


# [utest->earnest-req-28]
def test_a_saved_citation_of_the_first_line_of_a_region_moves_with_it(tmp_path, history):
    first = run(tmp_path, Recorded(SELECTOR, answers={**GREET, "implemented": answer(line=1)}))
    (tmp_path / "src/a.py").write_text("top\ntop\n" + (tmp_path / "src/a.py").read_text())
    model = Recorded(SELECTOR)
    second = run(tmp_path, model, first.slot, at=found(("src/a.py", 3, 7)))
    assert model.requests == []
    assert second.observations[0]["location"]["region"] == {"startLine": 3}


# [utest->earnest-req-28]
def test_a_saved_citation_that_its_region_cannot_hold_is_asked_again(tmp_path, history):
    first = run(tmp_path, stub(tmp_path, {REQ: GREET}))
    entry_of(first.slot)["regions"][0]["last"] = 9
    entry_of(first.slot)["verdicts"]["implemented"] = answer(line=9)
    model = Counting(stub(tmp_path, {REQ: GREET}))
    run(tmp_path, model, first.slot)
    assert model.asked == [(REQ, "implemented")]


def changed_with(tmp_path, spoil):
    """Judge, spoil the saved entry, edit the code and judge again; return the model of the second run."""
    first = run(tmp_path, Recorded(SELECTOR))
    spoil(entry_of(first.slot))
    edit_code(tmp_path)
    model = Recorded(SELECTOR)
    run(tmp_path, model, first.slot)
    return model


# [utest->earnest-req-28]
def test_a_region_that_is_gone_is_shown_as_its_diff_beside_the_changed_one(tmp_path, history):
    model = changed_with(tmp_path, lambda entry: entry["regions"].append(GONE))
    assert full_and_diffed(model) == ([], BOTH)
    assert "src/gone.py:1-1 diff\n" in model.requests[0]["implemented"][0]


# [utest->earnest-req-26]
@pytest.mark.parametrize(
    "fault",
    [
        pytest.param({"type": "note"}, id="unknown type"),
        pytest.param({"path": "src//gone.py"}, id="empty part"),
        pytest.param({"path": "./gone.py"}, id="dot part"),
        pytest.param({"path": "../gone.py"}, id="climbs"),
        pytest.param({"path": ".git/gone"}, id="Git's own file"),
        pytest.param({"path": "gone\0.py"}, id="null character"),
        pytest.param({"path": "\ud800.py"}, id="path that is no text"),
        pytest.param({"text": "\ud800"}, id="lines that are no text"),
        pytest.param({"first": 0, "last": 0}, id="line zero"),
    ],
)
def test_a_saved_region_that_no_check_could_have_written_is_never_shown_as_a_diff(tmp_path, history, fault):
    model = changed_with(tmp_path, lambda entry: entry["regions"].append({**GONE, **fault}))
    assert full_and_diffed(model) == (BOTH, [])


# [utest->earnest-req-26]
def test_a_saved_verdict_without_reasoning_is_asked_in_full_beside_a_diff(tmp_path, history):
    model = changed_with(tmp_path, lambda entry: entry["verdicts"]["implemented"].update(reasoning="  "))
    assert full_and_diffed(model) == (["implemented"], ["tested"])


# [utest->earnest-req-28]
def test_only_the_saved_regions_that_changed_or_are_gone_are_checked_again(tmp_path, history):
    model = changed_with(tmp_path, lambda entry: entry["regions"][1].update(first=0, last=3))
    assert full_and_diffed(model) == (["tested"], ["implemented"])


# [utest->earnest-req-28]
def test_a_new_region_asks_both_questions_again(tmp_path, history):
    first = run(tmp_path, Recorded(SELECTOR))
    model = Recorded(SELECTOR)
    run(tmp_path, model, first.slot, at=found(("src/a.py", 1, 5), ("src/b.py", 1, 3)))
    assert list(model.requests[0]) == BOTH


# [utest->earnest-req-30]
def test_a_commit_that_holds_the_requirement_twice_gives_no_old_text(tmp_path, history):
    model = stub(tmp_path, {REQ: GREET})
    first = run(tmp_path, model)
    history.files[HEAD, SPEC] = (GREET_ITEM, replace(GREET_ITEM, statement="The system SHALL wave."))
    counted = Counting(model)
    run(tmp_path, counted, first.slot, at=found(item=REWORDED))
    assert (counted.changes, [kind for _, kind in counted.asked]) == ([], BOTH)


# [utest->earnest-req-26]
@pytest.mark.parametrize("model", ["stub", "claude-code"])
def test_an_entry_without_a_table_of_verdicts_asks_both_questions(tmp_path, history, model):
    canned = stub(tmp_path, {REQ: GREET})
    first = run(tmp_path, canned if model == "stub" else Recorded(SELECTOR))
    entry_of(first.slot)["verdicts"] = None
    again = Counting(canned) if model == "stub" else Recorded(SELECTOR)
    run(tmp_path, again, first.slot)
    asked = [kind for _, kind in again.asked] if model == "stub" else list(again.requests[0])
    assert asked == BOTH


# [utest->earnest-req-29]
def test_a_replaced_scenario_id_is_judged_in_full_without_a_change_question(tmp_path, history):
    model = stub(tmp_path, {REQ: GREET})
    history.files = {(HEAD, SPEC): (TWO,)}
    first = run(tmp_path, model, at=found(item=TWO))
    replaced = replace(TWO, statement=REWORDED.statement, scenario_ids=("shop-scn-3", "shop-scn-9"))
    counted = Counting(model)
    run(tmp_path, counted, first.slot, at=found(item=replaced))
    assert (counted.changes, [kind for _, kind in counted.asked]) == ([], BOTH)


# [utest->earnest-req-26]
def test_an_entry_with_other_scenario_ids_leaves_every_current_region_new():
    part = Part("impl", "src/a.py", 1, 1, "x")
    entry = {
        "model": SELECTOR,
        "prompt": judge.PROMPT_HASH,
        "text": text_digest(TWO),
        "regions": [asdict(part)],
        "scenario_ids": ["shop-scn-3", "shop-scn-9"],
    }
    assert compare(entry, TWO, SELECTOR, judge.PROMPT_HASH, [part]) == Comparison("unusable", (Pair(None, part),))


def from_version_three(tmp_path, history, item):
    """Return a version 3 slot that names the old commit, and the stub model that wrote its verdicts."""
    model = stub(tmp_path, {REQ: GREET})
    history.head = None
    slot = run(tmp_path, model, at=found(item=item)).slot
    for key in ("scope", "schema", "scenario_ids"):
        del entry_of(slot)[key]
    entry_of(slot)["commit"] = OLD
    return Counting(model), slot


# [utest->earnest-req-34]
def test_a_migrated_entry_keeps_the_old_commit_that_holds_its_text(tmp_path, history):
    counted, slot = from_version_three(tmp_path, history, TWO)
    history.files = {(OLD, SPEC): (TWO,)}
    migrated = run(tmp_path, counted, slot, at=found(item=TWO), version=3)
    assert (counted.asked, entry_of(migrated.slot)["commit"]) == ([], OLD)


# [utest->earnest-req-34]
def test_a_migrated_entry_names_no_commit_when_none_holds_its_text(tmp_path, history):
    counted, slot = from_version_three(tmp_path, history, TWO)
    history.head, history.files = HEAD, {}
    migrated = run(tmp_path, counted, slot, at=found(item=TWO), version=3)
    assert len(counted.asked) == 2
    assert entry_of(migrated.slot)["commit"] is None


# [utest->earnest-req-34]
def test_exchanged_ids_of_two_equal_scenarios_are_judged_in_full(tmp_path, history):
    same = replace(TWO, steps=(("a",), ("a",)))
    counted, slot = from_version_three(tmp_path, history, same)
    history.files = {(OLD, SPEC): (replace(same, scenario_ids=same.scenario_ids[::-1]),)}
    run(tmp_path, counted, slot, at=found(item=same), version=3)
    assert (counted.changes, len(counted.asked)) == ([], 2)


def saved(**fields):
    return {"prompt": judge.PROMPT_HASH, **fields}


RAW = saved(model="stub:verdicts")
THIRD = saved(model="stub:verdicts", scope="main", schema=judge.SCHEMA_HASH)
FOURTH = saved(model=SELECTOR, scope="main", schema=judge.CLI_SCHEMA_HASH, scenario_ids=list(TWO.scenario_ids))


# [utest->earnest-req-34]
@pytest.mark.parametrize(("entry", "version"), [(saved(), None), (RAW, None), (RAW, 3), (THIRD, 3), (FOURTH, VERSION)])
def test_history_of_a_known_protocol_is_compatible(entry, version):
    assert judge.compatible(entry, version, TWO, "main")


# [utest->earnest-req-34]
@pytest.mark.parametrize(
    ("entry", "version"),
    [
        pytest.param(saved(model=SELECTOR), None, id="raw from Claude Code"),
        pytest.param({**RAW, "scope": "main"}, None, id="raw with a scope"),
        pytest.param({**RAW, "schema": judge.SCHEMA_HASH}, None, id="raw with a schema"),
        pytest.param({**RAW, "scenario_ids": []}, None, id="raw with scenario IDs"),
        pytest.param({**THIRD, "scope": "change:first"}, 3, id="version 3 of a change"),
        pytest.param({**THIRD, "schema": "sha256:another"}, 3, id="version 3 of another schema"),
        pytest.param({**FOURTH, "schema": "sha256:another"}, VERSION, id="another schema"),
        pytest.param({**FOURTH, "prompt": "sha256:another"}, VERSION, id="another prompt"),
    ],
)
def test_history_of_another_protocol_is_not_compatible(entry, version):
    assert not judge.compatible(entry, version, TWO, "main")


# [utest->earnest-req-34]
def test_no_history_is_compatible_with_scenarios_that_have_no_ids():
    assert not judge.compatible(RAW, None, replace(TWO, scenario_ids=()), "main")
