"""Tests for earnest.specs: how the main specs become requirements and scenarios, one rule at a time (C1 to C4)."""

import re

import pytest

from earnest import specs
from earnest.index import Id, Item
from tests.spec_text import HEAD, SPEC, requirement


def read(files_repo, body, **more):
    return specs.read(files_repo({SPEC: HEAD + body, **more}))


def to_write(found):
    """Return the fixes of the no-id problems: each gives the ID to write."""
    return [problem.fix for problem in found.problems if problem.rule == "no-id"]


def summary(found):
    return [(problem.rule, problem.line, problem.subject, problem.fix) for problem in found.problems]


def misses(found):
    return [(miss.line, miss.text, miss.fix) for miss in found.near_misses]


# A requirement and its scenario.


def test_a_requirement_and_its_scenario_become_items_at_their_headings(files_repo):
    found = read(files_repo, requirement())
    assert found.items == (Item(Id("shop", "req", 1), SPEC, 9), Item(Id("shop", "scn", 1), SPEC, 15))
    assert found.items[0].statement == "The system SHALL work."
    assert found.items[0].shall
    assert [item.name for item in found.items] == ["Work", "Work works"]
    assert (found.problems, found.near_misses, found.project) == ((), (), "shop")


def test_a_requirement_holds_the_steps_of_each_scenario_as_written_less_the_blank_lines(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n\n"
        "#### Scenario: One\n\n`shop-scn-1`\n\n- **WHEN** a member acts\n\n  and waits  \n- **THEN** the system answers\n\n"
        "#### Scenario: Two\n\n`shop-scn-2`\n\n- **WHEN** nobody acts\n"
    )
    requirement_item, first, second = read(files_repo, body).items
    assert requirement_item.steps == (
        ("- **WHEN** a member acts", "  and waits  ", "- **THEN** the system answers"),
        ("- **WHEN** nobody acts",),
    )
    assert (first.steps, second.steps) == ((), ())  # the steps belong to the requirement alone


def test_a_scenario_without_an_id_line_gives_its_whole_body_as_steps(files_repo):
    body = requirement("shop-req-1", "shop-scn-1").replace("`shop-scn-1`\n\n", "")
    assert read(files_repo, body).items[0].steps == (("- **WHEN** a member acts", "- **THEN** the system answers"),)


