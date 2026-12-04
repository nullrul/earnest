"""Tests for earnest.structural: the ID rules and each requirement's trace level."""

import pytest

from earnest import structural
from earnest.index import Id, Index, Item, Link, NearMiss, Problem


SPEC = "openspec/specs/orders/spec.md"
REQ = Id("shop", "req", 2, 2)
ITEM = Item(REQ, SPEC, 9)
IMPL = Link("impl", REQ, "src/a.py", 3)
UTEST = Link("utest", REQ, "tests/test_a.py", 3)


def index(*links, items=(ITEM,), misses=(), problems=(), project="shop"):
    return Index(tuple(items), links, tuple(misses), (), tuple(problems), project)


def check(*links, **kwargs):
    return structural.check(index(*links, **kwargs))


def located(rule, found):
    return [(finding.path, finding.line) for finding in found if finding.rule == rule]


def message(rule, found):
    (text,) = [finding.message for finding in found if finding.rule == rule]
    return text


def test_a_requirement_whose_needs_resolve_at_its_revision_is_traced():
    assert check(IMPL, UTEST) == []
    assert structural.traced(index(IMPL, UTEST)) == {"shop-req-2~2": "traced"}


def test_a_need_with_no_cover_at_any_revision_is_a_gap_at_the_heading():
    found = check(IMPL)
    assert located("earnest/gap", found) == [(SPEC, 9)]
    assert message("earnest/gap", found) == (
        "`shop-req-2~2` needs a `utest` cover and has none: tag a unit test that verifies it with `[utest->shop-req-2~2]`"
    )
    assert structural.traced(index(IMPL)) == {"shop-req-2~2": "untraced"}


@pytest.mark.parametrize(
    ("link", "hint"),
    [
        (UTEST, "tag the code that implements it with `[impl->shop-req-2~2]`"),
        (IMPL, "tag a unit test that verifies it with `[utest->shop-req-2~2]`"),
    ],
)
def test_a_gap_says_which_tag_to_write(link, hint):
    assert hint in message("earnest/gap", check(link))


def test_a_gap_for_an_integration_test_says_so():
    item = Item(REQ, SPEC, 9, ("impl", "itest"))
    assert "tag an integration test that verifies it with `[itest->shop-req-2~2]`" in message(
        "earnest/gap", check(IMPL, items=(item,))
    )


def test_a_cover_of_an_older_revision_is_outdated_not_a_gap():
    old = Link("utest", Id("shop", "req", 2, 1), "tests/test_a.py", 9)
    found = check(IMPL, old)
    assert [finding.rule for finding in found] == ["earnest/outdated"]
    assert "check the change, then write `shop-req-2~2`" in message("earnest/outdated", found)
    assert structural.traced(index(IMPL, old)) == {"shop-req-2~2": "untraced"}


def test_a_link_to_a_revision_above_the_items_is_predated():
    ahead = Link("utest", Id("shop", "req", 2, 3), "tests/test_a.py", 9)
    found = check(IMPL, ahead)
    assert located("earnest/predated", found) == [("tests/test_a.py", 9)]
    assert "write `shop-req-2~2`" in message("earnest/predated", found)


def test_a_link_to_no_item_is_orphaned_and_says_what_to_name():
    nothing = Link("utest", Id("shop", "req", 12, 1), "tests/test_a.py", 9)
    found = check(IMPL, UTEST, nothing)
    assert located("earnest/orphaned", found) == [("tests/test_a.py", 9)]
    assert message("earnest/orphaned", found) == (
        "`shop-req-12~1` names no item: name a requirement that a spec defines, or add it to a spec"
    )


def test_a_link_to_a_number_that_the_projects_item_has_is_orphaned_and_names_that_item():
    mine = Item(Id("shop", "req", 8, 1), SPEC, 22)
    typo = Link("utest", Id("other", "req", 8, 1), "tests/test_a.py", 9)
    found = check(IMPL, UTEST, typo, items=(ITEM, mine))
    assert message("earnest/orphaned", found) == "`other-req-8~1` names no item: did you mean `shop-req-8~1`?"


@pytest.mark.parametrize(
    ("project", "advice"),
    [
        ("shop", "the item `shp-req-8~1` has this number under another project name: write `shop-req-8~1` there"),
        ("zz", "did you mean `shop-req-8~1`?"),
    ],
)
def test_a_link_to_a_number_whose_item_has_a_mistyped_project_gets_advice_that_agrees_with_the_items(project, advice):
    typo = Item(Id("shp", "req", 8, 1), SPEC, 22)
    link = Link("utest", Id(project, "req", 8, 1), "tests/test_a.py", 9)
    found = check(IMPL, UTEST, link, items=(ITEM, typo))
    assert message("earnest/orphaned", found).startswith(f"`{project}-req-8~1` names no item: " + advice)
    assert message("earnest/other-project", found) == "`shp-req-8~1` is not of the project `shop`: write `shop-req-8~1`"


