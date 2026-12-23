"""Tests for the links between tags and specs: what each broken one reports, where, at which level and with which fix."""

from dataclasses import replace

import pytest

from earnest import specs, structural
from earnest.index import BddScenario, Id, Item, Line, Link, Source, build_index
from tests.spec_text import block, spec


SPEC = "openspec/specs/orders/spec.md"
DELTA = "openspec/changes/add/specs/orders/spec.md"
TEST = "tests/test_orders.py"
FEATURE = "tests/orders.feature"


def ident(text):
    project, kind, number = text.rsplit("-", 2)
    return Id(project, kind, int(number))


def item(identifier, line, name, path=SPEC, **kwargs):
    return Item(ident(identifier), path, line, name=name, **kwargs)


def comments(*texts):
    """Return a test file with one comment on each line, from line 1."""
    return Source(TEST, tuple(Line(number, f"# {text}") for number, text in enumerate(texts, 1)))


def feature(*cases):
    """Return a feature file of (heading line, title, (tag line, tag), ...) cases."""
    found = [BddScenario(FEATURE, line, title, tuple(Line(*tag) for tag in tags), ()) for line, title, *tags in cases]
    return Source(FEATURE, (), scenarios=tuple(found))


def index_of(items, *sources, **facts):
    return build_index(specs.Specs(items=items, project="shop", **facts), sources)


def findings(index):
    return sorted((f.path, f.line, f.rule, f.level, f.subject, f.message) for f in structural.check(index))


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_each_broken_test_tag_is_reported_at_its_line_with_its_fix():
    items = (
        item("shop-req-1", 9, "Pay", scenario_ids=("shop-scn-1",)),
        item("shop-scn-1", 15, "Pay by card"),
        item("shop-req-2", 30, "Refund"),
    )
    tags = comments(
        "[utest->shop-req-1]",
        "[utest->other-req-2]",
        "[utest->shop-req-99]",
        "[itest->shop-req-1]",
        "[utest->shop-scn-1]",
        "[impl->shop-req-1] is history, and hides no broken tag after it: [utest-shop-req-1]",
        "[1, 2, 3] is no tag",
    )
    index = index_of(items, tags, feature((3, "Pay by card", (2, "shop-scn-1"))))
    gap = "needs a `utest` cover and has none: tag a unit test that verifies it with `[utest->shop-req-2]`"
    unwanted = "so it counts toward nothing"

    assert findings(index) == [
        (SPEC, 30, "earnest/gap", "error", "shop-req-2", f"`shop-req-2` (Refund) {gap}"),
        (
            *(TEST, 2, "earnest/orphaned", "error", "other-req-2"),
            "`other-req-2` names no item: did you mean `shop-req-2` (Refund)?",
        ),
        (
            *(TEST, 3, "earnest/orphaned", "error", "shop-req-99"),
            "`shop-req-99` names no item: name a requirement that a spec defines, or add it to a spec",
        ),
        (
            *(TEST, 4, "earnest/unwanted", "error", "shop-req-1"),
            (
                f"`shop-req-1` (Pay) does not need a `itest` cover, {unwanted}:"
                " use a type it needs, or add `itest` to its `Needs:` line"
            ),
        ),
        (
            *(TEST, 5, "earnest/unwanted", "error", "shop-scn-1"),
            (
                f"`shop-scn-1` (Pay by card) is a scenario, which needs no cover, {unwanted}:"
                " tag the requirement that it belongs to instead"
            ),
        ),
        (
            *(TEST, 6, "earnest/near-miss", "error", "[utest-shop-req-1]"),
            "`[utest-shop-req-1]` does not parse: write `->` between the artifact type and the ID",
        ),
    ]
    assert structural.traced(index) == {"shop-req-1": "traced", "shop-req-2": "untraced"}


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_a_requirement_under_a_wrong_project_name_and_its_tag_both_say_what_to_write():
    index = index_of((item("shp-req-3", 22, "Ship"),), comments("[utest->shop-req-3]"))
    assert findings(index) == [
        (
            *(SPEC, 22, "earnest/gap", "error", "shp-req-3"),
            (
                "`shp-req-3` (Ship) needs a `utest` cover and has none:"
                " tag a unit test that verifies it with `[utest->shop-req-3]`"
            ),
        ),
        (
            *(SPEC, 22, "earnest/other-project", "error", "shp-req-3"),
            "`shp-req-3` (Ship) is not of the project `shop`: write `shop-req-3`",
        ),
        (
            *(TEST, 1, "earnest/orphaned", "error", "shop-req-3"),
            (
                "`shop-req-3` names no item: the item `shp-req-3` (Ship) has this number under another project name:"
                " write `shop-req-3` there"
            ),
        ),
    ]


