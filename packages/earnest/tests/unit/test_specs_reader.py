"""What the spec reader takes from a project's OpenSpec files, seen in its result and in the findings that follow."""

import pytest

from earnest import adapters, specs, structural
from earnest.index import build_index
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section, tasks
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, code, requirement


CHANGE = "revise"
ORDERS = delta(CHANGE)
ARCHIVED = delta("archive/2026-01-01-old")
BILLING = "openspec/specs/billing/spec.md"
MOVE_UP = "move `{}` up to the first line under the heading"
WRITE = "write `{}` on the first line under the heading"
NO_STATEMENT = "write what the system does with the word SHALL or MUST"
NO_SCENARIO = "add a `#### Scenario:` with an ID line"
# YAML front matter whose block scalar holds a heading-like fence that never closes, and an ID on its last line.
FRONT = "---\nnote: |\n  ```\n  `shop-req-96`\n---\n"


def bare(kind, *blocks):
    """Return a delta section whose blocks follow one another with no blank line between them."""
    return f"## {kind} Requirements\n" + "".join(blocks)


def tight(n, name, *, statement="The system SHALL count.", step="- **THEN** one", scenario=True):
    """Return a requirement with no blank line in it or after it: the ID stands directly under the heading."""
    text = f"### Requirement: {name}\n`shop-req-{n}`\n{statement}\n"
    return text + (f"#### Scenario: {name} works\n`shop-scn-{n}`\n{step}\n" if scenario else "")


# A scenario heading and a requirement heading, each glued to its hashes, between two good requirements.
GLUED = section(
    "ADDED",
    item(1) + "####Scenario: Twice\n\n- **THEN** two\n",
    item(2).replace("### Requirement:", "###Requirement:"),
    item(3),
)


def places(found):
    return [(block.name, str(block.id), block.path, block.line) for block in found.blocks]


def problems(found):
    return [(p.rule, p.path, p.line, p.subject, p.name, p.fix) for p in found.problems]


def misses(found):
    return [(miss.path, miss.line, miss.text, miss.fix) for miss in found.near_misses]


def unmet(found):
    return [p for p in problems(found) if p[0] in ("no-statement", "no-scenario")]


def links(root, change=None):
    """Return the findings at the test tags, as their rule, level, line and subject."""
    index = build_index(specs.read(root, change), adapters.scan(root))
    return [(f.rule, f.level, f.line, f.subject) for f in structural.check(index) if f.path.startswith("tests/")]


def orphaned(*numbered):
    return [("earnest/orphaned", "error", line, f"shop-req-{n}") for line, n in numbered]


# Which files are read.


# [utest->earnest-req-8]
def test_the_files_in_subfolders_are_read_and_those_in_hidden_folders_are_left_out(tmp_path):
    write(tmp_path, "openspec/specs/billing/refunds/spec.md", HEAD + requirement())
    write(tmp_path, "openspec/specs/.draft/spec.md", HEAD + requirement("shop-req-90", "shop-scn-90"))
    write(tmp_path, "openspec/changes/.draft/specs/a/spec.md", section("ADDED", item(91)))
    write(tmp_path, "openspec/changes/later/.draft/spec.md", section("ADDED", item(92)))
    write(tmp_path, "openspec/changes/later/proposal.md", "`shop-req-93`\n")
    write(tmp_path, "openspec/changes/later/specs/a/notes.md", "`shop-req-94`\n")
    write(tmp_path, delta("later", "billing/refunds"), section("ADDED", item(7)))
    write(tmp_path, delta("archive/2026-01-01-old", "billing"), section("ADDED", item(5)))
    write(
        tmp_path, delta(CHANGE, "billing/fees"), section("ADDED", item(2)) + "## ADDED Requirements\n" + tight(3, "A")
    )
    write(tmp_path, delta(CHANGE, "billing/fees/late"), section("ADDED", "### Requirement: New\nIt SHALL.\n"))
    found = specs.read(tmp_path, CHANGE)
    assert [(i.path, str(i.id)) for i in found.items if i.id.kind == "req"] == [
        (delta(CHANGE, "billing/fees"), "shop-req-2"),
        (delta(CHANGE, "billing/fees"), "shop-req-3"),
        ("openspec/specs/billing/refunds/spec.md", "shop-req-1"),
    ]
    # Every spec.md below a change takes numbers, the archive's too, and no hidden folder or other file does.
    assert [p.fix for p in found.problems if p.rule == "no-id"] == [WRITE.format("shop-req-8")]


# [utest->earnest-req-8]
def test_the_specs_of_a_project_inside_the_folder_are_left_out(tmp_path):
    write(tmp_path, f"service/{SPEC}", HEAD + requirement())
    write(tmp_path, "service/openspec/changes/add/proposal.md", "# Add\n")
    with pytest.raises(specs.SpecsError, match="no OpenSpec specs or changes"):
        specs.read(tmp_path)


# [utest->earnest-req-8]
def test_a_change_is_read_from_its_subfolders_in_a_project_with_no_main_spec(tmp_path):
    write(tmp_path, delta(CHANGE, "billing/refunds"), section("ADDED", item(1)))
    write(tmp_path, delta("other", "billing"), section("ADDED", item(2)))
    assert [(i.path, str(i.id)) for i in specs.read(tmp_path, CHANGE).items] == [
        (delta(CHANGE, "billing/refunds"), "shop-req-1"),
        (delta(CHANGE, "billing/refunds"), "shop-scn-1"),
    ]
    assert specs.read(tmp_path).items == ()


