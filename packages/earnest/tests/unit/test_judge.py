"""Unit tests for the judge: the stub model, its questions and its observations (D14)."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from earnest import adapters, judge
from earnest.index import COMMENT, MARKDOWN, Id, Line, Region, Source, build_index, split_lines
from earnest.reporter import Record
from tests.sarif import write


SPEC = "docs/req.md"
REQS = """# Requirements

`req~greet~1`

When a member logs in, the system shall greet them.

`req~prose~1`

Members get greeted.
"""


def code(path, tag, lines):
    return Source(path, COMMENT, (Line(1, f"# [{tag}]"),), code_lines=frozenset(range(2, lines + 1)), line_count=lines)


def index(*extra):
    tags = (
        code("src/a.py", "impl->req~greet~1", 5),
        code("tests/a.py", "utest->req~greet~1", 4),
        code("src/b.py", "impl->req~prose~1", 3),
    )
    return build_index([Source(SPEC, MARKDOWN, split_lines(REQS)), *tags, *extra])


LEVELS = {"req~greet~1": "traced", "req~prose~1": "traced"}


def answer(result="satisfied", file="src/a.py", line=3, reasoning="it does"):
    return {"result": result, "reasoning": reasoning, "location": {"file": file, "line": line}}


def write_code(root):
    for path, lines in (("src/a.py", 5), ("tests/a.py", 4), ("src/b.py", 3)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("".join(f"line {number}\n" for number in range(1, lines + 1)))


def at(root, path="src/a.py", last=5):
    """Write the tagged files, unless they are there, and return the fingerprint of the region of path."""
    if not (root / path).exists():
        write_code(root)
    return judge.fingerprint(root, [Region(Id("req", "greet", 1), path, 1, last)])


def one(result, rule):
    """Return the one finding of a rule in a judge run."""
    (found,) = [each for each in result.findings if each.rule == rule]
    return found


def ask(found, model, root, slot=None):
    if not (root / "src").exists():
        write_code(root)
    return judge.judge(found, LEVELS, model, root, Record(judge=slot or {"cache": {}}))


def stub(tmp_path, data):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(data))
    return judge.load_model(f"stub:{path}", tmp_path)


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
        '{"req~greet~1": []}',
        '{"req~greet~1": {"ok": {}}}',
        '{"req~greet~1": {"tested": {"result": "maybe", "reasoning": "x", "location": {"file": "a", "line": 1}}}}',
        '{"req~greet~1": {"tested": {"result": "satisfied", "reasoning": "x", "location": {"file": "a", "line": 0}}}}',
        '{"req~greet~1": {"tested": {"result": "satisfied", "reasoning": "x"}}}',
    ],
)
def test_a_file_that_is_not_the_object_of_canned_verdicts_cannot_run(tmp_path, data):
    path = tmp_path / "verdicts.json"
    path.write_text(data)
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        judge.load_model(f"stub:{path}", tmp_path)


def test_a_question_the_file_does_not_answer_cannot_run(tmp_path):
    model = stub(tmp_path, {"req~greet~1": {"implemented": answer()}})
    with pytest.raises(judge.JudgeError, match="req~greet~1` tested"):
        ask(index(), model, tmp_path)


def test_each_traced_ears_requirement_asks_two_questions_and_others_none():
    asked = judge.questions(index(), {**LEVELS, "req~greet~1": "traced"})
    assert [(question.subject, question.kind) for question in asked] == [
        ("req~greet~1", "implemented"),
        ("req~greet~1", "tested"),
    ]
    implemented, tested = asked
    assert [region.path for region in implemented.regions] == ["src/a.py"]
    assert [region.path for region in tested.regions] == ["tests/a.py"]
    assert judge.questions(index(), {"req~greet~1": "untraced", "req~prose~1": "traced"}) == []


def test_a_not_satisfied_verdict_sits_at_its_location_inside_an_asked_region(tmp_path):
    model = stub(tmp_path, {"req~greet~1": {"implemented": answer("not-satisfied"), "tested": answer()}})
    result = ask(index(), model, tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line, found.subject) == ("src/a.py", 3, "req~greet~1")
    assert "it does" in found.message
    assert found.observations[0]["author"] == "judge"


def test_a_not_satisfied_verdict_outside_the_asked_regions_sits_at_the_id_line(tmp_path):
    outside = answer("not-satisfied", file="src/a.py", line=9)
    model = stub(tmp_path, {"req~greet~1": {"implemented": answer(), "tested": outside}})
    result = ask(index(), model, tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 3)


def test_observations_are_sorted_by_subject_and_question(tmp_path):
    model = stub(tmp_path, {"req~greet~1": {"tested": answer(file="tests/a.py"), "implemented": answer()}})
    result = ask(index(), model, tmp_path)
    assert [(each["subject"], each["question"], each["method"]) for each in result.observations] == [
        ("req~greet~1", "implemented", "inspection"),
        ("req~greet~1", "tested", "inspection"),
    ]


def overridden(*lines, code_lines=5):
    text = REQS.replace(
        "When a member logs in, the system shall greet them.\n",
        "When a member logs in, the system shall greet them.\n" + "".join(f"{line}\n" for line in lines),
    )
    tags = (code("src/a.py", "impl->req~greet~1", code_lines), code("tests/a.py", "utest->req~greet~1", 4))
    return build_index([Source(SPEC, MARKDOWN, split_lines(text)), *tags])


def test_a_standing_override_replaces_its_question_which_is_not_asked(tmp_path):
    model = stub(tmp_path, {"req~greet~1": {"tested": answer(file="tests/a.py")}})
    index = overridden(f"Override: req~greet~1 implemented at {at(tmp_path)},  the gateway greets  ")
    result = ask(index, model, tmp_path)
    implemented, tested = result.observations
    assert implemented == {
        "method": "inspection",
        "subject": "req~greet~1",
        "question": "implemented",
        "author": "maintainer",
        "result": "satisfied",
        "reasoning": "the gateway greets",
        "location": {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 6}},
    }
    assert tested["author"] == "judge"


def test_two_overrides_of_one_id_and_kind_are_a_duplicate(tmp_path):
    model = stub(tmp_path, {"req~greet~1": {"tested": answer(file="tests/a.py")}})
    now = at(tmp_path)
    index = overridden(
        f"Override: req~greet~1 implemented at {now}, one", f"Override: req~greet~1 implemented at {now}, two"
    )
    result = ask(index, model, tmp_path)
    found = one(result, "earnest/duplicate")
    assert (found.path, found.line) == (SPEC, 7)
    assert result.observations[0]["reasoning"] == "one"


@pytest.mark.parametrize(("tested", "level"), [("satisfied", "judged"), ("not-satisfied", "traced")])
def test_judged_means_traced_with_every_question_satisfied_or_overridden(tmp_path, tested, level):
    model = stub(tmp_path, {"req~greet~1": {"tested": answer(tested, file="tests/a.py")}})
    index = overridden(f"Override: req~greet~1 implemented at {at(tmp_path)}, why")
    assert ask(index, model, tmp_path).levels == {"req~greet~1": level, "req~prose~1": "traced"}


class Counting:
    """A model that counts the questions put to it."""

    def __init__(self, model):
        """Wrap model, keeping its id."""
        self.id, self.model, self.asked = model.id, model, []

    def ask(self, question):
        self.asked.append((question.subject, question.kind))
        return self.model.ask(question)


GREET = {"implemented": answer(), "tested": answer(file="tests/a.py")}


def test_an_unchanged_key_reuses_the_cached_verdict(tmp_path):
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    first = ask(index(), model, tmp_path)
    second = ask(index(), model, tmp_path, first.cache)
    assert model.asked == [("req~greet~1", "implemented"), ("req~greet~1", "tested")]
    assert second.cache == first.cache
    assert second.observations == first.observations
    entries = sorted(first.cache["cache"].values(), key=lambda entry: entry["question"])
    assert [(entry["item"], entry["question"], entry["result"]) for entry in entries] == [
        ("req~greet~1", "implemented", "satisfied"),
        ("req~greet~1", "tested", "satisfied"),
    ]


KEY = ("item", "question", "sentence", "regions", "tests", "model", "prompt")


def test_the_cache_key_is_the_digest_of_its_seven_parts_so_each_reruns_the_question(tmp_path):
    first = ask(index(), stub(tmp_path, {"req~greet~1": GREET}), tmp_path)
    for key, entry in first.cache["cache"].items():
        parts = {part: entry[part] for part in KEY}
        assert key == judge.digest(judge.canonical(parts).encode())
        assert (parts["model"], parts["prompt"]) == (first_model_id(tmp_path), judge.PROMPT_HASH)


def first_model_id(tmp_path):
    return "stub:" + judge.digest((tmp_path / "verdicts.json").read_bytes())


def test_a_changed_region_reruns_both_questions(tmp_path):
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    first = ask(index(), model, tmp_path)
    model.asked.clear()
    moved = (code("src/a.py", "impl->req~greet~1", 6), code("tests/a.py", "utest->req~greet~1", 4))
    found = build_index([Source(SPEC, MARKDOWN, split_lines(REQS)), *moved])
    ask(found, model, tmp_path, first.cache)
    assert len(model.asked) == 2


def test_an_edited_requirement_sentence_reruns_both_questions(tmp_path):
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    first = ask(index(), model, tmp_path)
    model.asked.clear()
    edited = REQS.replace("shall greet them", "shall greet them by name")
    tags = (code("src/a.py", "impl->req~greet~1", 5), code("tests/a.py", "utest->req~greet~1", 4))
    ask(build_index([Source(SPEC, MARKDOWN, split_lines(edited)), *tags]), model, tmp_path, first.cache)
    assert len(model.asked) == 2


def test_a_stub_file_edit_changes_the_model_id_and_reruns(tmp_path):
    first = ask(index(), stub(tmp_path, {"req~greet~1": GREET}), tmp_path)
    model = Counting(stub(tmp_path, {"req~greet~1": GREET, "req~other~1": {}}))
    ask(index(), model, tmp_path, first.cache)
    assert len(model.asked) == 2


def rules(result):
    return [each.rule for each in result.findings]


def test_an_override_at_another_revision_expires_and_its_question_is_asked(tmp_path):
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    result = ask(overridden(f"Override: req~greet~2 implemented at {at(tmp_path)}, why"), model, tmp_path)
    found = one(result, "earnest/override-expired")
    assert (found.path, found.line, found.subject) == (SPEC, 6, "req~greet~2")
    assert "req~greet~1" in found.message
    assert model.asked == [("req~greet~1", "implemented"), ("req~greet~1", "tested")]
    assert "earnest/override-drift" not in rules(result)


def test_an_override_whose_region_changed_drifts_and_carries_both_observations(tmp_path):
    before = at(tmp_path)
    (tmp_path / "src/a.py").write_text("line 1\nline 2\nchanged\nline 4\nline 5\n")
    verdicts = {"implemented": answer("not-satisfied", reasoning="it moved"), "tested": GREET["tested"]}
    result = ask(
        overridden(f"Override: req~greet~1 implemented at {before}, why"),
        stub(tmp_path, {"req~greet~1": verdicts}),
        tmp_path,
    )
    found = one(result, "earnest/override-drift")
    assert (found.path, found.line) == (SPEC, 6)
    assert before in found.message
    assert at(tmp_path) in found.message
    assert [(each["author"], each["result"]) for each in found.observations] == [
        ("maintainer", "satisfied"),
        ("judge", "not-satisfied"),
    ]
    assert "earnest/judge-not-satisfied" not in rules(result)
    assert result.observations[0]["author"] == "maintainer"
    assert result.levels["req~greet~1"] == "judged"


def test_an_override_whose_region_held_still_does_not_drift(tmp_path):
    now = at(tmp_path)
    (tmp_path / "src/cited.py").write_text("other\n")
    model = Counting(stub(tmp_path, {"req~greet~1": {"tested": GREET["tested"]}}))
    result = ask(overridden(f"Override: req~greet~1 implemented at {now}, why"), model, tmp_path)
    assert "earnest/override-drift" not in rules(result)
    assert model.asked == [("req~greet~1", "tested")]


def test_a_relative_stub_path_reads_against_the_working_directory(tmp_path, monkeypatch):
    stub(tmp_path, {"req~greet~1": GREET})
    monkeypatch.chdir(tmp_path)
    model = judge.load_model("stub:verdicts.json", tmp_path / "elsewhere")
    assert isinstance(model, judge.Stub)
    assert model.id == first_model_id(tmp_path)
    assert model.answers["req~greet~1"]["tested"].path == "tests/a.py"


def test_a_file_nested_past_the_parser_s_depth_cannot_run(tmp_path):
    path = tmp_path / "deep.json"
    path.write_text("[" * 100_000 + "]" * 100_000)
    with pytest.raises(judge.JudgeError, match="not an object of canned verdicts"):
        judge.load_model(f"stub:{path}", tmp_path)


def under_tested_override(tmp_path, path, text):
    """Rewrite path as text under a `tested` override of the code as it was, and return the judge run."""
    before = at(tmp_path, "tests/a.py", 4)
    (tmp_path / path).write_text(text)
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    return model, ask(overridden(f"Override: req~greet~1 tested at {before}, why"), model, tmp_path)


def test_a_tested_override_stands_for_tested_and_drifts_when_its_test_changes(tmp_path):
    model, result = under_tested_override(tmp_path, "tests/a.py", "line 1\nchanged\nline 3\nline 4\n")
    found = one(result, "earnest/override-drift")
    assert found.subject == "req~greet~1"
    assert model.asked == [("req~greet~1", "implemented"), ("req~greet~1", "tested")]
    tested = [each for each in result.observations if each["question"] == "tested"]
    assert [each["author"] for each in tested] == ["maintainer"]


def test_a_tested_override_holds_when_only_the_code_changes(tmp_path):
    model, result = under_tested_override(tmp_path, "src/a.py", "line 1\nline 2\nchanged\nline 4\nline 5\n")
    assert "earnest/override-drift" not in rules(result)
    assert model.asked == [("req~greet~1", "implemented")]


def test_an_override_drifts_when_the_second_of_its_files_loses_its_tag(tmp_path):
    def judged(override, second):
        text = REQS.replace("greet them.\n", f"greet them.\n{override}", 1)
        for path, content in (TAGGED | {SPEC: text, "src/b.py": second}).items():
            write(tmp_path, path, content)
        return ask(build_index(adapters.scan(tmp_path)), model, tmp_path)

    model = stub(tmp_path, {"req~greet~1": {**GREET, "implemented": answer("not-satisfied")}})
    printed = one(judged("", TAGGED["src/b.py"]), "earnest/judge-not-satisfied").message
    (fingerprint,) = re.findall(r"\b[0-9a-f]{12}\b", printed)
    override = f"Override: req~greet~1 implemented at {fingerprint}, why\n"
    assert rules(judged(override, TAGGED["src/b.py"])) == []
    assert rules(judged(override, TAGGED["src/b.py"].removeprefix(TAG))) == ["earnest/override-drift"]


def test_an_expired_duplicate_is_still_a_duplicate(tmp_path):
    now = at(tmp_path)
    index = overridden(
        f"Override: req~greet~2 implemented at {now}, one", f"Override: req~greet~2 implemented at {now}, two"
    )
    result = ask(index, stub(tmp_path, {"req~greet~1": GREET}), tmp_path)
    assert rules(result).count("earnest/duplicate") == 1


def test_an_items_region_hashes_are_taken_once_for_both_its_questions(tmp_path, monkeypatch):
    hashed = []
    original = judge.region_hash
    monkeypatch.setattr(judge, "region_hash", lambda root, found: hashed.append(found) or original(root, found))
    ask(index(), stub(tmp_path, {"req~greet~1": GREET}), tmp_path)
    assert len(hashed) == 2


def test_control_characters_in_the_judge_s_reasoning_are_escaped_in_the_finding_message(tmp_path):
    shouting = answer("not-satisfied", reasoning="bad\n\x1b[31mred\r")
    result = ask(
        index(), stub(tmp_path, {"req~greet~1": {"implemented": shouting, "tested": GREET["tested"]}}), tmp_path
    )
    found = one(result, "earnest/judge-not-satisfied")
    assert "bad\\n\\x1b[31mred\\r" in found.message
    assert not any(character in found.message for character in "\n\r\x1b")


@pytest.mark.parametrize(
    "file", ["/etc/passwd", "../outside.py", "src/../src/a.py", "src/missing.py", ".git/config", "src/.git/HEAD"]
)
def test_a_verdict_location_outside_the_work_tree_falls_back_to_the_id_line(tmp_path, file):
    write_code(tmp_path)
    for path in (".git/config", "src/.git/HEAD"):  # they exist, and must still be refused
        write(tmp_path, path, "line\n" * 5)
    stray = answer("not-satisfied", file=file, line=3)
    result = ask(index(), stub(tmp_path, {"req~greet~1": {"implemented": stray, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 3)
    implemented = result.observations[0]
    assert implemented["location"] == {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 3}}


def test_a_verdict_line_past_the_end_of_its_file_falls_back_to_the_id_line(tmp_path):
    write_code(tmp_path)
    past = answer("not-satisfied", file="src/a.py", line=9999)
    result = ask(index(), stub(tmp_path, {"req~greet~1": {"implemented": past, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 3)


@pytest.mark.parametrize("kind", ["symlink", "symlinked directory", "unreadable"])
def test_a_verdict_location_at_a_symlink_or_unreadable_file_falls_back_to_the_id_line(tmp_path, kind):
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
            index(), stub(tmp_path, {"req~greet~1": {"implemented": stray, "tested": GREET["tested"]}}), tmp_path
        )
    finally:
        if kind == "unreadable":
            cited.chmod(0o644)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == (SPEC, 3)
    assert result.observations[0]["location"] == {"artifactLocation": {"uri": SPEC}, "region": {"startLine": 3}}


def test_a_verdict_location_with_a_dot_component_normalises_to_its_work_tree_file(tmp_path):
    write_code(tmp_path)
    dotted = answer("not-satisfied", file="./src//a.py", line=3)
    result = ask(index(), stub(tmp_path, {"req~greet~1": {"implemented": dotted, "tested": GREET["tested"]}}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line) == ("src/a.py", 3)
    assert result.observations[0]["location"] == {"artifactLocation": {"uri": "src/a.py"}, "region": {"startLine": 3}}


def test_an_override_under_a_duplicate_of_its_item_counts_for_nothing(tmp_path):
    again = f"`req~greet~1`\n\nWhen a member logs in, the system shall greet them.\nOverride: req~greet~1 implemented at {at(tmp_path)}, why\n"
    found = index(Source("docs/other.md", MARKDOWN, split_lines(again)))
    model = Counting(stub(tmp_path, {"req~greet~1": GREET}))
    result = ask(found, model, tmp_path)
    assert ("req~greet~1", "implemented") in model.asked
    assert all(each["author"] == "judge" for each in result.observations if each["subject"] == "req~greet~1")


def test_a_not_satisfied_finding_names_the_fingerprint_that_an_override_of_it_needs(tmp_path):
    unmet = answer("not-satisfied", file="tests/a.py")
    result = ask(index(), stub(tmp_path, {"req~greet~1": {"implemented": answer(), "tested": unmet}}), tmp_path)
    assert at(tmp_path, "tests/a.py", 4) in one(result, "earnest/judge-not-satisfied").message


TAG = "# [impl->req~greet~1]\n"
GREET_CODE = f"{TAG}def greet():\n    return 1\n"
OTHER = "# [impl->req~prose~1]\ndef other():\n    return 2\n"
TAGGED = {
    SPEC: REQS,
    "src/a.py": f"import os\n\n\n{GREET_CODE}\n\n{OTHER}",
    "src/b.py": f"{TAG}x = 1\ny = 2\n",
    "src/c.py": "z = 3\n",
    "tests/a.py": "# [utest->req~greet~1]\nt = 1\n",
}


def fingerprint_of(root, files):
    """Write files under root, scan them, and return the fingerprint of the code of `req~greet~1`."""
    for path, text in files.items():
        write(root, path, text)
    found = build_index(adapters.scan(root))
    item = next(each for each in found.items if str(each.id) == "req~greet~1")
    return judge.fingerprint(root, judge.regions(found, item, judge.KINDS["implemented"]))


@pytest.mark.parametrize(
    "edited",
    [
        {"src/a.py": TAGGED["src/a.py"].replace("return 1", "return 2")},
        {"src/b.py": f"{TAG}x = 1\n"},
        {"src/a.py": f"import os\n\n{TAG}"},
        {"src/b.py": TAGGED["src/b.py"] + "more = 1\n"},
        {"src/b.py": "x = 1\ny = 2\n"},
        {"src/c.py": f"{TAG}z = 3\n"},
    ],
    ids=[
        "an edited line",
        "the last line deleted",
        "all lines under the tag deleted",
        "a line added at the end",
        "a lost tag",
        "an added region",
    ],
)
def test_the_fingerprint_changes_with(tmp_path, edited):
    assert fingerprint_of(tmp_path / "one", TAGGED) != fingerprint_of(tmp_path / "two", TAGGED | edited)


@pytest.mark.parametrize(
    "edited",
    [
        {"src/a.py": "import os\nimport sys\n\n\n" + TAGGED["src/a.py"].removeprefix("import os\n\n")},
        {"src/a.py": TAGGED["src/b.py"], "src/b.py": TAGGED["src/a.py"]},
        {"tests/a.py": "t = 1\n"},
        {"src/a.py": f"import os\n\n\n{OTHER}\n\n{GREET_CODE}"},
        {"src/a.py": f"import os\n\n\n{GREET_CODE}"},
        {"src/b.py": TAGGED["src/b.py"] + f"\n\n{OTHER}"},
    ],
    ids=[
        "code moved down its file",
        "the regions in another order",
        "a lost tag of its tests",
        "the function moved to the end of its file",
        "the function below it removed",
        "a function added below it",
    ],
)
def test_the_fingerprint_stays_with(tmp_path, edited):
    assert fingerprint_of(tmp_path / "one", TAGGED) == fingerprint_of(tmp_path / "two", TAGGED | edited)


def test_windows_line_endings_give_the_same_fingerprint(tmp_path):
    plain = fingerprint_of(tmp_path, TAGGED | {"src/a.py": f"{TAG}a = 1\n# [impl->req~prose~1]\nb = 1\n"})
    for path in ("src/a.py", "src/b.py"):
        (tmp_path / path).write_bytes((tmp_path / path).read_bytes().replace(b"\n", b"\r\n"))
    assert fingerprint_of(tmp_path, {}) == plain


def test_a_line_that_moves_from_one_region_to_the_next_changes_the_fingerprint(tmp_path):
    write(tmp_path, "a.py", "1\n2\n3\n")

    def split_after(line):
        spans = ((1, line), (line + 1, 3))
        return judge.fingerprint(tmp_path, [Region(Id("req", "greet", 1), "a.py", *span) for span in spans])

    assert split_after(1) != split_after(2)


def test_the_region_hash_is_the_one_the_cache_key_holds(tmp_path):
    found = index()
    (entry, *_) = ask(found, stub(tmp_path, {"req~greet~1": GREET}), tmp_path).cache["cache"].values()
    item = next(each for each in found.defined.values() if str(each.id) == "req~greet~1")
    assert entry["regions"] == judge.region_hash(tmp_path, judge.regions(found, item, judge.KINDS["implemented"]))
    assert entry["tests"] == judge.region_hash(tmp_path, judge.regions(found, item, judge.KINDS["tested"]))
    assert entry["regions"] != entry["tests"]


def test_a_requirement_named_twice_in_a_verdicts_file_cannot_run(tmp_path):
    entry = '{"implemented": {"result": "satisfied", "reasoning": "r", "location": {"file": "a", "line": 1}}}'
    path = tmp_path / "verdicts.json"
    path.write_text(f'{{"req~a~1": {entry}, "req~a~1": {entry}}}', encoding="utf-8")
    with pytest.raises(judge.JudgeError, match=r"req~a~1"):
        judge.load_model(f"stub:{path}", tmp_path)


def test_a_key_named_twice_reaches_the_message_escaped(tmp_path):
    path = tmp_path / "verdicts.json"
    path.write_text('{"\\u001b[31mX": {}, "\\u001b[31mX": {}}', encoding="utf-8")
    with pytest.raises(judge.JudgeError) as caught:
        judge.load_model(f"stub:{path}", tmp_path)
    assert "\x1b" not in str(caught.value)
    assert "\\x1b[31mX more than once" in str(caught.value)
