"""Tests for earnest.structural: the ID rules and each requirement's trace level."""

import pytest

from earnest import adapters, specs, structural
from earnest.index import Id, Index, Item, Link, NearMiss, Problem, UnreadTag, build_index


SPEC = "openspec/specs/orders/spec.md"
REQ = Id("shop", "req", 2)
ITEM = Item(REQ, SPEC, 9)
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


def test_a_requirement_whose_needs_resolve_is_traced():
    assert check(UTEST) == []
    assert structural.traced(index(UTEST)) == {"shop-req-2": "traced"}


def test_check_requires_measured_code_after_static_lint_passes():
    linked = index(UTEST)
    levels = structural.traced(linked)
    assert located("earnest/gap", structural.measured(linked, levels)) == [(SPEC, 9)]
    assert levels == {"shop-req-2": "untraced"}
    assert structural.measured(linked, levels) == []


def test_check_accepts_implementation_coverage_for_the_requirement():
    measured = index(UTEST, Link("impl", REQ, "src/a.py", 4))
    levels = structural.traced(measured)
    assert structural.measured(measured, levels) == []
    assert levels == {"shop-req-2": "traced"}


def test_a_need_with_no_cover_is_a_gap_at_the_heading():
    found = check()
    assert located("earnest/gap", found) == [(SPEC, 9)]
    assert message("earnest/gap", found) == (
        "`shop-req-2` needs a `utest` cover and has none: tag a unit test that verifies it with `[utest->shop-req-2]`"
    )
    assert structural.traced(index()) == {"shop-req-2": "untraced"}


def test_a_gap_for_an_integration_test_says_so():
    item = Item(REQ, SPEC, 9, ("itest",))
    assert "tag an integration test that verifies it with `[itest->shop-req-2]`" in message(
        "earnest/gap", check(items=(item,))
    )


def test_a_link_to_no_item_is_orphaned_and_says_what_to_name():
    nothing = Link("utest", Id("shop", "req", 12), "tests/test_a.py", 9)
    found = check(UTEST, nothing)
    assert located("earnest/orphaned", found) == [("tests/test_a.py", 9)]
    assert message("earnest/orphaned", found) == (
        "`shop-req-12` names no item: name a requirement that a spec defines, or add it to a spec"
    )


def test_a_link_to_a_number_that_the_projects_item_has_is_orphaned_and_names_that_item():
    mine = Item(Id("shop", "req", 8), SPEC, 22)
    typo = Link("utest", Id("other", "req", 8), "tests/test_a.py", 9)
    found = check(UTEST, typo, items=(ITEM, mine))
    assert message("earnest/orphaned", found) == "`other-req-8` names no item: did you mean `shop-req-8`?"


@pytest.mark.parametrize(
    ("project", "advice"),
    [
        ("shop", "the item `shp-req-8` has this number under another project name: write `shop-req-8` there"),
        ("zz", "did you mean `shop-req-8`?"),
    ],
)
def test_a_link_to_a_number_whose_item_has_a_mistyped_project_gets_advice_that_agrees_with_the_items(project, advice):
    typo = Item(Id("shp", "req", 8), SPEC, 22)
    link = Link("utest", Id(project, "req", 8), "tests/test_a.py", 9)
    found = check(UTEST, link, items=(ITEM, typo))
    assert message("earnest/orphaned", found).startswith(f"`{project}-req-8` names no item: " + advice)
    assert message("earnest/other-project", found) == "`shp-req-8` is not of the project `shop`: write `shop-req-8`"


def test_a_cover_by_a_type_the_item_never_needs_is_unwanted_and_says_how_to_fix_it():
    itest = Link("itest", REQ, "tests/test_b.py", 4)
    found = check(UTEST, itest)
    assert located("earnest/unwanted", found) == [("tests/test_b.py", 4)]
    assert [finding.level for finding in found] == ["error"]
    assert message("earnest/unwanted", found) == (
        "`shop-req-2` does not need a `itest` cover, so it counts toward nothing:"
        " use a type it needs, or add `itest` to its `Needs:` line"
    )


