"""Unit tests for the judge: the stub model, its questions and its observations (D14)."""

import hashlib
import re
from dataclasses import replace
from pathlib import Path

import pytest

from earnest import judge
from earnest.index import Region
from tests.judge_support import (
    GREET,
    GREET_CODE,
    GREET_ITEM,
    LEVELS,
    OTHER,
    PROSE_ITEM,
    REQ_ID,
    REQS,
    SPEC,
    STATEMENT,
    TAGGED,
    Counting,
    answer,
    ask,
    at,
    code,
    files_index,
    first_model_id,
    index,
    one,
    over,
    overridden,
    rules,
    stub,
    write_code,
)
from tests.sarif import write


def test_the_model_id_is_the_stub_and_the_files_sha256(tmp_path):
    model = stub(tmp_path, {})
    data = (tmp_path / "verdicts.json").read_bytes()
    assert model.id == "stub:sha256:" + hashlib.sha256(data).hexdigest()


def test_the_prompt_hash_is_the_prompts_sha256():
    assert judge.PROMPT_HASH.startswith("sha256:")
    assert len(judge.PROMPT_HASH) == len("sha256:") + 64


@pytest.mark.parametrize("value", [None, "", "foo:x", "stub:", "stub"])
def test_an_unset_or_unknown_model_cannot_run(value):
    with pytest.raises(judge.JudgeError):
        judge.load_model(value, Path())


def test_a_missing_file_cannot_run(tmp_path):
    with pytest.raises(judge.JudgeError, match="cannot be read"):
        judge.load_model(f"stub:{tmp_path / 'none.json'}", tmp_path)


@pytest.mark.parametrize(
    "data",
    [
        "[]",
        "not json",
        '{"shop-req-1": []}',
        '{"shop-req-1": {"ok": {}}}',
        '{"shop-req-1": {"change": "maybe"}}',
        '{"shop-req-1": {"change": {}}}',
        '{"shop-req-1": {"tested": {"result": "maybe", "reasoning": "x", "location": {"file": "a", "line": 1}}}}',
        '{"shop-req-1": {"tested": {"result": "satisfied", "reasoning": "x", "location": {"file": "a", "line": 0}}}}',
        '{"shop-req-1": {"tested": {"result": "satisfied", "reasoning": "x"}}}',
    ],
)
def test_a_file_that_is_not_the_object_of_canned_verdicts_cannot_run(tmp_path, data):
    path = tmp_path / "verdicts.json"
    path.write_text(data)
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        judge.load_model(f"stub:{path}", tmp_path)


def test_a_question_the_file_does_not_answer_cannot_run(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"implemented": answer()}})
    with pytest.raises(judge.JudgeError, match="shop-req-1` tested"):
        ask(index(), model, tmp_path)


def test_each_traced_requirement_with_a_statement_asks_two_questions_and_others_none():
    asked = judge.questions(index(), LEVELS)
    assert [(question.subject, question.kind) for question in asked] == [
        ("shop-req-1", "implemented"),
        ("shop-req-1", "tested"),
    ]
    implemented, tested = asked
    assert [region.path for region in implemented.regions] == ["src/a.py"]
    assert [region.path for region in tested.regions] == ["tests/a.py"]
    assert judge.questions(index(), {"shop-req-1": "untraced", "shop-req-2": "traced"}) == []


def test_a_tested_question_asks_about_the_regions_of_unit_and_integration_tests():
    asked = judge.questions(index(code("tests/i.py", "itest->shop-req-1", 3)), LEVELS)
    tested = next(question for question in asked if question.kind == "tested")
    assert sorted(region.path for region in tested.regions) == ["tests/a.py", "tests/i.py"]


def test_a_not_satisfied_verdict_sits_at_its_location_inside_an_asked_region(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"implemented": answer("not-satisfied"), "tested": answer()}})
    result = ask(index(), model, tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line, found.subject) == ("src/a.py", 3, "shop-req-1")
    assert "it does" in found.message
    assert found.observations[0]["author"] == "judge"


def test_a_not_satisfied_verdict_outside_the_asked_regions_sits_at_the_heading(tmp_path):
    outside = answer("not-satisfied", file="src/a.py", line=9)
    model = stub(tmp_path, {"shop-req-1": {"implemented": answer(), "tested": outside}})
    result = ask(index(), model, tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 9)