# [utest->earnest-req-1]
# [utest->earnest-req-10]
# [utest->earnest-req-15]
def test_each_broken_id_and_missing_test_of_a_spec_is_reported_at_its_line_with_its_fix(files_repo):
    other = "openspec/specs/refunds/spec.md"
    repo = files_repo(
        {
            SPEC: spec(
                block("Pay", "shop-req-1", "shop-scn-1"),
                block("Refund", None, "shop-scn-2"),
                block("Cancel", "shop-req-03", "shop-scn-3"),
                block("Ship", "shp-req-4", "shop-scn-4"),
                block("Wrap", "shop-req-5", "shop-scn-5"),
            ),
            other: spec(block("Pay again", "shop-req-1", "shop-scn-6")),
        }
    )
    names = ["Pay", "Refund", "Cancel", "Ship", "Wrap", "Pay again"]
    cases = feature(*((n * 4, f"{name} works", (n * 4 - 1, f"shop-scn-{n}")) for n, name in enumerate(names, 1)))
    index = build_index(specs.read(repo), [comments("[utest->shop-req-1]", "[utest->shp-req-4]"), cases])
    assert findings(index) == [
        (
            *(SPEC, 22, "earnest/no-id", "error", "Refund"),
            "`Refund` has no ID: write `shop-req-6` on the first line under the heading",
        ),
        (
            *(SPEC, 35, "earnest/near-miss", "error", "shop-req-03"),
            "`shop-req-03` does not parse: write the number from 1, without a leading zero",
        ),
        (
            *(SPEC, 46, "earnest/other-project", "error", "shp-req-4"),
            "`shp-req-4` (Ship) is not of the project `shop`: write `shop-req-4`",
        ),
        (
            *(SPEC, 59, "earnest/gap", "error", "shop-req-5"),
            (
                "`shop-req-5` (Wrap) needs a `utest` cover and has none:"
                " tag a unit test that verifies it with `[utest->shop-req-5]`"
            ),
        ),
        (
            *(other, 9, "earnest/duplicate", "error", "shop-req-1"),
            f"`shop-req-1` (Pay again) is already defined at {SPEC}:9: give one of them another number",
        ),
    ]


# [utest->earnest-req-1]
# [utest->earnest-req-13]
# [utest->earnest-req-15]
def test_a_missing_statement_and_a_missing_scenario_are_two_errors_that_say_what_to_add(files_repo):
    plain = "The system accepts it."
    repo = files_repo(
        {
            SPEC: spec(
                block("Pay", "shop-req-1", "shop-scn-1", statement=plain),
                block("Refund", "shop-req-2", None, scenario=False),
                block("Ship", "shop-req-3", None, statement=plain, scenario=False),
            )
        }
    )
    tags = comments("[utest->shop-req-1]", "[utest->shop-req-2]", "[utest->shop-req-3]")
    index = build_index(specs.read(repo), [tags, feature((3, "Pay works", (2, "shop-scn-1")))])
    statement = "has no statement with SHALL or MUST: write what the system does with the word SHALL or MUST"
    scenario = "has no scenario: add a `#### Scenario:` with an ID line"
    assert findings(index) == [
        (SPEC, 9, "earnest/no-statement", "error", "shop-req-1", f"`shop-req-1` (Pay) {statement}"),
        (SPEC, 22, "earnest/no-scenario", "error", "shop-req-2", f"`shop-req-2` (Refund) {scenario}"),
        (SPEC, 28, "earnest/no-scenario", "error", "shop-req-3", f"`shop-req-3` (Ship) {scenario}"),
        (SPEC, 28, "earnest/no-statement", "error", "shop-req-3", f"`shop-req-3` (Ship) {statement}"),
    ]


