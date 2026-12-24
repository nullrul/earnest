"""Run pytest on tests of every form below a tag: each is required, or the check names it at the tag and stops."""

import json
from types import SimpleNamespace

import pytest

from earnest import adapters, coverage, evidence, pytest_observer, pytest_runner
from earnest.collection import Collected, Starts
from earnest.index import Id, Item, build_index
from earnest.specs import Specs
from tests.sarif import write


TESTS = "tests/test_shop.py"
BINDING = "sha256:" + "a" * 64
PLAIN = "def test_total():\n    assert total() == 1\n\n\n"
TAG = "# [utest->shop-req-1]\n"
HEAD = "import unittest\n\nimport pytest\n\nfrom shop import total\n\n\n"
SKIPPED = '@pytest.mark.skip(reason="broken")\n'
PLAIN_ITEMS = (Item(Id("shop", "req", 1), "openspec/specs/shop/spec.md", 9),)


def checked(root, text, *, items=PLAIN_ITEMS, **files):
    """Measure a project with one requirement and these tests, and validate its evidence as `earnest check` does."""
    write(root, "conftest.py", "")  # puts the project on the import path
    write(root, "shop.py", "def total():\n    return 1\n")
    for path, content in {TESTS: text, **files}.items():
        write(root, path, content)
    index = build_index(Specs(items=items, project="shop"), adapters.scan(root))
    required = evidence.required_cases(root, index)
    measured = coverage.discover(root, index, required)
    return evidence.validate(root, evidence.input_version(root), required, measured)


def line_of(text, part):
    return text[: text.index(part)].count("\n") + 1


# Each form that pytest collects and no tag binds, with the name pytest gives it and the text of the line it starts on.
FORMS = {
    "TestCase of another name": (
        f"class CartCase(unittest.TestCase):\n    {SKIPPED}    def test_cart(self):\n        assert total() == 2\n",
        "CartCase::test_cart",
        "def test_cart",
    ),
    "runTest": (
        "class CartCase(unittest.TestCase):\n    def runTest(self):\n        assert total() == 1\n",
        "CartCase::runTest",
        "def runTest",
    ),
    "below if": (f"if total():\n    {SKIPPED}    def test_cart():\n        pass\n", "test_cart", "def test_cart"),
    "below try": (
        "try:\n    import missing\nexcept ImportError:\n    def test_cart():\n        assert total() == 1\n",
        "test_cart",
        "def test_cart",
    ),
    "async below if": (
        f"if total():\n    {SKIPPED}    async def test_cart():\n        pass\n",
        "test_cart",
        "async def test_cart",
    ),
    "nested class": (
        "class TestCart:\n    class TestFull:\n        def test_cart(self):\n            assert total() == 1\n",
        "TestCart::TestFull::test_cart",
        "def test_cart",
    ),
    "below if in a class": (
        "class TestCart:\n    if total():\n        def test_cart(self):\n            assert total() == 1\n",
        "TestCart::test_cart",
        "def test_cart",
    ),
    "assigned": ("test_cart = lambda: None\n", "test_cart", "test_cart ="),
    "assigned in a class": (
        "def check(self):\n    assert total() == 1\n\n\nclass TestCart:\n    test_cart = check\n",
        "TestCart::test_cart",
        "test_cart =",
    ),
    "parametrized below if": (
        'if total():\n    @pytest.mark.parametrize("size", [1, 2])\n    def test_cart(size):\n        assert total()\n',
        "test_cart",
        "def test_cart",
    ),
}


# [utest->earnest-req-183]
@pytest.mark.parametrize(("form", "name", "start"), FORMS.values(), ids=FORMS)
def test_a_collected_test_of_another_form_is_named_at_its_tag_and_stops_the_check(tmp_path, form, name, start):
    text = HEAD + TAG + PLAIN + form
    result = checked(tmp_path, text)
    assert result.blocked
    (finding,) = result.findings
    assert (finding.path, finding.line, finding.rule) == (TESTS, line_of(text, TAG), "earnest/evidence-failed")
    assert f"pytest collects {TESTS}::{name}, which starts at {TESTS}:{line_of(text, start)}, below" in finding.message