# What is read from the main specs.

# [utest->earnest-req-9]
# Line 1 is the section heading, and the file has no title. Phase X starts on line 2, with closing hashes.
BILLED = """## Requirements
### requirement: Phase X ###
`shop-req-1`
The system SHALL bill.
###Requirement: glued to its hashes, so text
  ### Requirement: indented, so text
Needs: utest, itest
```text
Needs: impl
### Requirement: fenced
```
The system bills once.
##### Detail
in full
#### Scenario: Paid
`shop-scn-1`
- **WHEN** paid

- **THEN** booked
#### A plain heading
`config.yaml`
#### Scenario: Empty

### Requirement: Fees ###\u00a0
`shop-req-2`

The system MUST charge.

#### scenario: Charged

`shop-scn-2`

- **THEN** charged
``` a`b
### Requirement: After no fence
```
`shop-req-4`
```
~~~ a`b
### Requirement: in a fence
~~~
### Requirement: Annex X
## Notes
### Requirement: after the section
"""


@pytest.mark.parametrize("stored", ["plain", "bom-crlf-and-a-bad-byte"])
def test_main_specs_give_each_requirement_its_place_name_id_statement_and_scenarios(tmp_path, stored):
    text = BILLED.replace("- **WHEN** paid", "- **WHEN** paid \ufffd")
    data = text.encode()
    if stored != "plain":
        data = b"\xef\xbb\xbf" + data.replace(b"\n", b"\r\n").replace("\ufffd".encode(), b"\xff")
    write(tmp_path, BILLING, "")
    (tmp_path / BILLING).write_bytes(data)
    write(tmp_path, "openspec/specs/notes/spec.md", "# Notes\n\n## Purpose\n\nNo requirement.\n")
    found = specs.read(tmp_path)
    assert places(found) == [
        ("Phase X", "shop-req-1", BILLING, 2),
        ("Fees ###", "shop-req-2", BILLING, 24),  # only a space or a tab may follow closing hashes
        ("After no fence", "None", BILLING, 35),  # a backtick in the info string opens no fence
        ("Annex X", "None", BILLING, 42),
    ]
    assert [(s.kind, s.name, str(s.id), s.path, s.line, s.steps) for s in found.blocks[0].scenarios] == [
        ("scn", "Paid", "shop-scn-1", BILLING, 15, ("- **WHEN** paid \ufffd", "- **THEN** booked")),
        ("scn", "A plain heading", "None", BILLING, 20, ("`config.yaml`",)),
    ]
    assert [b.kind for b in found.blocks] == ["req"] * 4
    phase = found.items[0]
    assert (phase.name, phase.path, phase.line, phase.shall, phase.needs) == (
        "Phase X",
        BILLING,
        2,
        True,
        ("utest", "itest"),
    )
    assert phase.statement == (
        "The system SHALL bill.\n###Requirement: glued to its hashes, so text\n"
        "  ### Requirement: indented, so text\n```text\nNeeds: impl\n### Requirement: fenced\n```\n"
        "The system bills once.\n##### Detail\nin full"
    )
    assert phase.steps == (("- **WHEN** paid \ufffd", "- **THEN** booked"), ("`config.yaml`",))
    assert phase.scenario_ids == ("shop-scn-1", "")
    assert [(str(i.id), i.name, i.path, i.line) for i in found.items[1:]] == [
        ("shop-scn-1", "Paid", BILLING, 15),
        ("shop-req-2", "Fees ###", BILLING, 24),
        ("shop-scn-2", "Charged", BILLING, 29),
    ]
    assert (found.scope, found.project, found.invalid, found.near_misses) == ("main", "shop", False, ())
    assert [(p.line, p.subject) for p in found.problems if p.rule == "no-id"] == [
        (20, "A plain heading"),
        (35, "After no fence"),
        (42, "Annex X"),
    ]


# What one named change makes of the main specs.


# [utest->earnest-req-9]
def test_the_named_change_alone_is_applied_to_the_main_specs(tmp_path):
    write(tmp_path, MAIN, main(item(1), item(2), item(3)))
    revised = "The counter SHALL show two."
    text = (
        section("MODIFIED", item(2, statement=revised))
        + rename_section("Count 1", "Placed")
        + section("REMOVED", "### Requirement: Count 3")
        + section("ADDED", item(4))
    )
    write(tmp_path, ORDERS, FRONT + text)
    returns = delta(CHANGE, "returns")
    write(tmp_path, returns, FRONT.replace("  ```\n", "") + bare("ADDED", tight(5, "Returned")))
    write(tmp_path, delta("other"), section("ADDED", item(8)))
    write(tmp_path, ARCHIVED, section("REMOVED", "### Requirement: Count 2"))

    found = specs.read(tmp_path, CHANGE)
    line = FRONT.count("\n") + text.split("\n").index("### Requirement: Count 2") + 1
    assert places(found) == [
        ("Placed", "shop-req-1", MAIN, 9),
        ("Count 2", "shop-req-2", ORDERS, line),
        ("Count 4", "shop-req-4", ORDERS, FRONT.count("\n") + text.split("\n").index("### Requirement: Count 4") + 1),
        ("Returned", "shop-req-5", returns, 6),
    ]
    assert [i.statement for i in found.items if i.id.kind == "req"][1] == revised
    assert {str(i) for i in found.removed} == {"shop-req-3", "shop-scn-3"}
    assert (found.scope, found.project, found.invalid) == ("change:revise", "shop", False)
    assert (found.problems, found.near_misses) == ((), ())
    assert [b.name for b in specs.read(tmp_path).blocks] == ["Count 1", "Count 2", "Count 3"]