# [utest->earnest-req-1]
# [utest->earnest-req-41]
@pytest.mark.parametrize("unfinished", [True, False])
def test_only_the_missing_links_of_an_unfinished_change_are_pending(unfinished):
    items = (
        item("shop-req-1", 9, "Added", path=DELTA),
        item("shop-req-2", 20, "Untouched", path=DELTA),
        item("shop-req-3", 30, "Main"),
        item("shop-scn-4", 40, "Ship", path=DELTA),
        item("shop-scn-5", 50, "Wrap", path=DELTA),
    )
    index = index_of(
        items,
        comments("[utest->shop-req-7]", "[utest->shop-req-9]"),
        feature((3, "ship", (2, "shop-scn-4")), (7, "Gone", (6, "shop-scn-8"))),
        affected=frozenset(map(ident, ["shop-req-1", "shop-req-3", "shop-scn-4", "shop-scn-5"])),
        removed=frozenset(map(ident, ["shop-req-7", "shop-scn-8"])),
        unfinished=unfinished,
    )
    waits = ("earnest/pending", "note")
    gap = ("earnest/gap", "error")
    orphaned = ("earnest/orphaned", "error")
    found = {(f.path, f.line, f.subject): (f.rule, f.level) for f in structural.check(index)}

    assert found == {
        (DELTA, 9, "shop-req-1"): waits if unfinished else gap,
        (DELTA, 20, "shop-req-2"): gap,
        (SPEC, 30, "shop-req-3"): gap,
        # a feature claims it under another title, so the link is wrong and not only missing
        (DELTA, 40, "shop-scn-4"): gap,
        (DELTA, 50, "shop-scn-5"): waits if unfinished else gap,
        (TEST, 1, "shop-req-7"): waits if unfinished else orphaned,
        (TEST, 2, "shop-req-9"): orphaned,
        (FEATURE, 3, "shop-scn-4"): ("earnest/unwanted", "error"),
        (FEATURE, 6, "shop-scn-8"): waits if unfinished else orphaned,
    }


# [utest->earnest-req-15]
def test_a_pending_link_to_something_removed_says_what_to_do_with_it():
    index = index_of(
        (),
        comments("[utest->shop-req-7]"),
        feature((7, "Gone", (6, "shop-scn-8"))),
        removed=frozenset(map(ident, ["shop-req-7", "shop-scn-8"])),
        unfinished=True,
    )
    assert findings(index) == [
        (
            *(FEATURE, 6, "earnest/pending", "note", "shop-scn-8"),
            "BDD scenario `shop-scn-8` (Gone) names a scenario removed by this change: update or retire the BDD case",
        ),
        (
            *(TEST, 1, "earnest/pending", "note", "shop-req-7"),
            "`shop-req-7` was removed by this change: remove the tag or link it to a current requirement",
        ),
    ]


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_each_broken_bdd_link_is_reported_at_its_line_with_its_fix():
    items = (
        item("shop-req-1", 9, "Checkout", scenario_ids=("shop-scn-1", "shop-scn-2", "shop-scn-3")),
        item("shop-scn-1", 15, "Pay"),
        item("shop-scn-2", 21, "Cancel"),
        item("shop-scn-3", 27, "Ship"),
    )
    cases = feature(
        (3, "pay", (2, "shop-scn-1")),
        (7, "Cancel", (6, "smoke")),
        (11, "Ship", (10, "shop-scn-3")),
        (15, "Ship", (14, "shop-scn-3")),
        (19, "Unknown", (18, "shop-scn-9")),
        (23, "Typo", (22, "shop-scn-05")),
        (27, "Wrong kind", (26, "shop-req-1")),
        (31, "Elsewhere", (30, "other-scn-4")),
    )
    index = index_of(items, comments("[utest->shop-req-1]"), cases)
    conflict = "has conflicting claims: give each scenario a unique ID and tag exactly one BDD case"
    plain = "needs a plain scenario ID without a revision or leading zero"
    above = "write `@shop-scn-<number>` directly above the BDD heading"
    bdd = [f for f in findings(index) if f[0] == FEATURE]
    missing = [f for f in findings(index) if f[0] == SPEC]

    assert bdd == [
        (FEATURE, *row)
        for row in [
            (
                *(3, "earnest/unwanted", "error", "shop-scn-1"),
                "BDD scenario `shop-scn-1` (pay) has the wrong title: change the BDD heading to `Pay`",
            ),
            (
                *(7, "earnest/no-id", "error", "Cancel"),
                "BDD scenario `Cancel` has no scenario ID: write `@shop-scn-2` directly above the BDD heading",
            ),
            (10, "earnest/duplicate", "error", "shop-scn-3", f"BDD scenario `shop-scn-3` (Ship) {conflict}"),
            (14, "earnest/duplicate", "error", "shop-scn-3", f"BDD scenario `shop-scn-3` (Ship) {conflict}"),
            (
                *(18, "earnest/orphaned", "error", "shop-scn-9"),
                (
                    "BDD scenario `shop-scn-9` (Unknown) has no spec scenario:"
                    " use the ID of an existing spec scenario with the same title"
                ),
            ),
            (22, "earnest/near-miss", "error", "shop-scn-05", f"BDD scenario `shop-scn-05` (Typo) {plain}: {above}"),
            (
                26,
                "earnest/near-miss",
                "error",
                "shop-req-1",
                f"BDD scenario `shop-req-1` (Wrong kind) {plain}: {above}",
            ),
            (
                *(30, "earnest/other-project", "error", "other-scn-4"),
                f"BDD scenario `other-scn-4` (Elsewhere) names a different project: {above}",
            ),
        ]
    ]
    assert missing == [
        (
            *(SPEC, line, "earnest/gap", "error", f"shop-scn-{number}"),
            (
                f"`shop-scn-{number}` ({name}) has no matching BDD scenario:"
                f" put `@shop-scn-{number}` directly above one feature scenario with the same title"
            ),
        )
        for line, number, name in [(15, 1, "Pay"), (21, 2, "Cancel"), (27, 3, "Ship")]
    ]
    assert structural.traced(index) == {"shop-req-1": "untraced"}


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_a_bdd_tag_in_a_project_with_no_name_yet_is_told_the_form_to_write():
    index = build_index(specs.Specs(), [feature((3, "Pay", (2, "shop-scn-05")))])
    (finding,) = structural.check(index)
    assert (finding.path, finding.line, finding.rule, finding.level) == (FEATURE, 2, "earnest/near-miss", "error")
    assert finding.message.endswith("write `@<project>-scn-<number>` directly above the BDD heading")