# [utest->earnest-req-183]
@pytest.mark.parametrize("form", [form for form, _, _ in FORMS.values()], ids=FORMS)
def test_a_test_of_another_form_above_the_first_tag_stops_nothing(tmp_path, form):
    assert checked(tmp_path, HEAD + form + "\n\n" + TAG + PLAIN) == evidence.Validation(False, (), {})


# [utest->earnest-req-183]
def test_a_test_that_a_class_inherits_starts_at_that_class(tmp_path):
    base = "class Contract:\n    def test_cart(self):\n        assert total() == 1\n\n\n"
    child = "class TestCart(Contract):\n    pass\n\n\n"
    above, below = HEAD + base + child + TAG + PLAIN, HEAD + base + TAG + PLAIN + child
    assert not checked(tmp_path / "above", above).blocked
    (finding,) = checked(tmp_path / "below", below).findings
    assert f"TestCart::test_cart, which starts at {TESTS}:{line_of(below, 'class TestCart')}, below" in finding.message


# [utest->earnest-req-183]
def test_the_tagged_code_of_a_test_that_another_file_collects_is_not_left_out(tmp_path):
    contract = f"from shop import total\n\n\n{TAG}{PLAIN}class Contract:\n    def test_cart(self):\n        pass\n"
    cart = "from tests.test_contract import Contract\n\n\nclass TestCart(Contract):\n    pass\n"
    write(tmp_path, "tests/__init__.py", "")
    (finding,) = checked(tmp_path, cart, **{"tests/test_contract.py": contract}).findings
    assert (finding.path, finding.line) == ("tests/test_contract.py", 4)
    assert f"{TESTS}::TestCart::test_cart, which starts at tests/test_contract.py:10, below" in finding.message


# [utest->earnest-req-183]
@pytest.mark.parametrize(
    "form",
    [
        'globals()["test_" + "cart"] = lambda: None\n',
        'class TestCart:\n    pass\n\n\nsetattr(TestCart, "test_cart", lambda self: None)\n',
        "from tests.checks import *\n",
    ],
    ids=["module", "class", "star import"],
)
def test_a_test_whose_start_the_file_does_not_show_stops_the_check_even_above_the_tag(tmp_path, form):
    write(tmp_path, "tests/__init__.py", "")
    text = HEAD + form + "\n\n" + TAG + PLAIN
    result = checked(tmp_path, text, **{"tests/checks.py": "def test_cart():\n    pass\n"})
    (finding,) = result.findings
    assert (finding.path, finding.line) == (TESTS, line_of(text, TAG))
    assert "test_cart, which starts at a line that Earnest cannot find, maybe below a tag" in finding.message


# [utest->earnest-req-183]
def test_the_names_that_the_pytest_settings_add_are_tests_too(tmp_path):
    settings = "[pytest]\npython_functions = test_* check_*\npython_classes = Test *Suite\n"
    more = "def check_cart():\n    pass\n\n\nclass CartSuite:\n    def test_cart(self):\n        pass\n"
    found = checked(tmp_path, HEAD + TAG + PLAIN + more, **{"pytest.ini": settings}).findings
    assert [each.message.partition("collects ")[2].partition(",")[0] for each in found] == [
        f"{TESTS}::check_cart",
        f"{TESTS}::CartSuite::test_cart",
    ]


# [utest->earnest-req-183]
def test_every_tag_of_the_group_above_names_the_test(tmp_path):
    text = f"{HEAD}{TAG}# [utest->shop-req-1]\n{PLAIN}if total():\n    def test_cart():\n        pass\n"
    assert [each.line for each in checked(tmp_path, text).findings] == [line_of(text, TAG), line_of(text, TAG) + 1]


# [utest->earnest-req-183]
def test_a_deselected_parameter_of_a_required_test_is_a_missing_case(tmp_path):
    text = (
        HEAD + TAG + '@pytest.mark.parametrize("size", [1, pytest.param(2, marks=pytest.mark.slow)])\n'
        "def test_total(size):\n    assert total() == 1\n"
    )
    settings = "[pytest]\naddopts = -m 'not slow'\nmarkers = slow\n"
    (finding,) = checked(tmp_path, text, **{"pytest.ini": settings}).findings
    assert f"required test {TESTS}::test_total[2]: missing result" in finding.message


