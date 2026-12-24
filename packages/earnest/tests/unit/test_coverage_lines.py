"""Which lines of a measured file count: for a case, for a load, as a source and against the saved assessment."""

import warnings
from dataclasses import asdict
from pathlib import Path

import pytest

from earnest import adapters, coverage, evidence, judge, pytest_runner
from earnest.evidence import Measurement, Source
from earnest.index import Id, Item, Region, build_index
from earnest.reporter import Comparison, Finding, Record
from earnest.specs import Specs
from tests.sarif import write


ONE, TWO = Id("app", "req", 1), Id("app", "req", 2)
RUN = "t.py::test_a|run"


def covered(statements, executed, contexts):
    lines = {str(number): names for number, names in contexts.items()}
    return pytest_runner.FileCoverage(tuple(statements), frozenset(executed), lines)


def read(root, files, nodes=None, tests=frozenset()):
    result = pytest_runner.RunnerResult((), files, (), set(tests))
    return coverage._read_regions(root, result, nodes or {"t.py::test_a": {ONE}})


# [utest->earnest-req-4]
def test_a_report_on_a_file_outside_the_project_or_a_case_without_lines_hides_no_later_one(tmp_path):
    root = tmp_path / "project"
    write(root, "calc.py", "x = 1\ny = 2\n")
    write(tmp_path, "outside.py", "x = 1\n")
    files = {
        "../outside.py": covered([1], [1], {1: [RUN]}),
        # The first case has a context on no executed line, the second ran one.
        "calc.py": covered([1, 2], [2], {1: ["t.py::test_idle|run"], 2: [RUN]}),
    }
    regions, hits = read(root, files)
    assert regions == [Region(ONE, "calc.py", 2, 2)]
    assert hits == {"t.py::test_idle": frozenset(), "t.py::test_a": {("calc.py", 2)}}


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("files", "message"),
    [
        (
            {"calc.py": covered([1, 2, 99], [1], {1: [RUN]})},
            (
                "coverage: cannot read measured source: calc.py: reported statement line 99 lies beyond the last source"
                " statement"
            ),
        ),
        (
            {"gone.py": covered([1], [1], {1: [RUN]})},
            "coverage: cannot read measured source: [Errno 2] No such file or directory: '{root}/gone.py'",
        ),
    ],
    ids=["statement past the end", "no file"],
)
def test_a_measured_file_that_does_not_fit_its_report_stops_the_check(tmp_path, files, message):
    write(tmp_path, "calc.py", "x = 1\ny = 2\n")
    with pytest.raises(evidence.EvidenceError) as caught:
        read(tmp_path, files)
    assert str(caught.value) == message.format(root=tmp_path)


# [utest->earnest-req-4]
def test_each_line_of_a_statement_belongs_to_its_whole_statement():
    source = b"a = 1\nb = (2,\n     3)\n# about c\nif a:\n    pass\n"
    assert coverage._logical_ends(source, "a.py", (1, 2, 5, 6)) == {1: 1, 2: 3, 3: 3, 4: 5, 5: 5, 6: 6}
    assert coverage._logical_ends(b"# nothing\n", "a.py", ()) == {}
    with pytest.raises(ValueError) as caught:  # noqa: PT011 - the whole message is checked
        coverage._logical_ends(source, "a.py", (1, 2, 99))
    assert str(caught.value) == "a.py: reported statement line 99 lies beyond the last source statement"


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("statements", "physical", "statement"),
    [((1, 3), 1, 1), ((1, 3), 2, 1), ((1, 3), 3, 3), ((1, 3), 4, 3), ((1, 3), 5, 5), ((2,), 1, 1)],
)
def test_a_line_maps_to_the_statement_that_holds_it(statements, physical, statement):
    ends = {1: 2, 2: 2, 3: 4, 4: 4}
    assert coverage._statement_line(physical, statements, ends) == statement


# [utest->earnest-req-4]
def test_regions_cover_each_run_of_covered_statements_by_requirement():
    statements = (1, 2, 4, 5)
    ends = {1: 1, 2: 3, 3: 3, 4: 4, 5: 5}
    hits = {TWO: {1, 2}, ONE: {4}}
    assert coverage._regions("a.py", statements, ends, hits, set()) == [
        Region(ONE, "a.py", 4, 4),
        Region(TWO, "a.py", 1, 3),
    ]
    assert coverage._regions("a.py", statements, ends, {ONE: {1}}, {5}) == [
        Region(ONE, "a.py", 1, 1),
        Region(ONE, "a.py", 5, 5),
    ]