def test_a_cover_of_a_scenario_is_unwanted_and_names_no_needs_line():
    scenario = Item(Id("shop", "scn", 2), SPEC, 17)
    tag = Link("utest", scenario.id, "tests/test_b.py", 4)
    found = check(UTEST, tag, items=(ITEM, scenario))
    assert located("earnest/gap", found) == [(SPEC, 17)]
    assert located("earnest/unwanted", found) == [("tests/test_b.py", 4)]
    assert message("earnest/unwanted", found) == (
        "`shop-scn-2` is a scenario, which needs no cover, so it counts toward nothing:"
        " tag the requirement that it belongs to instead"
    )


def test_an_explicit_needs_line_replaces_the_default():
    item = Item(REQ, SPEC, 9, ("itest",))
    itest = Link("itest", REQ, "tests/test_b.py", 4)
    assert located("earnest/unwanted", check(UTEST, itest, items=(item,))) == [("tests/test_a.py", 3)]
    assert structural.traced(index(itest, items=(item,))) == {"shop-req-2": "traced"}


def test_a_standalone_scenario_needs_a_bdd_partner_but_has_no_requirement_level():
    scenario = Item(Id("shop", "scn", 2), SPEC, 17, name="Invoice paid")
    linked = index(UTEST, items=(ITEM, scenario))
    (finding,) = structural.check(linked)
    assert (finding.rule, finding.path, finding.line, finding.subject) == ("earnest/gap", SPEC, 17, "shop-scn-2")
    assert "@shop-scn-2" in finding.message
    assert "Invoice paid" in finding.message
    assert structural.traced(linked) == {"shop-req-2": "traced"}


def test_needs_are_the_items_needs_line_or_the_default_of_its_kind():
    assert structural.needs(ITEM) == ("utest",)
    assert structural.needs(Item(REQ, SPEC, 9, ("itest",))) == ("itest",)
    assert structural.needs(Item(Id("shop", "scn", 2), SPEC, 17)) == ()


def test_traced_follows_the_needs():
    index_ = index()
    assert structural.traced(index_) == {"shop-req-2": "untraced"}
    assert structural.resolved_covers(index_) == set()


@pytest.mark.parametrize(
    "later",
    [Id("shop", "req", 2), Id("other", "req", 2)],
    ids=["same", "project"],
)
def test_a_later_item_of_one_kind_and_number_is_a_duplicate_at_its_heading(later):
    other = Item(later, "openspec/specs/more/spec.md", 31)
    found = check(UTEST, items=(ITEM, other))
    assert located("earnest/duplicate", found) == [("openspec/specs/more/spec.md", 31)]
    assert message("earnest/duplicate", found) == (
        f"`{later}` is already defined at {SPEC}:9: give one of them another number"
    )


def test_a_later_duplicate_with_another_projects_name_gets_the_duplicate_finding_alone():
    other = Item(Id("other", "req", 2), "openspec/specs/more/spec.md", 31)
    assert [finding.rule for finding in check(UTEST, items=(ITEM, other))] == ["earnest/duplicate"]


def test_a_duplicate_is_left_out_of_the_search_for_code_and_tests():
    other = Item(Id("shop", "req", 2), "openspec/specs/more/spec.md", 31)
    found = check(UTEST, items=(ITEM, other))
    assert [finding.rule for finding in found] == ["earnest/duplicate"]


def test_a_requirement_and_a_scenario_of_one_number_are_no_duplicates():
    scenario = Item(Id("shop", "scn", 2), SPEC, 17)
    (finding,) = check(UTEST, items=(ITEM, scenario))
    assert (finding.rule, finding.subject) == ("earnest/gap", "shop-scn-2")


def test_an_item_with_another_projects_name_says_what_to_write_and_is_still_searched_for_code_and_tests():
    foreign = Item(Id("other", "req", 8), SPEC, 22)
    tags = (Link("utest", foreign.id, "tests/test_a.py", 1),)
    found = check(*tags, items=(foreign,))
    assert located("earnest/other-project", found) == [(SPEC, 22)]
    assert message("earnest/other-project", found) == ("`other-req-8` is not of the project `shop`: write `shop-req-8`")
    assert [finding.rule for finding in found] == ["earnest/other-project"]
    assert structural.traced(index(*tags, items=(foreign,))) == {"other-req-8": "traced"}


