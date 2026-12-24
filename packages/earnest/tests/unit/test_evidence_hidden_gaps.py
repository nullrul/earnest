"""The looks for code that mutmut leaves out, the reading of its mutants, and the small helpers of its runs."""

import json
import os
import subprocess
import sys
import warnings

import pytest

from earnest import adapters, evidence
from earnest.index import Id, Item, Region, build_index
from earnest.specs import Specs
from tests.sarif import write


REQ = "shop-req-1"
CODE = "code.py"
PRAGMA = "  # pragma: no mutate"
DECO = "def deco(f):\n    return f\n\n\n"
ITEMS = Specs(items=(Item(Id("shop", "req", 1), "openspec/specs/a/spec.md", 9),))
TEST_FILE = "tests/test_n.py"


def indexed(root, data):
    """Write one test file with these bytes, and return the index of its tags."""
    (root / "tests").mkdir()
    (root / TEST_FILE).write_bytes(data)
    return build_index(ITEMS, adapters.scan(root))


def tagged(root, data):
    """Return the pytest node ids that the tags of one test file with these bytes give."""
    return evidence.tagged_tests(root, indexed(root, data), {("req", 1)})


# [utest->earnest-req-33]
def test_a_test_file_in_another_encoding_still_gives_its_tests(tmp_path):
    text = f"# -*- coding: latin-1 -*-\n# [utest->{REQ}]\ndef test_one():\n    assert 'é'\n"
    assert tagged(tmp_path, text.encode("latin-1")) == [f"{TEST_FILE}::test_one"]


# [utest->earnest-req-33]
def test_a_byte_order_mark_hides_no_method_of_a_test_class(tmp_path):
    text = f"class TestBox:\n    # [utest->{REQ}]\n    def test_one(self):\n        pass\n"
    assert tagged(tmp_path, text.encode("utf-8-sig")) == [f"{TEST_FILE}::TestBox::test_one"]


# [utest->earnest-req-33]
def test_only_top_level_tests_and_the_methods_of_test_classes_are_tests(tmp_path):
    top = "def test_first():\n    pass\n\n\n"
    cases = "class TestBox:\n    def test_one(self):\n        pass\n\n\n"
    helper = "class Box:\n    def test_two(self):\n        pass\n"
    found = tagged(tmp_path, f"# [utest->{REQ}]\n{top}{cases}{helper}".encode())
    assert found == [f"{TEST_FILE}::TestBox::test_one", f"{TEST_FILE}::test_first"]


# [utest->earnest-req-33]
def test_a_test_file_with_a_syntax_error_still_names_the_tagged_tests(tmp_path):
    before = "def test_before():\n    pass\n\n\n"
    top = "def test_first():\n    pass\n\n\n"
    cases = "class TestBox:\n    def test_one(self):\n        pass\n\n\n"
    after = "# [utest->shop-req-2]\ndef test_after(:\n    pass\n"
    found = tagged(tmp_path, f"{before}# [utest->{REQ}]\n{top}{cases}{after}".encode())
    assert found == [f"{TEST_FILE}::TestBox::test_one", f"{TEST_FILE}::test_first"]


# [utest->earnest-req-33]
def test_a_test_file_with_an_unknown_escape_gives_its_tests_without_a_warning(tmp_path):
    index = indexed(tmp_path, f'# [utest->{REQ}]\ndef test_one():\n    assert "\\d"\n'.encode())
    # Recorded, not raised: a raised warning would be a SyntaxError, which the line scan hides.
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        assert evidence.tagged_tests(tmp_path, index, {("req", 1)}) == [f"{TEST_FILE}::test_one"]
    assert seen == []


def hidden(root, files, regions=None):
    """Look for what mutmut leaves out of files, all of whose lines are measured unless regions are given."""
    for path, text in files.items():
        write(root, path, text)
    if regions is None:
        regions = [(path, 1, len(text.splitlines())) for path, text in files.items()]
    return evidence._hidden(root, [Region(Id("shop", "req", 1), *each) for each in regions])


def places(found):
    pragmas, _ = found
    return [(path, line) for path, line, _ in pragmas]


def functions(found):
    """Return the name and lines of each decorated function, in the order of their lines."""
    _, decorated = found
    return [(name, lines) for _, (name, lines) in sorted(decorated.items())]


ONE_HIDDEN = f"def f(n):\n    return n + 1{PRAGMA}\n"


# [utest->earnest-req-67]
def test_a_file_with_a_byte_order_mark_is_searched_for_pragmas(tmp_path):
    assert places(hidden(tmp_path, {CODE: f"\ufeff{ONE_HIDDEN}"})) == [(CODE, 2)]


