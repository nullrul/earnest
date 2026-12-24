"""Tests for earnest.adapters.gherkin: the cases that a feature file holds, and the steps of each."""

import pytest

from earnest import structural
from earnest.adapters import gherkin
from earnest.index import build_index
from earnest.specs import Specs


def cases(text):
    """Return the title of each scenario with the title and steps of each of its examples."""
    found = gherkin.scan("a.feature", text).scenarios
    return [(case.title, [(row.title, row.steps) for row in case.examples]) for case in found]


def errors(text):
    """Return the line, rule, level and subject of each finding that the file itself causes."""
    findings = structural.check(build_index(Specs(), [gherkin.scan("a.feature", text)]))
    return [(f.line, f.rule, f.level, f.subject) for f in findings if f.rule == "earnest/unread-feature"]


def outline(table, heading="Examples"):
    return f"Feature: F\n  Scenario Outline: Read <side>\n    Then I see <side>\n    {heading}:\n{table}"


RULES = """Feature: Shop
  Background:
    Given a shop

  Scenario: At the top
    Then the top

  Rule: first
    Background:
      Given a first rule

    Scenario: In the first rule
      Then one

  Rule: second
    Scenario: In the second rule
      Then two
"""


# [utest->earnest-req-33]
def test_each_case_takes_the_background_of_its_feature_and_of_its_own_rule_only():
    assert cases(RULES) == [
        ("At the top", [("At the top", ("a shop", "the top"))]),
        ("In the first rule", [("In the first rule", ("a shop", "a first rule", "one"))]),
        ("In the second rule", [("In the second rule", ("a shop", "two"))]),
    ]


# [utest->earnest-req-33]
@pytest.mark.parametrize("heading", ["Examples", "Scenarios"])
def test_either_heading_of_a_table_gives_one_case_for_each_row_under_its_rendered_title(heading):
    text = outline("      |side|\n      |left|\n      |right|\n", heading)
    assert cases(text) == [
        ("Read <side>", [("Read left", ("I see left",)), ("Read right", ("I see right",))]),
    ]


# [utest->earnest-req-33]
def test_a_scenario_with_a_table_gives_a_case_for_each_row():
    text = "Feature: F\n  Scenario: Read <side>\n    Then I see <side>\n    Examples:\n      |side|\n      |left|\n"
    assert cases(text) == [("Read <side>", [("Read left", ("I see left",))])]


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("cell", "value"),
    [(r"a\|b", "a|b"), (r"a\\b", "a\\b"), (r"a\nb", "a\nb"), (r"a\tb", "a\\tb")],
    ids=["pipe", "backslash", "newline", "unknown"],
)
def test_an_escape_in_a_cell_renders_as_the_runner_reads_it(cell, value):
    text = outline(f"      |side|\n      |{cell}|\n")
    assert cases(text) == [("Read <side>", [(f"Read {value}", (f"I see {value}",))])]


# [utest->earnest-req-33]
# [utest->earnest-req-185]
@pytest.mark.parametrize(
    "table",
    [
        "",
        "\n",
        "      |side|\n",
        "      |other|\n      |a|\n",
        "      |side|\n      |a|\n      |a|\n",
        "      |side|\n      |a|\n    Examples:\n",
        "      |side|side|\n      |a|b|\n",
        "      |side||\n      |a|b|\n",
        "      |side|\n      |a|b\n",
        "      |side|\n      |a|b\\|\n",
        "      |side|\n      |a|\\\n",
    ],
    ids=[
        "no-heading",
        "no-table",
        "no-row",
        "no-column-for-a-name",
        "equal-rows",
        "second-table-empty",
        "repeated-column",
        "unnamed-column",
        "text-after-the-last-pipe",
        "escaped-last-pipe",
        "backslash-at-the-end",
    ],
)
def test_an_outline_without_a_usable_table_has_no_case_to_credit_and_is_an_error(table):
    text = outline(table) if table else "Feature: F\n  Scenario Outline: Read <side>\n    Then I see\n"
    assert cases(text) == [("Read <side>", [])]
    assert errors(text) == [(2, "earnest/unread-feature", "error", "Read <side>")]


def test_a_table_without_a_column_gives_no_case():
    text = "Feature: F\n  Scenario Outline: Read\n    Then I see\n    Examples:\n      |\n      |\n"
    assert cases(text) == [("Read", [])]
    assert errors(text) == [(2, "earnest/unread-feature", "error", "Read")]