# [utest->earnest-req-9]
# [utest->earnest-req-13]
def test_a_modification_that_repeats_its_requirement_leaves_it_in_the_main_spec(tmp_path):
    first = tight(1, "First", scenario=False)
    second, third = tight(2, "Second"), tight(3, "Third")
    write(tmp_path, MAIN, HEAD + first + second + third + "## Notes\n\nSome notes.\n")
    write(tmp_path, ORDERS, bare("MODIFIED", third, first, second) + bare("ADDED", tight(4, "Fourth")))
    found = specs.read(tmp_path, CHANGE)
    assert places(found) == [
        ("First", "shop-req-1", MAIN, 9),
        ("Second", "shop-req-2", MAIN, 12),
        ("Third", "shop-req-3", MAIN, 18),
        ("Fourth", "shop-req-4", ORDERS, 18),
    ]
    assert [(p.rule, p.path, p.line) for p in found.problems] == [("no-scenario", MAIN, 9)]
    assert not found.invalid


# [utest->earnest-req-9]
def test_a_modification_of_only_the_last_line_of_a_requirement_is_applied(tmp_path):
    write(tmp_path, MAIN, HEAD + tight(1, "First") + tight(2, "Second"))
    write(tmp_path, ORDERS, bare("MODIFIED", tight(1, "First", step="- **THEN** two"), tight(2, "Second")))
    found = specs.read(tmp_path, CHANGE)
    assert places(found) == [("First", "shop-req-1", ORDERS, 2), ("Second", "shop-req-2", MAIN, 15)]
    assert found.blocks[0].scenarios[0].steps == ("- **THEN** two",)


