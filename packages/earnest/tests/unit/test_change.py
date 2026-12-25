"""Tests for earnest.judge.change: the judged text, the comparison with a record entry, region pairs and diffs."""

from dataclasses import asdict, replace

import pytest

from earnest.index import Id, Item, digest
from earnest.judge.change import (
    Pair,
    Part,
    compare,
    diff,
    entry_parts,
    judged_text,
    pair,
    scenarios_removed,
    text_digest,
)


MODEL = "claude-code:claude-sonnet-4-5-20250929"
PROMPT = "sha256:prompt-a"
SPEC = "openspec/specs/shop/spec.md"


def requirement(statement="The system SHALL greet.", *steps, ids=()):
    # an ID follows its steps, so a scenario that only moves keeps it
    named = ids or tuple(f"{'/'.join(each)}#{steps[:place].count(each)}" for place, each in enumerate(steps))
    return Item(Id("shop", "req", 1), SPEC, 3, statement=statement, steps=tuple(steps), scenario_ids=named)


def entry(item, parts=(), **changes):
    saved = {
        "commit": None,
        "text": text_digest(item),
        "model": MODEL,
        "prompt": PROMPT,
        "regions": [asdict(part) for part in parts],
        "verdicts": {},
    }
    return {**saved, **changes}


def impl(text, first=1, path="src/a.py"):
    return Part("impl", path, first, first + text.count("\n"), text)


def states(pairs):
    return [each.state for each in pairs]


# The judged text and its digest (C4)


def test_the_judged_text_is_the_statement_then_the_steps_of_each_scenario_set_apart_by_a_blank_line():
    item = requirement("The system SHALL greet.", ("A member logs in.", "The member sees a greeting."), ("Else.",))

    assert judged_text(item) == "The system SHALL greet.\n\nA member logs in.\nThe member sees a greeting.\n\nElse."


def test_the_digest_is_the_sha256_of_the_judged_text():
    item = requirement("The system SHALL greet.", ("A member logs in.",))

    assert text_digest(item) == digest(judged_text(item).encode())


def test_the_digest_ignores_where_the_requirement_sits_and_what_it_is_called():
    item = requirement("The system SHALL greet.", ("A member logs in.",))
    moved = replace(item, path="openspec/specs/other/spec.md", line=40, name="Another name", needs=("impl",))

    assert text_digest(moved) == text_digest(item)


@pytest.mark.parametrize(
    "other",
    [
        requirement("The system SHALL greet a member.", ("A member logs in.", "Hi.")),
        requirement("The system SHALL greet.", ("A member logs in.", "Hello.")),
        requirement("The system SHALL greet.", ("A member logs in.",), ("Hi.",)),
        requirement("The system SHALL greet.", ("A member logs in.", "Hi."), ("Else.",)),
        requirement("The system SHALL greet.", ("Hi.", "A member logs in.")),
    ],
)
def test_the_digest_changes_with_a_word_of_the_statement_a_step_or_the_split_into_scenarios(other):
    item = requirement("The system SHALL greet.", ("A member logs in.", "Hi."))

    assert text_digest(other) != text_digest(item)


def test_two_scenarios_that_split_the_steps_differently_have_two_digests():
    assert text_digest(requirement("S", ("a", "b"))) != text_digest(requirement("S", ("a",), ("b",)))


# The comparison with a record entry: the text (C4)


def test_a_requirement_with_the_digest_of_its_entry_has_the_same_text():
    item = requirement("The system SHALL greet.", ("A member logs in.",))

    assert compare(entry(item), item, MODEL, ()).text == "same"


def test_a_requirement_with_another_digest_than_its_entry_has_changed_text():
    item = requirement("The system SHALL greet.", ("A member logs in.",))
    reworded = requirement("The system SHALL greet a member.", ("A member logs in.",))

    assert compare(entry(item), reworded, MODEL, ()).text == "changed"


# [utest->earnest-req-35]
@pytest.mark.parametrize(
    "previous",
    ["anthropic:claude-sonnet-4-5-20250929", "claude-code:claude-haiku-4-5-20251001", "stub:abc"],
)
def test_only_the_same_requested_selector_can_supply_a_diff(previous):
    item = requirement()
    before, after = [impl("before")], [impl("after")]
    saved = entry(item, before)

    assert states(compare(saved, item, MODEL, after).pairs) == ["changed"]
    stale = compare({**saved, "model": previous}, item, MODEL, after)
    assert stale.text == "unusable"
    assert stale.pairs == (Pair(None, after[0]),)


def without(key):
    return lambda saved: {name: value for name, value in saved.items() if name != key}


def with_(**changes):
    return lambda saved: {**saved, **changes}


REGION = {"type": "impl", "path": "src/a.py", "first": 1, "last": 2, "text": "a\nb"}


