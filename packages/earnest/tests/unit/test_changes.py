"""What a selected change keeps, replaces and retires within one capability."""

from dataclasses import asdict, replace

import pytest

from earnest import specs, structural
from earnest.index import Id, Index, Link
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section
from tests.sarif import write


DELTA = delta("preview")
FIRST = "### Requirement: Count 1"
SECOND = "#### Scenario: Empty\n\n`shop-scn-8`\n\n- **WHEN** there are no orders\n- **THEN** the result is 0\n\n"


def _line(text, marker):
    lines = text.splitlines()
    return len(lines) - lines[::-1].index(marker)


def _preview(files_repo, change, *blocks):
    return specs.read(files_repo({MAIN: main(*blocks), DELTA: change}), "preview")


# [utest->earnest-req-39]
def test_edits_follow_openspec_order_keep_positions_and_take_whole_bodies_from_their_sources(files_repo):
    revised = item(3, "Accepted", title="Count 3 works", statement="The counter SHALL return 2.").replace(
        "result is 1", "result is 2"
    )
    # The first addition would collide with Count 2 before removal. The modification needs the rename.
    change = (
        section("ADDED", item(5, "COUNT 2"), item(4))
        + section("MODIFIED", revised)
        + section("REMOVED", "### Requirement: Count 2")
        + rename_section("Count 3", "Accepted")
    )
    baseline = main(item(1), item(2), item(3), item(6))
    root = files_repo({MAIN: baseline, DELTA: change})
    found = specs.read(root, "preview")
    assert not found.invalid
    assert not found.problems
    assert not found.near_misses
    expected = [
        (1, "Count 1", MAIN),
        (3, "Accepted", DELTA),
        (6, "Count 6", MAIN),
        (5, "COUNT 2", DELTA),
        (4, "Count 4", DELTA),
    ]
    assert [(b.id, b.name, b.path, b.line) for b in found.blocks] == [
        (Id("shop", "req", n), name, path, _line(baseline if path == MAIN else change, f"### Requirement: {name}"))
        for n, name, path in expected
    ]
    assert [(i.id, i.path) for i in found.items] == [
        (Id("shop", kind, n), path) for n, _, path in expected for kind in ("req", "scn")
    ]
    edited, scenario = found.items[2:4]
    assert (edited.name, edited.line, edited.statement) == (
        "Accepted",
        found.blocks[1].line,
        "The counter SHALL return 2.",
    )
    assert (scenario.name, scenario.line) == ("Count 3 works", _line(change, "#### Scenario: Count 3 works"))
    assert edited.scenario_ids == ("shop-scn-3",)
    assert edited.steps == (tuple(line for line in revised.splitlines() if line.startswith("- ")),)
    assert found.removed == {Id("shop", "req", 2), Id("shop", "scn", 2)}
    assert {i for i in found.affected if i.kind == "req"} == {Id("shop", "req", n) for n in (3, 5, 4)}
    for path, text in ((MAIN, baseline), (DELTA, change)):
        assert (root / path).read_text(encoding="utf-8") == text


def test_a_case_only_rename_keeps_the_body_and_leaves_resolver_inputs_untouched(files_repo):
    from earnest import changes  # noqa: PLC0415

    original = item(
        1, statement="Orders SHALL count.\nNeeds: itest\nOverride: shop-req-1 tested at 0123456789ab, reviewed"
    )
    parsed = specs.read(files_repo({MAIN: main(original, item(2))}))
    bundles = [
        changes.Bundle(parsed.blocks[i], parsed.items[2 * i : 2 * i + 2], raw)
        for i, raw in enumerate((original, item(2)))
    ]
    edits = [changes.Edit("rename", "Count 1", DELTA, 3, to="COUNT 1", to_line=4)]
    before = [asdict(v) for v in (*bundles, *edits)]
    result = changes.resolve(bundles, edits)
    assert [asdict(v) for v in (*bundles, *edits)] == before
    assert not result.problems
    assert not result.removed
    assert not result.affected
    renamed, sibling = result.bundles
    assert asdict(sibling) == before[1]
    assert renamed.block == replace(parsed.blocks[0], name="COUNT 1")
    assert asdict(renamed.items[0]) == asdict(replace(parsed.items[0], name="COUNT 1"))
    assert renamed.items[0].overrides
    assert renamed.items[0].needs == ("itest",)
    assert renamed.items[1:] == parsed.items[1:2]