def test_a_heading_without_text_under_it_is_no_scenario_and_gives_no_steps(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n\n#### Scenario: Empty\n\n"
    (found,) = read(files_repo, body).items
    assert found.steps == ()


def test_each_requirement_holds_the_steps_of_its_own_scenarios(files_repo):
    second = requirement("shop-req-2", "shop-scn-2").replace("a member acts", "a guest acts")
    found = read(files_repo, requirement("shop-req-1", "shop-scn-1") + second)
    assert [(item.id.number, item.steps) for item in found.items if item.id.kind == "req"] == [
        (1, (("- **WHEN** a member acts", "- **THEN** the system answers"),)),
        (2, (("- **WHEN** a guest acts", "- **THEN** the system answers"),)),
    ]


def test_the_blocks_keep_every_requirement_and_scenario_by_name_even_without_an_id(files_repo):
    body = requirement() + "### Plain heading ###\n\nThe system SHALL work.\n\n#### Scenario: Seen ####\n\ntext\n"
    found = read(files_repo, body)
    assert [(block.kind, block.name, block.line, block.id) for block in found.blocks] == [
        ("req", "Work", 9, Id("shop", "req", 1)),
        ("req", "Plain heading", 22, None),
    ]
    assert [[(scn.name, scn.line) for scn in block.scenarios] for block in found.blocks] == [
        [("Work works", 15)],
        [("Seen", 26)],
    ]


def test_a_third_level_heading_is_a_requirement_only_in_the_requirements_section(files_repo):
    before = "# a Specification\n\n## Purpose\n\n### Aside\n\ntext\n\n## requirements\n\n"
    after = "## Notes\n\n### Not a requirement\n\nThe system SHALL work.\n"
    found = specs.read(files_repo({SPEC: before + requirement() + after}))
    assert [block.name for block in found.blocks] == ["Work"]


def test_closing_hashes_on_the_requirements_heading_change_nothing(files_repo):
    text = (HEAD + requirement()).replace("## Requirements\n", "## Requirements ##\n")
    assert [block.name for block in specs.read(files_repo({SPEC: text})).blocks] == ["Work"]


@pytest.mark.parametrize("text", ["###Foo", "  ### Foo", "\t### Foo"])
def test_a_line_that_is_no_heading_to_openspec_is_text(files_repo, text):
    found = read(files_repo, requirement() + f"{text}\n\nThe system SHALL work.\n")
    assert [block.name for block in found.blocks] == ["Work"]


def test_a_fifth_level_heading_in_a_requirement_leaves_its_statement_and_key_lines_whole(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system does it.\n\n##### Detail\n\nIt SHALL work.\n\n"
        f"Needs: utest\n\n{OVERRIDE}\n\n#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert found.problems == ()
    assert found.items[0].statement == "The system does it.\n\n##### Detail\n\nIt SHALL work."
    assert found.items[0].needs == ("utest",)
    assert [override.line for override in found.items[0].overrides] == [21]


def test_a_fifth_level_heading_at_the_start_of_a_scenario_leaves_the_scenario_whole(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n##### Sub\n\n`shop-scn-1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [scenario.name for scenario in found.blocks[0].scenarios] == ["Seen"]
    assert [problem.rule for problem in found.problems] == ["no-id"]


def test_only_a_fourth_level_heading_is_a_scenario(files_repo):  # OpenSpec 2.2.0 also takes a fifth-level child
    body = "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n\n##### Scenario: Deep\n\n`shop-scn-1`\n\ntext\n"
    assert [problem.rule for problem in read(files_repo, body).problems] == ["no-scenario"]


def test_a_fourth_level_heading_without_text_below_it_is_no_scenario(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n\n#### Scenario: Empty\n\n#### Scenario: Next\n\n`shop-scn-1`\n"
    found = read(files_repo, body)
    assert [scn.name for scn in found.blocks[0].scenarios] == ["Next"]


def test_a_heading_inside_a_code_fence_is_text_and_so_is_the_word_shall(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system does it.\n\n```text\nThe system SHALL work.\n"
        "### Not a requirement\n```\n\n#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [block.name for block in found.blocks] == ["Work"]
    assert [problem.rule for problem in found.problems] == ["no-statement"]


@pytest.mark.parametrize(
    "fence",
    [
        "```text\nSHALL\n```",
        "~~~\nSHALL\n~~~",
        "````\nSHALL\n```\nstill fenced\n````",
        "   ```\nSHALL\n   ```",
        "```\n``` text after it\nSHALL\n```",
        "~~~ a`b\nSHALL\n~~~",
    ],
)
def test_the_fences_of_markdown_hide_the_word_shall(files_repo, fence):
    body = f"### Requirement: Work\n\n`shop-req-1`\n\nThe system does it.\n\n{fence}\n\n#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    found = read(files_repo, body)
    # A fence that would open inside another also leaves the outer one unclosed.
    unclosed = ["open-fence"] if "``` text" in fence else []
    assert [problem.rule for problem in found.problems] == [*unclosed, "no-statement"]


def test_backticks_in_the_info_string_of_a_backtick_fence_open_no_fence(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system does it.\n\n``` a`b\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    assert read(files_repo, body).problems == ()


def test_an_unclosed_fence_runs_to_the_end_of_the_file_and_hides_the_scenario_heading_below_it(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1`\n\nThe system does it.\n\n```\nSHALL\n\n#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["open-fence", "no-statement", "no-scenario"]


def test_the_statement_keeps_its_line_breaks_and_fences_and_loses_its_key_lines(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL do a.\nThe system SHALL do b.\n\n"
        "Needs: utest, itest\n\n```text\nOverride: kept\n```\n\n#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    (requirement_item, _) = read(files_repo, body).items
    assert requirement_item.statement == (
        "The system SHALL do a.\nThe system SHALL do b.\n\n\n```text\nOverride: kept\n```"
    )


@pytest.mark.parametrize("statement", ["The system MUST work.", "The system SHALL work."])
def test_a_statement_with_shall_or_must_is_a_statement(files_repo, statement):
    found = read(files_repo, requirement(statement=statement))
    assert found.problems == ()
    assert found.items[0].shall


@pytest.mark.parametrize("statement", ["The system shall work.", "The system must work.", "SHALLOW and MUSTARD words."])
def test_the_words_shall_and_must_count_whole_and_in_capitals(files_repo, statement):
    found = read(files_repo, requirement(statement=statement))
    assert [(problem.rule, problem.line, problem.subject) for problem in found.problems] == [
        ("no-statement", 9, "shop-req-1")
    ]
    assert not found.items[0].shall


# Problems, one row of the table at a time.


def test_a_block_with_no_id_is_reported_at_its_heading_with_the_id_to_write(files_repo):
    body = requirement() + requirement(req_id="x", scn_id="y").replace("`x`\n\n", "").replace("`y`\n\n", "")
    found = read(files_repo, body)
    assert summary(found) == [
        ("no-id", 22, "Work", "write `shop-req-2` on the first line under the heading"),
        ("no-id", 26, "Work works", "write `shop-scn-2` on the first line under the heading"),
    ]
    assert [item.id for item in found.items] == [Id("shop", "req", 1), Id("shop", "scn", 1)]


def test_an_id_shaped_line_inside_a_code_fence_is_no_id_no_near_miss_and_takes_no_number(files_repo):
    body = (
        "### Requirement: Work\n\n```\n`shop-req-7`\n```\n\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert to_write(found) == ["write `shop-req-1` on the first line under the heading"]
    assert found.near_misses == ()
    assert [str(item.id) for item in found.items] == ["shop-scn-1"]


@pytest.mark.parametrize("line", ["`config.yaml` holds the limit", "`config.yaml`"])
def test_a_first_line_that_is_text_and_no_id_is_no_near_miss(files_repo, line):
    body = requirement().replace("`shop-req-1`", line)
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert found.near_misses == ()


@pytest.mark.parametrize(
    ("line", "fix"),
    [
        ("`shop-req-1~1`", "remove `~` and the revision: write the ID as `<project>-<req|scn>-<number>`"),
        ("`shop-req-x`", "rewrite it as `<project>-<req|scn>-<number>`"),
        ("`Shop-req-1`", "write the ID in lower case"),
        ("`shop-req-01`", "without a leading zero"),
        ("`shop-req-feat-1`", "write `req` or `scn` between the project and the number"),
        ("`shop-scn-1`", "a requirement's ID has `req`, and a scenario's has `scn`"),
    ],
)
def test_a_malformed_id_line_is_a_near_miss_at_the_line_and_no_item(files_repo, line, fix):
    found = read(files_repo, requirement().replace("`shop-req-1`", line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (11, line.strip("`"))
    assert fix in miss.fix
    assert [item.id for item in found.items] == [Id("shop", "scn", 1)]
    assert found.problems == ()  # the ID line is the one finding for the block's ID


def test_an_id_that_stands_further_down_is_to_be_moved_up_in_place_of_a_new_number(files_repo):
    body = requirement().replace("`shop-req-1`\n\nThe system SHALL work.", "The system SHALL work.\n\n`shop-req-1`")
    assert summary(read(files_repo, body))[0] == (
        "no-id",
        9,
        "Work",
        "move `shop-req-1` up to the first line under the heading",
    )


def test_move_it_up_names_only_an_id_of_the_blocks_own_kind(files_repo):
    body = requirement().replace("`shop-req-1`\n\nThe system SHALL work.", "The system SHALL work.\n\n`shop-scn-5`")
    assert to_write(read(files_repo, body))[0] == "write `shop-req-1` on the first line under the heading"


def test_a_problem_of_a_requirement_with_an_id_keeps_its_name(files_repo):
    found = read(files_repo, "### Requirement: Loose\n\n`shop-req-1`\n\nThe system works.\n")
    assert [(problem.rule, problem.subject, problem.name) for problem in found.problems] == [
        ("no-statement", "shop-req-1", "Loose"),
        ("no-scenario", "shop-req-1", "Loose"),
    ]


def test_a_requirement_with_no_id_is_reported_for_its_statement_and_scenario_by_its_name(files_repo):
    found = read(files_repo, "### Requirement: Loose\n\nThe system works.\n")
    assert [(problem.rule, problem.line, problem.subject) for problem in found.problems] == [
        ("no-id", 9, "Loose"),
        ("no-statement", 9, "Loose"),
        ("no-scenario", 9, "Loose"),
    ]


def test_the_word_shall_in_an_override_reason_is_no_statement(files_repo):
    line = "Override: shop-req-1 implemented at 3f9a1c07be42, it SHALL stay"
    found = read(files_repo, keyed(line).replace("The system SHALL work.", "The system works."))
    assert [problem.rule for problem in found.problems] == ["no-statement"]
    assert len(found.items[0].overrides) == 1


# The next free numbers (C2) and the project (C3, C4).


def numbered(*numbers, project="shop", kind="req"):
    return "".join(f"### Requirement: Old {n}\n\n`{project}-{kind}-{n}`\n\n" for n in numbers)


def test_the_next_free_number_follows_the_highest_in_the_main_specs_open_changes_and_archive(files_repo):
    missing = "### Requirement: Missing\n\ntext SHALL be\n"
    found = specs.read(
        files_repo(
            {
                SPEC: HEAD + numbered(3, 4) + missing,
                "openspec/changes/add-x/specs/b/spec.md": "## ADDED Requirements\n\n" + numbered(9),
                "openspec/changes/archive/2026-01-01-old/specs/c/spec.md": "## REMOVED Requirements\n\n" + numbered(12),
                "openspec/changes/add-x/proposal.md": "`shop-req-40`\n",
            }
        )
    )
    assert to_write(found) == ["write `shop-req-13` on the first line under the heading"]


def test_each_missing_id_gets_its_own_number_in_path_and_line_order(files_repo):
    missing = "### Requirement: Missing\n\ntext SHALL be\n\n"
    found = specs.read(
        files_repo(
            {
                "openspec/specs/b/spec.md": HEAD + missing + missing,
                "openspec/specs/a/spec.md": HEAD + numbered(2) + missing,
            }
        )
    )
    assert [
        (problem.path, problem.line, problem.fix.split("`")[1]) for problem in found.problems if problem.rule == "no-id"
    ] == [
        ("openspec/specs/a/spec.md", 13, "shop-req-3"),
        ("openspec/specs/b/spec.md", 9, "shop-req-4"),
        ("openspec/specs/b/spec.md", 13, "shop-req-5"),
    ]


def test_the_number_of_a_kind_counts_every_id_line_of_it_whatever_the_project(files_repo):
    body = numbered(1) + numbered(7, project="other") + "### Requirement: Missing\n\ntext SHALL be\n"
    assert to_write(read(files_repo, body)) == ["write `shop-req-8` on the first line under the heading"]


@pytest.mark.parametrize("line", ["`shop-req-1~1`", "`shop-req-1~`", "`Shop-req-1`", "`shop-req-01`"])
def test_an_id_line_that_fails_its_grammar_still_takes_its_number(files_repo, line):
    missing = "### Requirement: Missing\n\ntext SHALL be\n\n"
    body = requirement().replace("`shop-req-1`", line) + missing + missing
    assert to_write(read(files_repo, body)) == [
        "write `shop-req-2` on the first line under the heading",
        "write `shop-req-3` on the first line under the heading",
    ]


def test_an_upper_case_id_line_still_takes_its_number(files_repo):
    missing = "### Requirement: Missing\n\ntext SHALL be\n\n"
    body = requirement().replace("`shop-req-1`", "`SHOP-REQ-1`") + missing
    # `-REQ-` is no mark of an ID, so the line is no ID of its requirement, yet no fix may hand out its number
    assert to_write(read(files_repo, body)) == [
        "write `shop-req-2` on the first line under the heading",
        "write `shop-req-3` on the first line under the heading",
    ]


def test_the_project_is_the_name_most_ids_start_with_and_the_first_in_path_order_when_equal(files_repo):
    common = specs.read(
        files_repo({"openspec/specs/a/spec.md": HEAD + numbered(1, project="x") + numbered(2, 3, project="y")})
    )
    assert common.project == "y"
    tie = specs.read(
        files_repo(
            {
                "openspec/specs/b/spec.md": HEAD + numbered(1, project="y"),
                "openspec/specs/a/spec.md": HEAD + numbered(2, project="x"),
            }
        )
    )
    assert tie.project == "x"


def test_the_main_specs_alone_name_the_project_while_they_hold_an_id(files_repo):
    found = specs.read(
        files_repo(
            {
                SPEC: HEAD + numbered(1),
                "openspec/changes/add-x/specs/b/spec.md": "## ADDED Requirements\n\n" + numbered(4, 5, project="other"),
            }
        )
    )
    assert found.project == "shop"


def test_while_the_main_specs_have_no_id_the_open_changes_and_the_archive_name_the_project(files_repo):
    found = specs.read(
        files_repo(
            {
                SPEC: HEAD + "### Requirement: Missing\n\ntext SHALL be\n",
                "openspec/changes/add-x/specs/a/spec.md": "## ADDED Requirements\n\n"
                + numbered(4, project="from-change"),
                "openspec/changes/archive/2026-01-01-old/specs/a/spec.md": numbered(1, 2, project="archived"),
            }
        )
    )
    assert found.project == "archived"
    assert to_write(found) == ["write `archived-req-5` on the first line under the heading"]


def test_while_no_id_exists_at_all_the_finding_asks_for_a_name_and_shows_the_form(files_repo):
    found = read(files_repo, "### Requirement: Missing\n\ntext SHALL be\n")
    assert found.project is None
    (fix,) = to_write(found)
    assert fix.startswith("choose a project name of lower-case letters, digits and hyphens")
    assert "`<project>-req-1`" in fix


# Needs and Override lines.


def keyed(*lines):
    """Return a requirement with the lines between its statement and its scenario."""
    return requirement().replace(
        "The system SHALL work.\n\n", "The system SHALL work.\n\n" + "".join(f"{line}\n\n" for line in lines)
    )


def test_a_needs_line_sets_what_the_requirement_needs(files_repo):
    found = read(files_repo, keyed("Needs: utest, itest"))
    assert found.items[0].needs == ("utest", "itest")
    assert found.items[1].needs is None
    assert found.near_misses == ()
    assert found.items[0].statement == "The system SHALL work."


@pytest.mark.parametrize(
    "line",
    [
        "Needs: impl",
        "Needs: impl, utest",
        "Needs: itest utest",
        "Needs: utest,utest",
        "Needs: utest, utst",
        "Needs: Impl",
        "Needs:",
        "Needs: utest, ",
    ],
)
def test_a_needs_line_that_fails_its_grammar_is_a_near_miss_and_sets_nothing(files_repo, line):
    found = read(files_repo, keyed(line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (15, line.rstrip())
    assert miss.fix.startswith("write the types separated by `, `")
    assert found.items[0].needs is None


@pytest.mark.parametrize(
    "line", ["**Needs:** utest", "needs: utest", "Needs:utest", "- Needs: utest", "> Needs: utest", "_Needs_: utest"]
)
def test_a_key_not_written_exactly_is_a_near_miss_that_names_the_key(files_repo, line):
    found = read(files_repo, keyed(line))
    assert misses(found) == [
        (15, line, "write the key exactly as `Needs: `, with a capital, no formatting and one space after the colon")
    ]


def test_a_word_that_only_unicode_case_folding_would_match_is_text(files_repo):
    line = "Need" + chr(0x17F) + ": utest"  # U+017F, the long s, which Unicode folds to `s`
    found = read(files_repo, keyed(line))
    assert found.near_misses == ()
    assert line in found.items[0].statement


OVERRIDE = "Override: shop-req-1 implemented at 3f9a1c07be42, lives in the gateway"


def test_an_override_line_is_kept_with_its_place_and_is_no_part_of_the_statement(files_repo):
    found = read(files_repo, keyed(OVERRIDE))
    (override,) = found.items[0].overrides
    assert (str(override.target), override.kind, override.fingerprint) == (
        "shop-req-1",
        "implemented",
        "3f9a1c07be42",
    )
    assert (override.reason, override.path, override.line) == ("lives in the gateway", SPEC, 15)
    assert found.near_misses == ()
    assert "Override" not in found.items[0].statement


def test_an_override_under_a_requirement_without_an_id_is_no_override_and_no_near_miss(files_repo):
    body = (
        "### Requirement: Work\n\nThe system SHALL work.\nOverride: shop-req-1 implemented at 3f9a1c07be42, why\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert found.near_misses == ()
    assert found.items == (Item(Id("shop", "scn", 1), SPEC, 14),)


@pytest.mark.parametrize(
    "line",
    [
        "Override: shop-req-1 implemented 3f9a1c07be42, why",
        "Override: shop-req-1 implemented at 3f9a1c0, why",
        "Override: shop-req-1 implemented at 3f9a1c07be421, why",
        "Override: shop-req-1 tested at 3F9A1C07BE42, why",
        "Override: shop-req-1 implemented at 3f9a1c07be42,   ",
        "Override: shop-req-1 satisfied at 3f9a1c07be42, why",
        "Override: shop-req-1~1 implemented at 3f9a1c07be42, why",
    ],
)
def test_an_override_that_fails_its_grammar_is_a_near_miss_and_no_override(files_repo, line):
    found = read(files_repo, keyed(line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (15, line.removeprefix("Override: ").rstrip())
    assert "12 hex digits" in miss.fix
    assert found.items[0].overrides == ()


@pytest.mark.parametrize("target", ["shop-req-2", "zz-req-1", "shop-scn-1"])
def test_an_override_naming_another_item_is_a_near_miss_and_no_override(files_repo, target):
    found = read(files_repo, keyed(f"Override: {target} implemented at 3f9a1c07be42, why"))
    (miss,) = found.near_misses
    assert miss.text == f"{target} implemented at 3f9a1c07be42, why"
    assert miss.fix == f"name the item the override sits under, `shop-req-1`, or move it under `{target}`"
    assert found.items[0].overrides == ()


@pytest.mark.parametrize(
    ("target", "fix"),
    [
        (
            "shop-req-1",
            "the item it sits under, `zz-req-1`, has another project name: write `shop-req-1` there",
        ),
        ("shp-req-1", "name the item the override sits under, `shop-req-1`, or move it under `shp-req-1`"),
    ],
)
def test_an_override_under_an_item_with_a_mistyped_project_is_told_the_projects_name(files_repo, target, fix):
    body = keyed(f"Override: {target} implemented at 3f9a1c07be42, why").replace("`shop-req-1`", "`zz-req-1`")
    (miss,) = read(files_repo, body + numbered(2)).near_misses
    assert miss.fix == fix


FINGERPRINT = "3f9a1c07be4258d6019ce7a4b2f80d35"
MARK = f"Equivalent: shop-req-1 at {FINGERPRINT}, both branches return ten"


def bold(line):
    """Write the key as OpenSpec's metadata, `**Key**: value`, which its limit on a requirement's text leaves out."""
    return re.sub(r"^(\w+):", r"**\1**:", line)


# [utest->earnest-req-61]
@pytest.mark.parametrize("form", [str, bold], ids=["plain", "bold"])
def test_a_mark_is_kept_with_its_place_and_is_no_part_of_the_statement(files_repo, form):
    found = read(files_repo, keyed(form(MARK), form(OVERRIDE)))
    (mark,) = found.items[0].marks
    assert (str(mark.target), mark.fingerprint, mark.reason) == (
        "shop-req-1",
        FINGERPRINT,
        "both branches return ten",
    )
    assert (mark.path, mark.line) == (SPEC, 15)
    assert len(found.items[0].overrides) == 1
    assert found.near_misses == ()
    assert found.items[0].statement == "The system SHALL work."


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "value",
    [
        "shop-req-1 at *, why",
        f"shop-req-1 at {FINGERPRINT} {FINGERPRINT[::-1]}, why",
        f"shop-req-1 at {FINGERPRINT[:12]}, why",
        f"shop-req-1 at {FINGERPRINT}0, why",
        f"shop-req-1 at {FINGERPRINT.upper()}, why",
        f"shop-req-1 implemented at {FINGERPRINT}, why",
        f"shop-req-1 at {FINGERPRINT}",
        f"shop-req-1 at {FINGERPRINT}, <reason>",
        f"shop-req-1 at {FINGERPRINT}, <reason>.",
        f"shop-req-1 at {FINGERPRINT}, .",
        f"shop-req-1 at {FINGERPRINT}, \u200b",
        f"shop-req-1 at {FINGERPRINT}, <!-- why -->",
        f"shop-req-*  at {FINGERPRINT}, why",
    ],
)
@pytest.mark.parametrize("key", ["Equivalent", "**Equivalent**"])
def test_a_mark_that_names_no_single_mutant_or_gives_no_reason_is_a_near_miss(files_repo, key, value):
    found = read(files_repo, keyed(f"{key}: {value}"))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (15, value)
    assert "one surviving mutant" in miss.fix
    assert found.items[0].marks == ()


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "key",
    [
        "**Equivalent:**",
        "**Equivalent** :",
        "**Equivalent*:",
        "**Equivalent:",
        "Equivalent**:",
        "*Equivalent*:",
        "__Equivalent__:",
        "***Equivalent***:",
        "**equivalent**:",
        "- **Equivalent**:",
        " **Equivalent**:",
    ],
)
def test_a_mark_with_any_other_formatting_of_its_key_is_a_near_miss(files_repo, key):
    line = MARK.replace("Equivalent:", key)
    found = read(files_repo, keyed(line))
    fix = "write the key exactly as `**Equivalent**: ` or `Equivalent: `, with a capital, no other formatting and one"
    assert misses(found) == [(15, line, f"{fix} space after the colon")]
    assert found.items[0].marks == ()


# [utest->earnest-req-61]
def test_a_bold_mark_without_a_space_after_the_colon_or_a_value_is_a_near_miss(files_repo):
    found = read(files_repo, keyed(bold(MARK).replace(": ", ":"), "**Equivalent**:"))
    assert [miss.line for miss in found.near_misses] == [15, 17]
    assert found.items[0].marks == ()


def test_a_bold_needs_line_is_a_near_miss(files_repo):
    found = read(files_repo, keyed("**Needs**: utest"))
    assert [miss.line for miss in found.near_misses] == [15]
    assert found.items[0].needs is None


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "lines",
    [
        ("<!--", bold(MARK), "-->"),
        ("<!--", MARK, "-->"),
        ("<!-- was", f"{MARK} -->"),
        ("<!-- open", "", MARK),
        ("<!--", "Equivalent: x", "-->"),
    ],
)
def test_a_mark_inside_a_comment_is_no_mark(files_repo, lines):
    found = read(files_repo, keyed(*lines))
    assert found.items[0].marks == ()
    assert found.near_misses == ()


# [utest->earnest-req-61]
def test_a_comment_beside_a_mark_hides_nothing(files_repo):
    (mark,) = read(files_repo, keyed("<!-- see below -->", MARK, "<!-- end -->")).items[0].marks
    assert mark.line == 17


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    ("text", "visible"),
    [
        ("Handles `<!--` openers.", True),
        ("Handles `` ` <!-- `` openers.", True),
        (r"Handles \<!-- openers.", True),
        ("Handles `<!--` openers. <!-- hidden", False),
        ("Handles ``` <!-- `` openers.", False),
        (r"Handles \`<!--` openers.", False),
        ("A stray ` opens\n\nnothing <!-- here `", False),
        ("A stray ` opens\n- nothing <!-- here `", False),
        ("A stray ` opens\n<!-- nothing `", False),
    ],
)
def test_only_a_comment_that_a_reader_would_not_see_hides_a_mark_or_an_override(files_repo, text, visible):
    item = read(files_repo, keyed(text, MARK, OVERRIDE)).items[0]
    assert (len(item.marks), len(item.overrides)) == ((1, 1) if visible else (0, 0))


# [utest->earnest-req-61]
@pytest.mark.parametrize("line", [MARK, bold(MARK), OVERRIDE])
@pytest.mark.parametrize(
    ("above", "fault"),
    [
        ("A stray ` opens\n---\nnothing <!-- here `\n", 17),
        ("A stray ` opens\n***\nnothing <!-- here `\n", 17),
        ("<div>`<!--`\n", 15),
        ("<div>\n```\n<!--\n```\n\n", 15),
        ("text\n    ~~~\n<!--\n    ~~~\n\n", 17),
        ('See <a title="`">x</a> <!-- `\n', 15),
        ("See <http://x.y/`> <!-- `\n", 15),
        ('<a title="\n', 15),
        ("<?x\n\n", 15),
        ("<!X\n\n", 15),
        ("<template>\n\n", 15),
        ("</p>\n\n", 15),
        ("a ` b\n`<template>`\n\n", 16),
        ("Handles `an opener\n<such as> <!--` over two lines.\n\n", 16),
        ("a `\r- ` `<!--` b\n\n", 15),
        ("<!-- a --> `<template>`\n\n", 15),
        ("<!--> <template> -->\n\n", 15),
        ("1. <!--\\\n---> \n\n", 15),
        ('[//]: # "\n', 0),
        ("[label\n", 0),
        ('See [a](/b "\n', 0),
        ('[//]: # "\n\u00a0\n', 0),
        ('See [a](/b "\r\r\n', 0),
        (f'{OVERRIDE} [a](/b "\n', 0),
        (f'{OVERRIDE} `\n{OVERRIDE} `[a](/b "`\n', 0),
    ],
)
def test_a_line_that_a_reader_might_not_see_is_an_error_and_counts_for_nothing(files_repo, above, fault, line):
    found = read(files_repo, keyed(f"{above}{line}"))
    lost = found.near_misses[-1]
    number = 15 + above.count("\n")
    assert (lost.line, lost.text) == (number, line)
    place = f"line {fault} " if fault else "put a blank line above it"
    assert place in lost.fix
    item = found.items[0]
    assert all(each.line != number for each in (*item.marks, *item.overrides))


# [utest->earnest-req-61]
@pytest.mark.parametrize(
    "above",
    [
        "At n < 3 or n <= 4, `<div>` and `` ` <!-- `` stay.\n\n",
        "```text\nplain ` tick\n```\n\n`<b>`\n\n",
        f"{OVERRIDE} as `list[<T>]` has it\n",
        "See [a](/b).\n\nPlain text right above.\n",
        " <!-- note -->\n \t\n",
        "Handles \\<b> and \\`.\n",
    ],
)
def test_plain_text_code_and_whole_comments_above_a_mark_leave_it_in_force(files_repo, above):
    found = read(files_repo, keyed(f"{above}{MARK}"))
    assert found.near_misses == ()
    assert len(found.items[0].marks) == 1


@pytest.mark.parametrize("line", [OVERRIDE, "Override: shop-req-1"])
def test_an_override_inside_a_comment_is_text(files_repo, line):
    found = read(files_repo, keyed("<!--", line, "-->"))
    assert found.items[0].overrides == ()
    assert found.near_misses == ()


# [utest->earnest-req-61]
@pytest.mark.parametrize("target", ["shop-req-2", "zz-req-1", "shop-scn-1"])
def test_a_mark_naming_another_item_is_a_near_miss(files_repo, target):
    found = read(files_repo, keyed(MARK.replace("shop-req-1", target)))
    (miss,) = found.near_misses
    assert miss.fix == f"name the item the mark sits under, `shop-req-1`, or move it under `{target}`"
    assert found.items[0].marks == ()


@pytest.mark.parametrize("line", ["Needs: utest", OVERRIDE, MARK, bold(OVERRIDE), bold(MARK)])
def test_a_key_line_under_a_scenario_is_a_near_miss_that_says_to_move_it_up(files_repo, line):
    body = requirement() + f"{line}\n"
    found = read(files_repo, body)
    assert misses(found) == [
        (22, line, "move it into the requirement's text, above its first scenario"),
    ]
    assert found.items[0].overrides == ()
    assert found.items[0].needs is None


def test_a_key_line_inside_a_fence_is_text_and_keys_nothing(files_repo):
    body = requirement().replace("The system SHALL work.\n", "The system SHALL work.\n\n```\nNeeds: utest utest\n```\n")
    found = read(files_repo, body)
    assert (found.near_misses, found.items[0].needs) == ((), None)
    assert "Needs: utest utest" in found.items[0].statement


def test_a_key_line_in_a_fence_below_a_scenario_is_text(files_repo):
    assert read(files_repo, requirement() + "```\nNeeds: utest\n```\n").near_misses == ()


def test_crlf_line_ends_read_like_newlines(files_repo):
    text = HEAD + keyed("Needs: utest")
    found = specs.read(files_repo({SPEC: text.replace("\n", "\r\n")}))
    assert found == read(files_repo, keyed("Needs: utest"))
    assert found.items[0].statement == "The system SHALL work."  # the statement is no part of an item's equality


def test_a_byte_order_mark_and_bytes_that_are_not_utf_8_move_no_line(files_repo):
    repo = files_repo({SPEC: ""})
    (repo / SPEC).write_bytes(b"\xef\xbb\xbf# Caf\xe9\n" + (HEAD + requirement()).split("\n", 1)[1].encode())
    assert [item.line for item in specs.read(repo).items] == [9, 15]


# [utest->earnest-req-13]
def test_a_requirement_with_no_statement_is_reported_at_its_heading_with_its_fix(files_repo):
    found = read(files_repo, requirement(statement="The system works."))
    assert [problem.path for problem in found.problems] == [SPEC]
    assert summary(found) == [
        ("no-statement", 9, "shop-req-1", "write what the system does with the word SHALL or MUST")
    ]


def test_a_requirement_with_no_scenario_is_reported_at_its_heading_with_its_fix(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1`\n\nThe system SHALL work.\n"
    found = read(files_repo, body)
    assert [problem.path for problem in found.problems] == [SPEC]
    assert summary(found) == [("no-scenario", 9, "shop-req-1", "add a `#### Scenario:` with an ID line")]