@pytest.mark.parametrize(
    "spoil",
    [
        lambda _: None,
        without("text"),
        with_(text=None),
        with_(text=7),
        without("model"),
        with_(model="claude-code:claude-haiku-4-5-20251001"),
        with_(model="stub:abc"),
        without("regions"),
        with_(regions="src/a.py"),
        with_(regions=["src/a.py"]),
        with_(regions=[{"type": "impl", "path": "src/a.py"}]),
        with_(regions=[{**REGION, "first": "1"}]),
        with_(regions=[{**REGION, "text": None}]),
        with_(regions=[{**REGION, "extra": 1}]),
        with_(regions=[{**REGION, "text": "a"}]),
    ],
)
def test_an_entry_with_no_digest_another_model_or_odd_regions_is_not_usable(spoil):
    item = requirement("The system SHALL greet.", ("A member logs in.",))

    found = compare(spoil(entry(item)), item, MODEL, [impl("a")])

    assert found.text == "unusable"
    assert states(found.pairs) == ["new"]


def test_a_saved_region_of_a_file_whose_name_is_not_utf_8_is_read():
    named = {**REGION, "path": "caf\udce9.py"}

    assert entry_parts([named]) == (Part(**named),)


def test_a_requirement_whose_scenarios_were_removed_is_a_changed_text_that_scenarios_removed_tells_apart():
    old = requirement("The system SHALL greet.", ("One.",), ("Two.",))
    new = requirement("The system SHALL greet.", ("One.",))

    assert compare(entry(old), new, MODEL, ()).text == "changed"
    assert scenarios_removed(old, new)


@pytest.mark.parametrize(
    ("old_steps", "new_steps", "removed"),
    [
        ((("One.",), ("Two.",)), (("One.",),), True),
        ((("One.",), ("Two.",)), (("Two.",),), True),
        ((("One.",), ("Two.",)), (("Two.",), ("One.",)), True),
        ((("One.",), ("Two.",)), (("One.",), ("Two.",)), True),
        ((("One.",), ("Two.",)), (), True),
        ((("One.",),), (("One.",), ("Two.",)), False),
        ((("One.",),), (("One.",), ("One.",)), False),
        ((("One.",),), (("One.", "More."),), False),
        ((("One.",), ("Two.",)), (("One.",), ("Three.",)), False),
    ],
)
def test_only_scenarios_were_removed_when_each_current_scenario_has_the_steps_of_a_different_old_one(
    old_steps, new_steps, removed
):
    old = requirement("The system SHALL greet.", *old_steps)
    new = requirement("The system SHALL greet.", *new_steps)

    assert scenarios_removed(old, new) is removed


def test_a_scenario_that_takes_the_steps_of_a_removed_one_is_not_only_a_removal():
    old = requirement("The system SHALL greet.", ("One.",), ("Two.",), ids=("shop-scn-1", "shop-scn-2"))
    new = requirement("The system SHALL greet.", ("Two.",), ids=("shop-scn-1",))

    assert not scenarios_removed(old, new)


def test_a_reworded_statement_is_never_only_a_removal_of_scenarios():
    old = requirement("The system SHALL greet.", ("One.",), ("Two.",))
    new = requirement("The system SHALL greet a member.", ("One.",))

    assert not scenarios_removed(old, new)


# The comparison with a record entry: the regions (C7)


def test_the_regions_of_an_entry_pair_with_the_current_regions_through_compare():
    item = requirement()
    old = [impl("a\nb"), Part("utest", "tests/test_a.py", 1, 2, "t1\nt2")]
    new = [impl("a\nb", first=20), Part("utest", "tests/test_a.py", 5, 6, "t1\nT2")]

    found = compare(entry(item, old), item, MODEL, new)

    assert found.text == "same"
    assert states(found.pairs) == ["same", "changed"]
    assert [each.old for each in found.pairs] == old
    assert [each.new for each in found.pairs] == new


def test_an_entry_with_no_regions_pairs_every_current_region_as_new():
    item = requirement()

    assert states(compare(entry(item), item, MODEL, [impl("a")]).pairs) == ["new"]


def test_a_region_pairs_with_its_old_text_wherever_its_lines_moved():
    old, new = impl("a\nb\nc", first=3), impl("a\nb\nc", first=90)

    assert pair([old], [new]) == (Pair(old, new),)
    assert states(pair([old], [new])) == ["same"]


def test_a_region_with_another_text_is_changed_and_keeps_both_texts():
    old, new = impl("a\nb"), impl("a\nB")

    (found,) = pair([old], [new])

    assert found.state == "changed"
    assert (found.old, found.new) == (old, new)


def test_a_current_region_with_no_old_one_is_new():
    (found,) = pair([], [impl("a")])

    assert found.state == "new"
    assert found.old is None


def test_an_old_region_with_no_current_one_is_removed_and_keeps_its_text():
    old = impl("a\nb")

    (found,) = pair([old], [])

    assert found.state == "removed"
    assert found.old == old
    assert found.new is None


