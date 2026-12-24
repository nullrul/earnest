"""What the judge is asked about a person's mark, which saved answers still hold, and what each mark is reported as."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from unittest.mock import patch

import pytest

from earnest import judge
from earnest.evidence import Change, Mutant
from earnest.index import Mark, Region
from earnest.judge import claude_code, equivalent
from earnest.reporter import Finding, canonical, location
from tests.judge_support import GREET_ITEM, PROSE_ID, PROSE_ITEM, REQ_ID, SPEC, at, code, index, write_code


REQ, PROSE = "shop-req-1", "shop-req-2"
MODEL = "stub:canned"
WHY = "both versions agree"
REASON = "no input tells them apart"
RULES = (Path(judge.__file__).parent / "equivalent.txt").read_text(encoding="utf-8")
UNMUTABLE_RULES = (Path(judge.__file__).parent / "unmutable.txt").read_text(encoding="utf-8")
CHANGE = Change("greet", 1, "def greet():\n    return 1", "def greet():\n    return 2")
MUTANT = Mutant("src/a.py", 2, "greet__mutmut_1", 0, REQ, CHANGE)
OTHER = replace(MUTANT, line=3, change=replace(CHANGE, mutated="def greet():\n    return 3"))
YES = ("equivalent", WHY)
CITED = ("satisfied", "the test would fail", "tests/a.py", 2)


@dataclass
class Model:
    """A judge that records each question and gives the answers it was made with, by requirement."""

    answers: dict
    id: str = MODEL
    asked: list = field(default_factory=list)

    def equivalent(self, subject, fingerprint, text):
        self.asked.append((subject, fingerprint, text))
        return self._answer(subject)

    def unmutable(self, subject, text, tests):
        self.asked.append((subject, text, tests))
        return self._answer(subject)

    def _answer(self, subject):
        if subject not in self.answers:
            msg = "no canned answer"
            raise judge.JudgeError(msg)
        return self.answers[subject]


def mark_of(mutant, line=15):
    return Mark(REQ_ID, mutant.fingerprint, REASON, SPEC, line)


def marked(tmp_path, *marks, extra=()):
    """Return the index of a project whose two requirements hold these marks."""
    write_code(tmp_path)
    items = tuple(
        replace(item, marks=tuple(mark for mark in marks if mark.target == item.id))
        for item in (GREET_ITEM, PROSE_ITEM)
    )
    return index(*extra, items=items)


def block(name, text):
    tag = judge.digest(text.encode()).removeprefix("sha256:")[:16]
    return [f"BEGIN {tag} {name}", text, f"END {tag}"]


SOURCE = "".join(f"line {number}\n" for number in range(1, 6))


# [utest->earnest-req-61]
@pytest.mark.parametrize("name", ["greet", ""], ids=["a function", "a whole file"])
def test_the_equivalence_question_shows_the_file_and_both_versions(tmp_path, name):
    write_code(tmp_path)
    mutant = replace(MUTANT, change=replace(CHANGE, name=name))
    original = ["Original code:", *block("original greet", CHANGE.original)] if name else []
    shown = [
        "",
        "Changed line: src/a.py:2",
        "The file with the original code:",
        *block("src/a.py", SOURCE),
        *original,
        "Mutated code:",
        *block(f"mutated {name or 'src/a.py'}", CHANGE.mutated),
    ]
    assert equivalent.question_text(tmp_path, mutant) == RULES + "\n".join(shown) + "\n"


# [utest->earnest-req-61]
# [utest->earnest-req-62]
def test_a_confirmation_is_reported_with_both_reasons_and_saved_with_the_change(tmp_path):
    found = marked(tmp_path, mark_of(MUTANT))
    model = Model({REQ: YES})

    settled = equivalent.settle(tmp_path, found, [MUTANT], model, {})

    text = equivalent.question_text(tmp_path, MUTANT)
    assert model.asked == [(REQ, MUTANT.fingerprint, text)]
    message = (
        f"`{REQ}` marks a surviving mutant that counts as equivalent for every requirement that measures it: it turns"
        f" `return 1` into `return 2` at src/a.py:2; marked here because: {REASON}; confirmed by the judge {MODEL}: {WHY}"
    )
    (note,) = settled.findings
    assert note == Finding(SPEC, 15, "earnest/equivalent", REQ, message)
    common = {"method": "inspection", "subject": REQ, "question": "equivalent", "result": "equivalent"}
    assert note.observations == (
        {**common, "author": "maintainer", "reasoning": REASON, "location": location(SPEC, 15)},
        {**common, "author": "judge", "reasoning": WHY, "location": location("src/a.py", 2)},
    )
    row = {
        "model": MODEL,
        "prompt": judge.digest((RULES + canonical(claude_code.EQUIVALENT_SCHEMA)).encode()),
        "question": judge.digest((text + canonical(claude_code.EQUIVALENT_SCHEMA)).encode()),
        "result": "equivalent",
        "reasoning": WHY,
        "path": "src/a.py",
        "line": 2,
        "before": "return 1",
        "after": "return 2",
    }
    assert settled.slot == {"equivalents": {REQ: {MUTANT.fingerprint: row}}}
    assert (settled.confirmed, settled.doubts, settled.failure) == ({(REQ, MUTANT.fingerprint)}, {}, "")


# [utest->earnest-req-61]
def test_a_saved_answer_is_asked_again_once_the_answer_format_changes(tmp_path, monkeypatch):
    found = marked(tmp_path, mark_of(MUTANT))
    model = Model({REQ: YES})
    first = equivalent.settle(tmp_path, found, [MUTANT], model, {})
    equivalent.settle(tmp_path, found, [MUTANT], model, first.slot)
    assert len(model.asked) == 1

    monkeypatch.setattr(claude_code, "EQUIVALENT_SCHEMA", {"type": "object"})
    equivalent.settle(tmp_path, found, [MUTANT], model, first.slot)

    assert len(model.asked) == 2


# [utest->earnest-req-61]
def test_a_mark_that_names_two_changes_does_not_stop_the_next_mark_from_being_asked(tmp_path):
    twin = replace(MUTANT, line=4, change=replace(CHANGE, first=3))
    assert twin.fingerprint == MUTANT.fingerprint
    found = marked(tmp_path, mark_of(MUTANT), mark_of(OTHER, 16))

    settled = equivalent.settle(tmp_path, found, [MUTANT, twin, OTHER], Model({REQ: YES}), {})

    assert settled.confirmed == {(REQ, OTHER.fingerprint)}


# [utest->earnest-req-61]
def test_a_mark_whose_mutant_is_gone_is_reported_at_its_line(tmp_path):
    settled = equivalent.settle(tmp_path, marked(tmp_path, mark_of(MUTANT)), [], Model({}), {})

    message = (
        f"no surviving mutant of any requirement has the fingerprint {MUTANT.fingerprint}, so this mark counts for nothing:"
        " its code changed or a test now kills it; remove the mark, or write the line that the mutant's error prints"
    )
    assert settled.findings == (Finding(SPEC, 15, "earnest/equivalent-drift", REQ, message),)
    assert (settled.slot, settled.failure) == ({}, "")


# [utest->earnest-req-61]
def test_a_stub_without_an_answer_to_one_mark_is_still_asked_about_the_next(tmp_path):
    second = replace(OTHER, subject=PROSE)
    found = marked(tmp_path, mark_of(MUTANT), replace(mark_of(second), target=PROSE_ID))

    settled = equivalent.settle(tmp_path, found, [MUTANT, second], Model({PROSE: YES}), {})

    assert settled.confirmed == {(PROSE, second.fingerprint)}
    assert settled.failure == ""


# [utest->earnest-req-61]
def test_claude_code_is_sent_the_question_and_after_a_failed_request_no_other(tmp_path):
    found = marked(tmp_path, mark_of(MUTANT), mark_of(OTHER, 16))
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")

    with patch.object(claude_code, "_request", side_effect=claude_code.CLIError("request timed out")) as request:
        settled = equivalent.settle(tmp_path, found, [MUTANT, OTHER], model, {})

    request.assert_called_once()
    assert request.call_args.args[1] == equivalent.question_text(tmp_path, MUTANT)
    assert settled.failure == "request timed out"


def answered(result="equivalent", model=MODEL, prompt=None):
    """Return a saved answer to an equivalence question, as the record keeps it."""
    rules = judge.digest((RULES + canonical(claude_code.EQUIVALENT_SCHEMA)).encode())
    return {
        "model": model,
        "prompt": prompt or rules,
        "question": "sha256:q",
        "result": result,
        "reasoning": WHY,
        "path": "src/a.py",
        "line": 2,
        "before": "return 1",
        "after": "return 2",
    }


VERDICT = {
    "model": MODEL,
    "question": "sha256:q",
    "result": "satisfied",
    "reasoning": WHY,
    "path": "tests/a.py",
    "line": 2,
}


def slot_of(row, entry=MODEL):
    return {"equivalents": {REQ: {"f" * 32: row}}, "requirements": {REQ: {"model": entry}}}


# [utest->earnest-req-62]
def test_lint_shows_the_note_of_a_confirmed_mark_only_while_its_requirement_is_evidenced(tmp_path):
    found = marked(tmp_path, mark_of(MUTANT))
    checked = equivalent.settle(tmp_path, found, [MUTANT], Model({REQ: YES}), {})
    slot = {**checked.slot, "requirements": {REQ: {"model": MODEL}}}

    assert equivalent.recorded(found, {REQ: "evidenced"}, slot) == list(checked.findings)
    assert equivalent.recorded(found, {REQ: "judged"}, slot) == []


# [utest->earnest-req-62]
def test_lint_credits_a_saved_confirmation_of_the_verdicts_judge_under_todays_rules(monkeypatch):
    row = answered()
    assert equivalent.confirmed(slot_of(row), REQ, "f" * 32) == row

    monkeypatch.setattr(claude_code, "EQUIVALENT_SCHEMA", {"type": "object"})

    assert equivalent.confirmed(slot_of(row), REQ, "f" * 32) is None


# [utest->earnest-req-62]
@pytest.mark.parametrize(
    "slot",
    [
        None,
        {},
        slot_of(answered("not-equivalent")),
        slot_of(answered(prompt="sha256:other")),
        slot_of(answered(), entry="stub:another"),
        {**slot_of(answered()), "requirements": {}},
        {**slot_of(answered()), "requirements": [REQ]},
        {**slot_of(answered()), "requirements": {REQ: MODEL}},
    ],
    ids=["no record", "empty", "rejected", "other rules", "other judge", "no entry", "no table", "no mapping"],
)
def test_lint_credits_nothing_that_the_record_does_not_vouch_for(slot):
    assert equivalent.confirmed(slot, REQ, "f" * 32) is None


# [utest->earnest-req-61]
def test_a_rejection_is_kept_also_without_its_requirement_and_a_confirmation_is_not():
    rejected = answered("not-equivalent")
    slot = {
        "equivalents": {
            REQ: {"a" * 32: answered(), "b" * 32: rejected, "c" * 32: {**rejected, "result": "maybe"}},
            "shop-req-9": {"b" * 32: {**rejected, "question": "sha256:other"}},
        }
    }
    assert equivalent.rejections(slot) == {
        MODEL: {"sha256:q": rejected, "sha256:other": {**rejected, "question": "sha256:other"}}
    }
    assert equivalent.rejections({"equivalents": [REQ], "unmutable": {REQ: [MODEL]}}) == {}


# [utest->earnest-req-123]
def test_a_rejected_unmutable_mark_is_kept_while_nothing_asks_about_it(tmp_path):
    found = marked(tmp_path)
    rejected = {**VERDICT, "result": "not-satisfied"}
    slot = {"unmutable": {REQ: {"a" * 12: VERDICT, "b" * 12: rejected}}}

    settled = equivalent.settle_unmutable(tmp_path, found, [], Model({}), slot, failure="")

    assert settled.slot == {"rejections": {MODEL: {"sha256:q": rejected}}}
    assert (settled.findings, settled.errors, settled.cleared) == ((), (), frozenset())


def nothing_to_mutate(req=REQ, line=9):
    return Finding(SPEC, line, "earnest/evidence-failed", req, "nothing to mutate")


def unmutable_mark(tmp_path, target=REQ_ID, fingerprint=None, line=15):
    return Mark(target, fingerprint or at(tmp_path), REASON, SPEC, line, unmutable=True)


def asked_text(tmp_path, item=GREET_ITEM):
    shown = [
        "",
        "Requirement:",
        *block("requirement", judge.judged_text(item)),
        "Code regions:",
        *block("src/a.py:1-5", SOURCE.rstrip("\n")),
        "Test regions:",
        *block("tests/a.py:1-4", "".join(f"line {number}\n" for number in range(1, 5)).rstrip("\n")),
    ]
    return UNMUTABLE_RULES + "\n".join(shown) + "\n"


# [utest->earnest-req-123]
def test_a_confirmed_mark_clears_its_requirement_and_leaves_the_next_error_with_the_line_to_write(tmp_path):
    mark = unmutable_mark(tmp_path)
    found = marked(tmp_path, mark)
    model = Model({REQ: CITED})
    errors = [nothing_to_mutate(), nothing_to_mutate(PROSE, 21)]

    settled = equivalent.settle_unmutable(tmp_path, found, errors, model, {}, failure="")

    ((subject, text, tests),) = model.asked
    assert (subject, text) == (REQ, asked_text(tmp_path))
    assert [(region.path, region.first, region.last) for region in tests] == [("tests/a.py", 1, 4)]
    message = (
        f"`{REQ}` stays judged, never evidenced: its measured code holds nothing that mutation testing can change, and"
        f" this mark clears the error; marked here because: {REASON}; confirmed by the judge {MODEL}, which cites"
        " tests/a.py:2: the test would fail"
    )
    (note,) = settled.findings
    assert note == Finding(SPEC, 15, "earnest/unmutable", REQ, message)
    common = {"method": "inspection", "subject": REQ, "question": "unmutable", "result": "satisfied"}
    assert note.observations == (
        {**common, "author": "maintainer", "reasoning": REASON, "location": location(SPEC, 15)},
        {**common, "author": "judge", "reasoning": "the test would fail", "location": location("tests/a.py", 2)},
    )
    ((fingerprint, row),) = settled.slot["unmutable"][REQ].items()
    assert fingerprint == mark.fingerprint
    assert set(row) == {"model", "question", "result", "reasoning", "path", "line"}
    assert (row["model"], row["result"], row["path"], row["line"]) == (MODEL, "satisfied", "tests/a.py", 2)
    prose = judge.fingerprint(tmp_path, [Region(PROSE_ID, "src/b.py", 1, 3)])
    advice = (
        "nothing to mutate; if no such test can exist, a person can put this line with their reason into the"
        f" requirement's text and the judge checks it: `**Unmutable**: {PROSE} at {prose}, <reason>`"
    )
    assert settled.errors == (replace(errors[1], message=advice),)
    assert (settled.cleared, settled.failure) == ({REQ}, "")


# [utest->earnest-req-123]
@pytest.mark.parametrize(
    ("given", "edit", "cited_line", "again"),
    [
        (CITED, {}, 2, False),
        (CITED, {"statement": "The system SHALL greet a member by name."}, 2, True),
        (CITED, {}, 9, True),
        (("not-satisfied", "it would not", "tests/a.py", 2), {}, 9, False),
    ],
    ids=["unchanged", "another statement", "confirmation outside the tests", "rejection outside the tests"],
)
def test_a_saved_answer_to_a_mark_is_reused_only_while_it_still_holds(tmp_path, given, edit, cited_line, again):
    mark = unmutable_mark(tmp_path)
    found = marked(tmp_path, mark)
    model = Model({REQ: given})
    first = equivalent.settle_unmutable(tmp_path, found, [nothing_to_mutate()], model, {}, failure="")
    ((row,),) = [rows.values() for part in first.slot.values() for rows in part.values()]
    row["line"] = cited_line
    changed = index(items=(replace(GREET_ITEM, marks=(mark,), **edit), PROSE_ITEM))

    second = equivalent.settle_unmutable(tmp_path, changed, [nothing_to_mutate()], model, first.slot, failure="")

    assert len(model.asked) == (2 if again else 1)
    assert second.cleared == first.cleared


# [utest->earnest-req-123]
def test_a_mark_of_other_code_is_reported_and_clears_nothing(tmp_path):
    write_code(tmp_path)
    mark = unmutable_mark(tmp_path, fingerprint="0" * 12)
    model = Model({REQ: CITED})

    settled = equivalent.settle_unmutable(
        tmp_path, marked(tmp_path, mark), [nothing_to_mutate()], model, {}, failure=""
    )

    message = (
        f"`{REQ}` has no error of code with nothing to mutate under the fingerprint {'0' * 12}, so this mark counts for"
        " nothing: its code changed, or mutation testing now finds code to change or another error there; remove the"
        " mark, or write the line that the error prints"
    )
    assert settled.findings == (Finding(SPEC, 15, "earnest/unmutable-drift", REQ, message),)
    assert (model.asked, settled.cleared, settled.slot) == ([], frozenset(), {})
    assert [each.subject for each in settled.errors] == [REQ]


# [utest->earnest-req-123]
def test_a_second_unmutable_mark_of_the_same_code_is_a_duplicate_at_its_line(tmp_path):
    marks = (unmutable_mark(tmp_path), unmutable_mark(tmp_path, line=16))
    fingerprint = marks[0].fingerprint

    settled = equivalent.settle_unmutable(tmp_path, marked(tmp_path, *marks), [], Model({}), {}, failure="")

    message = f"`{REQ}` already marks {fingerprint} at {SPEC}:15: keep one of the two marks"
    assert Finding(SPEC, 16, "earnest/duplicate", REQ, message) in settled.findings


# [utest->earnest-req-123]
def test_two_marked_requirements_are_asked_about_and_both_cleared(tmp_path):
    write_code(tmp_path)
    (tmp_path / "tests/b.py").write_text("line 1\nline 2\nline 3\n")
    prose = judge.fingerprint(tmp_path, [Region(PROSE_ID, "src/b.py", 1, 3)])
    marks = (unmutable_mark(tmp_path), unmutable_mark(tmp_path, PROSE_ID, prose, 27))
    found = marked(tmp_path, *marks, extra=[code("tests/b.py", "utest->shop-req-2", 3)])
    model = Model({REQ: CITED, PROSE: ("satisfied", "it would", "tests/b.py", 2)})
    errors = [nothing_to_mutate(), nothing_to_mutate(PROSE, 21)]

    settled = equivalent.settle_unmutable(tmp_path, found, errors, model, {}, failure="")

    assert [subject for subject, *_ in model.asked] == [REQ, PROSE]
    assert settled.cleared == {REQ, PROSE}
    assert sorted(settled.slot["unmutable"]) == [REQ, PROSE]