def test_observations_are_sorted_by_subject_and_question(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"tested": answer(file="tests/a.py"), "implemented": answer()}})
    result = ask(index(), model, tmp_path)
    assert [(each["subject"], each["question"], each["method"]) for each in result.observations] == [
        ("shop-req-1", "implemented", "inspection"),
        ("shop-req-1", "tested", "inspection"),
    ]


def test_a_standing_override_replaces_its_question_which_is_not_asked(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"tested": answer(file="tests/a.py")}})
    index = overridden(over("implemented", at(tmp_path), "the gateway greets"))
    result = ask(index, model, tmp_path)
    implemented, tested = result.observations
    assert implemented == {
        "method": "inspection",
        "subject": "shop-req-1",
        "question": "implemented",
        "author": "maintainer",
        "result": "satisfied",
        "reasoning": "the gateway greets",
        "location": {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 14}},
    }
    assert tested["author"] == "judge"


def test_two_overrides_of_one_id_and_kind_are_a_duplicate(tmp_path):
    model = stub(tmp_path, {"shop-req-1": {"tested": answer(file="tests/a.py")}})
    now = at(tmp_path)
    index = overridden(over("implemented", now, "one"), over("implemented", now, "two", 15))
    result = ask(index, model, tmp_path)
    found = one(result, "earnest/duplicate")
    assert (found.path, found.line) == (SPEC, 15)
    assert result.observations[0]["reasoning"] == "one"


@pytest.mark.parametrize(("tested", "level"), [("satisfied", "judged"), ("not-satisfied", "traced")])
def test_judged_means_traced_with_every_question_satisfied_or_overridden(tmp_path, tested, level):
    model = stub(tmp_path, {"shop-req-1": {"tested": answer(tested, file="tests/a.py")}})
    index = overridden(over("implemented", at(tmp_path), "why"))
    assert ask(index, model, tmp_path).levels == {"shop-req-1": level, "shop-req-2": "traced"}


def test_an_override_whose_region_changed_drifts_and_carries_both_observations(tmp_path):
    before = at(tmp_path)
    (tmp_path / "src/a.py").write_text("line 1\nline 2\nchanged\nline 4\nline 5\n")
    verdicts = {"implemented": answer("not-satisfied", reasoning="it moved"), "tested": GREET["tested"]}
    result = ask(
        overridden(over("implemented", before, "why")),
        stub(tmp_path, {"shop-req-1": verdicts}),
        tmp_path,
    )
    found = one(result, "earnest/override-drift")
    assert (found.path, found.line) == (SPEC, 14)
    assert before in found.message
    assert at(tmp_path) in found.message
    assert [(each["author"], each["result"]) for each in found.observations] == [
        ("maintainer", "satisfied"),
        ("judge", "not-satisfied"),
    ]
    warning = one(result, "earnest/judge-not-satisfied")
    assert (warning.path, warning.line) == ("src/a.py", 3)
    assert "it moved" in warning.message
    assert at(tmp_path) in warning.message
    assert result.observations[0] == found.observations[1]
    assert result.levels["shop-req-1"] == "traced"


def test_an_override_whose_region_held_still_does_not_drift(tmp_path):
    now = at(tmp_path)
    (tmp_path / "src/cited.py").write_text("other\n")
    model = Counting(stub(tmp_path, {"shop-req-1": {"tested": GREET["tested"]}}))
    result = ask(overridden(over("implemented", now, "why")), model, tmp_path)
    assert "earnest/override-drift" not in rules(result)
    assert model.asked == [("shop-req-1", "tested")]


def test_a_relative_stub_path_reads_against_the_working_directory(tmp_path, monkeypatch):
    stub(tmp_path, {"shop-req-1": GREET})
    monkeypatch.chdir(tmp_path)
    model = judge.load_model("stub:verdicts.json", tmp_path / "elsewhere")
    assert isinstance(model, judge.Stub)
    assert model.id == first_model_id(tmp_path)
    assert model.answers["shop-req-1"]["tested"].path == "tests/a.py"