# [utest->earnest-req-9]
def test_a_renamed_requirement_repeated_under_its_new_name_stays_in_the_main_spec(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(
        tmp_path,
        ORDERS,
        rename_section("Count 1", "Placed") + section("MODIFIED", item(1, "Placed", title="Count 1 works")),
    )
    found = specs.read(tmp_path, CHANGE)
    assert places(found) == [("Placed", "shop-req-1", MAIN, 9)]
    assert not found.invalid


# [utest->earnest-req-40]
def test_a_malformed_heading_in_a_change_is_not_taken_into_the_steps_above_it(tmp_path):
    write(tmp_path, ORDERS, GLUED)
    found = specs.read(tmp_path, CHANGE)
    assert [b.name for b in found.blocks] == ["Count 1", "Count 3"]
    assert [len(s.steps) for s in found.blocks[0].scenarios] == [3]
    assert [(p.rule, p.line) for p in found.problems] == [("delta", 17), ("delta", 21), ("delta", 27)]
    assert found.invalid


# [utest->earnest-req-9]
def test_a_change_with_no_main_spec_is_read_from_all_its_sections_under_its_own_project(tmp_path):
    text = (
        "---\nowner: orders\n---\n```md\n## REMOVED Requirements\n### Requirement: Absent\n```\n"
        "## Added Requirements ##\n" + item(1) + section("aDdEd", item(2))
    )
    write(tmp_path, ORDERS, text)
    write(tmp_path, delta("other"), section("ADDED", item(3), item(4), item(5)).replace("shop-", "desk-"))
    write(tmp_path, "openspec/config.yaml", "schema: spec-driven\n")
    found = specs.read(tmp_path, CHANGE)
    assert [(b.name, str(b.id)) for b in found.blocks] == [("Count 1", "shop-req-1"), ("Count 2", "shop-req-2")]
    assert (found.project, found.problems, found.near_misses, found.invalid) == ("shop", (), (), False)


# Which projects and selections there is nothing to read from.


# [utest->earnest-req-14]
@pytest.mark.parametrize(
    ("change", "path", "reason"),
    [
        ("absent", None, "cannot select change 'absent'"),
        ("../revise", None, "invalid change name"),
        ("revise", "openspec/changes/revise/proposal.md", "cannot select change 'revise'"),
        ("revise", delta(CHANGE).replace("/spec.md", "/notes.md"), "has no specs/<capability>/spec.md"),
    ],
    ids=["missing", "not-a-name", "proposal-only", "no-spec"],
)
def test_a_selection_of_no_open_change_with_specs_is_rejected_and_main_is_not_read_in_its_place(
    tmp_path, change, path, reason
):
    write(tmp_path, MAIN, main(item(1)))
    if path:
        write(tmp_path, path, "# Revise\n")
    with pytest.raises(specs.SpecsError, match=reason):
        specs.read(tmp_path, change)


# Statements and scenarios.


# [utest->earnest-req-13]
# In a main spec a heading glued to its hashes is text, and any fourth-level heading with text under it is a scenario.
WEAK_AND_WHOLE = (
    "## Requirements\n"
    + tight(1, "Tight")  # line 2
    + tight(2, "Weak", statement="The system counts.").replace("Weak works", "Weak SHALL work")  # line 8
    + tight(3, "Alone", scenario=False)  # line 14
    + "#### Scenario: Nothing under it\n\n"
    + tight(4, "Keyed", statement="The system counts.\nneeds: it MUST")  # line 19
    + "### Requirement: Unnumbered\nIt SHALL.\n#### Scenario: Unnumbered works\n- **THEN** one\n"  # line 26
    + "### Requirement: Closed ###\nIt SHALL.\n"  # line 30
    + "### requirement: Lower\n`shop-req-5`\nThe system SHALL count\nand report.\n"  # line 32
    + "### Requirement: Noted\n`shop-req-6`\nThe system counts.\n###Requirement: glued\nIt SHALL.\n"  # line 36
    + "#### A plain heading\ntext\n"
    + "### Requirement: Empty\n"  # line 43
    + tight(7, "Fenced word", statement="The system counts.\n```\nSHALL\n```")  # line 44
    + tight(8, "Tilde", statement="The system counts.\n~~~ x`y\nSHALL\n~~~")  # line 53
    + tight(9, "After no fence", statement="``` a`b\nThe system SHALL count.")  # line 62
    + "### Requirement: Loose\nIt counts.\n"  # line 69
    + "### Requirement: Open\n`shop-req-10`\nThe system counts.\n```\nSHALL\n"  # line 71
    + "#### Scenario: Hidden\n`shop-scn-10`\n- **THEN** one\n"
)


def test_each_main_requirement_needs_shall_or_must_and_a_scenario(tmp_path):
    write(tmp_path, SPEC, "")
    (tmp_path / SPEC).write_bytes(b"\xef\xbb\xbf" + WEAK_AND_WHOLE.encode().replace(b"\n", b"\r\n") + b"\xff")
    write(tmp_path, "openspec/specs/notes/spec.md", "# Notes\n\n## Purpose\n\nNo requirement.\n")
    write(tmp_path, "openspec/specs/.draft/spec.md", HEAD + tight(90, "Draft", statement="It does.", scenario=False))
    found = specs.read(tmp_path)
    assert unmet(found) == [
        ("no-statement", SPEC, 8, "shop-req-2", "Weak", NO_STATEMENT),
        ("no-scenario", SPEC, 14, "shop-req-3", "Alone", NO_SCENARIO),
        ("no-statement", SPEC, 19, "shop-req-4", "Keyed", NO_STATEMENT),
        ("no-scenario", SPEC, 30, "Closed", "", NO_SCENARIO),
        ("no-scenario", SPEC, 32, "shop-req-5", "Lower", NO_SCENARIO),
        ("no-statement", SPEC, 43, "Empty", "", NO_STATEMENT),
        ("no-scenario", SPEC, 43, "Empty", "", NO_SCENARIO),
        ("no-statement", SPEC, 44, "shop-req-7", "Fenced word", NO_STATEMENT),
        ("no-statement", SPEC, 53, "shop-req-8", "Tilde", NO_STATEMENT),
        ("no-statement", SPEC, 69, "Loose", "", NO_STATEMENT),
        ("no-scenario", SPEC, 69, "Loose", "", NO_SCENARIO),
        ("no-statement", SPEC, 71, "shop-req-10", "Open", NO_STATEMENT),
        ("no-scenario", SPEC, 71, "shop-req-10", "Open", NO_SCENARIO),
    ]
    assert [(p.line, p.subject) for p in found.problems if p.rule == "no-id" and p.line == 69] == [(69, "Loose")]
    requirements = [i for i in found.items if i.id.kind == "req"]
    assert [(str(i.id), i.path, i.line, i.shall) for i in requirements] == [
        ("shop-req-1", SPEC, 2, True),
        ("shop-req-2", SPEC, 8, False),
        ("shop-req-3", SPEC, 14, True),
        ("shop-req-4", SPEC, 19, False),
        ("shop-req-5", SPEC, 32, True),
        ("shop-req-6", SPEC, 36, True),
        ("shop-req-7", SPEC, 44, False),
        ("shop-req-8", SPEC, 53, False),
        ("shop-req-9", SPEC, 62, True),
        ("shop-req-10", SPEC, 71, False),
    ]
    assert requirements[4].statement == "The system SHALL count\nand report."
    assert [(p.path, p.line) for p in found.problems if p.rule == "open-fence"] == [(SPEC, 74)]
    assert found.invalid  # what the open fence hides is unknown


# [utest->earnest-req-13]
def test_each_requirement_that_the_named_change_adds_needs_shall_or_must_and_a_scenario(tmp_path):
    weak = "The system counts."
    text = (
        "## ADDED Requirements\n"
        + tight(1, "Tight")
        + tight(2, "Weak", statement=weak)  # line 12 of the file
        + "###Requirement: glued\nIt SHALL.\n"
        + tight(3, "Faint", statement=weak)  # line 20
        + "####Scenario: glued\nIt SHALL.\n"
        + tight(4, "Alone", scenario=False)  # line 28
        + "#### A plain heading\ntext\n"
    )
    write(tmp_path, ORDERS, FRONT + text)
    write(tmp_path, delta("other"), section("ADDED", item(9, statement=weak)))
    found = specs.read(tmp_path, CHANGE)
    assert unmet(found) == [
        ("no-statement", ORDERS, 13, "shop-req-2", "Weak", NO_STATEMENT),
        ("no-statement", ORDERS, 21, "shop-req-3", "Faint", NO_STATEMENT),
        ("no-scenario", ORDERS, 29, "shop-req-4", "Alone", NO_SCENARIO),
    ]
    assert found.invalid


# [utest->earnest-req-13]
def test_a_change_whose_requirements_are_whole_has_no_finding(tmp_path):
    write(tmp_path, ORDERS, FRONT + bare("ADDED", tight(1, "First")))
    found = specs.read(tmp_path, CHANGE)
    assert (found.problems, found.near_misses, found.invalid) == ((), (), False)


# [utest->earnest-req-13]
def test_a_modification_that_drops_shall_on_the_last_line_is_reported_where_it_is_written(tmp_path):
    write(tmp_path, MAIN, HEAD + tight(1, "First", scenario=False) + tight(2, "Second"))
    weak = tight(1, "First", statement="The system counts.", scenario=False)
    write(tmp_path, ORDERS, bare("MODIFIED", weak, tight(2, "Second")))
    found = specs.read(tmp_path, CHANGE)
    assert unmet(found) == [
        ("no-statement", ORDERS, 2, "shop-req-1", "First", NO_STATEMENT),
        ("no-scenario", ORDERS, 2, "shop-req-1", "First", NO_SCENARIO),
    ]


# IDs.


# [utest->earnest-req-10]
# [utest->earnest-req-15]
BROKEN_IDS = (
    "## Requirements\n"
    "### Requirement: Moved ###\nIt SHALL.\n`shop-req-2`\n#### Scenario: A\n`shop-scn-1`\ntext\n"  # line 2
    "### requirement: Late\nIt SHALL.\n###Requirement: glued\n  ### Requirement: indented\n"  # line 8
    "##### Detail\ntext\n#### A plain heading\ntext\n#### Scenario: B\n`shop-scn-2`\ntext\n"  # line 12
    "### Requirement: Wrong kind\n`shop-scn-3`\nIt SHALL.\n#### Scenario: C\n`shop-scn-4`\ntext\n"  # line 19
    "### Requirement: Weak\nIt does.\n#### Scenario: D\ntext\n"  # line 25
    "```text\n### Requirement: in a fence\n```\n~~~\n### Requirement: in another\n~~~\n"  # lines 29 to 34
    "### Requirement: Example\nIt SHALL.\n```\n`shop-req-50`\n```\n"  # line 35
    "### Requirement: Mistyped\n`shop-req-x`\nIt SHALL.\n"  # line 40
    "## Notes\n### Requirement: after the section\n"
)


def test_each_broken_id_is_reported_at_its_line_and_each_new_number_follows_the_highest(tmp_path):
    write(tmp_path, BILLING, "")
    (tmp_path / BILLING).write_bytes(b"\xef\xbb\xbf" + BROKEN_IDS.encode().replace(b"\n", b"\r\n") + b"\xff")
    write(tmp_path, "openspec/specs/notes/spec.md", "# Notes\n\n## Purpose\n\nNo requirement.\n")
    write(tmp_path, delta("other"), FRONT.replace("---\n", "--- \n", 1) + "## ADDED Requirements\n" + tight(7, "Other"))
    write(tmp_path, delta(".draft"), section("ADDED", item(90)))
    write(tmp_path, ARCHIVED, section("ADDED", item(1).replace("shop-scn-1", "shop-scn-8")))
    write(tmp_path, delta("archive/2026-01-02-empty"), "")
    found = specs.read(tmp_path)
    assert problems(found) == [
        ("no-id", BILLING, 2, "Moved", "", MOVE_UP.format("shop-req-2")),
        ("no-id", BILLING, 8, "Late", "", WRITE.format("shop-req-8")),
        ("no-id", BILLING, 14, "A plain heading", "", WRITE.format("shop-scn-9")),
        ("no-id", BILLING, 25, "Weak", "", WRITE.format("shop-req-9")),
        ("no-statement", BILLING, 25, "Weak", "", NO_STATEMENT),
        ("no-id", BILLING, 27, "D", "", WRITE.format("shop-scn-10")),
        ("no-id", BILLING, 35, "Example", "", WRITE.format("shop-req-10")),
        ("no-scenario", BILLING, 35, "Example", "", NO_SCENARIO),
        ("no-scenario", BILLING, 40, "Mistyped", "", NO_SCENARIO),
    ]
    assert misses(found) == [
        (BILLING, 20, "shop-scn-3", "a requirement's ID has `req`, and a scenario's has `scn`"),
        (
            BILLING,
            41,
            "shop-req-x",
            "rewrite it as `<project>-<req|scn>-<number>`, with a project of lower-case letters, digits and hyphens, and a number from 1",
        ),
    ]


# [utest->earnest-req-10]
# [utest->earnest-req-15]
def test_a_missing_id_in_the_named_change_takes_the_number_after_every_spec_file(tmp_path):
    write(tmp_path, MAIN, HEAD + tight(1, "First"))
    unnumbered = "### Requirement: New\nIt SHALL.\n#### Scenario: New works\n- **THEN** one\n"
    write(tmp_path, ORDERS, FRONT + bare("ADDED", unnumbered))
    write(tmp_path, delta("other"), FRONT.replace("---\n", "--- \n", 1) + section("ADDED", item(2)))
    write(tmp_path, "openspec/changes/other/proposal.md", "`shop-req-90`\n")
    found = specs.read(tmp_path, CHANGE)
    assert [(p.path, p.line, p.fix) for p in found.problems] == [
        (ORDERS, 7, WRITE.format("shop-req-3")),
        (ORDERS, 9, WRITE.format("shop-scn-3")),
    ]
    assert found.invalid


# [utest->earnest-req-10]
# [utest->earnest-req-15]
def test_the_first_number_of_each_kind_is_1_and_a_new_project_is_to_be_named(tmp_path):
    write(tmp_path, SPEC, "## Requirements\n### Requirement: Bare\n")
    found = specs.read(tmp_path)
    assert [p.fix for p in found.problems if p.rule == "no-id"] == [
        "choose a project name of lower-case letters, digits and hyphens, then " + WRITE.format("<project>-req-1")
    ]
    assert found.project is None


# [utest->earnest-req-10]
# [utest->earnest-req-15]
def test_a_lost_or_changed_id_and_a_rejected_addition_each_say_what_to_write(tmp_path):
    scenario = "#### Scenario: Count 4 works\n\n`shop-scn-4`"
    write(tmp_path, MAIN, main(tight(1, "First"), tight(2, "Second"), item(3), item(4)))
    write(
        tmp_path,
        ORDERS,
        bare(
            "MODIFIED",
            tight(5, "First").replace("shop-scn-5", "shop-scn-1"),  # lines 2 to 7: another ID under the heading
            tight(2, "Second").replace("`shop-scn-2`\n", ""),  # lines 8 to 12: the scenario's ID is gone
            item(4).replace(scenario, scenario.replace("`shop-scn-4`", "`shop-scn-9`")),  # line 13
        )
        + "## ADDED Requirements\n### Requirement: Count 3\nIt SHALL.\n",  # line 28
    )
    found = specs.read(tmp_path, CHANGE)
    restore = "restore the original ID `{}` on the first line under the heading"
    assert [(p.line, p.subject, p.fix) for p in found.problems if p.path == ORDERS and p.rule == "delta"] == [
        (3, "shop-req-1", restore.format("shop-req-1")),
        (11, "shop-scn-2", restore.format("shop-scn-2")),
        (21, "shop-scn-4", restore.format("shop-scn-4")),
        (28, "Count 3", "heading already exists, use MODIFIED or choose another name"),
    ]
    assert [(p.line, p.subject, p.fix) for p in found.problems if p.rule == "no-id"] == [
        (28, "Count 3", "resolve the conflicting edit before assigning a new ID")
    ]
    assert found.invalid


# [utest->earnest-req-10]
def test_while_main_has_no_id_the_named_change_says_which_project_name_is_wrong(tmp_path):
    text = section("ADDED", item(1), item(2), item(3))
    write(tmp_path, ORDERS, text)
    write(tmp_path, delta("other"), section("ADDED", *(item(n) for n in range(4, 9))).replace("shop-", "desk-"))
    assert not specs.read(tmp_path, CHANGE).invalid
    assert specs.read(tmp_path).project == "desk"  # by default the change is one of the open changes
    write(tmp_path, ORDERS, text.replace("shop-req-3", "zz-req-3"))
    found = specs.read(tmp_path, CHANGE)
    assert found.invalid
    (wrong,) = [f for f in structural.check(build_index(found, ())) if f.rule == "earnest/other-project"]
    line = text.split("\n").index("### Requirement: Count 3") + 1
    assert (wrong.level, wrong.path, wrong.line, wrong.subject) == ("error", ORDERS, line, "zz-req-3")
    assert "write `shop-req-3`" in wrong.message


# Every finding names its fix.


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("right", "wrong", "fix"),
    [
        ("The system SHALL work.", "The system works.", NO_STATEMENT),
        ("#### Scenario: Work works", "##### Scenario: Work works", NO_SCENARIO),
        ("`shop-req-1`\n\n", "", WRITE.format("shop-req-1")),
        ("Needs: utest, itest", "Needs: utest itest", "write the types separated by `, `, each one of"),
    ],
    ids=["no-statement", "no-scenario", "no-id", "needs"],
)
def test_making_the_named_change_removes_the_finding(tmp_path, right, wrong, fix):
    fixed = HEAD + requirement().replace("The system SHALL work.\n", "The system SHALL work.\n\nNeeds: utest, itest\n")
    write(tmp_path, SPEC, fixed.replace(right, wrong))
    found = specs.read(tmp_path)
    (named,) = [each.fix for each in (*found.problems, *found.near_misses)]
    assert fix in named
    write(tmp_path, SPEC, fixed)
    found = specs.read(tmp_path)
    assert (found.problems, found.near_misses) == ((), ())


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("line", "text", "fix"),
    [
        (
            "**Override**: shop-req-9 implemented at 3f9a1c07be42, why",
            "shop-req-9 implemented at 3f9a1c07be42, why",
            "name the item the override sits under, `shop-req-1`, or move it under `shop-req-9`",
        ),
        ("Override:  ", "Override:", "rewrite it as `<project>-<req|scn>-<number> implemented at <fingerprint>"),
        ("Needs: utest itest  ", "Needs: utest itest", "write the types separated by `, `"),
    ],
    ids=["bold-and-misnamed", "no-value", "needs"],
)
def test_a_broken_key_line_says_what_to_write_at_its_line(tmp_path, line, text, fix):
    write(tmp_path, SPEC, HEAD + requirement().replace("#### Scenario", f"{line}\n\n#### Scenario"))
    (miss,) = specs.read(tmp_path).near_misses
    assert (miss.path, miss.line, miss.text) == (SPEC, 15, text)
    assert fix in miss.fix


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("tail", "line", "fix"),
    [
        ("# Notes\n\nSome notes.\n", 23, "use a level-two heading so additions stay inside the Requirements section"),
        ("~~~md\nExample\n", 23, "close the code fence, or make it longer than a fence inside it"),
        (
            "# Notes\n\n### Requirement: Kept\n",
            23,
            "move `Kept` into Requirements before editing `Count 1` so it is checked before archive",
        ),
    ],
    ids=["heading", "open-fence", "hidden-requirement"],
)
def test_an_edit_that_archiving_would_hide_or_expose_says_how_to_keep_it_visible(tmp_path, tail, line, fix):
    write(tmp_path, MAIN, main(item(1)) + tail)
    edit = section("ADDED", item(2))
    if "Kept" in tail:  # replacing the last requirement drops the boundary that keeps `Kept` out of sight
        edit = section("MODIFIED", item(1, statement="The counter SHALL show one."))
    write(tmp_path, ORDERS, edit)
    found = specs.read(tmp_path, CHANGE)
    assert [(p.path, p.line) for p in found.problems] == [(MAIN, line)]
    assert fix in found.problems[0].fix