def test_the_fix_at_an_item_with_another_projects_name_gives_the_projects_own():
    foreign = Item(Id("other", "req", 8), SPEC, 22)
    found = check(items=(foreign,))
    assert "with `[utest->shop-req-8]`" in message("earnest/gap", found)


def test_a_scenario_with_another_projects_name_is_named_the_same_way():
    foreign = Item(Id("other", "scn", 5), SPEC, 22)
    found = check(items=(foreign,))
    assert "write `shop-scn-5`" in message("earnest/other-project", found)


def test_no_project_name_to_compare_with_leaves_only_the_missing_bdd_link():
    foreign = Item(Id("other", "scn", 5), SPEC, 22)
    (finding,) = check(items=(foreign,), project=None)
    assert (finding.rule, finding.subject) == ("earnest/gap", "other-scn-5")


@pytest.mark.parametrize(
    ("rule", "project", "link"),
    [
        ("gap", "shop", None),
        ("unwanted", "shop", Link("itest", Id("shop", "req", 8), "tests/test_a.py", 1)),
        ("other-project", "shp", None),
        ("orphaned", "shp", Link("utest", Id("shop", "req", 8), "tests/test_a.py", 1)),
        ("orphaned", "shop", Link("utest", Id("shp", "req", 8), "tests/test_a.py", 1)),
        ("duplicate", "shop", None),
    ],
)
def test_a_finding_about_an_item_shows_its_heading_beside_the_id(rule, project, link):
    item = Item(Id(project, "req", 8), SPEC, 22, ("utest",), name="Pay")
    items = (Item(item.id, SPEC, 9, ("utest",)), item) if rule == "duplicate" else (item,)
    shown = link.target if link and rule != "orphaned" else item.id
    assert f"`{shown}` (Pay)" in message(f"earnest/{rule}", check(*([link] if link else []), items=items))


def test_a_near_miss_is_a_finding_with_its_canned_fix():
    miss = NearMiss("tests/test_a.py", 8, "[utest-shop-req-2]", "write `->` between the artifact type and the ID")
    (finding,) = check(UTEST, misses=(miss,))
    assert (finding.rule, finding.subject) == ("earnest/near-miss", "[utest-shop-req-2]")
    assert finding.message == "`[utest-shop-req-2]` does not parse: " + miss.fix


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
    (finding,) = check(UTEST, problems=(problem,))
    assert (finding.path, finding.line, finding.rule, finding.subject) == (SPEC, 39, f"earnest/{rule}", "Login")
    assert finding.message == f"`Login` {reason}: write it"
    assert finding.level == "error"


def test_a_problem_of_a_block_with_an_id_shows_its_heading_beside_the_id():
    problem = Problem("no-scenario", SPEC, 39, "shop-req-2", "write it", "Login")
    assert message("earnest/no-scenario", check(UTEST, problems=(problem,))) == (
        "`shop-req-2` (Login) has no scenario: write it"
    )


# [utest->earnest-req-144]
def test_a_tag_outside_every_comment_is_a_warning_that_says_how_to_clear_it():
    tag = UnreadTag("src/a.test.ts", 7, "[utest->shop-req-2]")
    (finding,) = structural.check(Index((ITEM,), (UTEST,), (), project="shop", unread=(tag,)))
    assert (finding.path, finding.line, finding.rule, finding.level, finding.subject) == (
        "src/a.test.ts",
        7,
        "earnest/unread-tag",
        "warning",
        "[utest->shop-req-2]",
    )
    assert finding.message == (
        "`[utest->shop-req-2]` links nothing, because Earnest reads no comment there. If a comment holds it, rewrite the"
        " code before it that Earnest misreads, such as a regular expression with a quote or a backtick, or a statement"
        " without `;`. If it is text, split it, such as `[utest` and `->shop-req-1]`"
    )


# [utest->earnest-req-184]
def test_an_unread_tag_of_a_python_file_names_the_error_above_it():
    tag = UnreadTag("tests/test_a.py", 7, "[utest->shop-req-2]")
    (finding,) = structural.check(Index((ITEM,), (UTEST,), (), project="shop", unread=(tag,)))
    assert (finding.path, finding.line, finding.rule, finding.level) == (tag.path, 7, "earnest/unread-tag", "warning")
    assert finding.message == (
        "`[utest->shop-req-2]` links nothing, because Python cannot split this file into tokens. Correct the error above"
        " it, such as a string that is never closed or a line that is indented wrongly. If the tag is text in a string,"
        " nothing is lost"
    )


