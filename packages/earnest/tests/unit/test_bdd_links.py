"""Join real OpenSpec scenarios and Gherkin claims before deciding their owners' trace levels."""

import pytest

from earnest import adapters, specs, structural
from earnest.index import build_index
from tests.bdd_support import pair
from tests.open_changes_support import MAIN, delta, item, main, section, tasks
from tests.sarif import read, write
from tests.spec_text import code


REFUNDS = "openspec/specs/refunds/spec.md"
ORDERS = "tests/test_orders.py"
FIRST = "tests/shop_scn_1.feature"
SECOND = "tests/shop_scn_2.feature"


def _index(root, change=None):
    return build_index(specs.read(root, change), adapters.scan(root))


def _locations(index):
    return sorted((f.path, f.line, f.rule, f.level, f.subject) for f in structural.check(index))


def _orders(root):
    write(root, MAIN, main(item(1)))
    write(root, ORDERS, code("utest", "shop-req-1"))


# [utest->earnest-req-43]
def test_only_the_scenario_with_its_own_unique_pair_traces_its_parent(tmp_path):
    extra = "#### Scenario: An accepted order counts\n\n`shop-scn-2`\n\n- **WHEN** one order is accepted\n- **THEN** the count is one\n"
    write(tmp_path, MAIN, main(item(1) + extra))
    write(tmp_path, REFUNDS, main(item(3, title="An accepted order counts")))
    write(tmp_path, ORDERS, code("utest", "shop-req-1", "shop-req-3"))
    pair(tmp_path, "shop-scn-1", "Count 1 works")
    pair(tmp_path, "shop-scn-3", "An accepted order counts")

    incomplete = _index(tmp_path)
    assert structural.traced(incomplete) == {"shop-req-1": "untraced", "shop-req-3": "traced"}
    assert _locations(incomplete) == [(MAIN, 23, "earnest/gap", "error", "shop-scn-2")]
    (gap,) = structural.check(incomplete)
    assert "@shop-scn-2" in gap.message
    assert "An accepted order counts" in gap.message

    pair(tmp_path, "shop-scn-2", "An accepted order counts")
    complete = _index(tmp_path)
    assert structural.check(complete) == []
    assert structural.traced(complete) == {"shop-req-1": "traced", "shop-req-3": "traced"}
    assert {(kind, str(owner.id)) for kind, owner in structural.resolved_covers(complete)} == {
        ("utest", "shop-req-1"),
        ("utest", "shop-req-3"),
    }
    assert {region.path for region in complete.regions} == {ORDERS}


@pytest.mark.parametrize(("separator", "lines"), [(" ", {3}), ("\n  ", {3, 4})])
def test_repeated_direct_tags_cannot_collapse_to_a_single_match(tmp_path, separator, lines):
    _orders(tmp_path)
    pair(tmp_path, "shop-scn-1", "Count 1 works")
    write(tmp_path, FIRST, read(tmp_path, FIRST).replace("@shop-scn-1", f"@shop-scn-1{separator}@shop-scn-1"))
    index = _index(tmp_path)
    duplicates = [f for f in structural.check(index) if f.rule == "earnest/duplicate"]
    assert {(f.path, f.line) for f in duplicates} == {(FIRST, line) for line in lines}
    assert all(f.level == "error" and "shop-scn-1" in f.message for f in duplicates)
    assert structural.traced(index) == {"shop-req-1": "untraced"}


def test_the_second_id_of_an_ambiguous_case_still_conflicts_with_another_case(tmp_path):
    write(tmp_path, MAIN, main(item(1, title="Count works")))
    write(tmp_path, REFUNDS, main(item(2, title="Count works")))
    write(tmp_path, ORDERS, code("utest", "shop-req-1", "shop-req-2"))
    pair(tmp_path, "shop-scn-1", "Count works")
    pair(tmp_path, "shop-scn-2", "Count works")
    write(tmp_path, FIRST, read(tmp_path, FIRST).replace("@shop-scn-1", "@shop-scn-1\n  @shop-scn-2"))

    index = _index(tmp_path)
    duplicates = [f for f in structural.check(index) if f.rule == "earnest/duplicate"]
    assert {(f.path, f.line) for f in duplicates} == {(FIRST, 3), (FIRST, 4), (SECOND, 3)}
    assert structural.traced(index) == {"shop-req-1": "untraced", "shop-req-2": "untraced"}


def test_a_nested_project_cannot_pair_an_unmatched_outer_scenario(tmp_path):
    _orders(tmp_path)
    pair(tmp_path, "shop-scn-9", "Count 1 works")
    nested = tmp_path / "examples" / "orders"
    _orders(nested)
    pair(nested, "shop-scn-1", "Count 1 works")

    assert structural.check(_index(nested)) == []
    outer = _index(tmp_path)
    orphan = ("tests/shop_scn_9.feature", 3, "earnest/orphaned", "error", "shop-scn-9")
    assert _locations(outer) == [(MAIN, 15, "earnest/gap", "error", "shop-scn-1"), orphan]
    assert structural.traced(outer) == {"shop-req-1": "untraced"}
    pair(tmp_path, "shop-scn-1", "Count 1 works")
    assert _locations(_index(tmp_path)) == [orphan]


def test_an_invalid_spec_id_gets_its_own_repair_without_a_second_missing_match(tmp_path):
    _orders(tmp_path)
    write(tmp_path, MAIN, main(item(1).replace("shop-scn-1", "shop-scn-01")))
    (finding,) = structural.check(_index(tmp_path))
    assert (finding.path, finding.line, finding.rule) == (MAIN, 17, "earnest/near-miss")
    assert "leading zero" in finding.message