# [utest->earnest-req-67]
def test_the_pragmas_of_every_file_are_reported_on_its_own_measured_lines(tmp_path):
    source = f"def f(n):\n    a = n + 1{PRAGMA}\n    return a + 2{PRAGMA}\n"
    found = hidden(tmp_path, {"one.py": source, "two.py": source}, [("one.py", 2, 2), ("two.py", 3, 3)])
    assert places(found) == [("one.py", 2), ("two.py", 3)]


# [utest->earnest-req-67]
def test_only_the_measured_lines_are_reported(tmp_path):
    source = f"def f(n):\n    a = n + 1{PRAGMA}\n    b = a + 2{PRAGMA}\n    return b + 3{PRAGMA}\n"
    assert places(hidden(tmp_path, {CODE: source}, [(CODE, 3, 3)])) == [(CODE, 3)]


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ("def f(n): return n + 1  # pragma: no cover\n", [1]),
        ("def f(n):\n    return n + 1  # pragma: no cover", [2]),
        ('def f(n):\n    return n + 1, "# pragma: no cover"  # no pragma\n', []),
    ],
    ids=["first line", "last line without a newline", "another comment and a string"],
)
def test_no_cover_is_found_on_the_lines_that_it_excludes(tmp_path, source, lines):
    pragmas, _ = hidden(tmp_path, {CODE: source})
    assert [line for _, line, _ in pragmas] == lines
    assert all(does.startswith("no cover` comment excludes code here") for _, _, does in pragmas)
    assert all(does.endswith("move the pragma to lines that no test runs, or remove it") for _, _, does in pragmas)


# A warning would fail the test, as any warning here does.
# [utest->earnest-req-67]
def test_no_cover_is_found_in_a_file_with_an_unknown_escape_without_a_warning(tmp_path):
    source = 'def f():\n    return "\\d"  # pragma: no cover\n'
    assert places(hidden(tmp_path, {CODE: source})) == [(CODE, 2)]