# [utest->earnest-req-15]
def test_a_malformed_heading_in_a_change_says_how_to_write_it(tmp_path):
    write(tmp_path, ORDERS, GLUED)
    scenario = "write `#### Scenario: <name>` with an ID and steps under a requirement"
    assert [(p.line, p.fix) for p in specs.read(tmp_path, CHANGE).problems] == [
        (17, scenario),
        (21, "write a requirement heading as `### Requirement: <name>`"),
        (27, scenario),
    ]


# [utest->earnest-req-15]
def test_a_fix_in_a_project_that_is_only_a_change_names_the_project_of_that_change(tmp_path):
    keyed = tight(1, "Mistyped", statement="It SHALL.\nOverride: shop-req-1 implemented at 3f9a1c07be42, why")
    unnumbered = "### Requirement: New\nIt SHALL.\n#### Scenario: New works\n`shop-scn-2`\n- **THEN** one\n"
    write(tmp_path, ORDERS, bare("ADDED", keyed.replace("`shop-req-1`", "`zz-req-1`"), unnumbered, tight(3, "Third")))
    write(tmp_path, delta("other"), section("ADDED", *(item(n) for n in range(4, 9))).replace("shop-", "desk-"))
    found = specs.read(tmp_path, CHANGE)
    assert [p.fix for p in found.problems] == [WRITE.format("shop-req-9")]
    assert [miss.fix for miss in found.near_misses] == [
        "the item it sits under, `zz-req-1`, has another project name: write `shop-req-1` there"
    ]


