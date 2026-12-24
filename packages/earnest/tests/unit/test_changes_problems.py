"""The exact error, line and name that a selected change gets for each edit that cannot be applied."""

import pytest

from earnest import specs
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section
from tests.sarif import located, results, run_earnest


DELTA = delta("preview")
REVISED = "The counter SHALL return 2."
REMOVE = section("REMOVED", "### Requirement: Count 1")
RENAME = rename_section("Count 1", "Accepted")


def _preview(files_repo, change, *blocks):
    return specs.read(files_repo({MAIN: main(*blocks), DELTA: change}), "preview")


def _problems(found):
    return [(p.rule, p.path, p.line, p.subject, p.fix) for p in found.problems]


def _at(*problems):
    return [("delta", DELTA, line, subject, fix) for line, subject, fix in problems]


# [utest->earnest-req-40]
# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("change", "line", "subject", "fix"),
    [
        pytest.param(
            RENAME + rename_section("Count 1", "Other"),
            8,
            "Count 1",
            "duplicate FROM heading, keep one rename for this requirement",
            id="one-source-twice",
        ),
        pytest.param(
            RENAME + rename_section("Count 2", "Accepted"),
            9,
            "Accepted",
            "duplicate TO heading, choose a distinct name",
            id="one-destination-twice",
        ),
        pytest.param(
            section("MODIFIED", item(1, statement=REVISED)) * 2,
            19,
            "Count 1",
            "duplicate or conflicting edit, use one removal, modification or addition",
            id="one-modification-twice",
        ),
        pytest.param(
            REMOVE + RENAME,
            3,
            "Count 1",
            "the source of a rename cannot also be removed, choose one operation",
            id="remove-the-source",
        ),
        pytest.param(
            section("ADDED", item(3, "Accepted")) + RENAME,
            3,
            "Accepted",
            "this name is a rename destination, choose another heading for the addition",
            id="add-the-destination",
        ),
        pytest.param(
            "## RENAMED Requirements\n\n- FROM: `### Requirement: Count 1`\n- TO: ### Requirement: \n",
            3,
            "Count 1",
            "pair FROM with a TO heading in the same section",
            id="destination-without-a-name",
        ),
    ],
)
def test_a_conflicting_or_unpaired_edit_names_its_directive_and_its_repair(files_repo, change, line, subject, fix):
    found = _preview(files_repo, change, item(1), item(2))
    assert found.invalid
    assert _problems(found) == _at((line, subject, fix))


@pytest.mark.parametrize(
    ("change", "line", "subject", "fix"),
    [
        pytest.param(
            section("REMOVED", "### Requirement: count  1"),
            3,
            "count  1",
            "target not found, match `Count 1` exactly",
            id="similar-heading",
        ),
        pytest.param(
            section("REMOVED", "### Requirement: Absent"),
            3,
            "Absent",
            "target not found, use an existing heading in this capability",
            id="no-similar-heading",
        ),
        pytest.param(
            rename_section("Count 1", "count 2"),
            4,
            "count 2",
            "`Count 2` already exists, choose a distinct name",
            id="rename-onto-a-sibling-in-another-case",
        ),
    ],
)
def test_a_missing_target_or_a_taken_destination_names_the_heading_in_the_way(files_repo, change, line, subject, fix):
    found = _preview(files_repo, change, item(1), item(2))
    assert found.invalid
    assert _problems(found) == _at((line, subject, fix))


# A capital sharp s and a small one differ in case alone, though upper-casing keeps them apart.
def test_a_heading_that_differs_in_the_case_of_a_sharp_s_cannot_be_added(files_repo):
    found = _preview(files_repo, section("ADDED", item(3, "MA\u1e9e")), item(1, "Ma\u00df"))
    assert found.invalid
    assert _problems(found) == _at(
        (3, "MA\u1e9e", "`Ma\u00df` already exists, choose a distinct heading for the addition")
    )


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(
            section("REMOVED", "### Requirement: Absent", "### Requirement: Gone"),
            [
                (n, name, "target not found, use an existing heading in this capability")
                for n, name in ((3, "Absent"), (5, "Gone"))
            ],
            id="two-missing-targets",
        ),
        pytest.param(
            section("ADDED", item(1, statement=REVISED), item(2, statement=REVISED)),
            [
                (n, f"Count {i}", "heading already exists, use MODIFIED or choose another name")
                for n, i in ((3, 1), (17, 2))
            ],
            id="two-headings-already-there",
        ),
    ],
)
def test_one_invalid_edit_does_not_hide_the_next(files_repo, change, expected):
    found = _preview(files_repo, change, item(1), item(2))
    assert _problems(found) == _at(*expected)


def test_a_changed_id_that_does_not_parse_is_reported_at_its_own_line(files_repo):
    revised = item(1, statement="The counter returns 2.").replace("shop-req-1", "shop-req-01")
    found = _preview(files_repo, section("MODIFIED", revised), item(1))
    fix = "restore the original ID `shop-req-1` on the first line under the heading"
    assert [each for each in _problems(found) if each[0] == "delta"] == _at((5, "shop-req-1", fix))
    assert not found.near_misses  # the restore error stands for the line, with no second finding beside it


# [utest->earnest-req-39]
def test_a_renamed_requirement_keeps_its_findings_under_its_new_heading_as_after_archive(tmp_path, files_repo):
    unnumbered = item(1).replace("`shop-req-1`\n\n", "").replace("`shop-scn-1`\n\n", "")
    unstated = item(2, statement="The counter <!-- SHALL --> returns 1.")
    change = rename_section("Count 1", "Tally") + rename_section("Count 2", "Total")
    previewed = run_earnest(
        files_repo({MAIN: main(unnumbered, unstated), DELTA: change}), "lint", "--change", "preview"
    )
    archived = main(
        unnumbered.replace("Requirement: Count 1", "Requirement: Tally"),
        unstated.replace("Requirement: Count 2", "Requirement: Total"),
    )
    after = tmp_path / "after"
    (after / MAIN).parent.mkdir(parents=True)
    (after / MAIN).write_text(archived, encoding="utf-8")
    baseline = run_earnest(after, "lint")

    assert (previewed.returncode, results(previewed)) == (baseline.returncode, results(baseline))
    spec_rules = {"earnest/no-id", "earnest/no-statement"}
    assert sorted(
        (located(each)[1], each["message"]["text"]) for each in results(previewed) if each["ruleId"] in spec_rules
    ) == [
        (9, "`Tally` has no ID: write `shop-req-3` on the first line under the heading"),
        (13, "`Count 1 works` has no ID: write `shop-scn-3` on the first line under the heading"),
        (
            19,
            (
                "`shop-req-2` (Total) has no statement with SHALL or MUST: "
                "write what the system does with the word SHALL or MUST outside any HTML comment"
            ),
        ),
    ]


# No requirement asks for these two errors. The tag is for the repair that every finding names.
# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("change", "second", "line", "fix"),
    [
        pytest.param(
            REMOVE,
            item(2, "Count 1", title="Second"),
            3,
            "ambiguous target, give each main requirement a distinct heading",
            id="two-headings-match",
        ),
        pytest.param(
            rename_section("Count 1", "Count 1"),
            item(2),
            4,
            "`Count 1` already exists, choose a distinct name",
            id="rename-to-the-same-name",
        ),
    ],
)
def test_an_edit_with_no_single_new_place_names_its_repair(files_repo, change, second, line, fix):
    found = _preview(files_repo, change, item(1), second)
    assert found.invalid
    assert _problems(found) == _at((line, "Count 1", fix))