# [utest->earnest-req-67]
def test_a_pythonpath_of_the_caller_does_not_change_the_search(tmp_path, monkeypatch):
    write(tmp_path, "other/mutmut/__init__.py", "raise ImportError('not the installed mutmut')\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "other"))
    assert places(hidden(tmp_path, {CODE: ONE_HIDDEN})) == [(CODE, 2)]


# [utest->earnest-req-67]
def test_the_search_does_not_join_a_coverage_run_that_is_going(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    write(tmp_path, "rc", f"[run]\ndata_file = {data / 'measured'}\n")
    monkeypatch.setenv("COVERAGE_PROCESS_START", str(tmp_path / "rc"))
    assert places(hidden(tmp_path, {CODE: ONE_HIDDEN})) == [(CODE, 2)]
    assert list(data.iterdir()) == []


# [utest->earnest-req-106]
def test_a_search_that_times_out_is_an_evidence_error_that_names_the_files(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 0.001)
    with pytest.raises(evidence.EvidenceError, match=r"could not tell what it leaves out of one\.py, two\.py$"):
        hidden(tmp_path, {"one.py": ONE_HIDDEN, "two.py": ONE_HIDDEN})


# [utest->earnest-req-67]
def test_a_measured_file_that_is_gone_is_an_evidence_error_that_names_it(tmp_path):
    with pytest.raises(evidence.EvidenceError, match=r"cannot look for code that mutmut leaves out: .*gone\.py"):
        hidden(tmp_path, {}, [("gone.py", 1, 1)])


# A warning would fail the test, as any warning here does.
# [utest->earnest-req-68]
def test_a_decorator_is_taken_from_a_file_with_an_unknown_escape_without_a_warning():
    source, ((_, name),) = evidence._bare('@deco\ndef f():\n    return "\\d"\n')
    assert (source, name) == ('\ndef f():\n    return "\\d"\n', "f")


NESTED = """\
class Box:
    @{}
    def outer():
        @deco
        def inner():
            return 1 + 1

        return inner
"""


# mutmut changes a function that has one of these decorators alone, so only the one inside it is left out.
# [utest->earnest-req-68]
@pytest.mark.parametrize("kind", ["staticmethod", "classmethod"])
def test_a_decorated_function_inside_a_static_or_class_method_has_its_own_name(tmp_path, kind):
    assert functions(hidden(tmp_path, {CODE: DECO + NESTED.format(kind)})) == [("inner", [10])]


# [utest->earnest-req-68]
def test_a_decorated_function_after_a_static_method_is_still_reported(tmp_path):
    first = "class Box:\n    @staticmethod\n    def size():\n        return 1 + 1\n\n\n"
    second = "class Lid:\n    @deco\n    def lift(self):\n        return 2 + 2\n"
    assert functions(hidden(tmp_path, {CODE: DECO + first + second})) == [("Lid.lift", [14])]


# [utest->earnest-req-68]
def test_each_decorated_function_keeps_its_own_lines(tmp_path):
    method = "class Box:\n    @deco\n    def size(self):\n        return 1 + 1\n\n\n"
    module = "@deco\ndef double(n):\n    return n * 2\n"
    found = hidden(tmp_path, {CODE: DECO + method + module})
    assert functions(found) == [("Box.size", [8]), ("double", [13])]


# The first line is the `@` of a class, which stays, so a search upwards for the `@` of the decorator always ends.
# [utest->earnest-req-68]
def test_a_decorator_written_over_several_lines_is_taken_away_whole_and_no_more():
    plain = "@deco\nclass A:\n    pass\n\n\n"
    source, skipped = evidence._bare(plain + "@(\n    deco\n)\ndef b():\n    return 2\n")
    assert source == plain + "\n\n\ndef b():\n    return 2\n"
    assert skipped == [(range(6, 11), "b")]


MUTATED = """\
# A comment above moves no line.
def total__mutmut_sum(a, b):
    first = a
    return first + b


class Box:
    def size__mutmut_n(self, n):
        return n - 1
"""


def variants(root, source):
    """Return the mutants that the installed mutmut makes of source, as the evidence run reads them."""
    write(root, "setup.cfg", "[mutmut]\nsource_paths = .\n")
    write(root, CODE, source)
    done = subprocess.run(
        [sys.executable, "-I", "-c", evidence._TARGETS, CODE], cwd=root, capture_output=True, text=True, check=True
    )
    text, keys = json.loads(done.stdout)[CODE]
    return evidence._variants(root, CODE, text, keys, REQ)


# [utest->earnest-req-4]
def test_each_mutant_names_its_function_its_line_and_what_it_changes(tmp_path):
    found = variants(tmp_path, MUTATED)
    total, size = ("total__mutmut_sum", 2), ("Box.size__mutmut_n", 8)
    assert sorted((each.change.name, each.change.first, each.line, *each.edit) for each in found) == [
        (*size, 9, "return n - 1", "return n + 1"),
        (*size, 9, "return n - 1", "return n - 2"),
        (*total, 3, "first = a", "first = None"),
        (*total, 4, "return first + b", "return first - b"),
    ]
    first = min((each for each in found if each.line == 3), key=lambda each: each.key)
    assert first.change.original == "def total__mutmut_sum(a, b):\n    first = a\n    return first + b"
    assert first.change.mutated == "def total__mutmut_sum(a, b):\n    first = None\n    return first + b"


# mutmut's fourth mutant has the name that the default holds, which is no part of the change.
# [utest->earnest-req-4]
def test_a_default_that_holds_a_mutants_name_moves_no_line(tmp_path):
    found = variants(tmp_path, 'def f(n, key="x_f__mutmut_4"):\n    a = n\n    return a + 1\n')
    assert [(each.line, each.edit[1]) for each in found if each.key.endswith("__mutmut_4")] == [(3, "return a - 1")]


# A warning would fail the test, as any warning here does.
# [utest->earnest-req-4]
def test_the_mutants_of_a_file_with_an_unknown_escape_are_read_without_a_warning(tmp_path):
    write(tmp_path, "setup.cfg", "[mutmut]\nsource_paths = .\n")
    write(tmp_path, CODE, 'def f(n):\n    a = "\\d"\n    return n + 1\n')
    _, mutants = evidence._targets(tmp_path, REQ, [CODE])[CODE]
    assert 3 in {each.line for each in mutants}


def quoted(root, data):
    (root / "output").write_bytes(data)
    return evidence._last_lines(root / "output")


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", ""),
        (b"why\n", ":\n  why"),
        (b"one\r\ntwo\r\n", ":\n  one\n  two"),
        (b" 10%\r100% done\n", ":\n  100% done"),
        (b"bad \xff byte\n", ":\n  bad \ufffd byte"),
        (b"a" + b"b" * 2000, ":\n  " + "b" * 2000),
    ],
    ids=["nothing", "short", "windows newlines", "spinner", "no utf-8", "only the last 2000 bytes"],
)
def test_the_end_of_a_failed_runs_output_is_quoted_as_it_was_last_shown(tmp_path, data, expected):
    assert quoted(tmp_path, data) == expected.replace("\ufffd", evidence.judge.escaped("\ufffd"))


# [utest->earnest-req-106]
def test_a_group_that_the_system_refuses_to_signal_is_still_waited_for(monkeypatch):
    child = subprocess.Popen([sys.executable, "-c", ""], start_new_session=True)

    def refuse(*_):
        raise PermissionError

    monkeypatch.setattr(os, "killpg", refuse)  # as macOS does for a group of ended processes
    evidence._end(child)
    assert child.returncode == 0
