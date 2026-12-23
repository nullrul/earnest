"""Read one selected OpenSpec delta from a disposable project and retain its source locations."""

import pytest

from earnest import adapters, specs, structural
from earnest.index import build_index
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section, tasks
from tests.sarif import write
from tests.spec_text import block, code


CHANGE = "revise"
PATH = delta(CHANGE)
ARCHIVE = "archive/2026-01-01-old"


def _errors(found):
    assert found.invalid
    return {(p.path, p.line, p.subject) for p in found.problems if p.rule == "delta"}


# [utest->earnest-req-38]
def test_only_the_named_first_addition_sets_the_project_without_main_specs(tmp_path):
    write(tmp_path, PATH, section("ADDED", item(1)))
    for name in ("another", ARCHIVE):
        write(tmp_path, delta(name), section("ADDED", item(2), item(3)).replace("shop-", "foreign-"))
    preview = specs.read(tmp_path, CHANGE)
    assert (preview.scope, preview.project, preview.invalid) == ("change:revise", "shop", False)
    assert [(str(i.id), i.path, i.line) for i in preview.items] == [
        ("shop-req-1", PATH, 3),
        ("shop-scn-1", PATH, 9),
    ]
    assert not preview.problems
    assert specs.read(tmp_path).items == ()
    assert not (tmp_path / "openspec/specs").exists()


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        " revise",
        "revise ",
        ".hidden",
        "Revise",
        "absent",
        "archive",
        ARCHIVE,
        "./revise",
        "../changes/revise",
        "revise/",
        "a\\b",
        "a\tb",
    ],
)
def test_a_selection_requires_one_exact_visible_name_even_with_usable_main(tmp_path, name):
    write(tmp_path, MAIN, main(item(1)))
    for present in (CHANGE, ".hidden", ARCHIVE, "a\\b", "a\tb"):
        write(tmp_path, delta(present), section("ADDED", item(2)))
    with pytest.raises(specs.SpecsError):
        specs.read(tmp_path, name)
    assert [b.name for b in specs.read(tmp_path).blocks] == ["Count 1"]


@pytest.mark.parametrize("linked", ["", "specs", "specs/orders", "specs/orders/spec.md", "tasks.md"])
def test_a_link_to_another_proposal_cannot_supply_selected_inputs(tmp_path, linked):
    write(tmp_path, delta("other"), section("ADDED", item(1)))
    write(tmp_path, tasks("other"), "- [ ] Finish orders\n")
    changes = tmp_path / "openspec/changes"
    link = changes / CHANGE / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(changes / "other" / linked)
    if linked == "tasks.md":
        write(tmp_path, PATH, section("ADDED", item(2)))
    with pytest.raises((specs.SpecsError, OSError)):
        specs.read(tmp_path, CHANGE)


def test_a_proposal_with_no_capability_cannot_select_main_implicitly(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, "openspec/changes/revise/proposal.md", "# Orders\n")
    write(tmp_path, "openspec/changes/revise/specs/spec.md", section("ADDED", item(2)))
    with pytest.raises(specs.SpecsError, match=CHANGE):
        specs.read(tmp_path, CHANGE)


@pytest.mark.parametrize("directory", [False, True], ids=["file", "directory"])
def test_a_root_spec_file_is_not_a_capability_but_a_directory_can_be(tmp_path, directory):
    write(tmp_path, PATH, section("ADDED", item(1)))
    path = delta(CHANGE, "spec.md") if directory else "openspec/changes/revise/specs/spec.md"
    write(tmp_path, path, section("ADDED", item(2)))
    if directory:
        found = specs.read(tmp_path, CHANGE)
        assert not found.invalid
        assert {(b.path, b.name) for b in found.blocks} == {(PATH, "Count 1"), (path, "Count 2")}
    else:
        with pytest.raises(specs.SpecsError) as caught:
            specs.read(tmp_path, CHANGE)
        assert path in str(caught.value)


