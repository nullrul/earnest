"""Tests for earnest.specs: how the main specs become requirements and scenarios, one rule at a time (C1 to C4)."""

import os
import signal

import pytest

from earnest import specs
from earnest.index import Id, Item


SPEC = "openspec/specs/a/spec.md"
HEAD = "# a Specification\n\n## Purpose\n\nA.\n\n## Requirements\n\n"  # eight lines: the first block starts at line 9


def read(files_repo, body, **more):
    return specs.read(files_repo({SPEC: HEAD + body, **more}))


def requirement(req_id="shop-req-1~1", scn_id="shop-scn-1~1", statement="The system SHALL work.", name="Work"):
    """Return one requirement and its scenario, 12 lines, with a blank line before the next block."""
    return (
        f"### Requirement: {name}\n\n`{req_id}`\n\n{statement}\n\n#### Scenario: {name} works\n\n`{scn_id}`\n\n"
        "- **WHEN** a member acts\n- **THEN** the system answers\n\n"
    )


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
    assert found.items == (Item(Id("shop", "req", 1, 1), SPEC, 9), Item(Id("shop", "scn", 1, 1), SPEC, 15))
    assert found.items[0].statement == "The system SHALL work."
    assert found.items[0].shall
    assert [item.name for item in found.items] == ["Work", "Work works"]
    assert (found.problems, found.near_misses, found.project) == ((), (), "shop")