def test_a_cover_by_a_type_the_item_never_needs_is_unwanted_and_says_how_to_fix_it():
    itest = Link("itest", REQ, "tests/test_b.py", 4)
    found = check(IMPL, UTEST, itest)
    assert located("earnest/unwanted", found) == [("tests/test_b.py", 4)]
    assert [finding.level for finding in found] == ["error"]
    assert message("earnest/unwanted", found) == (
        "`shop-req-2~2` does not need a `itest` cover, so it counts toward nothing:"
        " use a type it needs, or add `itest` to its `Needs:` line"
    )


def test_an_unwanted_cover_names_the_id_it_wrote():
    old = Link("itest", Id("shop", "req", 2, 1), "tests/test_b.py", 4)
    assert message("earnest/unwanted", check(IMPL, UTEST, old)).startswith("`shop-req-2~1` does not need ")


def test_a_cover_of_a_scenario_is_unwanted_and_names_no_needs_line():
    scenario = Item(Id("shop", "scn", 2, 1), SPEC, 17)
    tag = Link("utest", scenario.id, "tests/test_b.py", 4)
    found = check(IMPL, UTEST, tag, items=(ITEM, scenario))
    assert located("earnest/unwanted", found) == [("tests/test_b.py", 4)]
    assert message("earnest/unwanted", found) == (
        "`shop-scn-2~1` is a scenario, which needs no cover, so it counts toward nothing:"
        " tag the requirement that it belongs to instead"
    )


def test_an_explicit_needs_line_replaces_the_default():
    item = Item(REQ, SPEC, 9, ("impl", "itest"))
    itest = Link("itest", REQ, "tests/test_b.py", 4)
    assert located("earnest/unwanted", check(IMPL, UTEST, itest, items=(item,))) == [("tests/test_a.py", 3)]
    assert structural.traced(index(IMPL, itest, items=(item,))) == {"shop-req-2~2": "traced"}


def test_a_scenario_needs_no_cover_and_is_no_requirement():
    scenario = Item(Id("shop", "scn", 2, 1), SPEC, 17)
    found = check(IMPL, UTEST, items=(ITEM, scenario))
    assert found == []
    assert structural.traced(index(IMPL, UTEST, items=(ITEM, scenario))) == {"shop-req-2~2": "traced"}


def test_needs_are_the_items_needs_line_or_the_default_of_its_kind():
    assert structural.needs(ITEM) == ("impl", "utest")
    assert structural.needs(Item(REQ, SPEC, 9, ("impl", "itest"))) == ("impl", "itest")
    assert structural.needs(Item(Id("shop", "scn", 2, 1), SPEC, 17)) == ()


def test_traced_follows_the_needs():
    index_ = index(IMPL)
    assert structural.traced(index_) == {"shop-req-2~2": "untraced"}
    assert structural.resolved_covers(index_) == {("impl", ITEM)}


@pytest.mark.parametrize(
    "later",
    [Id("shop", "req", 2, 2), Id("shop", "req", 2, 5), Id("other", "req", 2, 1)],
    ids=["same", "revision", "project"],
)
def test_a_later_item_of_one_kind_and_number_is_a_duplicate_at_its_heading(later):
    other = Item(later, "openspec/specs/more/spec.md", 31)
    found = check(IMPL, UTEST, items=(ITEM, other))
    assert located("earnest/duplicate", found) == [("openspec/specs/more/spec.md", 31)]
    assert message("earnest/duplicate", found) == (
        f"`{later}` is already defined at {SPEC}:9: give one of them another number"
    )


def test_a_later_duplicate_with_another_projects_name_gets_the_duplicate_finding_alone():
    other = Item(Id("other", "req", 2, 1), "openspec/specs/more/spec.md", 31)
    assert [finding.rule for finding in check(IMPL, UTEST, items=(ITEM, other))] == ["earnest/duplicate"]


def test_a_duplicate_is_left_out_of_the_search_for_code_and_tests():
    other = Item(Id("shop", "req", 2, 1), "openspec/specs/more/spec.md", 31)
    found = check(IMPL, UTEST, items=(ITEM, other))
    assert [finding.rule for finding in found] == ["earnest/duplicate"]


def test_a_requirement_and_a_scenario_of_one_number_are_no_duplicates():
    scenario = Item(Id("shop", "scn", 2, 1), SPEC, 17)
    assert [finding.rule for finding in check(IMPL, UTEST, items=(ITEM, scenario))] == []


