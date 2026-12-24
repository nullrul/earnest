"""Tests for earnest.index: the ID and tag grammar, the Near-miss fixes, Reference resolution and Regions."""

from dataclasses import replace

import pytest

from earnest.index import Id, Item, Line, Link, Region, Source, build_index, line_count, split_lines
from earnest.specs import Specs


def test_lines_split_at_each_newline_alone_as_git_counts_them():
    assert split_lines("a\rb\x0bc\x0cd\x1ce\x85f\ng\n") == (Line(1, "a\rb\x0bc\x0cd\x1ce\x85f"), Line(2, "g"))
    assert split_lines("a\n\nb") == (Line(1, "a"), Line(2, ""), Line(3, "b"))
    assert split_lines("") == ()


@pytest.mark.parametrize(("data", "count"), [(b"", 0), (b"a", 1), (b"a\n", 1), (b"a\n\nb", 3), (b"a\rb\x0cc\n", 1)])
def test_the_line_count_of_bytes_is_the_number_of_lines_they_split_into(data, count):
    assert line_count(data) == len(split_lines(data.decode())) == count


def comments(*lines):
    return Source("src/a.py", tuple(Line(number, text) for number, text in lines))


def tagged(*lines):
    """Return the index of one comment line per argument, numbered from 1."""
    return build_index(Specs(), [comments(*enumerate(lines, 1))])


@pytest.mark.parametrize(
    ("tag", "kind", "target"),
    [
        ("# [itest->shop-req-1]", "itest", Id("shop", "req", 1)),
        ("# [utest->my-shop-req-12]", "utest", Id("my-shop", "req", 12)),
        ("# [ itest -> shop-scn-7 ]", "itest", Id("shop", "scn", 7)),
        ("# [itest->s2-req-999999999]", "itest", Id("s2", "req", 999999999)),
    ],
)
def test_a_well_formed_tag_links_its_target_from_its_artifact_type(tag, kind, target):
    index = tagged(tag)
    assert index.links == (Link(kind, target, "src/a.py", 1),)
    assert index.near_misses == ()


def test_a_tag_is_an_id_by_its_project_kind_and_number_and_is_written_back_as_it_came():
    assert str(Id("shop", "req", 12)) == "shop-req-12"
    assert Id("shop", "req", 12).key == Id("other", "req", 12).key == ("req", 12)


def test_several_tags_on_one_line_each_link():
    index = tagged("# see [itest->shop-req-2] and [ utest -> shop-req-1 ]")
    assert [(link.type, str(link.target)) for link in index.links] == [
        ("itest", "shop-req-2"),
        ("utest", "shop-req-1"),
    ]


@pytest.mark.parametrize(
    ("tag", "fix"),
    [
        ("# [itest->shop-req-1~1]", "remove `~` and the revision: write the ID as `<project>-<req|scn>-<number>`"),
        ("# [itest->shop-scn-12~3]", "remove `~` and the revision: write the ID as `<project>-<req|scn>-<number>`"),
        ("# [itest->shop-req-feat-1]", "write `req` or `scn` between the project and the number"),
        ("# [itest->Shop-req-1]", "write the ID in lower case"),
        ("# [itest->shop-req-01]", "without a leading zero"),
        ("# [itest->shop-req-0]", "without a leading zero"),
        ("# [itest->shop-req-]", "rewrite it as `<project>-<req|scn>-<number>`"),
        ("# [itest-shop-req-1]", "write `->` between the artifact type and the ID"),
        ("# [ itest-shop-req-1 ]", "write `->` between the artifact type and the ID"),
        ("# [impel->shop-req-1]", "use `utest` or `itest` as the artifact type"),
        ("# [stest->shop-req-1]", "use `utest` or `itest` as the artifact type"),
        ("# [shop-req-1]", "rewrite it as `[type-><project>-<req|scn>-<number>]`"),
    ],
)
def test_a_tag_that_fails_the_grammar_is_a_near_miss_with_its_fix(tag, fix):
    index = tagged(tag)
    (miss,) = index.near_misses
    assert (miss.path, miss.line, miss.text) == ("src/a.py", 1, tag.removeprefix("# "))
    assert miss.fix.startswith(fix) or fix in miss.fix
    assert index.links == ()


def test_a_number_too_long_to_be_an_int_is_a_near_miss_not_a_crash():
    index = tagged(f"# [itest->shop-req-{'9' * 5000}]")
    assert [miss.line for miss in index.near_misses] == [1]
    assert index.links == ()


def test_a_line_of_bracket_and_arrow_runs_parses_at_once():
    index = tagged("# [" + "->~" * 2000 + " [itest->shop-req-1]")
    assert [str(link.target) for link in index.links] == ["shop-req-1"]


@pytest.mark.parametrize(
    "line",
    [
        "# [impl->shop-req-1]",
        "# [1, 2, 3]",
        "# see items[index - 1]",
        "/** @see shop-req-1 */",
        "# user@host:~/notes",
        "# plain text",
    ],
)
def test_text_that_is_no_bracketed_tag_is_no_candidate(line):
    index = tagged(line)
    assert (index.links, index.near_misses) == ((), ())


def item(number, *, kind="req", project="shop", line=9, path="openspec/specs/a/spec.md"):
    return Item(Id(project, kind, number), path, line)