FEATURE = "Feature: Shop\n\n  @shop-scn-1\n  Scenario: Pay\n    Then it works\n"
STEPS = (
    "import pytest\nfrom pytest_bdd import scenario, scenarios, then\n\nfrom shop import total\n\n\n"
    '@then("it works")\ndef works():\n    assert total() == 1\n\n\n'
)
LINKED = (
    Item(Id("shop", "req", 1), "openspec/specs/shop/spec.md", 9, scenario_ids=("shop-scn-1",)),
    Item(Id("shop", "scn", 1), "openspec/specs/shop/spec.md", 12, name="Pay"),
)


# [utest->earnest-req-183]
def test_a_scenario_that_ran_and_matched_by_its_id_needs_no_tag(tmp_path):
    text = f'{STEPS}{TAG}{PLAIN}scenarios("shop.feature")\n'
    assert not checked(tmp_path, text, items=LINKED, **{"tests/shop.feature": FEATURE}).blocked


# [utest->earnest-req-183]
def test_a_skipped_second_binding_of_a_satisfied_scenario_is_named(tmp_path):
    again = f'if total():\n    {SKIPPED}    @scenario("shop.feature", "Pay")\n    def test_again():\n        pass\n'
    text = f"{STEPS}{TAG}{PLAIN}{again}"
    bound = f'{STEPS}@scenario("shop.feature", "Pay")\ndef test_pay():\n    pass\n'
    files = {"tests/shop.feature": FEATURE, "tests/test_pay.py": bound}
    (finding,) = checked(tmp_path, text, items=LINKED, **files).findings
    assert f"{TESTS}::test_again, which starts at {TESTS}:{line_of(text, 'def test_again')}, below" in finding.message


# [utest->earnest-req-183]
def test_a_test_cannot_pass_itself_off_as_a_scenario(tmp_path):
    fake = (
        "if total():\n    def test_again():\n        pass\n\n"
        '    test_again.__scenario__ = type("S", (), {"feature": type("F", (), {"filename": "tests/shop.feature"})})\n'
    )
    text = f'{STEPS}scenarios("shop.feature")\n\n\n{TAG}{PLAIN}{fake}'
    (finding,) = checked(tmp_path, text, items=LINKED, **{"tests/shop.feature": FEATURE}).findings
    assert f"{TESTS}::test_again, which starts at" in finding.message


# [utest->earnest-req-183]
@pytest.mark.parametrize("line", [-1, None])
def test_an_item_for_a_whole_file_has_no_place_and_stops_nothing(tmp_path, line):
    conftest = (
        "import pytest\n\n\nclass Lint(pytest.Item):\n    def runtest(self):\n        pass\n\n"
        f"    def reportinfo(self):\n        return self.path, {line}, 'lint'\n\n\n"
        "class Whole(pytest.File):\n    def collect(self):\n        yield Lint.from_parent(self, name='lint')\n\n\n"
        "def pytest_collect_file(file_path, parent):\n    if file_path.name == 'test_shop.py':\n"
        "        return Whole.from_parent(parent, path=file_path)\n"
    )
    assert checked(tmp_path, HEAD + TAG + PLAIN, **{"conftest.py": conftest}) == evidence.Validation(False, (), {})


# [utest->earnest-req-183]
def test_a_lone_carriage_return_moves_no_test_out_of_its_region(tmp_path):
    text = f"NOTE = 1\r\rMORE = 2\r\r\n{HEAD}{TAG}{PLAIN}{SKIPPED}def test_last():\n    pass\n"
    (finding,) = checked(tmp_path / "plain", text).findings
    assert f"required test {TESTS}::test_last: setup skipped" in finding.message
    nested = text.replace(
        "def test_last():\n    pass", "class TestA:\n    class TestB:\n        def test_last(self): pass"
    )
    (finding,) = checked(tmp_path / "nested", nested.replace(SKIPPED, "")).findings
    assert (
        f"test_last, which starts at {TESTS}:{line_of(nested.replace(SKIPPED, ''), 'def test_last')}, "
        in finding.message
    )