@pytest.mark.parametrize("operation", ["ADDED", "MODIFIED"])
def test_identical_edits_keep_the_main_items_and_no_pending_eligibility(files_repo, operation):
    root = files_repo({MAIN: main(item(1), item(2)), DELTA: section(operation, item(1))})
    baseline = specs.read(root)
    found = specs.read(root, "preview")
    assert not found.invalid
    assert not found.problems
    assert not found.affected
    assert not found.removed
    assert found.blocks == baseline.blocks
    assert [asdict(i) for i in found.items] == [asdict(i) for i in baseline.items]


REMOVE = section("REMOVED", FIRST)
MODIFY = section("MODIFIED", item(1, statement="The counter SHALL return an integer."))
RENAME = rename_section("Count 1", "Accepted")


# [utest->earnest-req-40]
@pytest.mark.parametrize(
    ("change", "offender"),
    [
        (rename_section("Missing", "Count 2"), "- FROM: `### Requirement: Missing`"),
        (rename_section("COUNT 1", "Free"), "- FROM: `### Requirement: COUNT 1`"),
        (section("REMOVED", "### Requirement: Absent"), "### Requirement: Absent"),
        (section("REMOVED", "### Requirement: Count  1"), "### Requirement: Count  1"),
        (section("MODIFIED", item(1, "count 1")), "### Requirement: count 1"),
        (section("ADDED", item(3, "Count  2")), "### Requirement: Count  2"),
        (rename_section("Count 1", "COUNT 2"), "- TO: `### Requirement: COUNT 2`"),
        (rename_section("Count 1", "Count 2"), "- TO: `### Requirement: Count 2`"),
        (REMOVE + REMOVE, FIRST),
        (MODIFY + MODIFY, FIRST),
        (section("ADDED", item(3), item(3)), "### Requirement: Count 3"),
        (RENAME + rename_section("Count 1", "Other"), "- FROM: `### Requirement: Count 1`"),
        (RENAME + rename_section("Count 2", "Accepted"), "- TO: `### Requirement: Accepted`"),
        (RENAME + MODIFY, FIRST),
        (RENAME + REMOVE, FIRST),
        (REMOVE + MODIFY, FIRST),
        (REMOVE + section("ADDED", item(3, "Count 1")), FIRST),
    ],
)
def test_missing_targets_and_conflicting_edits_are_located_at_the_offending_directive(files_repo, change, offender):
    found = _preview(files_repo, change, item(1), item(2))
    assert found.invalid
    assert any(
        p.rule == "delta" and (p.path, p.line) == (DELTA, _line(change, offender)) and p.subject and p.fix
        for p in found.problems
    ), found.problems


@pytest.mark.parametrize(
    ("change", "directive"),
    [(REMOVE, FIRST), (MODIFY, FIRST), (RENAME, "- FROM: `### Requirement: Count 1`")],
    ids=["remove", "modify", "rename"],
)
def test_a_plain_main_heading_is_readable_but_cannot_be_an_edit_target(files_repo, change, directive):
    original = main(item(1).replace(FIRST, "### Count 1"), item(2))
    root = files_repo({MAIN: original, DELTA: change})
    baseline = specs.read(root)
    assert not baseline.problems
    assert [(b.name, b.id) for b in baseline.blocks] == [
        ("Count 1", Id("shop", "req", 1)),
        ("Count 2", Id("shop", "req", 2)),
    ]

    found = specs.read(root, "preview")
    assert found.invalid
    assert any(
        (p.rule, p.path, p.line, p.subject) == ("delta", DELTA, _line(change, directive), "Count 1") and p.fix
        for p in found.problems
    ), found.problems
    assert found.blocks == baseline.blocks
    assert [asdict(i) for i in found.items] == [asdict(i) for i in baseline.items]
    assert not found.removed
    assert not found.affected
    assert (root / MAIN).read_text(encoding="utf-8") == original


PLAIN_TWO = item(2).replace("### Requirement: Count 2", "### Count 2")


