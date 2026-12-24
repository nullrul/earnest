"""The judge's file of canned answers, the overrides over its questions and what it reports about each answer."""

import hashlib
import json
from dataclasses import replace

import pytest

from earnest import judge
from earnest.index import Region
from earnest.reporter import Finding, location
from tests.judge_support import (
    FIRST_OVERRIDE_LINE,
    GREET,
    PROSE_ITEM,
    REQ_ID,
    SPEC,
    answer,
    ask,
    at,
    index,
    one,
    over,
    overridden,
    stub,
    write_code,
)


REQ = "shop-req-1"
HEADING = 9  # the line of GREET_ITEM's heading
SELECTOR = "set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>"
UNFIT = [
    pytest.param([], "the file is not a JSON object", id="no object"),
    pytest.param(
        {REQ: []},
        "each requirement maps implemented, tested, change, equivalent or unmutable to an answer, not []",
        id="answers that are no object",
    ),
    pytest.param(
        {REQ: {"reviewed": 1}},
        "each requirement maps implemented, tested, change, equivalent or unmutable to an answer, not {'reviewed': 1}",
        id="unknown question",
    ),
    pytest.param(
        {REQ: {"change": "maybe"}}, "the answer to the change question is yes or no, not 'maybe'", id="change"
    ),
    pytest.param({REQ: {"equivalent": []}}, "equivalent maps fingerprints to answers, not []", id="equivalent"),
    pytest.param({REQ: {"tested": "yes"}}, "an answer is an object, not 'yes'", id="answer"),
]
NO_RESULT = "an answer has a result of satisfied or not-satisfied, a reasoning and a location: "
NO_PLACE = "a location is a file and a line from 1: "
UNFIT += [
    pytest.param({REQ: {"tested": entry}}, NO_RESULT + repr(entry), id=name)
    for name, entry in (
        ("result", answer("maybe")),
        ("reasoning", answer(reasoning=5)),
        ("location", {**answer(), "location": "src/a.py"}),
    )
]
UNFIT += [
    pytest.param({REQ: {"tested": entry}}, NO_PLACE + repr(entry["location"]), id=name)
    for name, entry in (
        ("file", answer(file=5)),
        ("part of a line", answer(line=2.5)),
        ("boolean line", answer(line=True)),
        ("line zero", answer(line=0)),
    )
]


def refused(value, root):
    """Return what the judge says when it cannot use a selector."""
    with pytest.raises(judge.JudgeError) as error:
        judge.load_model(value, root)
    return str(error.value)


def question(kind="implemented"):
    """Return a question about the greet requirement."""
    return next(each for each in judge.questions(index(), {REQ: "traced"}) if each.kind == kind)


def judged_with(tmp_path, implemented, found=None):
    """Judge the greet requirement with a stub whose implementation answer is the given one."""
    return ask(found or index(), stub(tmp_path, {REQ: {**GREET, "implemented": implemented}}), tmp_path)


def observed(question_kind, author, reasoning, path, line):
    return {
        "method": "inspection",
        "subject": REQ,
        "question": question_kind,
        "author": author,
        "result": "satisfied",
        "reasoning": reasoning,
        "location": location(path, line),
    }


# [utest->earnest-req-139]
@pytest.mark.parametrize(("data", "reason"), UNFIT)
def test_a_file_of_answers_in_another_form_is_refused_with_its_fault(tmp_path, data, reason):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert (
        refused(f"stub:{path}", tmp_path)
        == f"the stub model's file {path} is not an object of canned verdicts: {reason}"
    )


# [utest->earnest-req-139]
def test_a_file_of_answers_that_cannot_be_read_is_named(tmp_path):
    message = refused(f"stub:{tmp_path / 'absent.json'}", tmp_path)
    assert message.startswith("the stub model's file cannot be read: ")
    assert "absent.json" in message


# [utest->earnest-req-139]
def test_every_key_that_a_file_names_twice_is_listed(tmp_path):
    path = tmp_path / "verdicts.json"
    path.write_text('{"a": {}, "a": {}, "b": {}, "b": {}}', encoding="utf-8")
    assert refused(f"stub:{path}", tmp_path).endswith(": it names a, b more than once")


# [utest->earnest-req-139]
def test_a_question_that_the_file_does_not_answer_is_named(tmp_path):
    with pytest.raises(judge.JudgeError) as error:
        stub(tmp_path, {}).ask(question())
    assert str(error.value) == f"the stub model's file holds no answer to `{REQ}` implemented"


