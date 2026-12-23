"""`Unmutable` marks: a person's mark and the judge's confirmation clear the error of code with nothing to mutate."""

import json
import re
from contextlib import contextmanager
from unittest.mock import patch

import pytest

from earnest import judge, specs
from earnest.index import build_index
from earnest.judge import claude_code, equivalent
from earnest.reporter import Finding
from tests.equivalent_support import run
from tests.judge_support import answer
from tests.sarif import located, read, record, results, write
from tests.spec_text import HEAD, SPEC, requirement
from tests.unit.test_unchecked_mutations import (
    ADD,
    CODE,
    DECORATOR,
    LIMIT,
    NOTHING,
    REQ,
    UNIT,
    UNPROVEN,
    completion,
    held,
    level,
    project,
)


LINE = re.compile(r"`(\*\*Unmutable\*\*: shop-req-1 at ([0-9a-f]{12}), )<reason>`")
MARK_LINE = 15  # below the statement at line 13
STATEMENT = "The system SHALL work."
REASON = "the function hands its argument back"
WHY = "The assertion compares the returned value, so another value fails it."
CHECKED = answer(file=UNIT, line=6, reasoning=WHY)
SAME = "def same(value):\n    return value\n"
ONLY_DECORATED = DECORATOR + "@deco\ndef same(a):\n    return a * 1\n"


def passthrough(root, source=SAME, *, body="assert same(1) == 1"):
    """Return a project whose measured code holds nothing to mutate and whose test checks it."""
    return project(root, source, body, names="same")


def answers(root, given=CHECKED, **verdicts):
    """Write the canned file, with an answer about the mark unless given is None."""
    found = {"implemented": answer(file=CODE, line=1), "tested": answer(file=UNIT, line=5), **verdicts}
    if given is not None:
        found["unmutable"] = given
    write(root, "stub.json", json.dumps({REQ: found}))


@contextmanager
def recorded():
    """Keep each question about an `Unmutable` mark."""
    asked = []
    ask = judge.Stub.unmutable

    def keep(self, subject, text, tests):
        asked.append(text)
        return ask(self, subject, text, tests)

    with patch.object(judge.Stub, "unmutable", keep):
        yield asked


def rows(found, rule):
    return [each for each in results(found) if each["ruleId"] == rule]


def error(found):
    (row,) = rows(found, "earnest/evidence-failed")
    assert found.returncode == 1, found.stderr
    return row["message"]["text"]


def add_line(root, line):
    write(root, SPEC, read(root, SPEC).replace(STATEMENT, f"{STATEMENT}\n\n{line}"))


def mark(root, reason=REASON):
    """Copy the line that the error prints into the requirement, and return its fingerprint."""
    ((line, fingerprint),) = LINE.findall(error(run(root)))
    add_line(root, f"{line}{reason}")
    return fingerprint


def current_fingerprint(root):
    """Return the fingerprint that an override of the implementation verdict is told to name."""
    answers(root, None, implemented=answer("not-satisfied", file=CODE, line=1))
    (finding,) = rows(run(root), "earnest/judge-not-satisfied")
    (found,) = re.findall(r"names the fingerprint ([0-9a-f]{12})", finding["message"]["text"])
    answers(root)
    return found


# [utest->earnest-req-123]
@pytest.mark.parametrize("source", [SAME, ONLY_DECORATED], ids=["nothing to mutate", "only decorated"])
def test_a_confirmed_mark_clears_the_error_and_keeps_the_requirement_judged(tmp_path, source):
    root = passthrough(tmp_path / "repo", source)
    fingerprint = mark(root)
    answers(root)
    with recorded() as asked:
        found = run(root)
        assert found.returncode == 0, found.stderr + found.stdout
        # the decorator itself runs only on import, which is its own note
        (note,) = [r for r in results(found) if r["ruleId"] != "earnest/uncovered"]
        assert (note["ruleId"], note["level"], located(note)) == ("earnest/unmutable", "note", (SPEC, MARK_LINE))
        for part in (REASON, WHY, "stub:sha256:", f"{UNIT}:6", "clears the error"):
            assert part in note["message"]["text"]
        assert [row["author"] for row in note["properties"]["observations"]] == ["maintainer", "judge"]
        assert level(found) == "judged"
        assert held(root) is None
        assert "unmutable: 1" in found.stderr
        (question,) = asked
        for part in (STATEMENT, "return", "def test_code", REASON):
            assert part in question
        again = run(root)
    assert (again.returncode, again.stdout) == (0, found.stdout)
    assert len(asked) == 1
    row = record(root)["judge"]["unmutable"][REQ][fingerprint]
    assert (row["result"], row["path"], row["line"]) == ("satisfied", UNIT, 6)
    assert level(run(root, "lint")) == "traced"