@pytest.mark.parametrize(
    "empty", ["", "## ADDED Requirements\n", main(item(3)), f"~~~md\n{section('ADDED', item(3))}~~~\n"]
)
def test_each_delta_file_needs_a_real_operation_even_beside_a_valid_addition(tmp_path, empty):
    write(tmp_path, PATH, section("ADDED", item(1)))
    write(tmp_path, delta(CHANGE, "extra"), empty)
    with pytest.raises(specs.SpecsError, match="extra"):
        specs.read(tmp_path, CHANGE)


@pytest.mark.parametrize(
    ("text", "unfinished"),
    [
        (None, False),
        ("- [x] Done\n- [X] Also done\n", False),
        ("Example: - [ ] Not a list item\n", False),
        ("````md\n```\n- [ ] Example\n````\n~~~\n- [ ] More\n~~~\n", False),
        ("- [x] Started\n  - [ ] Finish orders\n", True),
    ],
)
def test_only_an_unfenced_unchecked_task_in_the_selected_list_counts(tmp_path, text, unfinished):
    write(tmp_path, PATH, section("ADDED", item(1)))
    write(tmp_path, tasks("other"), "- [ ] Other task\n")
    if text is not None:
        write(tmp_path, tasks(CHANGE), text)
    assert specs.read(tmp_path, CHANGE).unfinished is unfinished
    assert not specs.read(tmp_path).unfinished


@pytest.mark.parametrize(
    ("text", "pending"),
    [
        ("<!--\n- [ ] Example\n-->\n", False),
        ("<!--\n- [ ] Example --> Notes\n", False),
        ("    - [ ] Sample only\n", False),
        ("- [x] Start orders\n    - [ ] Finish orders\n", True),
        ("<!--\n- [x] Example\n-->\n- [ ] Finish orders\n", True),
    ],
    ids=["comment", "partial-comment", "code", "nested", "after-comment"],
)
def test_only_real_task_items_make_a_gap_pending(tmp_path, text, pending):
    write(tmp_path, PATH, section("ADDED", item(1)))
    write(tmp_path, tasks(CHANGE), text)
    found = specs.read(tmp_path, CHANGE)
    assert found.unfinished is pending
    rule, level = ("earnest/pending", "note") if pending else ("earnest/gap", "error")
    assert sorted((gap.subject, gap.rule, gap.level, gap.line) for gap in structural.check(build_index(found, []))) == [
        ("shop-req-1", rule, level, 3),
        ("shop-scn-1", rule, level, 9),
    ]


def test_repeated_sections_ignore_front_matter_and_fences_without_moving_lines(tmp_path):
    text = (
        "---\nowner: orders\nstatus: proposed\n---\n"
        "```md\n## REMOVED Requirements\n### Requirement: Absent\n```\n"
        "## Added Requirements ##\n" + item(1).replace("Count 1\n", "  Count 1 ###\n") + section("aDdEd", item(2))
    )
    write(tmp_path, PATH, text)
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert not found.problems
    assert [(b.name, b.line, b.scenarios[0].line) for b in found.blocks] == [("Count 1", 10, 16), ("Count 2", 26, 32)]


@pytest.mark.parametrize("separator", [" ", "\t", "\u00a0"], ids=["space", "tab", "nbsp"])
def test_only_space_and_tab_introduce_closing_hashes_on_a_removal(tmp_path, separator):
    write(tmp_path, MAIN, main(item(1)))
    target = f"Count 1{separator}###"
    write(tmp_path, PATH, section("REMOVED", f"### Requirement: {target}"))
    found = specs.read(tmp_path, CHANGE)
    if separator == "\u00a0":
        assert (PATH, 3, target) in _errors(found)
        assert [b.name for b in found.blocks] == ["Count 1"]
    else:
        assert not found.invalid
        assert not found.blocks