# [utest->earnest-req-139]
def test_one_requirement_can_hold_each_kind_of_answer(tmp_path):
    kept = {**GREET, "change": "no", "equivalent": {}, "unmutable": answer(file="tests/a.py", line=2)}
    model = stub(tmp_path, {REQ: kept})
    assert model.ask(question("tested")).path == "tests/a.py"
    assert model.unmutable(REQ, "", [Region(REQ_ID, "tests/a.py", 1, 4)]) == ("satisfied", "it does", "tests/a.py", 2)


# [utest->earnest-req-123]
def test_marked_code_that_the_file_does_not_answer_is_named(tmp_path):
    with pytest.raises(judge.JudgeError) as error:
        stub(tmp_path, {REQ: GREET}).unmutable(REQ, "", [])
    assert str(error.value) == f"the stub model's file holds no answer to `{REQ}` unmutable"


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    ("entry", "fault"),
    [
        pytest.param({}, "no answer", id="none for the requirement"),
        pytest.param({REQ: {"equivalent": {"abc": {"result": "equivalent"}}}}, "a malformed answer", id="malformed"),
    ],
)
def test_a_mark_without_a_usable_answer_says_what_the_file_lacks(tmp_path, entry, fault):
    with pytest.raises(judge.JudgeError) as error:
        stub(tmp_path, entry).equivalent(REQ, "abc", "")
    assert str(error.value) == f"the stub model's file holds {fault} to `{REQ}` equivalent abc"


# [utest->earnest-req-35]
def test_the_model_keeps_the_full_id_that_the_selector_names(tmp_path):
    selector = "claude-code:claude-opus-9-9"
    assert judge.load_model(selector, tmp_path).id == selector


# [utest->earnest-req-36]
@pytest.mark.parametrize("value", [None, "", "stub", "stub:", "anthropic:claude-opus-9-9"])
def test_a_selector_that_names_no_judge_says_what_to_set(tmp_path, value):
    assert refused(value, tmp_path) == SELECTOR


# [utest->earnest-req-140]
def test_a_second_override_of_a_question_is_an_error_and_the_first_stands(tmp_path):
    now = at(tmp_path)
    first = over("implemented", now, "the maintainer read it")
    second = over("implemented", now, "read again", FIRST_OVERRIDE_LINE + 1)
    result = ask(overridden(first, second), stub(tmp_path, {REQ: GREET}), tmp_path)
    message = f"`{REQ}` implemented is already overridden at {SPEC}:{first.line}: keep one of the two overrides"
    assert result.findings == [Finding(SPEC, second.line, "earnest/duplicate", REQ, message)]
    assert result.observations[0]["reasoning"] == "the maintainer read it"


# [utest->earnest-req-6]
def test_a_drifted_override_is_reported_with_both_verdicts_and_the_fingerprint_to_write(tmp_path):
    now = at(tmp_path)
    written = over("implemented", "000000000000", "the maintainer read it")
    result = ask(overridden(written), stub(tmp_path, {REQ: GREET}), tmp_path)
    message = (
        f"the override of `{REQ}` implemented drifted: it names the fingerprint 000000000000, and what it is about now"
        f" has {now}; the judge now answers satisfied; review the change, then write {now} in the override"
    )
    both = (
        observed("implemented", "maintainer", "the maintainer read it", SPEC, written.line),
        observed("implemented", "judge", "it does", "src/a.py", 3),
    )
    assert result.findings == [Finding(SPEC, written.line, "earnest/override-drift", REQ, message)]
    assert result.findings[0].observations == both  # a finding's equality leaves them out


# [utest->earnest-req-6]
def test_a_fingerprint_reads_the_same_text_alike_and_keeps_its_value(tmp_path):
    (tmp_path / "windows.py").write_bytes(b"  x = 1\r\ny = 2\r\n\r\n")
    (tmp_path / "unix.py").write_bytes(b"  x = 1\ny = 2\n")
    (tmp_path / "outdented.py").write_bytes(b"x = 1\ny = 2\n")
    windows, unix, outdented = (
        judge.fingerprint(tmp_path, [Region(REQ_ID, name, 1, 3)]) for name in ("windows.py", "unix.py", "outdented.py")
    )
    assert windows == unix != outdented
    # a written override names this value, so the way it is computed cannot change under it
    digests = sorted(f"sha256:{hashlib.sha256(text).hexdigest()}" for text in (b"  x = 1", b"y = 2"))
    both = [Region(REQ_ID, "unix.py", 1, 1), Region(REQ_ID, "unix.py", 2, 2)]
    assert judge.fingerprint(tmp_path, both) == hashlib.sha256("".join(digests).encode()).hexdigest()[:12]