# [utest->earnest-req-4]
def test_a_region_ends_before_a_statement_that_shares_its_last_line(tmp_path):
    write(tmp_path, "a.py", "x = (1,\n     2); y = 3\n")
    regions, _ = read(tmp_path, {"a.py": covered([1, 2], [1], {1: [RUN]})})
    assert regions == [Region(ONE, "a.py", 1, 1)]


# [utest->earnest-req-33]
def test_each_case_keeps_its_own_lines_under_its_whole_id():
    node = "t.py::test_a[x|y]"
    contexts = {"0": ["t.py::test_b|run"], "3": [f"{node}|run", ""]}
    assert coverage._hits(contexts) == {node: {3}}


# [utest->earnest-req-51]
def test_only_statements_common_to_every_load_are_shared():
    source = b"a = 1\ndef f():\n    return a\nb = 2\n"
    executed = {1: 1, 2: 2, 3: 3, 4: 4}
    contexts = {"1": ["", RUN], "2": ["", RUN], "3": [RUN], "4": [""]}
    assert coverage._import_statements(source, "a.py", contexts, executed) == {1, 2}
    assert coverage._import_statements(source, "a.py", {"3": [RUN]}, executed) == set()


LOADED = """import os
def f():
    return os
class A:
    x = 1
    def m(self):
        return 1
class B[T]:
    y = 2
"""


# [utest->earnest-req-51]
def test_a_load_runs_module_and_class_statements_but_no_function_body():
    found = set(coverage._import_lines(coverage._compiled(LOADED.encode(), "a.py"))) - {0}
    assert found == {1, 2, 4, 5, 6, 8, 9}


DEFINED = """@staticmethod
def outer(
    value,
):
    def inner():
        return value

    return inner
one = lambda: 1
class A:
    def get(self):
        return 1
def idle():
    return 0
"""


# [utest->earnest-req-51]
def test_a_definition_whose_body_ran_counts_from_its_first_decorator_to_its_body():
    code = coverage._compiled(DEFINED.encode(), "a.py")
    assert set(coverage._defined_lines(code, {6, 9, 12})) == {1, 2, 3, 4, 5, 9, 10, 11}


# [utest->earnest-req-51]
def test_only_the_projects_own_syntax_warnings_are_muted(tmp_path, monkeypatch):
    odd = 'x = "\\d"\n'
    write(tmp_path, "a.py", odd)
    parser = coverage.Coverage(data_file=None, config_file=False)
    assert coverage._parsed_source(parser, tmp_path / "a.py", "a.py") == Source(frozenset({1}))
    assert coverage._compiled(odd.encode(), "a.py")

    def warn(*_, **__):
        warnings.warn("not about syntax", UserWarning, stacklevel=1)
        return ("a.py", [1], [], [], "")

    monkeypatch.setattr(parser, "analysis2", warn)
    with pytest.warns(UserWarning, match="not about syntax"):
        coverage._parsed_source(parser, tmp_path / "a.py", "a.py")
    monkeypatch.setattr(coverage, "compile", warn, raising=False)
    with pytest.warns(UserWarning, match="not about syntax"):
        coverage._compiled(odd.encode(), "a.py")


MEASURED = """import os
def outer(
    value,
):
    \"\"\"Say.\"\"\"
    def inner():
        return value
    return inner
os.sep
"""


# [utest->earnest-req-51]
def test_a_measured_statement_ran_by_a_case_or_by_the_load(tmp_path):
    write(tmp_path, "a.py", MEASURED)
    # Lines 1 and 9 ran before the measurement began, and only the load of line 1 is known. Line 7 ran in a case, so
    # both definitions around it ran too.
    data = covered([1, 2, 6, 7, 8, 9], [1, 7, 9], {1: [""], 3: [""], 5: [""], 7: [RUN]})
    lines = frozenset({1, 2, 6, 7, 8, 9})
    found = coverage._measured_source(tmp_path / "a.py", "a.py", data, lines)
    assert found == Source(lines, frozenset({1, 2, 6, 7}))
    assert coverage._measured_source(tmp_path / "a.py", "a.py", covered([1], [], {}), lines) == Source(lines)


# [utest->earnest-req-51]
def test_a_report_past_the_end_of_an_unloaded_source_stops_the_check(tmp_path):
    write(tmp_path, "a.py", "x = 1\n")
    with pytest.raises(evidence.EvidenceError) as caught:
        coverage._measured_source(tmp_path / "a.py", "a.py", covered([1, 9], [1], {}), frozenset({1}))
    assert str(caught.value) == (
        "coverage: cannot read measured source: a.py: reported statement line 9 lies beyond the last source statement"
    )


