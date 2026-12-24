"""Small shapes of a spec file that change what the reader takes from it, one test for each shape that no other test had."""

import signal
import subprocess
from contextlib import contextmanager

import pytest

from earnest import specs
from earnest.index import Region, build_index
from earnest.reporter import location
from tests.judge_support import answer, ask, at, code, measured, stub
from tests.open_changes_support import MAIN, delta, item, main, section, tasks
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, requirement


CHANGE = "revise"
ORDERS = delta(CHANGE)
SHALL = "The system SHALL work."
STEPS = "- **WHEN** a member acts\n- **THEN** the system answers"
FINGERPRINT = "3f9a1c07be4258d6019ce7a4b2f80d35"
MARK = f"Equivalent: shop-req-1 at {FINGERPRINT}, both branches return ten"
CLOSE_FENCE = "close the code fence, or make it longer than a fence inside it: it hides the lines below it"
BOUNDARY = "use a level-two heading so additions stay inside the Requirements section after archive"


def read(root, text):
    write(root, SPEC, text)
    return specs.read(root)


def stated(root, statement):
    return read(root, HEAD + requirement(statement=statement))


def changed(root, text):
    write(root, ORDERS, text)
    return specs.read(root, CHANGE)


def problems(found):
    return [(p.rule, p.path, p.line, p.subject, p.fix) for p in found.problems]


def misses(found):
    return [(m.path, m.line, m.text, m.fix) for m in found.near_misses]


@contextmanager
def one_second_of_work():
    """Fail a reader that never ends after a second of processor time, which other programs do not use up."""

    def stop(*_):
        pytest.fail("the reader does not come to an end")

    before = signal.signal(signal.SIGVTALRM, stop)
    signal.setitimer(signal.ITIMER_VIRTUAL, 1)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, before)


# [utest->earnest-req-125]
def test_the_reader_comes_to_an_end_when_two_comments_hide_text(tmp_path):
    text = "## Requirements\n### Requirement: A\n`a-req-1`\nIt SHALL.\n<!-- b -->\n<!-- c -->\n#### Scenario: C\n`a-scn-1`\nd\n"
    write(tmp_path, SPEC, text)
    with one_second_of_work():
        (first, _) = specs.read(tmp_path).items
    assert first.shown_statement == "It SHALL."


# [utest->earnest-req-125]
@pytest.mark.parametrize(
    ("statement", "left"),
    [
        (f"{SHALL}\n\n    `x` a\nb <!-- c -->", f"{SHALL}\n\n    `x` a\nb"),
        (f"{SHALL}\n\nIt <!-- x\ny --> z\n\n| t |", f"{SHALL}\n\nIt\n z\n\n| t |"),
        (f"{SHALL}  \nMore <!-- a -->", f"{SHALL}  \nMore"),
        (f"{SHALL}\n\n| a <!-- x --> |", f"{SHALL}\n\n| a  |"),
        (f"{SHALL}\n<!-- a -->\n```\nx\n```\n\nEnd <!-- b -->", f"{SHALL}\n```\nx\n```\n\nEnd"),
        (f"{SHALL}\n\n- a\n  <!-- b\nx -->\n\nEnd <!-- c -->", f"{SHALL}\n\n- a\n  <!-- b\nx -->\n\nEnd"),
        (f"{SHALL}\n\n\nEnd <!-- a -->", f"{SHALL}\n\n\nEnd"),
        (f"{SHALL}\n<!-- a -->\n\nEnd", f"{SHALL}\n\nEnd"),
        (f"{SHALL}\n<!-->\n`<!-- x -->`", f"{SHALL}\n`<!-- x -->`"),
    ],
    ids=[
        "below-indented-code",
        "table-below-a-blank-line",
        "trailing-spaces",
        "one-cell",
        "above-a-fence",
        "after-a-left-list-item",
        "two-blank-lines",
        "blank-line-after-a-comment",
        "shortest-comment",
    ],
)
def test_the_judge_reads_the_text_around_a_hidden_comment_as_written(tmp_path, statement, left):
    assert stated(tmp_path, statement).items[0].shown_statement == left


# [utest->earnest-req-125]
def test_a_comment_in_a_line_that_leaves_an_open_comments_list_item_stays(tmp_path):
    statement = f"{SHALL}\n\n- a\n  <!-- b\nIt <!-- c --> MUST. -->"
    assert stated(tmp_path, statement).items[0].shown_statement == statement


# [utest->earnest-req-125]
@pytest.mark.parametrize(
    "step",
    ["- a\n  ```\n  b\n```\n<!-- c -->", "- a <!-- x\ny --> |"],
    ids=["below-a-loose-fence", "in-a-table-row"],
)
def test_a_comment_in_doubt_stays_on_the_last_line_of_the_file(tmp_path, step):
    found = read(tmp_path, (HEAD + requirement()).rstrip().replace(STEPS, step))
    assert found.items[0].shown_steps == (tuple(step.split("\n")),)