def test_a_file_nested_past_the_parser_s_depth_cannot_run(tmp_path):
    path = tmp_path / "deep.json"
    path.write_text("[" * 100_000 + "]" * 100_000)
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        judge.load_model(f"stub:{path}", tmp_path)


def under_tested_override(tmp_path, path, text):
    """Rewrite path as text under a `tested` override of the code as it was, and return the judge run."""
    before = at(tmp_path, "tests/a.py", 4)
    (tmp_path / path).write_text(text)
    model = Counting(stub(tmp_path, {"shop-req-1": GREET}))
    return model, ask(overridden(over("tested", before, "why")), model, tmp_path)


def test_a_positive_judge_verdict_counts_after_a_tested_override_drifts(tmp_path):
    model, result = under_tested_override(tmp_path, "tests/a.py", "line 1\nchanged\nline 3\nline 4\n")
    found = one(result, "earnest/override-drift")
    assert found.subject == "shop-req-1"
    assert model.asked == [("shop-req-1", "implemented"), ("shop-req-1", "tested")]
    tested = [each for each in result.observations if each["question"] == "tested"]
    assert [(each["author"], each["result"]) for each in tested] == [("judge", "satisfied")]
    assert rules(result) == ["earnest/override-drift"]
    assert result.levels["shop-req-1"] == "judged"


def test_a_tested_override_holds_when_only_the_code_changes(tmp_path):
    model, result = under_tested_override(tmp_path, "src/a.py", "line 1\nline 2\nchanged\nline 4\nline 5\n")
    assert "earnest/override-drift" not in rules(result)
    assert model.asked == [("shop-req-1", "implemented")]


def test_an_override_drifts_when_tests_stop_covering_the_second_file(tmp_path):
    def judged(override, covered):
        text = REQS.replace(f"{STATEMENT}\n", f"{STATEMENT}\n{override}", 1)
        return ask(files_index(tmp_path, TAGGED | {SPEC: text}, covered), model, tmp_path)

    both = [("src/a.py", 4, 5), ("src/b.py", 1, 2)]
    model = stub(tmp_path, {"shop-req-1": {**GREET, "implemented": answer("not-satisfied")}})
    printed = one(judged("", both), "earnest/judge-not-satisfied").message
    (fingerprint,) = re.findall(r"\b[0-9a-f]{12}\b", printed)
    override = f"Override: shop-req-1 implemented at {fingerprint}, why\n"
    assert rules(judged(override, both)) == []
    assert sorted(rules(judged(override, both[:1]))) == ["earnest/judge-not-satisfied", "earnest/override-drift"]


def test_control_characters_in_the_judge_s_reasoning_are_escaped_in_the_finding_message(tmp_path):
    shouting = answer("not-satisfied", reasoning="bad\n\x1b[31mred\r")
    result = ask(
        index(), stub(tmp_path, {"shop-req-1": {"implemented": shouting, "tested": GREET["tested"]}}), tmp_path
    )
    found = one(result, "earnest/judge-not-satisfied")
    assert "bad\\n\\x1b[31mred\\r" in found.message
    assert not any(character in found.message for character in "\n\r\x1b")