# [utest->earnest-req-15]
def test_a_mistyped_project_in_a_main_spec_is_to_be_written_as_the_name_of_the_project(tmp_path):
    keyed = tight(1, "Mistyped", statement="It SHALL.\nOverride: shop-req-1 implemented at 3f9a1c07be42, why")
    text = HEAD + keyed.replace("`shop-req-1`", "`zz-req-1`") + tight(2, "Second") + tight(3, "Third")
    write(tmp_path, SPEC, text)
    assert [miss.fix for miss in specs.read(tmp_path).near_misses] == [
        "the item it sits under, `zz-req-1`, has another project name: write `shop-req-1` there"
    ]


# Broken links between test tags and the specs as they are read.


# [utest->earnest-req-1]
def test_a_tag_is_broken_when_the_specs_that_are_read_do_not_define_its_requirement(tmp_path):
    text = (
        "## Requirements\n"
        + tight(1, "Tight")
        + "```\n### Requirement: fenced\n`shop-req-2`\n```\n"
        + tight(3, "Last")
        + "## Notes\n### Requirement: after\n`shop-req-4`\n"
    )
    write(tmp_path, SPEC, "")
    (tmp_path / SPEC).write_bytes(b"\xef\xbb\xbf" + text.encode().replace(b"\n", b"\r\n") + b"\xff\r\n")
    write(tmp_path, "openspec/specs/.draft/spec.md", HEAD + tight(5, "Hidden"))
    write(tmp_path, delta("other"), section("ADDED", item(6)))
    write(tmp_path, ARCHIVED, section("ADDED", item(7)))
    write(tmp_path, "tests/test_tags.py", code("utest", *(f"shop-req-{n}" for n in range(1, 8))))
    assert links(tmp_path) == orphaned((6, 2), (16, 4), (21, 5), (26, 6), (31, 7))


