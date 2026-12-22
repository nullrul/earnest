"""Which code no test ran, and what the main assessment tells about it."""

import pytest

from earnest import adapters, coverage
from earnest.evidence import Measurement, Source
from earnest.index import build_index
from earnest.reporter import Comparison, Record
from earnest.specs import Specs
from tests.sarif import write


LOADED = '''"""Every kind of statement."""
from functools import cache


TABLE = [
    str(n)
    for n in range(2)
]


@cache
def largest(
    value,
):
    return max(
        value,
        1,
    )


def on_load():
    return 1


ON_LOAD = on_load()


class Box[T]:
    size = 1

    def untested(self):
        """Say nothing."""
        return (
            self.size
        )


def excluded():  # pragma: no cover
    return 2


if not TABLE:
    TABLE.append("never")
def one_line(): return 3
'''


def discover(root):
    return coverage.discover(root, build_index(Specs(items=()), adapters.scan(root)))


# [utest->earnest-req-51]
def test_python_gaps_are_the_statements_that_no_case_ran_and_no_load_needed(files_repo):
    repo = files_repo(
        {
            "loaded.py": LOADED,
            "tests/test_loaded.py": "from loaded import largest\n\n\ndef test_it():\n    assert largest(\n        2\n    ) == 2\n",
        }
    )
    measured = discover(repo)
    # The body that ran only on load, the method and the branch. A line with some code that ran counts as run.
    assert coverage.gaps(measured) == {"loaded.py": {22, 33, 43}}


# [utest->earnest-req-51]
def test_python_files_that_no_test_loads_are_parsed_and_tests_are_left_out(files_repo):
    stop = "raise SystemExit('this file ran')\n"
    left_out = (
        *("test_a.py", "plain/a_test.py", "plain/conftest.py", "plain/tests/helper.py", "plain/test/helper.py"),
        *("build/made.py", "nested/openspec/a.py", "nested/b.py", ".hidden/a.py"),
    )
    repo = files_repo(
        {
            "tests/test_one.py": "def test_one():\n    pass\n",
            "root.py": stop,
            "package/__init__.py": "",
            "package/inside.py": stop,
            "plain/outside.py": f"# A comment.\n{stop}\n\ndef skipped():  # pragma: no cover\n    return '\\d'\n",
            "plain/broken.py": "def broken(:\n",
            "plain/coding.py": "# coding: unknown\n",
            **dict.fromkeys(left_out, "code = 1\n"),
        }
    )
    for path in left_out[1:]:
        if not path.endswith(("conftest.py", "a_test.py")):  # pytest runs those itself
            write(repo, path, stop)
    measured = discover(repo)
    assert coverage.gaps(measured) == {"root.py": {1}, "package/inside.py": {1}, "plain/outside.py": {2}}
    unmeasured = {path: source.reason for path, source in measured.sources.items() if source.reason}
    assert unmeasured.keys() == {"plain/broken.py", "plain/coding.py"}
    assert "'plain/broken.py'" in unmeasured["plain/broken.py"]
    assert "invalid syntax" in unmeasured["plain/broken.py"]
    assert measured.sources.keys() == {"package/__init__.py", *coverage.gaps(measured), *unmeasured}


CODE = "def fee(express):\n    if express:\n        return 9\n    return 4\n"
WAS = {"type": "impl", "path": "a.py", "first": 1, "last": 4, "text": CODE.rstrip("\n")}
TEST_PART = {"type": "utest", "path": "tests/gone.py", "first": 1, "last": 1, "text": "gone"}
CHANGED = "the code that the main assessment measured in this file has changed"


def assessment(*regions, version=4, **others):
    entries = {"shop-req-1": {"regions": [*regions, TEST_PART]}, **others}
    return Record(version=version, judge={"requirements": entries})