def test_regions_pair_by_artifact_type_path_and_place_among_those_of_that_type_in_that_file():
    old = [impl("a"), impl("b", first=10), impl("c", path="src/b.py"), Part("utest", "src/a.py", 1, 1, "a")]
    new = [impl("a"), impl("b", first=40), impl("c", path="src/b.py"), Part("utest", "src/a.py", 1, 1, "a")]

    assert states(pair(old, new)) == ["same"] * 4


def test_a_region_does_not_pair_across_types_or_paths():
    found = pair([impl("a")], [Part("utest", "src/a.py", 1, 1, "a")])
    assert sorted(states(found)) == ["new", "removed"]

    found = pair([impl("a")], [impl("a", path="src/b.py")])
    assert sorted(states(found)) == ["new", "removed"]


def test_the_place_follows_the_lines_not_the_order_the_regions_are_given_in():
    first, second = impl("a"), impl("b", first=10)

    assert states(pair([second, first], [first, second])) == ["same", "same"]


def test_a_region_added_above_an_old_one_pairs_by_place_so_both_count_as_a_change():
    old = impl("keep")
    added, kept = impl("added", first=1), impl("keep", first=10)

    assert states(pair([old], [added, kept])) == ["changed", "new"]


def test_a_region_that_lost_its_neighbour_leaves_the_last_old_region_removed():
    first, second = impl("a"), impl("b", first=10)

    assert states(pair([first, second], [first])) == ["same", "removed"]


def test_a_new_tag_below_all_old_regions_pairs_the_old_ones_by_place_and_leaves_one_new():
    first, second = impl("a"), impl("b", first=10)

    assert states(pair([first], [first, second])) == ["same", "new"]


# The diff (C8)


# [utest->earnest-req-28]
def test_a_diff_holds_the_whole_current_region_with_the_changed_lines_marked():
    assert diff("a\nb\nc\nd\ne", "a\nb\nX\nd\ne", 1, 1) == "@@ -1,5 +1,5 @@\n a\n b\n-c\n+X\n d\n e"


def test_a_diff_has_as_many_context_lines_as_the_longer_text():
    assert diff("a\nb", "a\nb\nc\nd\ne\nf", 1, 1) == "@@ -1,2 +1,6 @@\n a\n b\n+c\n+d\n+e\n+f"
    assert diff("a\nb\nc\nd\ne\nf", "a\nb", 1, 1) == "@@ -1,6 +1,2 @@\n a\n b\n-c\n-d\n-e\n-f"


def test_a_diff_of_a_long_region_with_changes_far_apart_is_one_hunk_of_every_line():
    old = "\n".join(f"line {number}" for number in range(1, 13))
    new = old.replace("line 1\n", "LINE 1\n").replace("line 12", "LINE 12")

    shown = diff(old, new, 1, 1).split("\n")

    assert shown[0] == "@@ -1,12 +1,12 @@"
    assert shown[1:3] == ["-line 1", "+LINE 1"]
    assert shown[3:-2] == [f" line {number}" for number in range(2, 12)]
    assert shown[-2:] == ["-line 12", "+LINE 12"]


def test_a_removed_region_is_a_diff_that_removes_each_line():
    assert diff("x\ny\nz", "", 1, 1) == "@@ -1,3 +1,0 @@\n-x\n-y\n-z"


def test_a_diff_header_counts_from_the_first_file_line_of_each_region():
    assert diff("a\nb\nc", "a\nb\nX", 40, 40).split("\n")[0] == "@@ -40,3 +40,3 @@"


def test_a_diff_header_of_a_moved_region_starts_at_each_regions_own_line():
    assert diff("a\nb\nc", "a\nb\nX", 40, 42).split("\n")[0] == "@@ -40,3 +42,3 @@"


def test_a_diff_header_of_a_one_line_region_counts_from_its_own_line():
    assert diff("x", "y", 40, 42).split("\n")[0] == "@@ -40 +42 @@"


def test_a_diff_header_of_a_gone_region_has_no_new_lines_at_its_old_first_line():
    assert diff("x\ny\nz", "", 40, 40) == "@@ -40,3 +40,0 @@\n-x\n-y\n-z"


def test_a_diff_of_two_equal_texts_is_empty():
    assert diff("a\nb", "a\nb", 1, 1) == ""


def test_a_diff_splits_the_text_at_each_newline_alone():
    assert diff("a\x0cb\rc", "a\x0cb\rd", 1, 1) == "@@ -1 +1 @@\n-a\x0cb\rc\n+a\x0cb\rd"


def test_a_diff_keeps_a_blank_line_as_a_line():
    assert diff("a\n\nb", "a\n\nB", 1, 1) == "@@ -1,3 +1,3 @@\n a\n \n-b\n+B"