@pytest.mark.parametrize(
    ("text", "embedded"),
    [
        ("# Notes\n\n" + section("ADDED", item(2), item(3)), False),
        (section("ADDED", item(2), "```md\n# Notes\n```", item(3)), False),
        (section("ADDED", item(2), "# Notes", item(3)), True),
    ],
    ids=["title", "fenced", "embedded"],
)
def test_a_top_level_heading_cannot_cut_off_later_additions(tmp_path, text, embedded):
    write(tmp_path, PATH, text)
    found = specs.read(tmp_path, CHANGE)
    if embedded:
        assert (PATH, 17) in {(path, line) for path, line, _ in _errors(found)}
    else:
        assert not found.invalid
        assert [str(b.id) for b in found.blocks] == ["shop-req-2", "shop-req-3"]


@pytest.mark.parametrize(
    ("tail", "hidden"),
    [
        ("# Notes\n\nSome notes.\n", True),
        ("~~~md\n# Notes\n~~~\n", False),
        ("## Notes\n\nSome notes.\n", False),
    ],
    ids=["heading", "closed-fence", "section"],
)
def test_a_fresh_addition_must_stay_visible_after_the_main_tail(tmp_path, tail, hidden):
    write(tmp_path, MAIN, main(item(1)) + tail)
    write(tmp_path, PATH, section("ADDED", item(2)))
    baseline = specs.read(tmp_path)
    assert not baseline.problems
    assert [b.name for b in baseline.blocks] == ["Count 1"]
    found = specs.read(tmp_path, CHANGE)
    if hidden:
        assert found.invalid
        assert any(
            (p.path, p.line) == (MAIN, 23) or ((p.path, p.line) == (PATH, 3) and MAIN in p.fix and "23" in p.fix)
            for p in found.problems
            if p.rule == "delta"
        )
    else:
        assert not found.invalid
        assert [(b.name, b.path) for b in found.blocks] == [("Count 1", MAIN), ("Count 2", PATH)]


def test_a_main_tail_allows_a_rename_and_an_addition_in_another_capability(tmp_path):
    write(tmp_path, MAIN, main(item(1)) + "# Notes\n\nSome notes.\n")
    write(tmp_path, PATH, rename_section("Count 1", "Placed"))
    other = delta(CHANGE, "returns")
    write(tmp_path, other, section("ADDED", item(2)))
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert [(b.name, b.path) for b in found.blocks] == [("Placed", MAIN), ("Count 2", other)]


def test_replacing_the_main_tail_before_adding_keeps_both_requirements_visible(tmp_path):
    write(tmp_path, MAIN, main(item(1)) + "# Notes\n\nSome notes.\n")
    revised = "The counter SHALL show the order count."
    write(tmp_path, PATH, section("MODIFIED", item(1, statement=revised)) + section("ADDED", item(2)))
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert [(b.name, b.path) for b in found.blocks] == [("Count 1", PATH), ("Count 2", PATH)]
    assert found.items[0].statement == revised


@pytest.mark.parametrize(
    ("edit", "fenced", "expected"),
    [
        (section("REMOVED", "### Requirement: Count 1"), False, None),
        (section("MODIFIED", item(1, statement="The counter SHALL show the order count.")), False, None),
        (rename_section("Count 1", "Placed"), False, ["Placed"]),
        (section("REMOVED", "### Requirement: Count 1"), True, []),
    ],
    ids=["removal", "replacement", "rename", "fenced-example"],
)
def test_an_edit_cannot_expose_an_unexamined_requirement_after_a_main_heading(tmp_path, edit, fenced, expected):
    tail = f"```md\n{item(2)}```\n" if fenced else item(2)
    write(tmp_path, MAIN, main(item(1)) + "# Notes\n\n" + tail)
    write(tmp_path, PATH, edit)
    assert [b.name for b in specs.read(tmp_path).blocks] == ["Count 1"]
    found = specs.read(tmp_path, CHANGE)
    if expected is None:
        assert (MAIN, 23) in {(path, line) for path, line, _ in _errors(found)}
    else:
        assert not found.invalid
        assert [b.name for b in found.blocks] == expected