def test_an_item_with_another_projects_name_says_what_to_write_and_is_still_searched_for_code_and_tests():
    foreign = Item(Id("other", "req", 8, 1), SPEC, 22)
    tags = (Link("impl", foreign.id, "src/a.py", 1), Link("utest", foreign.id, "tests/test_a.py", 1))
    found = check(*tags, items=(foreign,))
    assert located("earnest/other-project", found) == [(SPEC, 22)]
    assert message("earnest/other-project", found) == (
        "`other-req-8~1` is not of the project `shop`: write `shop-req-8~1`"
    )
    assert [finding.rule for finding in found] == ["earnest/other-project"]
    assert structural.traced(index(*tags, items=(foreign,))) == {"other-req-8~1": "traced"}


@pytest.mark.parametrize(
    ("rule", "revision", "fix"),
    [
        ("gap", None, "with `[utest->shop-req-8~2]`"),
        ("outdated", 1, "then write `shop-req-8~2`"),
        ("predated", 3, "write `shop-req-8~2`, or bump"),
    ],
)
def test_the_fix_at_an_item_with_another_projects_name_gives_the_projects_own(rule, revision, fix):
    foreign = Item(Id("other", "req", 8, 2), SPEC, 22)
    tags = [Link("impl", foreign.id, "src/a.py", 1)]
    if revision:
        tags.append(Link("utest", Id("other", "req", 8, revision), "tests/test_a.py", 1))
    assert fix in message(f"earnest/{rule}", check(*tags, items=(foreign,)))


def test_a_scenario_with_another_projects_name_is_named_the_same_way():
    foreign = Item(Id("other", "scn", 5, 3), SPEC, 22)
    found = check(items=(foreign,))
    assert "write `shop-scn-5~3`" in message("earnest/other-project", found)


def test_no_project_name_to_compare_with_makes_no_finding():
    foreign = Item(Id("other", "scn", 5, 1), SPEC, 22)
    assert check(items=(foreign,), project=None) == []


@pytest.mark.parametrize(
    ("rule", "project", "link"),
    [
        ("gap", "shop", None),
        ("outdated", "shop", Link("utest", Id("shop", "req", 8, 1), "tests/test_a.py", 1)),
        ("predated", "shop", Link("utest", Id("shop", "req", 8, 3), "tests/test_a.py", 1)),
        ("unwanted", "shop", Link("itest", Id("shop", "req", 8, 2), "tests/test_a.py", 1)),
        ("other-project", "shp", None),
        ("orphaned", "shp", Link("utest", Id("shop", "req", 8, 2), "tests/test_a.py", 1)),
        ("orphaned", "shop", Link("utest", Id("shp", "req", 8, 2), "tests/test_a.py", 1)),
        ("duplicate", "shop", None),
    ],
)
def test_a_finding_about_an_item_shows_its_heading_beside_the_id(rule, project, link):
    item = Item(Id(project, "req", 8, 2), SPEC, 22, ("impl",), name="Pay")
    items = (Item(item.id, SPEC, 9, ("impl",)), item) if rule == "duplicate" else (item,)
    shown = link.target if link and rule != "orphaned" else item.id
    assert f"`{shown}` (Pay)" in message(f"earnest/{rule}", check(*([link] if link else []), items=items))


def test_a_near_miss_is_a_finding_with_its_canned_fix():
    miss = NearMiss("src/a.py", 8, "[impl-shop-req-2~2]", "write `->` between the artifact type and the ID")
    (finding,) = check(IMPL, UTEST, misses=(miss,))
    assert (finding.rule, finding.subject) == ("earnest/near-miss", "[impl-shop-req-2~2]")
    assert finding.message == "`[impl-shop-req-2~2]` does not parse: " + miss.fix


@pytest.mark.parametrize(
    ("rule", "reason"),
    [
        ("no-id", "has no ID"),
        ("no-statement", "has no statement with SHALL or MUST"),
        ("no-scenario", "has no scenario"),
    ],
)
def test_a_problem_of_the_spec_reader_is_a_finding_at_the_heading_with_its_fix(rule, reason):
    problem = Problem(rule, SPEC, 39, "Login", "write it")
    (finding,) = check(IMPL, UTEST, problems=(problem,))
    assert (finding.path, finding.line, finding.rule, finding.subject) == (SPEC, 39, f"earnest/{rule}", "Login")
    assert finding.message == f"`Login` {reason}: write it"
    assert finding.level == "error"


def test_a_problem_of_a_block_with_an_id_shows_its_heading_beside_the_id():
    problem = Problem("no-scenario", SPEC, 39, "shop-req-2~2", "write it", "Login")
    assert message("earnest/no-scenario", check(IMPL, UTEST, problems=(problem,))) == (
        "`shop-req-2~2` (Login) has no scenario: write it"
    )