# [utest->earnest-req-15]
def test_a_gap_for_tests_that_ran_no_code_names_them_and_the_change_that_fixes_it():
    index = index_of(
        (item("shop-req-1", 9, "Pay"), item("shop-req-2", 20, "Refund")),
        comments("[utest->shop-req-1]", "[utest->shop-req-2]"),
    )
    ran = replace(index, links=(*index.links, Link("impl", ident("shop-req-1"), "src/pay.py", 1)))
    fix = "ran no implementation code. To fix it, update the tagged test to exercise the implementation."
    nodes = "tests/a.py::test_a, tests/a.py::test_b"
    empty = {ident("shop-req-2"): ("tests/a.py::test_a", "tests/a.py::test_b")}
    for args, tests in (((), "its tagged tests"), ((empty,), nodes)):
        levels = structural.traced(ran)
        found = structural.measured(ran, levels, *args)
        assert [(f.path, f.line, f.rule, f.level, f.subject, f.message) for f in found] == [
            (SPEC, 20, "earnest/gap", "error", "shop-req-2", f"`shop-req-2` (Refund): {tests} {fix}")
        ]
        assert levels == {"shop-req-1": "traced", "shop-req-2": "untraced"}


# [utest->earnest-req-9]
def test_requirements_of_every_main_spec_get_their_trace_level(files_repo):
    repo = files_repo(
        {
            "openspec/specs/billing/spec.md": spec(block("Charge", "shop-req-1", "shop-scn-1")),
            "openspec/specs/billing/refunds/spec.md": spec(block("Refund", "shop-req-2", "shop-scn-2")),
        }
    )
    index = build_index(
        specs.read(repo),
        [
            comments("[utest->shop-req-1]", "[utest->shop-req-2]"),
            feature((3, "Charge works", (2, "shop-scn-1")), (7, "Refund works", (6, "shop-scn-2"))),
        ],
    )
    assert structural.check(index) == []
    assert structural.traced(index) == {"shop-req-1": "traced", "shop-req-2": "traced"}


# [utest->earnest-req-10]
# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("token", "fix"),
    [
        (
            "shop-req-1~1",
            "remove `~` and the revision: write the ID as `<project>-<req|scn>-<number>`, such as `shop-req-12`",
        ),
        ("Shop-req-1", "write the ID in lower case"),
        ("shop-req-01", "write the number from 1, without a leading zero"),
        ("shop-req-feat-1", "write `req` or `scn` between the project and the number"),
        (
            "shop-req-",
            (
                "rewrite it as `<project>-<req|scn>-<number>`, with a project of lower-case letters, digits and hyphens,"
                " and a number from 1"
            ),
        ),
    ],
)
def test_a_malformed_id_gets_the_fix_for_its_fault(files_repo, token, fix):
    index = build_index(specs.read(files_repo({SPEC: spec(block("Pay", token, "shop-scn-1"))})), [])
    (miss,) = [found for found in findings(index) if found[2] == "earnest/near-miss"]
    assert miss == (SPEC, 11, "earnest/near-miss", "error", token, f"`{token}` does not parse: {fix}")