@pytest.mark.parametrize(
    ("change", "target", "sibling"),
    [
        (REMOVE, "Count 1", PLAIN_TWO),
        (MODIFY, "Count 1", PLAIN_TWO),
        (RENAME + MODIFY.replace(FIRST, "### Requirement: Accepted"), "Accepted", PLAIN_TWO),
        # Without a fourth-level heading the archive's scenario check cannot detect this lost suffix.
        (section("MODIFIED", item(1)), "Count 1", PLAIN_TWO.split("#### Scenario:")[0]),
        (section("ADDED", item(1)), "Count 1", PLAIN_TWO),
    ],
    ids=["remove", "modify", "rename-then-modify", "identical-prefix", "add-prefix"],
)
def test_an_edit_must_not_discard_the_following_plain_sibling(files_repo, change, target, sibling):
    original = main(item(1), sibling, item(3))
    root = files_repo({MAIN: original, DELTA: change})
    baseline = specs.read(root)
    found = specs.read(root, "preview")
    assert found.invalid
    line = _line(change, f"### Requirement: {target}")
    assert any(
        (p.rule, p.path, p.line, p.subject) == ("delta", DELTA, line, target) and "### Requirement: Count 2" in p.fix
        for p in found.problems
    ), found.problems
    assert [b.id for b in found.blocks] == [Id("shop", "req", n) for n in (1, 2, 3)]
    assert found.blocks[1:] == baseline.blocks[1:]
    assert found.items[0].statement == baseline.items[0].statement
    assert not found.removed
    assert not found.affected
    assert (root / MAIN).read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    ("change", "names"),
    [
        (RENAME, ["Accepted", "Count 2", "Count 3"]),
        (section("REMOVED", "### Requirement: Count 3"), ["Count 1", "Count 2"]),
        (section("MODIFIED", item(3)), ["Count 1", "Count 2", "Count 3"]),
        (section("ADDED", item(3)), ["Count 1", "Count 2", "Count 3"]),
        (section("ADDED", item(4)), ["Count 1", "Count 2", "Count 3", "Count 4"]),
    ],
    ids=["rename", "remove-other", "identical-other", "add-identical", "add-fresh"],
)
def test_a_plain_sibling_does_not_block_edits_that_preserve_it(files_repo, change, names):
    root = files_repo({MAIN: main(item(1), PLAIN_TWO, item(3)), DELTA: change})
    baseline = specs.read(root)
    found = specs.read(root, "preview")
    assert not found.invalid
    assert not found.problems
    assert [b.name for b in found.blocks] == names
    assert found.blocks[1] == baseline.blocks[1]
    assert [asdict(i) for i in found.items[2:4]] == [asdict(i) for i in baseline.items[2:4]]
    if change.startswith("## ADDED"):
        assert not found.removed
        assert found.blocks[:3] == baseline.blocks
        assert [asdict(i) for i in found.items[:6]] == [asdict(i) for i in baseline.items]
        added = [Id("shop", kind, 4) for kind in ("req", "scn")] if "Count 4" in names else []
        assert [(i.id, i.path) for i in found.items[6:]] == [(i, DELTA) for i in added]
        assert found.affected == set(added)
    else:
        assert not found.affected


def test_only_targeting_the_ambiguous_heading_invalidates_the_selection(files_repo):
    root = files_repo(
        {
            MAIN: main(item(1, title="First"), item(2, "Count 1", title="Second")),
            DELTA: REMOVE,
            delta("other"): section("ADDED", item(3)),
        }
    )
    found = specs.read(root, "preview")
    assert found.invalid
    assert any((p.rule, p.path, p.line, p.subject) == ("delta", DELTA, 3, "Count 1") for p in found.problems)
    untouched = specs.read(root, "other")
    assert not untouched.invalid
    assert [b.id for b in untouched.blocks] == [Id("shop", "req", n) for n in (1, 2, 3)]


@pytest.mark.parametrize(("kind", "heading"), [("req", FIRST), ("scn", "#### Scenario: Count 1 works")])
@pytest.mark.parametrize("replacement", ["", "`shop-{}-9`", "`other-{}-1`"])
def test_lost_ids_identify_the_exact_original_to_restore(files_repo, kind, heading, replacement):
    original = f"shop-{kind}-1"
    token = replacement.format(kind)
    change = MODIFY.replace(f"`{original}`", token)
    found = _preview(files_repo, change, item(1))
    assert found.invalid
    line = _line(change, token or heading)
    assert any((p.path, p.line) == (DELTA, line) and original in p.fix for p in found.problems), found.problems