def test_an_item_keeps_the_steps_of_its_scenarios_and_they_take_no_part_in_its_equality():
    steps = (("- **WHEN** a member acts", "- **THEN** the system answers"), ("- **WHEN** nobody acts",))
    stepped = replace(item(1), steps=steps)
    assert item(1).steps == ()
    assert stepped == item(1)
    assert build_index(Specs(items=(stepped,)), []).defined[("req", 1)].steps == steps


def test_defined_keeps_the_first_item_of_each_kind_and_number():
    first, second = item(1, line=9), item(1, line=22)
    index = build_index(Specs(items=(first, second)), [])
    assert index.items == (first, second)
    assert index.defined[("req", 1)] is first


def test_a_requirement_and_a_scenario_of_one_number_are_two_items():
    index = build_index(Specs(items=(item(1), item(1, kind="scn", line=17))), [])
    assert sorted(index.defined) == [("req", 1), ("scn", 1)]


def test_each_written_id_resolves_once_by_kind_and_number():
    specs = Specs(items=(item(1), item(2, project="other")))
    lines = (
        "# [itest->shop-req-1] [itest->shop-req-1]",
        "# [itest->shop-req-9] [itest->shop-req-9] [itest->shop-req-2] [itest->other-req-2]",
    )
    index = build_index(specs, [comments(*enumerate(lines, 1))])
    first, other = index.defined[("req", 1)], index.defined[("req", 2)]
    assert {str(target): (found.item, found.closest) for target, found in index.resolutions.items()} == {
        "shop-req-1": (first, None),
        "shop-req-9": (None, None),
        "shop-req-2": (None, other),  # the number is another project's: it names no item of this one
        "other-req-2": (other, None),
    }


def test_the_index_carries_the_near_misses_and_problems_and_project_of_the_specs():
    specs = Specs(project="shop")
    index = build_index(specs, [])
    assert (index.project, index.problems, index.near_misses) == ("shop", (), ())


def source(tags, code, count, path="src/a.py"):
    """Return a source with a tag comment at each (line, id), code on the given lines, and count lines in all."""
    lines = tuple(Line(number, f"# [itest->{target}]") for number, target in tags)
    return Source(path, lines, code_lines=frozenset(code), line_count=count)


A, B = Id("shop", "req", 1), Id("shop", "req", 2)


def regions(*sources):
    return build_index(Specs(), list(sources)).regions


# Each region holds the lines whose tests its tag covers.
# [utest->earnest-req-143]
def test_region_runs_from_a_tag_to_the_next_tag():
    found = regions(source([(1, "shop-req-1"), (5, "shop-req-2")], {2, 3, 4, 6, 7}, 8))
    assert found == (Region(A, "src/a.py", 1, 4), Region(B, "src/a.py", 5, 8))


def test_region_of_the_last_tag_ends_at_the_end_of_the_file():
    assert regions(source([(3, "shop-req-1")], {4, 5}, 6)) == (Region(A, "src/a.py", 3, 6),)
    assert regions(source([(3, "shop-req-1")], {4, 5}, 0)) == (Region(A, "src/a.py", 3, 3),)


def test_stacked_tags_share_the_region_that_follows():
    stacked = source([(1, "shop-req-1"), (2, "shop-req-2")], {3, 4}, 5)
    assert regions(stacked) == (Region(A, "src/a.py", 1, 5), Region(B, "src/a.py", 1, 5))
    on_code = source([(1, "shop-req-1"), (2, "shop-req-2")], {1, 3, 4}, 5)  # a code line on the tag's own line
    assert regions(on_code) == (Region(A, "src/a.py", 1, 1), Region(B, "src/a.py", 2, 5))


def test_a_tag_of_the_same_id_ends_the_region_like_any_other():
    found = regions(source([(1, "shop-req-1"), (4, "shop-req-1"), (7, "shop-req-2")], {2, 3, 5, 6, 8, 9}, 9))
    assert found == (Region(A, "src/a.py", 1, 3), Region(A, "src/a.py", 4, 6), Region(B, "src/a.py", 7, 9))


def test_an_id_named_twice_in_one_group_has_one_region():
    assert regions(source([(1, "shop-req-1"), (2, "shop-req-1")], {3}, 3)) == (Region(A, "src/a.py", 1, 3),)


def test_tags_in_different_files_never_share_a_region():
    one = source([(1, "shop-req-1")], {2}, 3, path="src/a.py")
    two = source([(1, "shop-req-1")], {2, 3}, 4, path="src/b.py")
    assert regions(one, two) == (Region(A, "src/a.py", 1, 3), Region(A, "src/b.py", 1, 4))


def test_regions_at_finds_the_regions_of_a_file_that_hold_a_line():
    index = build_index(Specs(), [source([(1, "shop-req-1"), (2, "shop-req-2"), (6, "shop-req-3")], {3, 4, 7}, 8)])
    assert index.regions_at("src/a.py", 3) == (Region(A, "src/a.py", 1, 5), Region(B, "src/a.py", 1, 5))
    assert index.regions_at("src/a.py", 7) == (Region(Id("shop", "req", 3), "src/a.py", 6, 8),)
    assert index.regions_at("src/b.py", 3) == ()
    assert build_index(Specs(), [source([(3, "shop-req-1")], {4}, 4)]).regions_at("src/a.py", 2) == ()
