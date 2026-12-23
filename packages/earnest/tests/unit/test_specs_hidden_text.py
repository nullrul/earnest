"""What a code fence that never closes or an HTML comment hides from a reader of a spec, and what Earnest says of it."""

import pytest

from earnest import cli, specs
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, requirement


CHANGE = "revise"
ORDERS = delta(CHANGE)
CLOSE_FENCE = "close the code fence, or make it longer than a fence inside it: it hides the lines below it"
VISIBLE_STATEMENT = "write what the system does with the word SHALL or MUST outside any HTML comment"
VISIBLE_NEEDS = "an HTML comment hides it from a reader: move it out of the comment or delete it"


def read(root, text):
    write(root, SPEC, text)
    return specs.read(root)


def problems(found):
    return [(p.rule, p.path, p.line, p.subject, p.fix) for p in found.problems]


def open_fence(path, line, text="```"):
    return ("open-fence", path, line, text, CLOSE_FENCE)


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    ("before", "line", "marker"),
    [
        ("# a\n\n```\nnever closed\n\n", 3, "```"),
        ("---\nnote: |\n  ~~~ text\n---\n\n", 3, "~~~ text"),
        ("# a\n\n````\n```\n\n", 3, "````"),
        ("# a\n\n```\n~~~\n\n", 3, "```"),
        ("# a\n\n```\n``` text\n\n", 3, "```"),
        ("# a\n\n    ```\n\n", 3, "```"),
        ("# a\n\n<!--\n```\n-->\n\n", 4, "```"),
        ("# a\n\n```\nclosed\n```\n\n~~~\n", 7, "~~~"),
    ],
    ids=["plain", "front-matter", "shorter", "other-mark", "info-string", "indented", "comment", "second"],
)
def test_an_unclosed_fence_above_the_requirements_is_a_finding(tmp_path, before, line, marker):
    found = read(tmp_path, before + "## Requirements\n\n" + requirement())
    assert problems(found) == [open_fence(SPEC, line, marker)]
    assert (found.items, found.invalid) == ((), True)


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    ("opener", "inner", "closer"),
    [("```", "```text", "```"), ("~~~ md", "~~~~ a`b", "~~~~"), ("```", "```a\nx\n```\n\n```b", "```")],
    ids=["backticks", "tildes", "two-later-fences"],
)
def test_a_fence_that_only_a_later_fence_closes_is_a_finding(tmp_path, opener, inner, closer):
    found = read(tmp_path, f"{opener}\n{HEAD}{requirement()}{inner}\nx\n{closer}\n")
    assert problems(found) == [open_fence(SPEC, 1, opener)]
    assert (found.items, found.invalid) == ((), True)


# [utest->earnest-req-124]
def test_every_unclosed_fence_is_a_finding_wherever_it_stands_and_whichever_spec_has_requirements(tmp_path):
    write(tmp_path, "openspec/specs/b/spec.md", "# b\n\n```\n")
    whole = HEAD + requirement()
    found = read(tmp_path, whole + "~~~md\n" + requirement("shop-req-2", "shop-scn-2"))
    assert problems(found) == [open_fence(SPEC, 22, "~~~md"), open_fence("openspec/specs/b/spec.md", 3)]
    assert [str(i.id) for i in found.items] == ["shop-req-1", "shop-scn-1"]


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    "before",
    [
        "```\n````\n",
        "~~~ a\n```\n~~~\n",
        "``` a`b\n",
        "See ```\n",
        "`<!--` and ```x```\n",
        "````md\n```text\nx\n```\n````\n",
        "```\n~~~ text\n```\n",
        "```\n```x```\n```\n",
    ],
)
def test_a_closed_fence_or_one_that_never_opens_is_no_finding(tmp_path, before):
    found = read(tmp_path, before + HEAD + requirement())
    assert (found.problems, found.invalid, len(found.items)) == ((), False, 2)


# [utest->earnest-req-124]
def test_an_unclosed_fence_in_the_named_change_is_a_finding_even_when_it_hides_every_edit(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, ORDERS, "```\n" + section("REMOVED", "### Requirement: Count 1"))
    found = specs.read(tmp_path, CHANGE)
    assert (problems(found), found.invalid) == ([open_fence(ORDERS, 1)], True)
    assert specs.read(tmp_path).problems == ()


# [utest->earnest-req-124]
def test_an_unclosed_fence_below_the_last_edit_of_the_named_change_is_one_finding(tmp_path):
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, ORDERS, section("MODIFIED", item(1)) + "```\n" + section("ADDED", item(3)))
    found = specs.read(tmp_path, CHANGE)
    assert (problems(found), found.invalid) == ([open_fence(ORDERS, 17)], True)


# [utest->earnest-req-124]
@pytest.mark.parametrize(
    "edit",
    [
        section("REMOVED", "### Requirement: Count 1"),
        section("MODIFIED", item(1, statement="The counter SHALL show one.")),
        section("ADDED", item(3)),
        rename_section("Count 1", "Placed"),
    ],
    ids=["removal", "modification", "addition", "rename"],
)
def test_no_edit_takes_away_the_finding_for_an_unclosed_fence_in_a_main_spec(tmp_path, edit):
    write(tmp_path, MAIN, main(item(1)) + "```\n" + item(2))
    write(tmp_path, ORDERS, edit)
    for found in (specs.read(tmp_path), specs.read(tmp_path, CHANGE)):
        assert (problems(found), found.invalid) == ([open_fence(MAIN, 23)], True)