# [utest->earnest-req-51]
@pytest.mark.parametrize(
    ("path", "production"),
    [
        ("a.py", True),
        ("pkg/a.py", True),
        ("conftest.py", False),
        ("pkg/conftest.py", False),
        ("test/a.py", False),
        ("tests/a.py", False),
        ("pkg/tests/a.py", False),
        ("pkg/test/deep/a.py", False),
        ("tests/deep/a.py", False),
        ("listed.py", False),
    ],
)
def test_test_folders_conftest_and_collected_files_are_no_production(path, production):
    assert coverage._is_production(Path(path), {"listed.py"}) is production


SPEED = "def speed():\n    return 1\n"


# [utest->earnest-req-51]
def test_each_production_file_is_read_from_its_report_or_parsed(tmp_path, monkeypatch):
    root, copy = tmp_path / "project", tmp_path / "copy"
    files = {
        ".coveragerc": "[report]\nexclude_also =\n    def idle\n",
        "conftest.py": SPEED,
        "idle.py": "def idle():\n    return 0\n\n\ndef no():  # pragma: no cover\n    return 0\n",
        "lib.ts": "export const one = 1;\n",
        "listed.py": SPEED,
        "ran.py": "x = 1\ny = 2\n",
        "speed_test.py": SPEED,
        "test_hit.py": SPEED,
        "test_idle.py": SPEED,
        "zz_broken.py": "def broken(:\n",
    }
    for path, text in files.items():
        write(root, path, text)
        write(copy, path, text)
    write(root, "zz_left_behind.py", SPEED)  # not in the copy
    monkeypatch.chdir(root)  # no coverage settings of the project or of the current folder apply, and no file appears
    result = pytest_runner.RunnerResult((), {"ran.py": covered([1, 2], [1], {1: [""]})}, (), {"listed.py"})
    sources = coverage._python_sources(root, copy, result, {"test_hit.py"})
    assert sources.keys() == {"idle.py", "ran.py", "test_hit.py", "zz_broken.py"}
    assert sources["idle.py"] == Source(frozenset({1, 2}))
    assert sources["ran.py"] == Source(frozenset({1, 2}), frozenset({1}))
    assert sources["test_hit.py"] == Source(frozenset({1, 2}))
    assert sources["zz_broken.py"].reason.startswith("no test loads it, and Python refuses it: ")
    assert "'zz_broken.py'" in sources["zz_broken.py"].reason
    assert not (root / ".coverage").exists()


def measurement(sources):
    return Measurement(build_index(Specs(items=()), []), (), {}, (), sources=sources)


def saved(*parts, **others):
    entries = {
        "app-req-1": {"regions": [dict(zip(("type", "path", "first", "last", "text"), p, strict=True)) for p in parts]}
    }
    return Record(judge={"requirements": entries | others})


def impl(path, first, text):
    return ("impl", path, first, first + text.count("\n"), text)


# [utest->earnest-req-52]
def test_each_finding_names_its_file_line_and_cause(tmp_path):
    write(tmp_path, "a.py", "x = 1\ny = 2\n")
    write(tmp_path, "gone_test.py", "x = 1\n")
    main = saved(impl("a.py", 1, "x = 1"), impl("gone_test.py", 1, "x = 1"))
    sources = {"a.py": Source(frozenset({1, 2})), "b.ts": Source(reason="Jest did not run")}
    findings, _ = coverage.compare(tmp_path, measurement(sources), main, blocked=False)
    assert findings == [
        Finding("b.ts", 1, "earnest/unmeasured", "b.ts", "this file has no coverage measurement: Jest did not run"),
        Finding(
            "gone_test.py",
            1,
            "earnest/unmeasured",
            "gone_test.py",
            "this file has no coverage measurement: it is now left out, as a test file is, or it has the name of one"
            " and no test runs its code; tests of `app-req-1` ran it in the main assessment, and nobody can tell what"
            " was lost",
        ),
        Finding(
            "a.py",
            1,
            "earnest/newly-uncovered",
            "a.py",
            "no measured test runs line 1 of this file any more: in the main assessment, tests of `app-req-1` did",
        ),
        Finding("a.py", 2, "earnest/uncovered", "a.py", "no measured test runs line 2 of this file"),
    ]


