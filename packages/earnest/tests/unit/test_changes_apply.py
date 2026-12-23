"""The effective requirements that one valid open change leaves, and the conflicts with a rename."""

import pytest

from earnest import specs
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section


DELTA = delta("preview")
RENAME = rename_section("Count 1", "Accepted")
SAME = "The counter SHALL return 1."
REVISED = "The counter SHALL return 2."
ONE, TWO, THREE = (1, "Count 1", SAME), (2, "Count 2", SAME), (3, "Count 3", SAME)
ACCEPTED = (1, "Accepted", SAME)


def _requirements(*found):
    return [(f"shop-req-{number}", name, statement) for number, name, statement in found]


def _effective(root):
    found = specs.read(root, "preview")
    assert not found.invalid
    assert not found.problems
    requirements = [each for each in found.items if each.id.kind == "req"]
    assert [block.name for block in found.blocks] == [each.name for each in requirements]
    return [(str(each.id), each.name, each.statement) for each in requirements]


def _plain(block):
    return block.replace("### Requirement: ", "### ", 1)


# [utest->earnest-req-9]
# [utest->earnest-req-39]
@pytest.mark.parametrize(
    ("third", "change", "expected"),
    [
        pytest.param(
            _plain(item(3)),
            section("REMOVED", "### Requirement: Count 1"),
            [TWO, THREE],
            id="removal-beside-a-plain-heading",
        ),
        pytest.param(
            item(3),
            section("ADDED", item(2), item(4)),
            [ONE, TWO, THREE, (4, "Count 4", SAME)],
            id="addition-after-one-main-already-holds",
        ),
    ],
)
def test_the_named_change_alone_gives_the_effective_requirements(files_repo, third, change, expected):
    other = section("REMOVED", "### Requirement: Count 2") + section("ADDED", item(9))
    root = files_repo({MAIN: main(item(1), item(2), third), DELTA: change, delta("other"): other})
    assert _effective(root) == _requirements(*expected)


# [utest->earnest-req-39]
@pytest.mark.parametrize(
    ("second", "change", "expected"),
    [
        pytest.param(
            item(2),
            section("MODIFIED", item(1, "Accepted", title="Count 1 works", statement=REVISED)) + RENAME,
            [(1, "Accepted", REVISED), TWO, THREE],
            id="modify-under-the-new-heading",
        ),
        pytest.param(
            item(2),
            section("ADDED", item(4, "Count 1")) + RENAME,
            [ACCEPTED, TWO, THREE, (4, "Count 1", SAME)],
            id="add-under-the-old-heading",
        ),
        pytest.param(
            item(2), section("REMOVED", "### Requirement: Count 2") + RENAME, [ACCEPTED, THREE], id="remove-another"
        ),
        pytest.param(
            item(2), rename_section("Count 1", "COUNT 1"), [(1, "COUNT 1", SAME), TWO, THREE], id="rename-case-only"
        ),
        pytest.param(
            item(2),
            section("MODIFIED", item(2, statement=REVISED)),
            [ONE, (2, "Count 2", REVISED), THREE],
            id="modify-in-place",
        ),
        pytest.param(_plain(item(2)), RENAME, [ACCEPTED, TWO, THREE], id="rename-before-a-plain-heading"),
    ],
)
def test_renames_and_modifications_keep_positions_and_ids(files_repo, second, change, expected):
    root = files_repo({MAIN: main(item(1), second, item(3)), DELTA: change})
    assert _effective(root) == _requirements(*expected)


# [utest->earnest-req-40]
@pytest.mark.parametrize(
    ("edit", "explanation"),
    [
        pytest.param(section("REMOVED", "### Requirement: Count 1"), "source of a rename", id="remove-the-source"),
        pytest.param(section("MODIFIED", item(1, statement=REVISED)), "`Accepted`", id="modify-the-source"),
        pytest.param(
            section("ADDED", item(1, "Accepted", title="Count 1 works")), "rename destination", id="add-the-destination"
        ),
    ],
)
def test_an_edit_that_conflicts_with_a_rename_is_reported_as_that_conflict(files_repo, edit, explanation):
    found = specs.read(files_repo({MAIN: main(item(1)), DELTA: edit + RENAME}), "preview")
    assert found.invalid
    (problem,) = found.problems
    assert (problem.rule, problem.path, problem.line) == ("delta", DELTA, 3)
    assert explanation in problem.fix