@pytest.mark.parametrize(("number", "closing"), [(1, ""), (1, "```\n"), (2, "")], ids=["hidden", "closed", "last"])
def test_a_replacement_fence_cannot_hide_a_surviving_sibling(tmp_path, number, closing):
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, PATH, section("MODIFIED", item(number) + "```md\nExample\n" + closing))
    found = specs.read(tmp_path, CHANGE)
    if not closing:
        assert found.invalid
        assert [(p.rule, p.path, p.line) for p in found.problems] == [("open-fence", PATH, 17)]
    else:
        assert not found.invalid
        assert [b.name for b in found.blocks] == ["Count 1", "Count 2"]
        assert found.blocks[number - 1].path == PATH


def test_thematic_breaks_do_not_hide_a_removal(tmp_path):
    write(tmp_path, MAIN, main(item(1), item(2)))
    removal = "---\n## REMOVED Requirements\n### Requirement: Count 1\n---\n"
    write(tmp_path, PATH, removal + section("ADDED", item(3)))
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert [(b.name, b.path) for b in found.blocks] == [("Count 2", MAIN), ("Count 3", PATH)]
    assert {str(i) for i in found.removed} == {"shop-req-1", "shop-scn-1"}


@pytest.mark.parametrize(
    "comment",
    ["<!--\n### Requirement: Commented\n-->\n", "<!--\n### Requirement: Count 1 --> Notes\n\n"],
    ids=["whole-comment", "partial-comment"],
)
@pytest.mark.parametrize("authored", [False, True], ids=["examples-only", "orphan"])
def test_a_misspelled_operation_reports_only_authored_requirements(tmp_path, authored, comment):
    write(tmp_path, MAIN, main(item(1)))
    text = "## MODIFED Requirements\n\n```md\n### Requirement: Fenced\n```\n" + comment
    if authored:
        text += item(1, statement="The counter SHALL show the order count.")
    write(tmp_path, PATH, text + section("ADDED", item(2)))
    found = specs.read(tmp_path, CHANGE)
    if authored:
        assert {(path, line) for path, line, _ in _errors(found)} == {(PATH, 9)}
    else:
        assert not found.invalid
        assert not found.problems
        assert [b.name for b in found.blocks] == ["Count 1", "Count 2"]


def test_recognized_operations_in_html_comments_apply_but_fenced_directives_do_not(tmp_path):
    write(tmp_path, MAIN, main(*(item(n) for n in range(1, 5))))
    revised = "The counter SHALL show the order count."
    text = (
        section(
            "REMOVED",
            "<!--\n### Requirement: Count 1\n- `### Requirement: Count 2`\n-->",
            "```md\n### Requirement: Count 4\n```",
        )
        + "<!--\n"
        + rename_section("Count 3", "Placed")
        + "-->\n"
        + section("MODIFIED", f"<!--\n{item(4, statement=revised)}-->")
        + section("ADDED", f"<!--\n{item(5)}-->", item(6))
    )
    write(tmp_path, PATH, text)
    found = specs.read(tmp_path, CHANGE)
    # The edits apply as archive applies them, but a reader sees no statement of the two requirements in comments.
    assert [(p.rule, p.subject) for p in found.problems] == [
        ("no-statement", "shop-req-4"),
        ("no-statement", "shop-req-5"),
    ]
    requirements = [i for i in found.items if i.id.kind == "req"]
    assert [(i.id.number, i.name) for i in requirements] == [
        (3, "Placed"),
        (4, "Count 4"),
        (5, "Count 5"),
        (6, "Count 6"),
    ]
    assert (requirements[1].path, requirements[1].statement) == (PATH, "")  # so no judge reads its text