def test_a_missing_pair_can_be_pending_only_for_the_addition_and_never_for_a_wrong_title(tmp_path):
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, delta("add"), section("ADDED", item(2)))
    write(tmp_path, tasks("add"), "- [ ] Verify the new count\n")
    write(tmp_path, ORDERS, code("utest", "shop-req-1", "shop-req-2"))
    existing = (MAIN, 15, "earnest/gap", "error", "shop-scn-1")
    added = _index(tmp_path, "add")
    assert _locations(added) == [(delta("add"), 9, "earnest/pending", "note", "shop-scn-2"), existing]
    assert structural.traced(added) == {"shop-req-1": "untraced", "shop-req-2": "untraced"}

    pair(tmp_path, "shop-scn-2", "count 2 works")
    wrong = _index(tmp_path, "add")
    assert _locations(wrong) == [
        (delta("add"), 9, "earnest/gap", "error", "shop-scn-2"),
        existing,
        (SECOND, 4, "earnest/unwanted", "error", "shop-scn-2"),
    ]
    assert structural.traced(wrong) == structural.traced(added)


@pytest.mark.parametrize(
    ("tag", "rule"), [("shop-scn-old", "earnest/near-miss"), ("other-scn-9", "earnest/other-project")]
)
def test_an_invalid_claim_keeps_an_unrelated_same_title_gap_pending(tmp_path, tag, rule):
    title = "Count works"
    addition = delta("add", "refunds")
    write(tmp_path, MAIN, main(item(1, title=title)))
    write(tmp_path, addition, section("ADDED", item(2, title=title)))
    write(tmp_path, tasks("add"), "- [ ] Verify the new count\n")
    write(tmp_path, ORDERS, code("utest", "shop-req-1", "shop-req-2"))
    write(tmp_path, FIRST, f"Feature: Orders\n\n  @{tag}\n  Scenario: {title}\n    Then the count is one\n")

    index = _index(tmp_path, "add")
    assert _locations(index) == [
        (addition, 9, "earnest/pending", "note", "shop-scn-2"),
        (MAIN, 15, "earnest/gap", "error", "shop-scn-1"),
        (FIRST, 3, rule, "error", tag),
    ]
    assert structural.traced(index) == {"shop-req-1": "untraced", "shop-req-2": "untraced"}
    (claim,) = [finding for finding in structural.check(index) if finding.path == FIRST]
    assert "@shop-scn-1" not in claim.message
    assert "@shop-scn-2" not in claim.message


@pytest.mark.parametrize(
    ("tag", "rule"),
    [("", "earnest/no-id"), ("shop-scn-01", "earnest/near-miss"), ("other-scn-1", "earnest/other-project")],
)
@pytest.mark.parametrize("claimed", [False, True], ids=["unclaimed", "claimed"])
def test_a_same_title_repair_suggests_only_an_unclaimed_id(tmp_path, tag, rule, *, claimed):
    _orders(tmp_path)
    title = "Count 1 works"
    extra = "tests/extra.feature"  # The invalid case sorts before the valid one.
    tag_line = f"  @{tag}\n" if tag else ""
    write(tmp_path, extra, f"Feature: Orders\n\n{tag_line}  Scenario: {title}\n    Then the count is one\n")
    if claimed:
        pair(tmp_path, "shop-scn-1", title)

    index = _index(tmp_path)
    invalid = (extra, 3, rule, "error", tag or title)
    (finding,) = [issue for issue in structural.check(index) if issue.path == extra]
    if claimed:
        assert _locations(index) == [invalid]
        assert structural.traced(index) == {"shop-req-1": "traced"}
        (match,) = index.pairing.pairs
        assert (str(match.scenario.id), match.case.path, match.tag_line) == ("shop-scn-1", FIRST, 3)
        assert "@shop-scn-1" not in finding.message
    else:
        assert _locations(index) == [(MAIN, 15, "earnest/gap", "error", "shop-scn-1"), invalid]
        assert structural.traced(index) == {"shop-req-1": "untraced"}
        assert "@shop-scn-1" in finding.message


def test_only_the_tag_of_a_removed_scenario_is_pending_until_the_final_tick(tmp_path):
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, delta("retire"), section("REMOVED", "### Requirement: Count 1"))
    write(tmp_path, tasks("retire"), "- [ ] Retire the first count\n")
    write(tmp_path, ORDERS, code("utest", "shop-req-2"))
    pair(tmp_path, "shop-scn-1", "Count 1 works")
    pair(tmp_path, "shop-scn-2", "Count 2 works")
    pair(tmp_path, "shop-scn-9", "Unknown count")
    unknown = ("tests/shop_scn_9.feature", 3, "earnest/orphaned", "error", "shop-scn-9")
    pending = _index(tmp_path, "retire")
    assert _locations(pending) == [(FIRST, 3, "earnest/pending", "note", "shop-scn-1"), unknown]
    assert structural.traced(pending) == {"shop-req-2": "traced"}

    write(tmp_path, tasks("retire"), "- [x] Retire the first count\n")
    finished = _index(tmp_path, "retire")
    assert _locations(finished) == [(FIRST, 3, "earnest/orphaned", "error", "shop-scn-1"), unknown]
    assert structural.traced(finished) == {"shop-req-2": "traced"}