# [utest->earnest-req-1]
# [utest->earnest-req-15]
@pytest.mark.parametrize("finished", [False, True], ids=["unfinished", "finished"])
def test_a_tag_is_judged_against_the_specs_as_the_named_change_leaves_them(tmp_path, finished):
    write(tmp_path, MAIN, main(item(1), item(2), item(3)))
    text = (
        rename_section("Count 1", "Placed")
        + section("REMOVED", "### Requirement: Count 2")
        + section("MODIFIED", item(3, statement="The counter SHALL show three."))
        + section("ADDED", item(4))
    )
    write(tmp_path, ORDERS, FRONT + text)
    write(tmp_path, tasks(CHANGE), "- [x] Count\n" if finished else "- [ ] Count\n")
    write(tmp_path, "tests/test_tags.py", code("utest", *(f"shop-req-{n}" for n in range(1, 5))))
    removed = ("earnest/orphaned", "error") if finished else ("earnest/pending", "note")
    assert links(tmp_path, CHANGE) == [(*removed, 6, "shop-req-2")]
    findings = structural.check(build_index(specs.read(tmp_path, CHANGE), adapters.scan(tmp_path)))
    (message,) = [f.message for f in findings if f.path.startswith("tests/")]
    fix = "name a requirement that a spec defines" if finished else "remove the tag or link it to a current requirement"
    assert fix in message