# [utest->earnest-req-125]
def test_a_comment_from_the_first_character_of_a_file_hides_what_follows(tmp_path):
    first = read(tmp_path, "<!--\n" + HEAD + requirement()).items[0]
    assert (first.shown_statement, first.shown_steps) == ("", ((),))


# [utest->earnest-req-125]
def test_a_comment_above_the_first_blank_line_of_a_file_is_hidden(tmp_path):
    text = (HEAD + requirement(statement=f"{SHALL} <!-- a -->")).partition("## Req")
    found = read(tmp_path, "## Req" + text[2].replace("\n\n", "\n"))
    assert found.items[0].shown_statement == SHALL


# [utest->earnest-req-13]
@pytest.mark.parametrize("statement", ["The system `SHALL` work.", "The system SHALL<!-- a --> work."])
def test_a_shall_in_a_code_span_or_against_a_comment_is_a_statement(tmp_path, statement):
    found = stated(tmp_path, statement)
    assert (found.problems, found.items[0].shall) == ((), True)


# [utest->earnest-req-13]
def test_a_scenario_without_an_id_whose_steps_no_reader_sees_is_named_by_its_heading_alone(tmp_path):
    text = HEAD + requirement().replace("`shop-scn-1`\n\n", "").replace(STEPS, f"<!--\n{STEPS}\n-->")
    (hidden,) = [p for p in read(tmp_path, text).problems if p.rule == "hidden-steps"]
    assert (hidden.line, hidden.subject, hidden.name) == (15, "Work works", "")


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    "front",
    [
        "---\n# note\nowner: |\n  ```\n---\n",
        "---\n  # note\nowner: |\n  ```\n---\n",
        "---\n\nowner: |\n  ```\n---\n",
        "---\nowner: |\n  ```\n---  \n",
    ],
    ids=["comment", "indented-comment", "blank-line", "spaces-after-the-end"],
)
def test_a_fence_in_the_front_matter_of_a_change_is_metadata(tmp_path, front):
    found = changed(tmp_path, front + section("ADDED", item(1)))
    assert (found.problems, len(found.items)) == ((), 2)


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    ("front", "line"),
    [
        ("---\nowner: a\n## Notes\n```\n---\n", 4),
        ("---\nSome text\n```\n---\n", 3),
        ("Notes\nowner: |\n  ```\n---\n", 3),
    ],
    ids=["heading", "prose", "no-first-rule"],
)
def test_an_unclosed_fence_above_a_rule_that_ends_no_metadata_is_a_finding(tmp_path, front, line):
    found = changed(tmp_path, front + section("ADDED", item(1)))
    assert problems(found) == [("open-fence", ORDERS, line, "```", CLOSE_FENCE)]


# [utest->earnest-req-124]
@pytest.mark.parametrize("notes", ["# Notes\n\n### Requirement: Kept\n", "# Notes\n", "## Notes\n"])
def test_an_unclosed_fence_below_the_requirements_section_is_a_finding(tmp_path, notes):
    text = f"{HEAD}{requirement()}{notes}"
    assert problems(read(tmp_path, f"{text}\n```\n")) == [
        ("open-fence", SPEC, text.count("\n") + 2, "```", CLOSE_FENCE)
    ]


# [utest->earnest-req-15]
def test_a_top_level_heading_right_below_the_requirements_heading_says_how_to_keep_an_addition_inside(tmp_path):
    write(tmp_path, MAIN, main() + "# Notes\n")
    found = changed(tmp_path, section("ADDED", item(1)))
    assert problems(found) == [("delta", MAIN, 9, "Notes", BOUNDARY)]


# [utest->earnest-req-39]
@pytest.mark.parametrize(
    "notes",
    ["## Notes\n\n# More\n\n### Requirement: Kept\n", "# Notes\n\n## More\n\n### Requirement: Kept\n"],
)
def test_a_level_two_heading_keeps_what_stands_below_it_out_of_a_modification(tmp_path, notes):
    write(tmp_path, MAIN, main(item(1)) + notes)
    found = changed(tmp_path, section("MODIFIED", item(1, statement="It SHALL count.")))
    assert (found.problems, found.invalid) == ((), False)


# [utest->earnest-req-40]
def test_a_malformed_heading_is_named_as_written_without_the_spaces_after_it(tmp_path):
    found = changed(tmp_path, "## ADDED Requirements\n###Requirement: Glued  \n")
    assert [(p.rule, p.line, p.subject) for p in found.problems] == [("delta", 2, "###Requirement: Glued")]