def test_pair_directives_and_remove_by_heading_or_bullet_only_in_the_named_nested_capability(tmp_path):
    east = "openspec/specs/east/orders/spec.md"
    west = "openspec/specs/west/orders/spec.md"
    write(tmp_path, east, main(*(item(n) for n in range(1, 7))))
    write(tmp_path, west, main(item(7, "Count 1")))
    text = (
        section("RENAMED", "FROM: ### Requirement: Count 1\nTO: ### Requirement: First")
        + section("Renamed", "* FROM: `### Requirement: Count 2`\n+ TO: `### Requirement: Second`")
        + section(
            "REMOVED",
            "### Requirement: Count 3 ###",
            "- `### Requirement: Count 4`",
            "+ ### Requirement: Count 5",
            "* `### Requirement: Count 6`",
        )
    )
    write(tmp_path, delta(CHANGE, "east/orders"), text)
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert not found.problems
    assert [(b.name, str(b.id), b.path) for b in found.blocks] == [
        ("First", "shop-req-1", east),
        ("Second", "shop-req-2", east),
        ("Count 1", "shop-req-7", west),
    ]
    assert [b.name for b in specs.read(tmp_path).blocks] == [*(f"Count {n}" for n in range(1, 7)), "Count 1"]


# [utest->earnest-req-40]
def test_rename_directives_in_separate_sections_are_both_unpaired(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(
        tmp_path,
        PATH,
        section("RENAMED", "FROM: ### Requirement: Count 1") + section("Renamed", "TO: ### Requirement: First"),
    )
    assert _errors(specs.read(tmp_path, CHANGE)) == {(PATH, 3, "Count 1"), (PATH, 7, "First")}


@pytest.mark.parametrize("heading", ["#### Scenario Count 1 works", "##### Scenario: Count 1 works", "#### Scenario:"])
def test_a_malformed_scenario_is_located_even_in_an_unfinished_edit(tmp_path, heading):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, tasks(CHANGE), "- [ ] Fix orders\n")
    write(tmp_path, PATH, section("MODIFIED", item(1).replace("#### Scenario: Count 1 works", heading)))
    found = specs.read(tmp_path, CHANGE)
    assert found.unfinished
    assert (PATH, 9) in {(path, line) for path, line, _ in _errors(found)}


@pytest.mark.parametrize("fenced", [False, True], ids=["visible", "fenced"])
@pytest.mark.parametrize(
    "extra",
    [
        (
            "####Scenario: Second order\n\n`shop-scn-2`\n\n"
            "- **GIVEN** two orders\n- **WHEN** counted\n- **THEN** the result is 2\n"
        ),
        "#### Scenario: Second order\n\n`shop-scn-2`\n",
        (
            "## Scenario: Second order\n\n`shop-scn-2`\n\n"
            "- **GIVEN** two orders\n- **WHEN** counted\n- **THEN** the result is 2\n"
        ),
        (
            "#### Scenario: Second order\n\n`shop-scn-2`\n\n~~~gherkin\n"
            "- **GIVEN** two orders\n- **WHEN** counted\n- **THEN** the result is 2\n~~~\n"
        ),
    ],
    ids=["missing-space", "id-only", "level-two", "example-only"],
)
def test_a_valid_scenario_cannot_mask_a_malformed_sibling(tmp_path, extra, fenced):
    write(tmp_path, MAIN, main(item(1)))
    suffix = f"```md\n{extra}```\n" if fenced else extra
    write(tmp_path, PATH, section("MODIFIED", item(1) + suffix))
    found = specs.read(tmp_path, CHANGE)
    if fenced:
        assert not found.invalid
        assert not found.problems
        assert not found.near_misses
        assert found.items[0].scenario_ids == ("shop-scn-1",)
    else:
        assert (PATH, 17) in {(path, line) for path, line, _ in _errors(found)}