# [utest->earnest-req-124]
def test_lint_exits_1_and_check_stops_before_the_judge_on_an_unclosed_fence(tmp_path, capsys, monkeypatch):
    write(tmp_path, SPEC, "# a\n\n```\n\n## Requirements\n\n" + requirement())
    write(tmp_path, "stub.json", "{}")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    for command in ("lint", "check"):
        assert cli.main([command]) == 1
        assert f"{SPEC}:3: error earnest/open-fence: `" in capsys.readouterr().err
    assert not (tmp_path / ".earnest").exists()


# [utest->earnest-req-13]
@pytest.mark.parametrize(
    "statement",
    [
        "The system works.\n\n<!-- TODO: it SHALL work -->",
        "The system works. <!-- It MUST work. -->",
        "The system works.\n\n<!--\nIt SHALL work.\n-->",
        "The system works. <!-- It\nSHALL work. --> Always.",
        "The system works.\n\n<!-- It SHALL work.",
        "Handles `<!--` openers. <!-- It SHALL work. -->",
        "The system works.\n\n<!--\n```\n-->\n```\nIt SHALL work.\n-->",
        "The system works.\n\n<!-- a --> ` b `<!-- It SHALL work. -->`",
    ],
    ids=["line", "inline", "block", "across-lines", "unclosed", "after-code", "around-fence", "raw-html"],
)
def test_a_shall_that_only_an_html_comment_holds_is_no_statement(tmp_path, statement):
    found = read(tmp_path, HEAD + requirement(statement=statement))
    assert problems(found) == [("no-statement", SPEC, 9, "shop-req-1", VISIBLE_STATEMENT)]
    assert not found.items[0].shall


# [utest->earnest-req-13]
@pytest.mark.parametrize(
    "statement",
    [
        "The system SHALL work.\n\n<!-- It MUST NOT stop. -->",
        "<!-- It MUST NOT stop. -->\nThe system SHALL work.",
        "<!--\nnote\n--> The system SHALL work.",
        "Handles `<!--` openers. The system SHALL work.",
        "```html\n<!--\n```\n\nThe system SHALL work.",
        r"Handles \<!-- openers. The system SHALL work.",
    ],
    ids=["before", "after", "same-line", "code-span", "fence", "escaped"],
)
def test_a_shall_outside_every_html_comment_is_a_statement(tmp_path, statement):
    found = read(tmp_path, HEAD + requirement(statement=statement))
    assert (found.problems, found.items[0].shall) == ((), True)
    assert found.items[0].statement == statement  # the comment stays as written


# [utest->earnest-req-13]
def test_a_comment_left_open_above_the_requirements_hides_each_statement(tmp_path):
    found = read(tmp_path, HEAD.replace("A.", "A. <!-- draft") + requirement())
    assert problems(found) == [("no-statement", SPEC, 9, "shop-req-1", VISIBLE_STATEMENT)]


# [utest->earnest-req-13]
def test_a_change_cannot_put_its_only_shall_in_an_html_comment(tmp_path):
    write(tmp_path, ORDERS, section("ADDED", item(1, statement="It works.\n\n<!-- It SHALL work. -->")))
    found = specs.read(tmp_path, CHANGE)
    assert (problems(found), found.invalid) == (
        [("no-statement", ORDERS, 3, "shop-req-1", VISIBLE_STATEMENT)],
        True,
    )


# [utest->earnest-req-11]
@pytest.mark.parametrize(
    ("lines", "line", "text"),
    [
        ("<!--\nNeeds: itest\n-->", 16, "Needs: itest"),
        ("<!--\nNeeds: utest, itest -->", 16, "Needs: utest, itest -->"),
        ("<!--\n- needs: utest\n-->", 16, "- needs: utest"),
        ("<!-- open\n\nNeeds: itest", 17, "Needs: itest"),
        ("<!-- Needs: itest -->", 15, "<!-- Needs: itest -->"),
        ("- <!--**needs**: itest-->", 15, "- <!--**needs**: itest-->"),
    ],
    ids=["block", "closed-on-its-line", "decorated", "unclosed", "one-line", "one-line-decorated"],
)
def test_a_needs_line_in_an_html_comment_sets_nothing_and_is_a_finding(tmp_path, lines, line, text):
    found = read(tmp_path, HEAD + requirement(statement=f"The system SHALL work.\n\n{lines}"))
    assert [(m.path, m.line, m.text, m.fix) for m in found.near_misses] == [(SPEC, line, text, VISIBLE_NEEDS)]
    assert found.items[0].needs is None


# [utest->earnest-req-11]
@pytest.mark.parametrize("before", ["<!-- note -->", "Handles `<!--` openers.", "```html\n<!--\n```"])
def test_a_needs_line_outside_every_html_comment_still_sets_the_needs(tmp_path, before):
    statement = f"The system SHALL work.\n\n{before}\n\nNeeds: itest\n\n<!-- end -->"
    found = read(tmp_path, HEAD + requirement(statement=statement))
    assert (found.near_misses, found.items[0].needs) == ((), ("itest",))


# [utest->earnest-req-11]
@pytest.mark.parametrize(
    "text", ["`<!-- Needs: itest -->`", "```\n<!-- Needs: itest -->\n```", "<!-- The needs: none -->"]
)
def test_text_that_only_shows_or_mentions_a_hidden_needs_line_is_no_finding(tmp_path, text):
    found = read(tmp_path, HEAD + requirement(statement=f"The system SHALL work.\n\n{text}"))
    assert (found.near_misses, found.problems, found.items[0].needs) == ((), (), None)