@pytest.mark.parametrize(("kind", "heading"), [("req", FIRST), ("scn", "#### Scenario: Count 1 works")])
@pytest.mark.parametrize("replacement", ["", "`shop-{}-9`"], ids=["dropped", "replaced"])
def test_an_invalid_modification_cannot_retire_the_owner_or_make_its_tag_pending(tmp_path, kind, heading, replacement):
    from earnest import changes  # noqa: PLC0415

    original = f"shop-{kind}-1"
    token = replacement.format(kind)
    revised = item(1).replace(f"`{original}`", token)
    write(tmp_path, MAIN, main(item(1)))
    baseline = specs.read(tmp_path)
    old = changes.Bundle(baseline.blocks[0], baseline.items, item(1))

    # Parse the replacement in isolation, then supply its delta location to the resolver.
    write(tmp_path / "edit", MAIN, main(revised))
    parsed = specs.read(tmp_path / "edit")
    block = parsed.blocks[0]
    new = changes.Bundle(
        replace(block, path=DELTA, scenarios=tuple(replace(s, path=DELTA) for s in block.scenarios)),
        tuple(replace(i, path=DELTA) for i in parsed.items),
        revised,
        problems=tuple(replace(p, path=DELTA) for p in parsed.problems),
    )
    result = changes.resolve([old], [changes.Edit("modify", block.name, DELTA, block.line, new)])
    owner = old.items[0]
    index = Index(
        items=tuple(i for bundle in result.bundles for i in bundle.items),
        links=(Link("utest", owner.id, "tests/test_count.py", 1),),
        near_misses=(),
        problems=result.problems,
        scope="change:preview",
        affected=result.affected,
        removed=result.removed,
        unfinished=True,
        invalid=bool(result.problems),
    )
    findings = structural.check(index)
    line = _line(main(revised), token or heading)
    assert any(
        (f.rule, f.level, f.path, f.line) == ("earnest/delta", "error", DELTA, line) and original in f.message
        for f in findings
    ), findings
    assert not [f for f in findings if f.rule == "earnest/pending"]
    assert structural.resolved_covers(index) == {("utest", owner)}
    assert not result.removed
    assert not result.affected
    assert result.bundles == (old,)


def test_swapping_scenario_ids_loses_both_title_associations_even_when_the_id_set_is_unchanged(files_repo):
    change = section("MODIFIED", item(1).replace("scn-1", "scn-8") + SECOND.replace("scn-8", "scn-1"))
    found = _preview(files_repo, change, item(1) + SECOND)
    assert found.invalid
    for new, old in ((8, 1), (1, 8)):
        line = _line(change, f"`shop-scn-{new}`")
        assert any((p.path, p.line) == (DELTA, line) and f"shop-scn-{old}" in p.fix for p in found.problems)


@pytest.mark.parametrize("kind", ["req", "scn"])
def test_a_removal_does_not_free_an_id_for_a_different_requirement(files_repo, kind):
    retired = f"shop-{kind}-1"
    change = REMOVE + section("ADDED", item(3).replace(f"shop-{kind}-3", retired))
    found = _preview(files_repo, change, item(1), item(2))
    assert found.invalid
    assert any((p.path, p.line) == (DELTA, _line(change, f"`{retired}`")) for p in found.problems)


@pytest.mark.parametrize("retitle", [True, False])
def test_a_retitle_preserves_the_scenario_and_only_a_removal_retires_its_id(files_repo, retitle):
    first = item(1)
    revised = first.replace("Count 1 works", "One order") if retitle else first.split("#### Scenario:")[0]
    found = _preview(files_repo, section("MODIFIED", revised + SECOND), first + SECOND)
    assert not found.invalid
    assert not found.problems
    expected = [("shop-scn-1", "One order"), ("shop-scn-8", "Empty")] if retitle else [("shop-scn-8", "Empty")]
    requirement, *scenarios = found.items
    assert [(str(s.id), s.name) for s in scenarios] == expected
    assert requirement.scenario_ids == tuple(identifier for identifier, _ in expected)
    assert requirement.steps == tuple(s.steps for s in found.blocks[0].scenarios)
    assert [s[-1] for s in requirement.steps] == (["- **THEN** the result is 1"] if retitle else []) + [
        "- **THEN** the result is 0"
    ]
    assert found.removed == (set() if retitle else {Id("shop", "scn", 1)})