@pytest.mark.parametrize(
    "file", ["/etc/passwd", "../outside.py", "src/../src/a.py", "src/missing.py", ".git/config", "src/.git/HEAD"]
)
def test_a_verdict_location_outside_the_work_tree_falls_back_to_the_heading(tmp_path, file):
    write_code(tmp_path)
    for path in (".git/config", "src/.git/HEAD"):  # they exist, and must still be refused
        write(tmp_path, path, "line\n" * 5)
    stray = answer("not-satisfied", file=file, line=3)
    result = ask(index(), stub(tmp_path, {"shop-req-1": {"implemented": stray, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 9)
    implemented = result.observations[0]
    assert implemented["location"] == {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 9}}


def test_a_verdict_line_past_the_end_of_its_file_falls_back_to_the_heading(tmp_path):
    write_code(tmp_path)
    past = answer("not-satisfied", file="src/a.py", line=9999)
    result = ask(index(), stub(tmp_path, {"shop-req-1": {"implemented": past, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 9)


@pytest.mark.parametrize("kind", ["symlink", "symlinked directory", "unreadable"])
def test_a_verdict_location_at_a_symlink_or_unreadable_file_falls_back_to_the_heading(tmp_path, kind):
    write_code(tmp_path)
    cited = tmp_path / "src/cited.py"
    if kind == "symlink":
        cited.symlink_to(tmp_path / "src/a.py")
    elif kind == "symlinked directory":  # src/vendor -> a directory outside the tree
        outside = tmp_path.parent / f"{tmp_path.name}-outside"
        outside.mkdir()
        (outside / "cited.py").write_text("x = 1\n" * 5)
        (tmp_path / "src/vendor").symlink_to(outside)
        cited = tmp_path / "src/vendor/cited.py"
    else:
        cited.write_text("x = 1\n" * 5)
        cited.chmod(0)
    try:
        stray = answer("not-satisfied", file=cited.relative_to(tmp_path).as_posix(), line=3)
        result = ask(
            index(), stub(tmp_path, {"shop-req-1": {"implemented": stray, "tested": GREET["tested"]}}), tmp_path
        )
    finally:
        if kind == "unreadable":
            cited.chmod(0o644)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 9)
    assert result.observations[0]["location"] == {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 9}}


def test_a_verdict_location_with_a_dot_component_normalises_to_its_work_tree_file(tmp_path):
    write_code(tmp_path)
    dotted = answer("not-satisfied", file="./src//a.py", line=3)
    result = ask(index(), stub(tmp_path, {"shop-req-1": {"implemented": dotted, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == ("src/a.py", 3)
    assert result.observations[0]["location"] == {"artifactLocation": {"uri": "src/a.py"}, "region": {"startLine": 3}}


def test_an_override_under_a_duplicate_of_its_item_counts_for_nothing(tmp_path):
    again = replace(
        GREET_ITEM, path="openspec/specs/other/spec.md", overrides=(over("implemented", at(tmp_path), "why"),)
    )
    found = index(items=(GREET_ITEM, PROSE_ITEM, again))
    model = Counting(stub(tmp_path, {"shop-req-1": GREET}))
    result = ask(found, model, tmp_path)
    assert ("shop-req-1", "implemented") in model.asked
    assert all(each["author"] == "judge" for each in result.observations if each["subject"] == "shop-req-1")


def fingerprint_of(root, files, covered=None):
    found = files_index(root, files, covered)
    item = next(each for each in found.items if each.id == REQ_ID)
    return judge.fingerprint(root, judge.regions(found, item, judge.KINDS["implemented"]))


@pytest.mark.parametrize(
    ("edited", "covered"),
    [
        ({"src/a.py": TAGGED["src/a.py"].replace("return 1", "return 2")}, None),
        ({"src/b.py": "x = 1\n"}, [("src/a.py", 4, 5), ("src/b.py", 1, 1)]),
        ({}, [("src/b.py", 1, 2)]),
        ({"src/b.py": TAGGED["src/b.py"] + "more = 1\n"}, [("src/a.py", 4, 5), ("src/b.py", 1, 3)]),
        ({}, [("src/a.py", 4, 5)]),
        ({}, [("src/a.py", 4, 5), ("src/b.py", 1, 2), ("src/c.py", 1, 1)]),
    ],
)
def test_the_fingerprint_changes_with_covered_code(tmp_path, edited, covered):
    assert fingerprint_of(tmp_path / "one", TAGGED) != fingerprint_of(tmp_path / "two", TAGGED | edited, covered)


@pytest.mark.parametrize(
    ("edited", "covered"),
    [
        ({"src/a.py": "\n" + TAGGED["src/a.py"]}, [("src/a.py", 5, 6), ("src/b.py", 1, 2)]),
        ({"src/a.py": TAGGED["src/b.py"], "src/b.py": TAGGED["src/a.py"]}, [("src/a.py", 1, 2), ("src/b.py", 4, 5)]),
        ({"tests/a.py": "t = 1\n"}, None),
        ({"src/a.py": f"{OTHER}{GREET_CODE}"}, [("src/a.py", 3, 4), ("src/b.py", 1, 2)]),
        ({"src/a.py": f"import os\n\n\n{GREET_CODE}"}, None),
        ({"src/b.py": TAGGED["src/b.py"] + OTHER}, None),
    ],
)
def test_the_fingerprint_stays_with_the_same_covered_text(tmp_path, edited, covered):
    assert fingerprint_of(tmp_path / "one", TAGGED) == fingerprint_of(tmp_path / "two", TAGGED | edited, covered)


def test_windows_line_endings_give_the_same_fingerprint(tmp_path):
    plain = fingerprint_of(tmp_path, TAGGED)
    for path in ("src/a.py", "src/b.py"):
        (tmp_path / path).write_bytes((tmp_path / path).read_bytes().replace(b"\n", b"\r\n"))
    assert fingerprint_of(tmp_path, {}) == plain


def test_a_line_that_moves_from_one_region_to_the_next_changes_the_fingerprint(tmp_path):
    write(tmp_path, "a.py", "1\n2\n3\n")

    def split_after(line):
        spans = ((1, line), (line + 1, 3))
        return judge.fingerprint(tmp_path, [Region(REQ_ID, "a.py", *span) for span in spans])

    assert split_after(1) != split_after(2)


def test_a_requirement_named_twice_in_a_verdicts_file_cannot_run(tmp_path):
    entry = '{"implemented": {"result": "satisfied", "reasoning": "r", "location": {"file": "a", "line": 1}}}'
    path = tmp_path / "verdicts.json"
    path.write_text(f'{{"shop-req-3": {entry}, "shop-req-3": {entry}}}', encoding="utf-8")
    with pytest.raises(judge.JudgeError, match=r"shop-req-3"):
        judge.load_model(f"stub:{path}", tmp_path)


def test_a_key_named_twice_reaches_the_message_escaped(tmp_path):
    path = tmp_path / "verdicts.json"
    path.write_text('{"\\u001b[31mX": {}, "\\u001b[31mX": {}}', encoding="utf-8")
    with pytest.raises(judge.JudgeError) as caught:
        judge.load_model(f"stub:{path}", tmp_path)
    assert "\x1b" not in str(caught.value)
    assert "\\x1b[31mX more than once" in str(caught.value)


# [utest->earnest-req-2]
def test_each_unsatisfied_question_has_a_warning_at_its_own_location(tmp_path):
    verdicts = {
        "implemented": answer("not-satisfied", file="src/a.py", line=4),
        "tested": answer("not-satisfied", file="tests/a.py", line=2),
    }
    result = ask(index(), stub(tmp_path, {"shop-req-1": verdicts}), tmp_path)
    assert sorted(
        (finding.rule, finding.level, finding.path, finding.line, finding.observations[0]["question"])
        for finding in result.findings
    ) == [
        ("earnest/judge-not-satisfied", "warning", "src/a.py", 4, "implemented"),
        ("earnest/judge-not-satisfied", "warning", "tests/a.py", 2, "tested"),
    ]


# [utest->earnest-req-6]
@pytest.mark.parametrize(("kind", "path", "line"), [("implemented", "src/a.py", 6), ("tested", "tests/a.py", 3)])
def test_an_override_survives_moving_the_region_but_reports_both_verdicts_after_an_edit(tmp_path, kind, path, line):
    original = files_index(tmp_path, TAGGED, [("src/a.py", 4, 5)])
    question = next(q for q in judge.questions(original, LEVELS) if q.kind == kind)
    before = judge.fingerprint(tmp_path, question.regions)
    override = f"Override: shop-req-1 {kind} at {before}, reviewed"
    spec = REQS.replace(STATEMENT, f"{STATEMENT}\n{override}")
    verdicts = {**GREET, kind: answer("not-satisfied", file=path, line=line, reasoning="wrong greeting")}
    model = Counting(stub(tmp_path, {"shop-req-1": verdicts}))

    def check(body):
        files = {SPEC: spec, path: "\n" + body}
        covered = ("src/a.py", 5, 6) if kind == "implemented" else ("src/a.py", 4, 5)
        return ask(files_index(tmp_path, files, [covered]), model, tmp_path)

    moved = check(TAGGED[path])
    assert not moved.findings
    assert model.asked == [("shop-req-1", other) for other in judge.QUESTIONS if other != kind]
    assert [(obs["author"], obs["result"]) for obs in moved.observations if obs["question"] == kind] == [
        ("maintainer", "satisfied")
    ]
    assert moved.levels["shop-req-1"] == "judged"

    model.asked.clear()
    changed = check(TAGGED[path].replace(" 1\n", " 2\n", 1))
    found = one(changed, "earnest/override-drift")
    assert (found.path, found.line, found.level) == (SPEC, 14, "warning")
    assert model.asked == [("shop-req-1", "implemented"), ("shop-req-1", "tested")]
    assert [(obs["author"], obs["result"]) for obs in found.observations] == [
        ("maintainer", "satisfied"),
        ("judge", "not-satisfied"),
    ]
    warning = one(changed, "earnest/judge-not-satisfied")
    assert (warning.path, warning.line, warning.level) == (path, line, "warning")
    assert "wrong greeting" in warning.message
    assert warning.observations == (found.observations[1],)
    assert [obs for obs in changed.observations if obs["question"] == kind] == [found.observations[1]]
    assert changed.levels["shop-req-1"] == "traced"


# [utest->earnest-req-7]
@pytest.mark.parametrize(("kind", "path", "last"), [("implemented", "src/a.py", 5), ("tested", "tests/a.py", 4)])
def test_a_not_satisfied_finding_names_the_fingerprint_that_an_override_of_it_needs(tmp_path, kind, path, last):
    verdicts = {**GREET, kind: answer("not-satisfied", file=path)}
    model = Counting(stub(tmp_path, {"shop-req-1": verdicts}))
    first = ask(index(), model, tmp_path)
    message = one(first, "earnest/judge-not-satisfied").message
    (printed,) = re.findall(r"\b[0-9a-f]{12}\b", message)
    assert printed == at(tmp_path, path, last)

    model.asked.clear()
    second = ask(overridden(over(kind, printed, "reviewed")), model, tmp_path, first.slot)
    assert not second.findings
    assert not model.asked
    assert [(obs["author"], obs["result"]) for obs in second.observations if obs["question"] == kind] == [
        ("maintainer", "satisfied")
    ]


def traced_all(found):
    return {str(each.id): "traced" for each in found.items if each.id.kind == "req"}


# [utest->earnest-req-16]
@pytest.mark.parametrize(
    "body",
    [
        "Members get greeted.",
        "The system shall greet them.",
        "The system may greet them.",
        "The system does it.\n\n```\nThe system SHALL do it.\n```",
        "The system does it.\n\n~~~text\nMUST\n~~~",
    ],
)
def test_a_requirement_without_shall_or_must_outside_a_code_fence_gets_no_question(tmp_path, body):
    found = files_index(tmp_path, TAGGED | {SPEC: REQS.replace(STATEMENT, body)})
    assert traced_all(found) == {"shop-req-1": "traced", "shop-req-2": "traced"}
    assert judge.questions(found, traced_all(found)) == []


AS_WRITTEN = "The system SHALL greet a member.\nThe system MUST do it fast.\n\n- It SHALL greet by name.\n\n```text\nOverride: kept\n```"


# [utest->earnest-req-16]
def test_both_questions_include_the_statement_and_steps_in_order_without_metadata(tmp_path):
    keys = f"Needs: utest\nOverride: shop-req-1 implemented at {'0' * 12}, reviewed previously"
    steps = "- **WHEN** a guest logs in\n- **THEN** the guest sees a welcome"
    scenario = f"#### Scenario: Guest login\n\n`shop-scn-3`\n\n{steps}"
    spec = REQS.replace(STATEMENT, f"{AS_WRITTEN}\n{keys}\n\n{scenario}")
    found = files_index(tmp_path, TAGGED | {SPEC: spec})
    asked = [question for question in judge.questions(found, traced_all(found)) if question.subject == "shop-req-1"]
    assert [q.kind for q in asked] == ["implemented", "tested"]
    payload = f"{AS_WRITTEN}\n\n{steps}\n\nThe member sees a greeting."
    tag = hashlib.sha256(payload.encode()).hexdigest()[:16]
    for question in asked:
        assert question.item.statement == AS_WRITTEN
        text = judge.question_text(tmp_path, question)
        assert (
            f"Question: {question.kind}\nRequirement:\nBEGIN {tag} requirement\n{payload}\nEND {tag}\nCode regions:\n"
            in text
        )
        assert "Needs:" not in text
        assert "shop-req-1 implemented at" not in text
        assert "reviewed previously" not in text