# [utest->earnest-req-123]
def test_a_mark_names_the_fingerprint_that_an_override_of_the_code_names(tmp_path):
    root = passthrough(tmp_path / "repo")
    assert mark(root) == current_fingerprint(root)


# [utest->earnest-req-123]
@pytest.mark.parametrize(
    ("given", "why"),
    [
        (answer("not-satisfied", file=UNIT, line=6, reasoning="It asserts nothing."), "not-satisfied: It asserts"),
        (None, "holds no answer"),
        ({"result": "satisfied", "reasoning": "sure"}, "malformed"),
        (answer(file=CODE, line=1), "malformed"),
    ],
    ids=["rejected", "no answer", "no citation", "citation outside the tests"],
)
def test_a_mark_that_the_judge_does_not_confirm_leaves_the_error_with_the_reason(tmp_path, given, why):
    root = passthrough(tmp_path / "repo")
    mark(root)
    answers(root, given)
    found = run(root)
    text = error(found)
    assert NOTHING in text
    assert f"its mark at {SPEC}:{MARK_LINE} does not count" in text
    assert why in text
    assert not rows(found, "earnest/unmutable")
    assert level(found) == "judged"


# [utest->earnest-req-123]
@pytest.mark.parametrize(
    ("source", "body", "names"),
    [
        (
            "def limit(n):  # pragma: no mutate block\n    if n > 10:\n        return 10\n    return n\n",
            "assert limit(3) == 3",
            "limit",
        ),
        (LIMIT.format("    if n > 10:\n        return 10\n    return n"), "assert limit(3) == 3", "limit"),
    ],
    ids=["pragma", "surviving mutant"],
)
def test_a_mark_clears_no_other_error(tmp_path, source, body, names):
    root = project(tmp_path / "repo", source, body, names=names)
    fingerprint = current_fingerprint(root)
    before = rows(run(root), "earnest/evidence-failed")
    add_line(root, f"**Unmutable**: {REQ} at {fingerprint}, {REASON}")
    with recorded() as asked:
        found = run(root)
    assert found.returncode == 1, found.stderr
    assert rows(found, "earnest/evidence-failed") == before
    assert before
    (drift,) = rows(found, "earnest/unmutable-drift")
    assert (drift["level"], located(drift)) == ("warning", (SPEC, MARK_LINE))
    assert not asked


# [utest->earnest-req-123]
def test_a_mark_is_not_asked_about_while_a_test_fails(tmp_path):
    root = passthrough(tmp_path / "repo")
    mark(root)
    write(root, UNIT, read(root, UNIT).replace("== 1", "== 2"))
    answers(root)
    with recorded() as asked:
        found = run(root)
    assert found.returncode == 1, found.stderr
    assert "failed on the unmutated code" in error(found)
    assert not asked


# [utest->earnest-req-123]
def test_a_change_to_the_measured_code_voids_the_mark(tmp_path):
    root = passthrough(tmp_path / "repo")
    fingerprint = mark(root)
    answers(root)
    assert run(root).returncode == 0
    write(root, CODE, "def same(item):\n    return item\n")
    with recorded() as asked:
        found = run(root)
    ((_, fresh),) = LINE.findall(error(found))
    assert fresh != fingerprint
    (drift,) = rows(found, "earnest/unmutable-drift")
    assert located(drift) == (SPEC, MARK_LINE)
    assert not asked
    assert "unmutable" not in record(root)["judge"]


# [utest->earnest-req-123]
def test_a_rejection_outlives_a_removed_or_reworded_mark(tmp_path):
    root = passthrough(tmp_path / "repo")
    mark(root)
    answers(root, answer("not-satisfied", file=UNIT, line=6, reasoning="It asserts nothing."))
    with recorded() as asked:
        run(root)
        marked = read(root, SPEC)
        write(root, SPEC, marked.replace("**Unmutable**: ", "Once: "))
        run(root)
        write(root, SPEC, marked.replace(REASON, "another reason"))
        found = run(root)
    assert "not-satisfied: It asserts nothing." in error(found)
    assert len(asked) == 1