# [utest->earnest-req-183]
def test_a_tagged_test_that_is_collected_again_is_said_to_be_shared(tmp_path):
    write(tmp_path, "tests/__init__.py", "")
    base = "class TestBase:\n    def test_cart(self):\n        assert total() == 1\n\n\n"
    child = "class TestChild(TestBase):\n    pass\n"
    other = "from tests.test_shop import test_total\n"
    found = checked(tmp_path, HEAD + TAG + PLAIN + base + child, **{"tests/test_other.py": other}).findings
    assert [each.message.partition("It is ")[2].partition(" again")[0] for each in found] == [
        f"{TESTS}::test_total",
        f"{TESTS}::TestBase::test_cart",
    ]


# [utest->earnest-req-183]
def test_a_doctest_below_a_tag_is_named_and_one_above_is_not(tmp_path):
    doctest = 'def example():\n    """Show it.\n\n    >>> 1\n    1\n    """\n\n\n'
    settings = {"pytest.ini": "[pytest]\naddopts = --doctest-modules\n"}
    assert not checked(tmp_path / "above", HEAD + doctest + TAG + PLAIN, **settings).blocked
    (finding,) = checked(tmp_path / "below", HEAD + TAG + PLAIN + doctest, **settings).findings
    assert "test_shop.example, which starts at tests/test_shop.py:" in finding.message


# [utest->earnest-req-183]
def test_a_file_that_cannot_be_read_shows_no_start(tmp_path):
    write(tmp_path, "tests/test_bad.py", "def test_a(:\n")
    starts = Starts(tmp_path)
    for path in ("tests/test_bad.py", "tests/test_gone.py"):
        assert starts.of(Collected(f"{path}::test_a", ("test_a",), ())) == (set(), False)


# [utest->earnest-req-183]
def test_a_case_that_a_hook_adds_or_renames_is_recorded_under_its_last_name(tmp_path, monkeypatch):
    report = tmp_path / "collected.jsonl"
    for name, value in {"BINDING": BINDING, "COLLECTED": str(report), "ROOT": str(tmp_path)}.items():
        monkeypatch.setitem(pytest_observer._SETTINGS, f"PYTEST_EARNEST_{name}", value)
    monkeypatch.setattr(pytest_observer, "_COLLECTED", [])
    config = SimpleNamespace(rootpath=tmp_path)
    first, added = (
        SimpleNamespace(nodeid=node, path=tmp_path / "a.txt", location=("a.txt", None, ""), config=config)
        for node in ("a.txt::one", "a.txt::two")
    )
    pytest_observer.pytest_itemcollected(first)
    first.nodeid = "a.txt::renamed"
    pytest_observer.pytest_collection_finish(SimpleNamespace(items=[first, added]))
    found = pytest_runner.read_collected(report, BINDING, "sub")
    assert found == (Collected("sub/a.txt::renamed", (), ()), Collected("sub/a.txt::two", (), ()))
    with pytest.raises(evidence.EvidenceError, match="cannot read which tests pytest collected"):
        pytest_runner.read_collected(report, "another run")


# [utest->earnest-req-183]
def test_a_case_that_ran_without_a_collection_record_is_refused(tmp_path, monkeypatch):
    write(tmp_path, TESTS, "def test_a():\n    pass\n")
    monkeypatch.setattr(pytest_runner, "read_collected", lambda *_: ())
    with pytest.raises(evidence.EvidenceError, match=f"pytest ran {TESTS}::test_a, but did not report"):
        pytest_runner.run(tmp_path, [], BINDING)


def test_a_collection_record_without_names_is_refused(tmp_path):
    write(tmp_path, "collected.jsonl", json.dumps({"binding": BINDING, "node": "a.py::test_a"}))
    with pytest.raises(evidence.EvidenceError, match="names"):
        pytest_runner.read_collected(tmp_path / "collected.jsonl", BINDING)
