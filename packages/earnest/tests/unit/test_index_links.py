"""Which tests the tags of a file give a requirement, and what Earnest says about a tag or a hint."""

from dataclasses import replace

import pytest

from earnest import adapters, evidence, structural
from earnest.index import BddScenario, Id, Item, Line, Source, build_index
from earnest.specs import Specs
from tests.judge_support import answer, ask, index, one, stub, write_code
from tests.sarif import write


TESTS = "test_shop.py"


def item(number, *, kind="req", name="", scenario_ids=()):
    return Item(Id("shop", kind, number), "openspec/specs/shop/spec.md", 9, name=name, scenario_ids=scenario_ids)


def scanned(root, text):
    """Write one test file and index it with two requirements of the project shop."""
    write(root, TESTS, text)
    return build_index(Specs(items=(item(1), item(2)), project="shop"), adapters.scan(root))


def bound(root, index, number):
    """Return the names of the tests that the tags of a requirement make required."""
    return [node.partition("::")[2] for node in evidence.tagged_tests(root, index, [("req", number)])]


def comment(text):
    return Source(TESTS, (Line(1, text),))


STACKED = """\
import shop


# [utest->shop-req-1]
# The same test shows the second requirement.

# [utest->shop-req-2]
def test_total():
    assert shop.total() == 1
"""

REPEATED = """\
# [utest->shop-req-1]
def test_one():
    pass


# [utest->shop-req-1]
def test_two():
    pass
"""


# [utest->earnest-req-33]
# [utest->earnest-req-143]
@pytest.mark.parametrize(
    ("text", "first", "second"),
    [
        pytest.param(STACKED, ["test_total"], ["test_total"], id="tags with no code between them"),
        pytest.param(REPEATED, ["test_one", "test_two"], [], id="two tags of one requirement in a row"),
    ],
)
def test_every_test_under_a_tag_of_a_requirement_is_one_it_requires(tmp_path, text, first, second):
    index = scanned(tmp_path, text)
    assert (bound(tmp_path, index, 1), bound(tmp_path, index, 2)) == (first, second)


TWO_KINDS = """\
# [utest->shop-req-1]
def test_part():
    pass


# [itest->shop-req-1]
def test_whole():
    pass
"""


# [utest->earnest-req-143]
def test_a_tag_covers_no_test_below_a_tag_of_another_type_for_the_same_requirement(tmp_path):
    write(tmp_path, TESTS, TWO_KINDS)
    specs = Specs(items=(replace(item(1), needs=("utest", "itest")),), project="shop")
    required = evidence.required_cases(tmp_path, build_index(specs, adapters.scan(tmp_path)))
    assert [(case.kind, case.node) for case in required] == [
        ("utest", f"{TESTS}::test_part"),
        ("itest", f"{TESTS}::test_whole"),
    ]


NEIGHBOURS = """\
# [utest->shop-req-1]
def test_one():
    pass


# [utest->shop-req-2]
def test_two():
    pass
"""

BETWEEN = """\
# [utest->shop-req-1]
def test_one(): pass
def test_two(): pass  # [utest->shop-req-2]
# [utest->shop-req-1]
def test_three(): pass
"""


# [utest->earnest-req-128]
@pytest.mark.parametrize(
    ("text", "first", "second"),
    [
        pytest.param(NEIGHBOURS, ["test_one"], ["test_two"], id="one tag above each test"),
        pytest.param(BETWEEN, ["test_one", "test_three"], ["test_two"], id="one line of another requirement between"),
    ],
)
def test_a_requirement_does_not_own_the_tests_under_another_requirements_tag(tmp_path, text, first, second):
    index = scanned(tmp_path, text)
    assert (bound(tmp_path, index, 1), bound(tmp_path, index, 2)) == (first, second)


# [utest->earnest-req-127]
def test_a_test_in_a_file_without_a_tag_is_linked_to_nothing(tmp_path):
    write(tmp_path, "test_other.py", "def test_other():\n    pass\n")
    index = scanned(tmp_path, NEIGHBOURS)
    assert bound(tmp_path, index, 1) == ["test_one"]
    assert index.regions_at("test_other.py", 1) == ()


# [utest->earnest-req-43]
def test_a_scenario_listed_by_two_requirements_traces_neither():
    case = BddScenario("tests/shop.feature", 3, "Pay", (Line(2, "shop-scn-1"),), ())
    items = (
        item(1, scenario_ids=("shop-scn-1",)),
        item(2, scenario_ids=("shop-scn-1",)),
        item(1, kind="scn", name="Pay"),
    )
    tags = comment("[utest->shop-req-1] [utest->shop-req-2]")
    index = build_index(Specs(items=items, project="shop"), [tags, Source(case.path, (), scenarios=(case,))])
    assert [pair.parent for pair in index.pairing.pairs] == [None]
    assert structural.traced(index) == {"shop-req-1": "untraced", "shop-req-2": "untraced"}


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("tag", "fix"),
    [
        ("[impel->shop-req-1]", "use `utest` or `itest` as the artifact type"),
        ("[utest->Shop-req-1]", "write the ID in lower case"),
    ],
)
def test_a_tag_with_a_fault_is_told_how_to_write_it(tag, fix):
    index = build_index(Specs(project="shop"), [comment(tag)])
    assert [finding.message for finding in structural.check(index)] == [f"`{tag}` does not parse: {fix}"]


# [utest->earnest-req-15]
def test_the_tag_to_add_keeps_the_items_id_while_the_project_has_no_name():
    (gap,) = structural.check(build_index(Specs(items=(item(1),)), []))
    assert gap.message.endswith("tag a unit test that verifies it with `[utest->shop-req-1]`")


# [utest->earnest-req-2]
def test_a_verdict_about_a_last_line_without_a_newline_is_a_warning_at_that_line(tmp_path):
    write_code(tmp_path)
    write(tmp_path, "src/a.py", "def greet():\n    pass\n\ndef leave():\n    pass")
    verdicts = {"implemented": answer("not-satisfied", file="src/a.py", line=5), "tested": answer()}
    result = ask(index(), stub(tmp_path, {"shop-req-1": verdicts}), tmp_path)
    found = one(result, "earnest/judge-not-satisfied")
    assert (found.path, found.line, found.level) == ("src/a.py", 5, "warning")