# [utest->earnest-req-123]
def test_a_repeated_mark_is_a_duplicate(tmp_path):
    root = passthrough(tmp_path / "repo")
    fingerprint = mark(root)
    add_line(root, f"Unmutable: {REQ} at {fingerprint}, again")
    answers(root)
    (duplicate,) = rows(run(root), "earnest/duplicate")
    assert fingerprint in duplicate["message"]["text"]


# [utest->earnest-req-123]
@pytest.mark.parametrize(
    "line",
    [
        f"Unmutable: {REQ} at *, all",
        f"Unmutable: {REQ} at {'0' * 32}, too long",
        f"Unmutable: {REQ} at {'0' * 12}",
        f"Unmutable: {REQ} at {'0' * 12}, <reason>",
        f"unmutable: {REQ} at {'0' * 12}, lower case",
        f"_Unmutable_: {REQ} at {'0' * 12}, emphasis",
        f"Unmutable: shop-req-2 at {'0' * 12}, another requirement",
        f"<span>\nUnmutable: {REQ} at {'0' * 12}, after raw HTML",
    ],
)
def test_a_line_that_is_no_mark_or_that_a_reader_might_not_see_is_a_near_miss(tmp_path, line):
    root = passthrough(tmp_path / "repo")
    add_line(root, line)
    found = run(root, "lint")
    assert found.returncode == 1, found.stdout
    assert rows(found, "earnest/near-miss")


# [utest->earnest-req-123]
def test_a_confirmed_mark_does_not_block_supervised_completion_and_a_rejected_one_does(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    root = passthrough(tmp_path / "repo")
    mark(root)
    answers(root)
    assert completion(root) == ([], [])
    answers(root, answer("not-satisfied", file=UNIT, line=6))
    (failure,), gaps = completion(root)
    assert NOTHING in failure
    assert "does not count" in failure
    assert UNPROVEN in gaps


# [utest->earnest-req-123]
def test_a_cleared_requirement_beside_a_broken_one_is_not_credited_to_it(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    root = passthrough(tmp_path / "repo", SAME + "\n\n" + ADD, body="assert same(1) == 1")
    mark(root)
    answers(root)
    assert completion(root) == ([], [])


# [utest->earnest-req-123]
def test_the_claude_code_judge_is_asked_with_the_verdict_schema_and_must_cite_a_test(tmp_path):
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")
    tests = (judge.Region(None, UNIT, 4, 6),)
    with patch.object(claude_code, "_request", return_value=CHECKED) as request:
        assert model.unmutable(REQ, "question", tests) == ("satisfied", WHY, UNIT, 6)
    request.assert_called_once_with("claude-opus-4-6", "question", claude_code._SCHEMA)
    for wrong in (answer(file=CODE, line=1), {"result": "satisfied"}, None):
        with patch.object(claude_code, "_request", return_value=wrong), pytest.raises(claude_code.CLIError):
            model.unmutable(REQ, "question", tests)


# [utest->earnest-req-123]
def test_a_failed_request_leaves_the_error_and_stops_the_later_questions(tmp_path):
    fingerprint = judge.fingerprint(tmp_path, ())  # an index without a measurement has no code regions
    line = f"Unmutable: {REQ} at {fingerprint}, {REASON}"
    write(tmp_path, SPEC, HEAD + requirement(statement=f"{STATEMENT}\n\n{line}"))
    index = build_index(specs.read(tmp_path), [])
    errors = [Finding(CODE, 1, "earnest/evidence-failed", REQ, "nothing to mutate")]
    model = claude_code.ClaudeCode("claude-code:claude-opus-4-6")
    with patch.object(claude_code, "_request", side_effect=claude_code.CLIError("request timed out")) as request:
        first = equivalent.settle_unmutable(tmp_path, index, errors, model, {}, failure="")
        later = equivalent.settle_unmutable(tmp_path, index, errors, model, {}, failure=first.failure)
    request.assert_called_once()
    assert not first.cleared
    assert "the judge gave no usable answer: request timed out" in first.errors[0].message
    assert "not asked, because an earlier request failed: request timed out" in later.errors[0].message
    assert later.slot == {}