# [utest->earnest-req-144]
def test_each_scanned_typescript_file_hands_its_unread_tags_to_the_index(tmp_path):
    hidden = "const s = `\n// [utest->shop-req-1]\n`;\n"
    for name in ("a.ts", "b.tsx", "c.mts", "d.cts"):
        (tmp_path / name).write_text(hidden, encoding="utf-8")
    (tmp_path / "e.py").write_text(f"s = '''{hidden}'''\n", encoding="utf-8")
    # read as JSX, the tag is in a comment, and without it the backtick opens a template
    (tmp_path / "f.tsx").write_text("x = <p>`</p>; // [utest->shop-req-1]\n", encoding="utf-8")
    linked = build_index(specs.Specs((), ()), adapters.scan(tmp_path))
    assert [(tag.path, tag.line) for tag in linked.unread] == [("a.ts", 2), ("b.tsx", 2), ("c.mts", 2), ("d.cts", 2)]
    assert [(link.path, link.line) for link in linked.links] == [("f.tsx", 1)]


# [utest->earnest-req-1]
def test_each_broken_link_keeps_its_own_rule_level_and_location():
    path = "tests/test_b.py"
    wrong_project = Link("utest", Id("other", "req", 2), path, 4)
    missing = Link("utest", Id("shop", "req", 99), path, 5)
    extra = Link("itest", REQ, path, 6)
    malformed = NearMiss(path, 7, "[utest-shop-req-2]", "write the arrow")
    found = check(wrong_project, missing, extra, misses=(malformed,))
    assert sorted((f.path, f.line, f.rule, f.level) for f in found) == [
        (SPEC, 9, "earnest/gap", "error"),
        (path, 4, "earnest/orphaned", "error"),
        (path, 5, "earnest/orphaned", "error"),
        (path, 6, "earnest/unwanted", "error"),
        (path, 7, "earnest/near-miss", "error"),
    ]


# [utest->earnest-req-15]
def test_each_seeded_trace_finding_suggests_an_edit_for_its_rule(fixture_repo):
    repo = fixture_repo("broken-links")
    linked = build_index(specs.read(repo), adapters.scan(repo))
    findings = structural.check(linked)
    assert structural.traced(linked)["shop-req-1"] == "untraced"
    (conflict,) = [f for f in findings if f.path == "tests/sign_in.feature"]
    assert (conflict.rule, conflict.line, conflict.subject) == ("earnest/duplicate", 3, "shop-scn-1")
    assert "give each scenario a unique ID" in conflict.message
    edits = {
        "earnest/duplicate": "give one of them another number",
        "earnest/gap": "tag a unit test that verifies it with",
        "earnest/near-miss": "write ",
        "earnest/no-id": "on the first line under the heading",
        "earnest/no-scenario": "add a `#### Scenario:` with an ID line",
        "earnest/no-statement": "write what the system does with the word SHALL or MUST",
        "earnest/orphaned": "name a requirement that a spec defines, or add it to a spec",
        "earnest/other-project": "write `shop-req-8`",
        "earnest/unwanted": "use a type it needs, or add `itest` to its `Needs:` line",
    }
    assert {finding.rule for finding in findings} == edits.keys()
    for finding in findings:
        if finding is conflict:
            continue
        assert edits[finding.rule] in finding.message
        if finding.rule == "earnest/gap":
            assert f"[utest->{finding.subject}]" in finding.message
        if finding.rule == "earnest/near-miss":
            correction = "write `->`" if finding.path.endswith(".py") else "write the types separated by `, `"
            assert correction in finding.message


def test_a_no_code_gap_tells_the_author_how_to_fix_the_tagged_test():
    linked = index(UTEST)
    (finding,) = structural.measured(linked, structural.traced(linked))
    assert finding.rule == "earnest/gap"
    assert "ran no implementation code" in finding.message
    assert "update the tagged test to exercise the implementation" in finding.message