def test_the_blocks_keep_every_requirement_and_scenario_by_name_even_without_an_id(files_repo):
    body = requirement() + "### Plain heading ###\n\nThe system SHALL work.\n\n#### Scenario: Seen ####\n\ntext\n"
    found = read(files_repo, body)
    assert [(block.kind, block.name, block.line, block.id) for block in found.blocks] == [
        ("req", "Work", 9, Id("shop", "req", 1, 1)),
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
        "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system does it.\n\n##### Detail\n\nIt SHALL work.\n\n"
        f"Needs: impl\n\n{OVERRIDE}\n\n#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert found.problems == ()
    assert found.items[0].statement == "The system does it.\n\n##### Detail\n\nIt SHALL work."
    assert found.items[0].needs == ("impl",)
    assert [override.line for override in found.items[0].overrides] == [21]


def test_a_fifth_level_heading_at_the_start_of_a_scenario_leaves_the_scenario_whole(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n##### Sub\n\n`shop-scn-1~1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [scenario.name for scenario in found.blocks[0].scenarios] == ["Seen"]
    assert [problem.rule for problem in found.problems] == ["no-id"]


def test_only_a_fourth_level_heading_is_a_scenario(files_repo):  # OpenSpec 2.2.0 also takes a fifth-level child
    body = "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system SHALL work.\n\n##### Scenario: Deep\n\n`shop-scn-1~1`\n\ntext\n"
    assert [problem.rule for problem in read(files_repo, body).problems] == ["no-scenario"]


def test_a_fourth_level_heading_without_text_below_it_is_no_scenario(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system SHALL work.\n\n#### Scenario: Empty\n\n#### Scenario: Next\n\n`shop-scn-1~1`\n"
    found = read(files_repo, body)
    assert [scn.name for scn in found.blocks[0].scenarios] == ["Next"]


def test_a_heading_inside_a_code_fence_is_text_and_so_is_the_word_shall(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system does it.\n\n```text\nThe system SHALL work.\n"
        "### Not a requirement\n```\n\n#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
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
    body = f"### Requirement: Work\n\n`shop-req-1~1`\n\nThe system does it.\n\n{fence}\n\n#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-statement"]


def test_backticks_in_the_info_string_of_a_backtick_fence_open_no_fence(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system does it.\n\n``` a`b\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    )
    assert read(files_repo, body).problems == ()


def test_an_unclosed_fence_runs_to_the_end_of_the_file_and_hides_the_scenario_heading_below_it(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system does it.\n\n```\nSHALL\n\n#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-statement", "no-scenario"]


def test_the_statement_keeps_its_line_breaks_and_fences_and_loses_its_key_lines(files_repo):
    body = (
        "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system SHALL do a.\nThe system SHALL do b.\n\n"
        "Needs: impl, itest\n\n```text\nOverride: kept\n```\n\n#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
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
        ("no-statement", 9, "shop-req-1~1")
    ]
    assert not found.items[0].shall


# Problems, one row of the table at a time.


def test_a_requirement_with_no_statement_is_reported_at_its_heading_with_its_fix(files_repo):
    found = read(files_repo, requirement(statement="The system works."))
    assert summary(found) == [
        ("no-statement", 9, "shop-req-1~1", "write what the system does with the word SHALL or MUST")
    ]


def test_a_requirement_with_no_scenario_is_reported_at_its_heading_with_its_fix(files_repo):
    body = "### Requirement: Work\n\n`shop-req-1~1`\n\nThe system SHALL work.\n"
    assert summary(read(files_repo, body)) == [
        ("no-scenario", 9, "shop-req-1~1", "add a `#### Scenario:` with an ID line")
    ]


def test_a_block_with_no_id_is_reported_at_its_heading_with_the_id_to_write(files_repo):
    body = requirement() + requirement(req_id="x", scn_id="y").replace("`x`\n\n", "").replace("`y`\n\n", "")
    found = read(files_repo, body)
    assert summary(found) == [
        ("no-id", 22, "Work", "write `shop-req-2~1` on the first line under the heading"),
        ("no-id", 26, "Work works", "write `shop-scn-2~1` on the first line under the heading"),
    ]
    assert [item.id for item in found.items] == [Id("shop", "req", 1, 1), Id("shop", "scn", 1, 1)]


def test_an_id_shaped_line_inside_a_code_fence_is_no_id_no_near_miss_and_takes_no_number(files_repo):
    body = (
        "### Requirement: Work\n\n```\n`shop-req-7~1`\n```\n\nThe system SHALL work.\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert to_write(found) == ["write `shop-req-1~1` on the first line under the heading"]
    assert found.near_misses == ()
    assert [str(item.id) for item in found.items] == ["shop-scn-1~1"]


@pytest.mark.parametrize("line", ["`config.yaml` holds the limit", "`config.yaml`"])
def test_a_first_line_that_is_text_and_no_id_is_no_near_miss(files_repo, line):
    body = requirement().replace("`shop-req-1~1`", line)
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert found.near_misses == ()


@pytest.mark.parametrize(
    ("line", "fix"),
    [
        ("`shop-req-1`", "append `~` and the revision"),
        ("`shop-req-1~`", "rewrite it as"),
        ("`Shop-req-1~1`", "write the ID in lower case"),
        ("`shop-req-01~1`", "without a leading zero"),
        ("`shop-feat-1~1`", "write `req` or `scn` between the project and the number"),
        ("`req~login~1`", "write the ID as `<project>-<req|scn>-<number>~<revision>`"),
        ("`shop-scn-1~1`", "a requirement's ID has `req`, and a scenario's has `scn`"),
    ],
)
def test_a_malformed_id_line_is_a_near_miss_at_the_line_and_no_item(files_repo, line, fix):
    found = read(files_repo, requirement().replace("`shop-req-1~1`", line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (11, line.strip("`"))
    assert fix in miss.fix
    assert [item.id for item in found.items] == [Id("shop", "scn", 1, 1)]
    assert found.problems == ()  # the ID line is the one finding for the block's ID


def test_an_id_that_stands_further_down_is_to_be_moved_up_in_place_of_a_new_number(files_repo):
    body = requirement().replace("`shop-req-1~1`\n\nThe system SHALL work.", "The system SHALL work.\n\n`shop-req-1~1`")
    assert summary(read(files_repo, body))[0] == (
        "no-id",
        9,
        "Work",
        "move `shop-req-1~1` up to the first line under the heading",
    )


def test_move_it_up_names_only_an_id_of_the_blocks_own_kind(files_repo):
    body = requirement().replace("`shop-req-1~1`\n\nThe system SHALL work.", "The system SHALL work.\n\n`shop-scn-5~1`")
    assert to_write(read(files_repo, body))[0] == "write `shop-req-1~1` on the first line under the heading"


def test_a_problem_of_a_requirement_with_an_id_keeps_its_name(files_repo):
    found = read(files_repo, "### Requirement: Loose\n\n`shop-req-1~1`\n\nThe system works.\n")
    assert [(problem.rule, problem.subject, problem.name) for problem in found.problems] == [
        ("no-statement", "shop-req-1~1", "Loose"),
        ("no-scenario", "shop-req-1~1", "Loose"),
    ]


def test_a_requirement_with_no_id_is_reported_for_its_statement_and_scenario_by_its_name(files_repo):
    found = read(files_repo, "### Requirement: Loose\n\nThe system works.\n")
    assert [(problem.rule, problem.line, problem.subject) for problem in found.problems] == [
        ("no-id", 9, "Loose"),
        ("no-statement", 9, "Loose"),
        ("no-scenario", 9, "Loose"),
    ]


def test_the_word_shall_in_an_override_reason_is_no_statement(files_repo):
    line = "Override: shop-req-1~1 implemented at 3f9a1c07be42, it SHALL stay"
    found = read(files_repo, keyed(line).replace("The system SHALL work.", "The system works."))
    assert [problem.rule for problem in found.problems] == ["no-statement"]
    assert len(found.items[0].overrides) == 1


# The next free numbers (C2) and the project (C3, C4).


def numbered(*numbers, project="shop", kind="req"):
    return "".join(f"### Requirement: Old {n}\n\n`{project}-{kind}-{n}~1`\n\n" for n in numbers)


def test_the_next_free_number_follows_the_highest_in_the_main_specs_open_changes_and_archive(files_repo):
    missing = "### Requirement: Missing\n\ntext SHALL be\n"
    found = specs.read(
        files_repo(
            {
                SPEC: HEAD + numbered(3, 4) + missing,
                "openspec/changes/add-x/specs/b/spec.md": "## ADDED Requirements\n\n" + numbered(9),
                "openspec/changes/archive/2026-01-01-old/specs/c/spec.md": "## REMOVED Requirements\n\n" + numbered(12),
                "openspec/changes/add-x/proposal.md": "`shop-req-40~1`\n",
            }
        )
    )
    assert to_write(found) == ["write `shop-req-13~1` on the first line under the heading"]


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
        ("openspec/specs/a/spec.md", 13, "shop-req-3~1"),
        ("openspec/specs/b/spec.md", 9, "shop-req-4~1"),
        ("openspec/specs/b/spec.md", 13, "shop-req-5~1"),
    ]


def test_the_number_of_a_kind_counts_every_id_line_of_it_whatever_the_project(files_repo):
    body = numbered(1) + numbered(7, project="other") + "### Requirement: Missing\n\ntext SHALL be\n"
    assert to_write(read(files_repo, body)) == ["write `shop-req-8~1` on the first line under the heading"]


@pytest.mark.parametrize(
    "line", ["`shop-req-1`", "`shop-req-1~`", "`Shop-req-1~1`", "`SHOP-REQ-1~1`", "`shop-req-01~1`"]
)
def test_an_id_line_that_fails_its_grammar_still_takes_its_number(files_repo, line):
    missing = "### Requirement: Missing\n\ntext SHALL be\n\n"
    body = requirement().replace("`shop-req-1~1`", line) + missing + missing
    assert to_write(read(files_repo, body)) == [
        "write `shop-req-2~1` on the first line under the heading",
        "write `shop-req-3~1` on the first line under the heading",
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
    assert to_write(found) == ["write `archived-req-5~1` on the first line under the heading"]


def test_while_no_id_exists_at_all_the_finding_asks_for_a_name_and_shows_the_form(files_repo):
    found = read(files_repo, "### Requirement: Missing\n\ntext SHALL be\n")
    assert found.project is None
    (fix,) = to_write(found)
    assert fix.startswith("choose a project name of lower-case letters, digits and hyphens")
    assert "`<project>-req-1~1`" in fix


# Needs and Override lines.


def keyed(*lines):
    """Return a requirement with the lines between its statement and its scenario."""
    return requirement().replace(
        "The system SHALL work.\n\n", "The system SHALL work.\n\n" + "".join(f"{line}\n\n" for line in lines)
    )


def test_a_needs_line_sets_what_the_requirement_needs(files_repo):
    found = read(files_repo, keyed("Needs: impl, itest"))
    assert found.items[0].needs == ("impl", "itest")
    assert found.items[1].needs is None
    assert found.near_misses == ()
    assert found.items[0].statement == "The system SHALL work."


@pytest.mark.parametrize(
    "line",
    ["Needs: impl utest", "Needs: impl,utest", "Needs: impl, utst", "Needs: Impl", "Needs:", "Needs: impl, "],
)
def test_a_needs_line_that_fails_its_grammar_is_a_near_miss_and_sets_nothing(files_repo, line):
    found = read(files_repo, keyed(line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (15, line.rstrip())
    assert miss.fix.startswith("write the types separated by `, `")
    assert found.items[0].needs is None


@pytest.mark.parametrize(
    "line", ["**Needs:** impl", "needs: impl", "Needs:impl", "- Needs: impl", "> Needs: impl", "_Needs_: impl"]
)
def test_a_key_not_written_exactly_is_a_near_miss_that_names_the_key(files_repo, line):
    found = read(files_repo, keyed(line))
    assert misses(found) == [
        (15, line, "write the key exactly as `Needs: `, with a capital, no formatting and one space after the colon")
    ]


def test_a_word_that_only_unicode_case_folding_would_match_is_text(files_repo):
    line = "Need" + chr(0x17F) + ": impl"  # U+017F, the long s, which Unicode folds to `s`
    found = read(files_repo, keyed(line))
    assert found.near_misses == ()
    assert line in found.items[0].statement


OVERRIDE = "Override: shop-req-1~1 implemented at 3f9a1c07be42, lives in the gateway"


def test_an_override_line_is_kept_with_its_place_and_is_no_part_of_the_statement(files_repo):
    found = read(files_repo, keyed(OVERRIDE))
    (override,) = found.items[0].overrides
    assert (str(override.target), override.kind, override.fingerprint) == (
        "shop-req-1~1",
        "implemented",
        "3f9a1c07be42",
    )
    assert (override.reason, override.path, override.line) == ("lives in the gateway", SPEC, 15)
    assert found.near_misses == ()
    assert "Override" not in found.items[0].statement


def test_an_override_names_a_revision_of_its_own_requirement_and_an_older_one_is_kept(files_repo):
    found = read(files_repo, keyed(OVERRIDE).replace("`shop-req-1~1`\n\nThe", "`shop-req-1~2`\n\nThe", 1))
    (override,) = found.items[0].overrides
    assert str(override.target) == "shop-req-1~1"
    assert found.near_misses == ()


def test_an_override_under_a_requirement_without_an_id_is_no_override_and_no_near_miss(files_repo):
    body = (
        "### Requirement: Work\n\nThe system SHALL work.\nOverride: shop-req-1~1 implemented at 3f9a1c07be42, why\n\n"
        "#### Scenario: Seen\n\n`shop-scn-1~1`\n\ntext\n"
    )
    found = read(files_repo, body)
    assert [problem.rule for problem in found.problems] == ["no-id"]
    assert found.near_misses == ()
    assert found.items == (Item(Id("shop", "scn", 1, 1), SPEC, 14),)


@pytest.mark.parametrize(
    "line",
    [
        "Override: shop-req-1~1 implemented 3f9a1c07be42, why",
        "Override: shop-req-1~1 implemented at 3f9a1c0, why",
        "Override: shop-req-1~1 implemented at 3f9a1c07be421, why",
        "Override: shop-req-1~1 tested at 3F9A1C07BE42, why",
        "Override: shop-req-1~1 implemented at 3f9a1c07be42,   ",
        "Override: shop-req-1~1 satisfied at 3f9a1c07be42, why",
        "Override: shop-req-1 implemented at 3f9a1c07be42, why",
    ],
)
def test_an_override_that_fails_its_grammar_is_a_near_miss_and_no_override(files_repo, line):
    found = read(files_repo, keyed(line))
    (miss,) = found.near_misses
    assert (miss.line, miss.text) == (15, line.removeprefix("Override: ").rstrip())
    assert "12 hex digits" in miss.fix
    assert found.items[0].overrides == ()


@pytest.mark.parametrize("target", ["shop-req-2~1", "zz-req-1~1", "shop-scn-1~1"])
def test_an_override_naming_another_item_is_a_near_miss_and_no_override(files_repo, target):
    found = read(files_repo, keyed(f"Override: {target} implemented at 3f9a1c07be42, why"))
    (miss,) = found.near_misses
    assert miss.text == f"{target} implemented at 3f9a1c07be42, why"
    assert miss.fix == f"name the item the override sits under, `shop-req-1~1`, or move it under `{target}`"
    assert found.items[0].overrides == ()


@pytest.mark.parametrize(
    ("target", "fix"),
    [
        (
            "shop-req-1~1",
            "the item it sits under, `zz-req-1~1`, has another project name: write `shop-req-1~1` there",
        ),
        ("shp-req-1~1", "name the item the override sits under, `shop-req-1~1`, or move it under `shp-req-1~1`"),
    ],
)
def test_an_override_under_an_item_with_a_mistyped_project_is_told_the_projects_name(files_repo, target, fix):
    body = keyed(f"Override: {target} implemented at 3f9a1c07be42, why").replace("`shop-req-1~1`", "`zz-req-1~1`")
    (miss,) = read(files_repo, body + numbered(2)).near_misses
    assert miss.fix == fix


@pytest.mark.parametrize("line", ["Needs: impl", OVERRIDE])
def test_a_key_line_under_a_scenario_is_a_near_miss_that_says_to_move_it_up(files_repo, line):
    body = requirement() + f"{line}\n"
    found = read(files_repo, body)
    assert misses(found) == [
        (22, line, "move it into the requirement's text, above its first scenario"),
    ]
    assert found.items[0].overrides == ()
    assert found.items[0].needs is None


def test_a_key_line_inside_a_fence_is_text_and_keys_nothing(files_repo):
    body = requirement().replace("The system SHALL work.\n", "The system SHALL work.\n\n```\nNeeds: impl utest\n```\n")
    found = read(files_repo, body)
    assert (found.near_misses, found.items[0].needs) == ((), None)
    assert "Needs: impl utest" in found.items[0].statement


def test_a_key_line_in_a_fence_below_a_scenario_is_text(files_repo):
    assert read(files_repo, requirement() + "```\nNeeds: impl\n```\n").near_misses == ()


def test_crlf_line_ends_read_like_newlines(files_repo):
    text = HEAD + keyed("Needs: impl")
    found = specs.read(files_repo({SPEC: text.replace("\n", "\r\n")}))
    assert found == read(files_repo, keyed("Needs: impl"))
    assert found.items[0].statement == "The system SHALL work."  # the statement is no part of an item's equality


def test_a_byte_order_mark_and_bytes_that_are_not_utf_8_move_no_line(files_repo):
    repo = files_repo({SPEC: ""})
    (repo / SPEC).write_bytes(b"\xef\xbb\xbf# Caf\xe9\n" + (HEAD + requirement()).split("\n", 1)[1].encode())
    assert [item.line for item in specs.read(repo).items] == [9, 15]


# What there is to read (C1).


def test_every_spec_md_below_the_specs_folder_is_read_at_any_depth_and_in_path_order(files_repo):
    one = requirement()
    found = specs.read(
        files_repo(
            {
                "openspec/specs/z/spec.md": HEAD
                + one.replace("shop-req-1~1", "shop-req-3~1").replace("scn-1~1", "scn-3~1"),
                "openspec/specs/billing/spec.md": HEAD + one,
                "openspec/specs/billing/refunds/spec.md": HEAD
                + one.replace("shop-req-1~1", "shop-req-2~1").replace("scn-1~1", "scn-2~1"),
                "openspec/specs/build/dist/spec.md": HEAD + one.replace("1~1", "4~1"),
            }
        )
    )
    assert [(item.path, str(item.id)) for item in found.items if item.id.kind == "req"] == [
        ("openspec/specs/billing/refunds/spec.md", "shop-req-2~1"),
        ("openspec/specs/billing/spec.md", "shop-req-1~1"),
        ("openspec/specs/build/dist/spec.md", "shop-req-4~1"),
        ("openspec/specs/z/spec.md", "shop-req-3~1"),
    ]


@pytest.mark.parametrize(
    "path",
    [
        "openspec/specs/spec.md",
        "openspec/specs/a/notes.md",
        "openspec/specs/.hidden/spec.md",
        "openspec/changes/x/specs/a/spec.md",
    ],
)
def test_a_file_that_is_no_spec_of_a_capability_adds_nothing(files_repo, path):
    found = specs.read(
        files_repo({SPEC: HEAD + requirement(), path: HEAD + requirement("shop-req-9~1", "shop-scn-9~1")})
    )
    assert [str(item.id) for item in found.items] == ["shop-req-1~1", "shop-scn-1~1"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_symlinked_spec_is_read_like_any_spec(files_repo):
    repo = files_repo(
        {SPEC: HEAD + requirement(), "outside/spec.md": HEAD + requirement("shop-req-9~1", "shop-scn-9~1")}
    )
    (repo / "openspec/specs/b").mkdir()
    (repo / "openspec/specs/b/spec.md").symlink_to(repo / "outside/spec.md")
    assert [str(item.id) for item in specs.read(repo).items] == [
        "shop-req-1~1",
        "shop-scn-1~1",
        "shop-req-9~1",
        "shop-scn-9~1",
    ]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_linked_folder_is_not_followed(files_repo):
    repo = files_repo(
        {SPEC: HEAD + requirement(), "outside/c/spec.md": HEAD + requirement("shop-req-9~1", "shop-scn-9~1")}
    )
    (repo / "openspec/specs/linked").symlink_to(repo / "outside", target_is_directory=True)
    assert [str(item.id) for item in specs.read(repo).items] == ["shop-req-1~1", "shop-scn-1~1"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_linked_specs_folder_is_read_like_a_folder(files_repo):
    repo = files_repo({"openspec/changes/add-x/proposal.md": "# Add x\n", "shared/a/spec.md": HEAD + requirement()})
    (repo / "openspec/specs").symlink_to(repo / "shared", target_is_directory=True)
    assert [(item.path, str(item.id)) for item in specs.read(repo).items] == [
        (SPEC, "shop-req-1~1"),
        (SPEC, "shop-scn-1~1"),
    ]


@pytest.fixture
def alarm():
    """Stop a test that waits: the alarm interrupts an open or a read that would block for ever."""

    def stop(*_):
        pytest.fail("the read waited for a pipe")

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(5)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


@pytest.mark.skipif(os.name == "nt", reason="pipes")
@pytest.mark.usefixtures("alarm")
@pytest.mark.parametrize("linked", [False, True])
def test_a_pipe_named_spec_md_holds_no_text_and_is_not_waited_for(files_repo, linked):
    repo = files_repo({SPEC: HEAD + requirement()})
    file = repo / "openspec/specs/b/spec.md"
    file.parent.mkdir()
    os.mkfifo(repo / "pipe" if linked else file)
    if linked:
        file.symlink_to(repo / "pipe")
    assert [str(item.id) for item in specs.read(repo).items] == ["shop-req-1~1", "shop-scn-1~1"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_broken_symlinked_spec_stops_the_read_like_an_unreadable_one(files_repo):
    repo = files_repo({SPEC: HEAD + requirement()})
    (repo / "openspec/specs/b").mkdir()
    (repo / "openspec/specs/b/spec.md").symlink_to(repo / "outside/missing.md")
    with pytest.raises(OSError, match=r"openspec/specs/b/spec\.md"):
        specs.read(repo)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_a_folder_that_cannot_be_read_stops_the_read(files_repo):
    repo = files_repo({SPEC: HEAD + requirement()})
    folder = repo / "openspec/specs/a"
    mode = folder.stat().st_mode
    folder.chmod(0o000)
    try:
        with pytest.raises(OSError, match="openspec/specs/a"):
            specs.read(repo)
    finally:
        folder.chmod(mode)


def test_a_folder_with_no_openspec_folder_cannot_be_read(files_repo):
    with pytest.raises(specs.SpecsError, match="no OpenSpec specs or changes"):
        specs.read(files_repo({"src/a.py": "x = 1\n"}))


@pytest.mark.parametrize(
    "files",
    [
        {"openspec/config.yaml": "schema: spec-driven\n"},
        {"openspec/changes/archive/2026-01-01-old/proposal.md": "# Old\n"},
        {"openspec/changes/.hidden/proposal.md": "# Hidden\n"},
        {"openspec/changes/README.md": "# Changes\n"},
        {"openspec/specs/spec.md": "# Not a capability\n"},
    ],
)
def test_an_openspec_folder_with_no_main_spec_and_no_open_change_cannot_be_read(files_repo, files):
    with pytest.raises(specs.SpecsError, match="no OpenSpec specs or changes"):
        specs.read(files_repo(files))


def test_one_open_change_is_enough_and_gives_no_item(files_repo):
    found = specs.read(files_repo({"openspec/changes/add-x/proposal.md": "# Add x\n"}))
    assert (found.items, found.blocks, found.problems, found.near_misses, found.project) == ((), (), (), (), None)


def test_a_main_spec_is_enough_without_a_change(files_repo):
    assert specs.read(files_repo({SPEC: HEAD + requirement()})).project == "shop"
