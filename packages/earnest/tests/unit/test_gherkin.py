"""Tests for earnest.adapters.gherkin: the cases that a feature file holds, and the steps of each."""

import pytest

from earnest.adapters import gherkin


def cases(text):
    """Return the title of each scenario with the title and steps of each of its examples."""
    return [(case.title, [(row.title, row.steps) for row in case.examples]) for case in gherkin.scan("a.feature", text)]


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
# Invalid Gherkin can still reach a run: Jest feature files never pass through a Gherkin parser.
def test_a_background_reaches_the_cases_of_a_rule_when_the_feature_line_is_missing():
    text = "Background:\n  Given a shop\nRule: first\n  Scenario: S\n    Then one\n"
    assert cases(text) == [("S", [("S", ("a shop", "one"))])]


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
@pytest.mark.parametrize(
    "table",
    [
        "",
        "      |side|side|\n      |a|b|\n",
        "      |side||\n      |a|b|\n",
        "      |side|\n      |a|b\n",
        "      |side|\n      |a|\\\n",
    ],
    ids=["no-table", "repeated-column", "unnamed-column", "text-after-the-last-pipe", "backslash-at-the-end"],
)
def test_an_outline_without_a_usable_table_has_no_case_to_credit(table):
    text = outline(table) if table else "Feature: F\n  Scenario Outline: Read\n    Then I see\n"
    ((_, examples),) = cases(text)
    assert examples == []


# [utest->earnest-req-43]
# Invalid Gherkin can still reach a run: Jest feature files never pass through a Gherkin parser.
@pytest.mark.parametrize(
    "above",
    [
        '"""\n',
        '* a note\n"""\n',
        'Feature: F\n  Scenario: First\n    Given a text\n      """\n      text\n      """\n      """\n',
        "Examples:\n  |side|\n",
    ],
    ids=["quote-on-the-first-line", "quote-under-a-stray-step", "second-quote-after-a-doc-string", "stray-table"],
)
def test_a_stray_line_cannot_hide_the_scenario_below_it(above):
    found = gherkin.scan("a.feature", f"{above}Scenario: Pay\n  Then paid\n")
    assert found[-1].title == "Pay"