def test_a_valid_addition_cannot_hide_a_malformed_requirement_heading(tmp_path):
    malformed = item(2).replace("### Requirement:", "###Requirement:")
    write(tmp_path, PATH, section("ADDED", item(1), malformed))
    assert (PATH, 17) in {(path, line) for path, line, _ in _errors(specs.read(tmp_path, CHANGE))}


def test_wrong_project_additions_cannot_outvote_the_main_project(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, PATH, section("ADDED", item(2), item(3)).replace("shop-", "foreign-"))
    found = specs.read(tmp_path, CHANGE)
    assert found.project == "shop"
    assert found.invalid
    findings = structural.check(build_index(found, []))
    assert (PATH, 3, "foreign-req-2") in {
        (f.path, f.line, f.subject) for f in findings if f.rule == "earnest/other-project"
    }


def test_an_unrelated_main_id_problem_stays_visible_without_invalidating_the_edit(tmp_path):
    write(tmp_path, MAIN, main(block("Existing", None, "shop-scn-9")))
    write(tmp_path, delta(CHANGE, "returns"), section("ADDED", item(1)))
    preview = specs.read(tmp_path, CHANGE)
    assert not preview.invalid
    assert [(p.path, p.line, p.rule) for p in preview.problems] == [(MAIN, 9, "no-id")]
    assert preview.problems == specs.read(tmp_path).problems


@pytest.mark.parametrize("heading", ["Count 1", "Placed"], ids=["direct", "renamed"])
def test_repairing_a_missing_requirement_id_keeps_its_scenario(tmp_path, heading):
    write(tmp_path, MAIN, main(item(1).replace("`shop-req-1`", "")))
    rename = (
        ""
        if heading == "Count 1"
        else section("RENAMED", "FROM: ### Requirement: Count 1\nTO: ### Requirement: Placed")
    )
    write(tmp_path, PATH, rename + section("MODIFIED", item(1, heading, title="Count 1 works")))
    found = specs.read(tmp_path, CHANGE)
    assert not found.invalid
    assert not found.problems
    assert not found.removed
    owner, scenario = found.items
    assert (owner.name, str(owner.id), owner.scenario_ids) == (heading, "shop-req-1", ("shop-scn-1",))
    assert str(scenario.id) == "shop-scn-1"


@pytest.mark.parametrize("operation", ["MODIFIED", "REMOVED"])
def test_restored_or_removed_ids_do_not_consume_a_fresh_number(tmp_path, operation):
    if operation == "MODIFIED":
        write(tmp_path, MAIN, main(item(1)))
        edit = section(operation, item(1).replace("`shop-req-1`", ""))
    else:
        write(tmp_path, MAIN, main(item(1), block("Retired", None, "shop-scn-3")))
        edit = section(operation, "### Requirement: Retired")
    write(tmp_path, PATH, edit + section("ADDED", block("Count 2", None, "shop-scn-2")))
    found = specs.read(tmp_path, CHANGE)
    if operation == "MODIFIED":
        assert any(p.path == PATH and p.line == 3 and "shop-req-1" in p.fix for p in found.problems)
    (fresh,) = [p for p in found.problems if p.rule == "no-id"]
    assert (fresh.path, fresh.line, fresh.subject) == (PATH, edit.count("\n") + 3, "Count 2")
    assert "`shop-req-2`" in fresh.fix


@pytest.mark.parametrize(("capability", "first", "order"), [("billing", 2, 4), ("returns", 3, 2)])
def test_fresh_numbers_follow_effective_capability_and_block_order(tmp_path, capability, first, order):
    write(tmp_path, MAIN, main(block("Order", None, "shop-scn-1")))
    path = delta(CHANGE, capability)
    misplaced = block("Fee", None, "shop-scn-2", keys=("`shop-req-1`",))
    write(
        tmp_path, path, section("ADDED", misplaced, block("Tax", None, "shop-scn-3"), block("Bill", None, "shop-scn-4"))
    )
    found = specs.read(tmp_path, CHANGE)
    fixes = {(p.path, p.subject): p.fix.split("`")[1] for p in found.problems if p.rule == "no-id"}
    assert fixes == {
        (path, "Fee"): "shop-req-1",
        (path, "Tax"): f"shop-req-{first}",
        (path, "Bill"): f"shop-req-{first + 1}",
        (MAIN, "Order"): f"shop-req-{order}",
    }
    assert {str(i.id) for i in found.items} == {f"shop-scn-{n}" for n in range(1, 5)}