# [utest->earnest-req-41]
def test_an_unticked_task_deep_in_a_list_item_that_holds_a_fence_leaves_the_change_unfinished(tmp_path):
    write(tmp_path, tasks(CHANGE), "- a\n  ```\n  b\n  ```\n     - [ ] c\n")
    assert changed(tmp_path, section("ADDED", item(1))).unfinished


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("line", "fix"),
    [
        (
            "- Needs: itest",
            "write the key exactly as `Needs: `, with a capital, no formatting and one space after the colon",
        ),
        (
            "override: shop-req-1 implemented at 3f9a1c07be42, why",
            (
                "write the key exactly as `**Override**: ` or `Override: `, with a capital, no other formatting and one"
                " space after the colon"
            ),
        ),
    ],
    ids=["needs", "override"],
)
def test_a_decorated_key_says_exactly_how_to_write_it(tmp_path, line, fix):
    assert misses(stated(tmp_path, f"{SHALL}\n\n{line}")) == [(SPEC, 15, line, fix)]


# [utest->earnest-req-15]
def test_a_key_line_under_a_scenario_is_shown_as_written_and_says_to_move_it_up(tmp_path):
    found = read(tmp_path, HEAD + requirement() + "  Needs: itest  \n")
    fix = "move it into the requirement's text, above its first scenario"
    assert misses(found) == [(SPEC, 22, "  Needs: itest", fix)]


# [utest->earnest-req-6]
def test_an_override_in_a_spec_answers_its_question_with_the_reason_that_the_maintainer_wrote(tmp_path, monkeypatch):
    monkeypatch.setattr(specs, "head", lambda _: None)
    override = f"**Override**: shop-req-1 implemented at {at(tmp_path)}, seen by hand "
    found = stated(tmp_path, f"{SHALL}\n\n{override}")
    regions = [Region(found.items[0].id, "src/a.py", 1, 5)]
    tested = {"shop-req-1": {"tested": answer(file="tests/a.py")}}
    index = measured(build_index(found, [code("tests/a.py", "utest->shop-req-1", 4)]), regions)
    result = ask(index, stub(tmp_path, tested), tmp_path)
    (seen,) = [each for each in result.observations if each["author"] == "maintainer"]
    assert (seen["question"], seen["result"], seen["reasoning"]) == ("implemented", "satisfied", "seen by hand")
    assert (seen["location"], result.findings) == (location(SPEC, 15), [])


# [utest->earnest-req-15]
# [utest->earnest-req-61]
def test_a_mark_of_another_requirement_is_reported_at_its_line_with_its_text(tmp_path):
    value = f"shop-req-2 at {FINGERPRINT}, why"
    fix = "name the item the mark sits under, `shop-req-1`, or move it under `shop-req-2`"
    assert misses(stated(tmp_path, f"{SHALL}\n\nEquivalent: {value}")) == [(SPEC, 15, value, fix)]


# [utest->earnest-req-61]
@pytest.mark.parametrize("above", ["`a` is code\n`<b>` too", "a <` b", "a <`b`"])
def test_code_or_a_lone_angle_bracket_right_above_a_mark_leaves_it_in_force(tmp_path, above):
    found = stated(tmp_path, f"{SHALL}\n\n{above}\n{MARK}")
    assert (found.near_misses, len(found.items[0].marks)) == ((), 1)


# [utest->earnest-req-15]
# [utest->earnest-req-61]
@pytest.mark.parametrize(
    ("above", "fix"),
    [
        ("[\nX", "put a blank line above it, since the `[` before it could hide it from a reader"),
        (
            "a\r\r<div",
            (
                "line 15 could hide it from a reader: move it above that line, or there write each `<` in a code span and"
                " each comment alone, both closed on the same line"
            ),
        ),
    ],
    ids=["bracket", "tag-after-a-carriage-return"],
)
def test_a_mark_that_the_lines_above_could_hide_says_exactly_what_to_change(tmp_path, above, fix):
    found = stated(tmp_path, f"{SHALL}\n\n{above}\n{MARK}")
    assert misses(found) == [(SPEC, 16 + above.count("\n"), MARK, fix)]
    assert found.items[0].marks == ()


# [utest->earnest-req-30]
@pytest.mark.parametrize(
    ("status", "out", "commit"),
    [(0, b"a" * 40 + b"\n", "a" * 40), (0, b"\xff\n", None), (0, b"HEAD\n", None), (128, b"a" * 40, None)],
    ids=["commit", "bad-byte", "other-text", "failure"],
)
def test_only_a_commit_id_that_git_gives_can_be_kept(tmp_path, monkeypatch, status, out, commit):

    def run(args, *, check, **_):
        done = subprocess.CompletedProcess(args, status, out, b"")
        if check:
            done.check_returncode()  # as the real `run` does
        return done

    monkeypatch.setattr(subprocess, "run", run)
    assert specs.head(tmp_path) == commit
