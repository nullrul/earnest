"""Name each unbound test at its own line, also where a file binds names in less common ways."""

import pytest

from earnest import evidence
from earnest.collection import Collected, Starts
from tests.sarif import write
from tests.unit.test_collected_tests import HEAD, PLAIN, TAG, TESTS, checked, line_of


CHECKS = "tests/checks.py"


def named_at(root, text, name, start, **files):
    """Check the project, and require that its one error names the test at the tag and the line it starts on."""
    write(root, "tests/__init__.py", "")
    (finding,) = checked(root, text, **files).findings
    assert (finding.path, finding.line) == (TESTS, line_of(text, TAG))
    assert f"pytest collects {TESTS}::{name}, which starts at {TESTS}:{line_of(text, start)}, below" in finding.message
    return finding


# [utest->earnest-req-183]
def test_another_test_that_only_shares_the_name_of_a_tagged_one_is_not_called_the_same(tmp_path):
    other = "class TestCart:\n    class TestFull:\n        def test_total(self):\n            pass\n"
    finding = named_at(tmp_path, HEAD + TAG + PLAIN + other, "TestCart::TestFull::test_total", "def test_total(self)")
    assert "again under another name" not in finding.message
    assert "Earnest binds only a `def test…`" in finding.message


# [utest->earnest-req-183]
def test_an_invalid_escape_in_a_test_file_does_not_hide_where_its_test_starts(tmp_path):
    text = HEAD + 'NOTE = "\\d"\n\n\n' + TAG + PLAIN + "if total():\n    def test_cart():\n        pass\n"
    named_at(tmp_path, text, "test_cart", "def test_cart")


# [utest->earnest-req-183]
@pytest.mark.parametrize(
    ("path", "source"),
    [("tests/test_deep.py", "x = 1" + " + 1" * 100_000 + "\n"), ("tests/test_\0.py", None)],
    ids=["nested too deeply to parse", "a name that no file can have"],
)
def test_a_file_that_python_refuses_to_read_shows_no_start(tmp_path, path, source):
    if source is not None:
        write(tmp_path, path, source)
    assert Starts(tmp_path).of(Collected(f"{path}::test_a", ("test_a",), ())) == (set(), False)


# [utest->earnest-req-183]
def test_a_decorated_test_of_another_file_starts_at_its_def(tmp_path):
    decorated = '    @pytest.mark.parametrize("size", [1])\n    def test_cart(self, size):\n        pass\n'
    contract = f"import pytest\n\nfrom shop import total\n\n\n{TAG}{PLAIN}class Contract:\n{decorated}"
    cart = "from tests.test_contract import Contract\n\n\nclass TestCart(Contract):\n    pass\n"
    write(tmp_path, "tests/__init__.py", "")
    (finding,) = checked(tmp_path, cart, **{"tests/test_contract.py": contract}).findings
    assert (finding.path, finding.line) == ("tests/test_contract.py", line_of(contract, TAG))
    start = line_of(contract, "def test_cart")
    assert f"{TESTS}::TestCart::test_cart, which starts at tests/test_contract.py:{start}, below" in finding.message


# [utest->earnest-req-183]
def test_a_test_whose_name_was_a_class_before_is_named_at_its_def(tmp_path):
    both = "if total():\n    class test_cart:\n        pass\n\n    def test_cart():\n        pass\n"
    named_at(tmp_path, HEAD + TAG + PLAIN + both, "test_cart", "def test_cart")


# [utest->earnest-req-183]
def test_a_class_of_tests_that_is_imported_below_a_tag_is_named_at_its_import(tmp_path):
    text = HEAD + TAG + PLAIN + "from tests.checks import TestCart\n"
    checks = "class TestCart:\n    def test_cart(self):\n        pass\n"
    named_at(tmp_path, text, "TestCart::test_cart", "from tests.checks", **{CHECKS: checks})


# [utest->earnest-req-183]
def test_a_test_that_is_imported_under_its_own_name_is_named_at_its_import(tmp_path):
    text = HEAD + TAG + PLAIN + "from tests.checks import test_cart\n"
    named_at(tmp_path, text, "test_cart", "from tests.checks", **{CHECKS: "def test_cart():\n    pass\n"})


# [utest->earnest-req-183]
def test_an_inherited_test_of_a_nested_class_starts_at_that_class(tmp_path):
    base = "class Contract:\n    def test_cart(self):\n        assert total() == 1\n\n\n"
    nested = "class TestCart:\n    class TestFull(Contract):\n        pass\n\n\n"
    assert checked(tmp_path / "above", HEAD + base + nested + TAG + PLAIN) == evidence.Validation(False, (), {})
    below = HEAD + base + TAG + PLAIN + nested
    named_at(tmp_path / "below", below, "TestCart::TestFull::test_cart", "class TestFull")


# [utest->earnest-req-183]
def test_other_names_of_a_file_are_not_where_an_assigned_test_starts(tmp_path):
    text = f"{HEAD}test_cart = lambda: None\n\n\n{TAG}{PLAIN}LIMIT = 2\nAGAIN = test_cart\n"
    assert checked(tmp_path, text) == evidence.Validation(False, (), {})