# [utest->earnest-req-52]
def test_an_unknown_line_says_why_it_cannot_be_compared(tmp_path):
    write(tmp_path, "a.py", "x = 1\n")
    sources = {"a.py": Source(frozenset({1}), mixed=frozenset({1}))}
    reason = "the line also holds a declaration, and the main assessment does not tell the two apart"
    findings, comparison = coverage.compare(
        tmp_path, measurement(sources), saved(impl("a.py", 1, "x = 1")), blocked=False
    )
    message = f"no measured test runs line 1 of this file; its comparison is unavailable: {reason}"
    assert findings == [Finding("a.py", 1, "earnest/uncovered", "a.py", message)]
    assert comparison == Comparison("partial", (reason,))
    _, comparison = coverage.compare(tmp_path, measurement(sources), Record(), blocked=False)
    assert comparison == Comparison("unavailable", ("there is no main assessment",))


# [utest->earnest-req-52]
def test_a_saved_region_is_found_in_a_file_that_is_not_utf8(tmp_path):
    (tmp_path / "a.py").write_bytes(b"# caf\xe9\nx = 1\n")
    sources = {"a.py": Source(frozenset({2}))}
    findings, _ = coverage.compare(tmp_path, measurement(sources), saved(impl("a.py", 1, "x = 1")), blocked=False)
    assert [(finding.rule, finding.line) for finding in findings] == [("earnest/newly-uncovered", 2)]


# [utest->earnest-req-52]
def test_adjacent_regions_that_moved_together_keep_their_order(tmp_path):
    first, second = "def a():\n    return 1", "def b():\n    return 2"
    write(tmp_path, "a.py", f"# moved\n{first}\n{second}\n")
    sources = {"a.py": Source(frozenset({3, 5}))}
    other = dict(zip(("type", "path", "first", "last", "text"), impl("a.py", 3, second), strict=True))
    main = saved(impl("a.py", 1, first), **{"app-req-2": {"regions": [other]}})
    findings, _ = coverage.compare(tmp_path, measurement(sources), main, blocked=False)
    assert [(finding.rule, finding.line) for finding in findings] == [
        ("earnest/newly-uncovered", 3),
        ("earnest/newly-uncovered", 5),
    ]


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("text", "first", "lines"),
    [
        (["def f():", "    return 1"], 2, {1}),
        (["x = 1", "def f():", "    return 1"], 3, {2, 3}),
        (["def f():", "    if x:", "        y", "z = 1"], 3, {2}),
        (["def f():", "    a = 1", ""], 2, {1}),
        (["", "def f():", "    a = 1"], 3, {2}),
        (["        deep = 1", "def f():", "    return 1"], 3, {2}),
    ],
    ids=["first line", "line above", "code below", "blank below", "blank above", "deeper above the def"],
)
def test_the_enclosing_line_above_decides_whether_moved_code_is_nested_in_saved_code(text, first, lines):
    source = Source(frozenset(lines), frozenset(lines))
    saved_places = [range(4, 5)]
    assert not coverage._nested_in_saved(text, first, source, True, saved_places)
    assert coverage._nested_in_saved(text, first, source, False, saved_places)


# [utest->earnest-req-52]
def test_the_next_comparison_knows_the_code_of_an_unjudged_requirement(tmp_path):
    write(tmp_path, "tests/test_a.py", "# [utest->app-req-1]\ndef test_a():\n    pass\n")
    write(tmp_path, "tests/test_b.py", "# [utest->app-scn-1]\ndef test_b():\n    pass\n")
    write(tmp_path, "tests/test_c.py", "# [utest->app-req-2]\ndef test_c():\n    pass\n")
    items = (
        Item(ONE, "spec.md", 1),
        Item(TWO, "spec.md", 9),
        Item(Id("app", "scn", 1), "spec.md", 5),
        Item(Id("app", "req", 3), "spec.md", 12),
    )
    index = build_index(Specs(items=items), adapters.scan(tmp_path))
    main = Record(judge={"requirements": {"app-req-2": {"kept": True}}})
    coverage.keep_unjudged(tmp_path, index, main)
    parts = [asdict(part) for part in judge._parts(tmp_path, index, items[0])]
    assert parts
    assert main.judge["requirements"] == {
        "app-req-2": {"kept": True},
        "app-req-1": {"regions": parts, "verdicts": {}},
    }
    odd = Record(judge={"requirements": None})
    coverage.keep_unjudged(tmp_path, index, odd)
    assert odd.judge == {"requirements": None}