# [utest->earnest-req-141]
@pytest.mark.parametrize(
    ("cited", "where"),
    [
        pytest.param(("src/a.py", 3), ("src/a.py", 3), id="inside the asked code"),
        pytest.param(("./src//a.py", 3), ("src/a.py", 3), id="another spelling of the file"),
        pytest.param(("src/b.py", 1), (SPEC, HEADING), id="a file that was not asked about"),
    ],
)
def test_a_negative_verdict_warns_where_it_cites_the_asked_code_else_at_the_heading(tmp_path, cited, where):
    path, line = cited
    result = judged_with(tmp_path, answer("not-satisfied", path, line, "no"))
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line, found.subject) == (*where, REQ)


# [utest->earnest-req-141]
@pytest.mark.parametrize(
    ("path", "line"),
    [
        pytest.param("missing.py", 1, id="no such file"),
        pytest.param("src", 1, id="a folder"),
        pytest.param(".git/config", 1, id="Git's own file"),
        pytest.param("src/../src/a.py", 1, id="a path that climbs"),
        pytest.param("src/a.py", 99, id="past the end"),
        pytest.param("n" * 300, 1, id="a name too long to open"),
        pytest.param("", 1, id="no path"),
        pytest.param("{root}/src/a.py", 1, id="an absolute path"),
    ],
)
def test_a_verdict_that_cites_no_line_of_the_work_tree_is_recorded_at_the_heading(tmp_path, path, line):
    write_code(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    result = judged_with(tmp_path, answer(file=path.format(root=tmp_path), line=line))
    assert result.observations[0]["location"] == location(SPEC, HEADING)


# [utest->earnest-req-2]
def test_the_warning_shows_control_characters_of_the_reasoning_as_escapes(tmp_path):
    result = judged_with(tmp_path, answer("not-satisfied", reasoning="né\nno\x1b"))
    assert one(result, "earnest/judge-not-satisfied").message.endswith(": né\\nno\\x1b")


# [utest->earnest-req-141]
def test_the_observations_of_a_run_are_whole_and_ordered_by_requirement(tmp_path):
    second = replace(PROSE_ITEM, shall=True)
    found = index(items=(second, replace(second, id=REQ_ID, line=HEADING)))
    other = {"implemented": answer(file="src/b.py", line=1), "tested": answer(file="tests/a.py")}
    result = ask(found, stub(tmp_path, {REQ: GREET, "shop-req-2": other}), tmp_path)
    assert [(each["subject"], each["question"]) for each in result.observations] == [
        (REQ, "implemented"),
        (REQ, "tested"),
        ("shop-req-2", "implemented"),
        ("shop-req-2", "tested"),
    ]
    assert result.observations[0] == observed("implemented", "judge", "it does", "src/a.py", 3)


# [utest->earnest-req-46]
def test_a_supervised_check_receives_each_pair_of_effective_verdicts(tmp_path):
    received: list[dict[str, object]] = []
    standing = over("tested", at(tmp_path, "tests/a.py", 4), "the maintainer read it")
    token = judge.completed_pairs.set(received)
    try:
        judged_with(tmp_path, answer("not-satisfied"), overridden(standing))
    finally:
        judge.completed_pairs.reset(token)
    assert received == [
        {"subject": REQ, "question": "implemented", "result": "not-satisfied", "author": "judge"},
        {"subject": REQ, "question": "tested", "result": "satisfied", "author": "maintainer"},
    ]


# [utest->earnest-req-28]
def test_code_that_is_not_utf_8_is_shown_and_recorded_with_replacement_characters(tmp_path):
    write_code(tmp_path)
    (tmp_path / "src" / "a.py").write_bytes(b"name = '\xff'\n")
    result = judged_with(tmp_path, answer(line=1))
    assert result.slot["requirements"][REQ]["regions"][0]["text"] == "name = '\ufffd'\n"
    assert "name = '\ufffd'\n" in judge.question_text(tmp_path, question())