REJECTED = {
    "open-doc-string": ('Feature: F\n  Scenario: A\n    Then a\n      """\n\n  @shop-scn-1\n  Scenario: B\n', 8),
    "line-below-a-tag": ("Feature: F\n  @shop-scn-1\n  stray\n  Scenario: A\n", 3),
    "tag-with-a-space": ("Feature: F\n  @shop-scn-1 x\n  Scenario: A\n", 2),
    "tag-at-the-end": ("Feature: F\n  Scenario: A\n    Then a\n  @shop-scn-1\n", 5),
    "no-feature": ("Background:\n  Given a shop\nScenario: A\n  Then a\n", 1),
    "unknown-language": ("# language: xx\nFeature: F\n  Scenario: A\n", 1),
    "uneven-row": ("Feature: F\n  Scenario: A\n    Then <a>\n    Examples:\n      |a|\n      |1|2|\n", 6),
}


# [utest->earnest-req-185]
@pytest.mark.parametrize(("text", "line"), REJECTED.values(), ids=REJECTED)
def test_a_file_that_the_parser_rejects_is_one_error_at_the_line_of_the_parser(text, line):
    assert cases(text) == []
    assert errors(text) == [(line, "earnest/unread-feature", "error", "a.feature")]
    (problem,) = gherkin.scan("a.feature", text).problems
    assert f"The Gherkin parser says `({line}:" in problem.fix


GERMAN = """# language: de
Funktionalität: Laden
  Grundlage:
    Angenommen ein Laden

  @shop-scn-1 @shop-scn-2 # @shop-scn-3
  @slow@shop-scn-4
  Szenario: Zahlen
    Dann ist bezahlt

  Szenariogrundriss: Lesen <a>
    Dann steht <a> da
    Beispiele:
      | a |
      | x |
"""


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"], ids=["newline", "both", "carriage-return"])
def test_a_file_in_another_language_gives_its_scenarios_tags_and_rows_at_any_line_end(end):
    text = GERMAN.replace("\n", end)
    assert cases(text) == [
        ("Zahlen", [("Zahlen", ("ein Laden", "ist bezahlt"))]),
        ("Lesen <a>", [("Lesen x", ("ein Laden", "steht x da"))]),
    ]
    assert errors(text) == []
    pay, outline = gherkin.scan("a.feature", text).scenarios
    assert [(tag.number, tag.text) for tag in pay.tags] == [
        (6, "shop-scn-1"),
        (6, "shop-scn-2"),
        (7, "slow"),
        (7, "shop-scn-4"),
    ]
    assert (pay.line, outline.line, outline.examples[0].line) == (8, 11, 15)


def test_an_outline_in_another_language_without_a_table_is_an_error():
    text = GERMAN[: GERMAN.index("    Beispiele")]
    assert errors(text) == [(11, "earnest/unread-feature", "error", "Lesen <a>")]


def test_a_file_whose_text_is_a_file_name_is_read_as_text(tmp_path, monkeypatch):
    (tmp_path / "other").write_text("Feature: F\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert errors("other") == [(1, "earnest/unread-feature", "error", "a.feature")]


GROUPS = """@shop-scn-1 @slow
Feature: F
  @shop-scn-2 @shop-req-1 @other-scn-1
  Rule: R
    @shop-scn-3
    Scenario Outline: Read <a>
      Then I see <a>
      @shop-scn-4
      Examples:
        | a |
        | 1 |
"""


# [utest->earnest-req-186]
@pytest.mark.parametrize(("project", "other"), [("shop", []), (None, [(3, "other-scn-1")])], ids=["shop", "no-project"])
def test_a_scenario_id_on_another_heading_is_a_warning_at_its_line(project, other):
    index = build_index(Specs(project=project), [gherkin.scan("a.feature", GROUPS)])
    found = [f for f in structural.check(index) if f.rule == "earnest/unread-tag"]
    assert {f.level for f in found} == {"warning"}
    assert all("Put it directly above the heading of the scenario" in f.message for f in found)
    expected = [(1, "shop-scn-1"), (3, "shop-scn-2"), (8, "shop-scn-4"), *other]
    assert sorted((f.line, f.subject) for f in found) == sorted(expected)