def compared(root, main, source=CODE, *, lines=(1, 2, 3, 4), gap=(3,), mixed=(), blocked=False):
    """Compare one file, in which a case ran every line that is no gap."""
    write(root, "a.py", source)
    ran = frozenset(("a.py", line) for line in set(lines) - set(gap))
    sources = {"a.py": Source(frozenset(lines), mixed=frozenset(mixed))}
    measured = Measurement(build_index(Specs(items=()), []), (), {"tests/test_a.py::test_a": ran}, (), sources=sources)
    findings, comparison = coverage.compare(root, measured, main, blocked=blocked)
    return [(f.rule.removeprefix("earnest/"), f.line) for f in findings], comparison, [f.message for f in findings]


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("source", "line"),
    [(CODE, 3), (f"# above\n\n{CODE}", 5), (f"{CODE}{CODE}", 3), (f"{CODE}\n\nadded = 1\n", 3)],
    ids=["in place", "moved", "repeated but in place", "grown below"],
)
def test_a_gap_in_a_saved_region_is_a_loss_at_its_present_line(tmp_path, source, line):
    lines = range(1, source.count("\n") + 1)
    found, comparison, messages = compared(tmp_path, assessment(WAS), source, lines=lines, gap=(line,))
    assert found == [("newly-uncovered", line)]
    assert comparison == Comparison("available")
    assert "`shop-req-1`" in messages[0]


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("source", "line"),
    [(CODE.replace("9", "8"), 3), (f"# above\n{CODE}{CODE}", 4), (f"{CODE.replace('4', '5')}\nadded = 1\n", 6)],
    ids=["edited", "moved beside a copy", "outside the edited region"],
)
def test_a_gap_beside_a_region_without_a_place_stays_unknown(tmp_path, source, line):
    lines = range(1, source.count("\n") + 1)
    found, comparison, messages = compared(tmp_path, assessment(WAS), source, lines=lines, gap=(line,))
    assert found == [("uncovered", line)]
    assert comparison == Comparison("partial", (CHANGED,))
    assert messages[0].endswith(f"its comparison is unavailable: {CHANGED}")


# [utest->earnest-req-52]
def test_a_region_that_still_stands_is_compared_beside_one_that_changed(tmp_path):
    other = {**WAS, "first": 6, "last": 6, "text": "old = 1"}
    found, comparison, _ = compared(
        tmp_path, assessment(WAS, other), f"{CODE}\nnew = 1\n", lines=(1, 2, 3, 4, 6), gap=(3, 6)
    )
    assert found == [("newly-uncovered", 3), ("uncovered", 6)]
    assert comparison.status == "partial"


# [utest->earnest-req-52]
def test_a_line_that_also_holds_a_declaration_is_no_certain_loss(tmp_path):
    found, comparison, _ = compared(tmp_path, assessment(WAS), mixed=(3,))
    assert found == [("uncovered", 3)]
    assert comparison.status == "partial"
    assert "declaration" in comparison.reasons[0]


# [utest->earnest-req-52]
def test_a_file_without_history_is_an_old_gap_unless_a_saved_file_is_gone(tmp_path):
    kept = {**WAS, "path": "b.py"}
    found, comparison, messages = compared(tmp_path, assessment(kept))
    assert (found, comparison.status) == ([("uncovered", 3)], "partial")
    assert "b.py of the main assessment is gone" in messages[0]
    # A saved region in the file itself settles the matter, whatever became of the other file.
    first = {**WAS, "last": 2, "text": "def fee(express):\n    if express:"}
    found, comparison, messages = compared(tmp_path, assessment(first, kept))
    assert (found, comparison) == ([("uncovered", 3)], Comparison("available"))
    assert "comparison" not in messages[0]


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("main", "blocked", "reason"),
    [
        (Record(), False, "no main assessment"),
        (assessment(WAS, version=3), False, "version 3"),
        (assessment({**WAS, "first": 0}), False, "malformed"),
        (assessment({**WAS, "last": 9}), False, "malformed"),
        (assessment({**WAS, "path": "../a.py"}), False, "malformed"),
        (assessment(WAS, **{"shop-req-2": {}}), False, "malformed regions of `shop-req-2`"),
        (assessment(WAS), True, "mandatory evidence"),
    ],
    ids=["none", "old", "position", "length", "path", "missing", "blocked"],
)
def test_without_a_reliable_assessment_every_gap_is_a_note_with_the_reason(tmp_path, main, blocked, reason):
    found, comparison, messages = compared(tmp_path, main, blocked=blocked)
    assert found == [("uncovered", 3)]
    assert comparison.status == "unavailable"
    assert reason in comparison.reasons[0]
    assert messages[0].endswith(comparison.reasons[0])


# [utest->earnest-req-51]
def test_a_region_ends_at_a_covered_line_or_another_result(tmp_path):
    first = {**WAS, "last": 2, "text": "def fee(express):\n    if express:"}
    found, comparison, messages = compared(tmp_path, assessment(first), lines=(1, 2, 3, 4, 7, 9), gap=(1, 2, 3, 7, 9))
    assert found == [("newly-uncovered", 1), ("uncovered", 3), ("uncovered", 7)]
    assert "lines 1 to 2 " in messages[0]
    assert "line 3 " in messages[1]
    assert "lines 7 to 9 " in messages[2]
    assert comparison.status == "available"


# [utest->earnest-req-51]
def test_without_a_gap_there_is_no_comparison(tmp_path):
    assert compared(tmp_path, Record(), gap=()) == ([], None, [])