# [utest->earnest-req-1]
def test_a_first_change_with_no_main_spec_defines_what_its_tags_name(tmp_path):
    write(tmp_path, ORDERS, FRONT + bare("ADDED", tight(1, "First")))
    write(tmp_path, delta("other"), section("ADDED", item(2), item(3)).replace("shop-", "desk-"))
    write(tmp_path, "tests/test_tags.py", code("utest", "shop-req-1", "shop-req-2"))
    assert links(tmp_path, CHANGE) == orphaned((6, 2))


# [utest->earnest-req-1]
# [utest->earnest-req-10]
# [utest->earnest-req-15]
def test_a_modified_requirement_keeps_its_number_and_tag_against_an_addition_read_before_it(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, ORDERS, section("MODIFIED", item(1, statement="The counter SHALL show one.")))
    billing = delta(CHANGE, "billing")
    write(tmp_path, billing, section("ADDED", item(2).replace("shop-req-2", "shop-req-1")))
    write(tmp_path, "tests/test_tags.py", code("utest", "shop-req-1"))
    index = build_index(specs.read(tmp_path, CHANGE), adapters.scan(tmp_path))
    assert index.defined["req", 1].path == ORDERS
    (duplicate,) = [f for f in structural.check(index) if f.rule == "earnest/duplicate"]
    assert (duplicate.path, duplicate.line) == (billing, 3)
    assert "give one of them another number" in duplicate.message
    assert links(tmp_path, CHANGE) == []


# [utest->earnest-req-1]
# Which requirements a main spec defines, by the shape of what stands around them.
SHAPES = (
    "## Requirements\n"
    + tight(1, "Wants itest", statement="It SHALL.\nNeeds: itest")
    + tight(2, "Wants both", statement="It SHALL.\nNeeds: utest, itest")
    + "### requirement: Lower ###\n`shop-req-3`\nIt SHALL.\n#### A plain heading\n`shop-scn-3`\ntext\nNeeds: itest\n"
    + "``` a`b\n"  # a backtick in the info string opens no fence
    + tight(4, "After no fence")
    + "~~~ a`b\n"
    + tight(5, "In a fence")
    + "~~~\n"
    + "  ### Requirement: indented\n`shop-req-6`\n"
    + "###Requirement: glued\n`shop-req-7`\n"
    + "### Requirement: Late\nIt SHALL.\n`shop-req-8`\n"
    + "### Requirement: Fenced ID\n```\n`shop-req-9`\n```\nIt SHALL.\n"
    + "## Notes\n### Requirement: after the section\n`shop-req-10`\n"
)


def test_a_tag_names_only_what_the_spec_reader_takes_as_a_requirement_or_scenario(tmp_path):
    write(tmp_path, SPEC, SHAPES)
    numbers = [f"shop-req-{n}" for n in range(1, 11)]
    write(tmp_path, "tests/test_tags.py", code("utest", *numbers, "shop-scn-3"))
    write(tmp_path, "tests/test_more.py", code("itest", "shop-req-2"))
    unwanted = ("earnest/unwanted", "error")
    assert links(tmp_path) == [
        (*unwanted, 1, "shop-req-1"),
        *orphaned((21, 5), (26, 6), (31, 7), (36, 8), (41, 9), (46, 10)),
        (*unwanted, 51, "shop-scn-3"),
    ]


# [utest->earnest-req-1]
def test_a_tag_is_judged_by_a_modification_that_changes_only_the_last_line(tmp_path):
    before = tight(1, "First", statement="It SHALL.\nNeeds: utest", scenario=False)
    write(tmp_path, MAIN, HEAD + before + tight(2, "Second"))
    write(tmp_path, ORDERS, bare("MODIFIED", before.replace("Needs: utest", "Needs: itest"), tight(2, "Second")))
    write(tmp_path, "tests/test_tags.py", code("utest", "shop-req-1"))
    assert links(tmp_path) == []
    assert [(rule, line) for rule, _, line, _ in links(tmp_path, CHANGE)] == [("earnest/unwanted", 1)]