@pytest.mark.parametrize("highest", [MAIN, delta("other"), delta(ARCHIVE)])
def test_missing_ids_count_each_kind_across_main_proposals_and_archive(tmp_path, highest):
    for n, path in enumerate((MAIN, delta("other"), delta(ARCHIVE)), 1):
        numbered = block("Prior", f"shop-req-{9 if path == highest else n}", f"shop-scn-{19 if path == highest else n}")
        write(tmp_path, path, main(numbered) if path == MAIN else section("ADDED", numbered))
    write(tmp_path, PATH, section("ADDED", block("First", None, None), block("Next", None, None)))
    found = specs.read(tmp_path, CHANGE)
    assert [(p.path, p.line, p.fix.split("`")[1]) for p in found.problems if p.rule == "no-id"] == [
        (PATH, 3, "shop-req-10"),
        (PATH, 7, "shop-scn-20"),
        (PATH, 12, "shop-req-11"),
        (PATH, 16, "shop-scn-21"),
    ]


@pytest.mark.parametrize("kind", ["req", "scn"])
def test_new_capabilities_cannot_share_a_requirement_or_scenario_number(tmp_path, kind):
    write(tmp_path, delta(CHANGE, "east/orders"), section("ADDED", item(1)))
    west = delta(CHANGE, "west/orders")
    write(tmp_path, west, section("ADDED", item(2)))
    assert not specs.read(tmp_path, CHANGE).invalid
    write(tmp_path, west, section("ADDED", item(2).replace(f"shop-{kind}-2", f"shop-{kind}-1")))
    found = specs.read(tmp_path, CHANGE)
    assert found.invalid
    findings = structural.check(build_index(found, []))
    heading = 3 if kind == "req" else 9
    assert any(
        f.path == west
        and f.line in (heading, heading + 2)
        and f.rule in ("earnest/duplicate", "earnest/delta")
        and f"shop-{kind}-1" in f.message
        for f in findings
    )


@pytest.mark.parametrize("capability", ["billing", "returns"])
@pytest.mark.parametrize(("kind", "heading"), [("req", 3), ("scn", 9)])
def test_a_duplicate_belongs_to_the_addition_on_either_side_of_orders(tmp_path, capability, kind, heading):
    original = main(item(1))
    write(tmp_path, MAIN, original)
    baseline = specs.read(tmp_path)
    path = delta(CHANGE, capability)
    duplicate = f"shop-{kind}-1"
    write(tmp_path, path, section("ADDED", item(2).replace(f"shop-{kind}-2", duplicate)))

    found = specs.read(tmp_path, CHANGE)
    assert found.invalid
    index = build_index(found, [])
    for owner in baseline.items:
        assert index.defined[owner.id.key] == owner
    conflicts = [f for f in structural.check(index) if f.rule in ("earnest/duplicate", "earnest/delta")]
    assert {f.path for f in conflicts} == {path}
    assert any(f.level == "error" and f.line in (heading, heading + 2) and duplicate in f.message for f in conflicts)
    assert (tmp_path / MAIN).read_text(encoding="utf-8") == original
    assert specs.read(tmp_path) == baseline


@pytest.mark.parametrize("capability", ["billing", "returns"])
@pytest.mark.parametrize(("kind", "heading"), [("req", 3), ("scn", 9)])
def test_a_conflicting_addition_cannot_take_a_modified_owners_id_or_tag(tmp_path, capability, kind, heading):
    write(tmp_path, MAIN, main(item(1)))
    revised = "The counter SHALL show the order count."
    write(tmp_path, PATH, section("MODIFIED", item(1, statement=revised)))
    extra = delta(CHANGE, capability)
    duplicate = f"shop-{kind}-1"
    write(tmp_path, extra, section("ADDED", item(2).replace(f"shop-{kind}-2", duplicate)))
    write(tmp_path, "tests/test_orders.py", code("utest", "shop-req-1"))

    found = specs.read(tmp_path, CHANGE)
    assert found.invalid
    index = build_index(found, adapters.scan(tmp_path))
    conflicts = [f for f in structural.check(index) if f.rule in ("earnest/duplicate", "earnest/delta")]
    assert {f.path for f in conflicts} == {extra}
    assert any(f.level == "error" and f.line in (heading, heading + 2) and duplicate in f.message for f in conflicts)
    owner = index.defined["req", 1]
    scenario = index.defined["scn", 1]
    assert (owner.path, owner.line, owner.statement, owner.scenario_ids) == (PATH, 3, revised, ("shop-scn-1",))
    assert (scenario.path, scenario.line) == (PATH, 9)
    (link,) = index.links
    assert (link.path, link.line, link.target) == ("tests/test_orders.py", 1, owner.id)
    assert index.resolutions[link.target].item == owner


@pytest.mark.parametrize(("kind", "line"), [("req", 5), ("scn", 11)])
def test_removing_a_requirement_does_not_free_either_id_for_another_capability(tmp_path, kind, line):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, PATH, section("REMOVED", "### Requirement: Count 1"))
    other = delta(CHANGE, "returns")
    replacement = item(2).replace(f"shop-{kind}-2", f"shop-{kind}-1")
    write(tmp_path, other, section("ADDED", replacement))
    assert (other, line) in {(path, number) for path, number, _ in _errors(specs.read(tmp_path, CHANGE))}


@pytest.mark.parametrize(
    ("titles", "owner", "duplicate"),
    [(("New", "Original"), "Original", 9), (("Original", "New"), "Original", 17), (("Retitled",), "Retitled", None)],
    ids=["prepended", "appended", "retitled"],
)
def test_a_new_sibling_cannot_take_a_retained_scenarios_id_or_tag(tmp_path, titles, owner, duplicate):
    original = item(1, title="Original")
    write(tmp_path, MAIN, main(original))
    body, steps = original.split("#### Scenario: Original")
    edited = body + "".join(f"#### Scenario: {title}{steps}" for title in titles)
    write(tmp_path, PATH, section("MODIFIED", edited))
    # Exercise tag resolution only. A unit tag on a scenario does not cover its parent.
    write(tmp_path, "tests/test_orders.py", code("utest", "shop-scn-1"))
    found = specs.read(tmp_path, CHANGE)
    assert found.invalid is (duplicate is not None)
    index = build_index(found, adapters.scan(tmp_path))
    (link,) = index.links
    scenario = index.defined["scn", 1]
    assert scenario.name == owner
    assert index.resolutions[link.target].item == scenario
    conflicts = [(f.path, f.line, f.subject) for f in structural.check(index) if f.rule == "earnest/duplicate"]
    assert conflicts == ([(PATH, duplicate, "shop-scn-1")] if duplicate else [])


def test_a_scenario_cannot_move_to_another_surviving_parent(tmp_path):
    moved = "#### Scenario: Extra order\n\n`shop-scn-3`\n\n- **THEN** the result is 2\n"
    write(tmp_path, MAIN, main(item(1) + moved + "\n", item(2)))
    text = section("MODIFIED", item(1), item(2) + moved)
    write(tmp_path, PATH, text)
    line = text.splitlines().index("`shop-scn-3`") + 1
    assert (PATH, line) in {(path, number) for path, number, _ in _errors(specs.read(tmp_path, CHANGE))}
