import pytest

from earnest import adapters, coverage, jest_runner
from earnest.evidence import Measurement, Source
from earnest.index import Id, Item, build_index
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
    on_load_body, untested_method, untaken_branch = 22, 33, 43
    assert coverage.gaps(measured) == {"loaded.py": {on_load_body, untested_method, untaken_branch}}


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
    run_by_pytest = ("conftest.py", "a_test.py")
    for path in left_out[1:]:
        if not path.endswith(run_by_pytest):
            write(repo, path, stop)
    measured = discover(repo)
    assert coverage.gaps(measured) == {"root.py": {1}, "package/inside.py": {1}, "plain/outside.py": {2}}
    unmeasured = {path: source.reason for path, source in measured.sources.items() if source.reason}
    assert unmeasured.keys() == {"plain/broken.py", "plain/coding.py"}
    assert "'plain/broken.py'" in unmeasured["plain/broken.py"]
    assert "invalid syntax" in unmeasured["plain/broken.py"]
    assert measured.sources.keys() == {"package/__init__.py", *coverage.gaps(measured), *unmeasured}


# [utest->earnest-req-8]
def test_code_that_a_test_runs_in_a_folder_that_the_check_leaves_out_gets_no_credit(files_repo):
    left_out = ("nested/b", "nested/deep/b", "shop/.hidden/b", ".github/b")
    calls = "".join(f"    assert runpy.run_path('{path}.py')['code']() == 1\n" for path in ("shop/a", *left_out))
    body = "def code():\n    return 1\n"
    repo = files_repo(
        {
            "tests/test_all.py": f"import runpy\n\n\n# [utest->app-req-1]\ndef test_all():\n{calls}",
            "shop/a.py": body,
            **{f"{path}.py": body for path in left_out},
            **{f"{path}.ts": "export const one = 1;\n" for path in ("shop/a", *left_out)},
        }
    )
    (repo / "nested/openspec").mkdir()
    index = build_index(Specs(items=(Item(Id("app", "req", 1), "spec.md", 1),)), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    assert measured.hits == {"tests/test_all.py::test_all": {("shop/a.py", 1), ("shop/a.py", 2)}}
    assert {link.path for link in measured.index.links if link.type == "impl"} == {"shop/a.py"}
    assert jest_runner.production(repo) == ("shop/a.ts",)


# [utest->earnest-req-51]
def test_a_script_without_a_py_suffix_that_a_test_ran_is_named_as_unmeasured_and_earns_no_line(files_repo):
    script = "def add(a, b):\n    return (\n        a\n        + b\n    )\n"
    ran = ("bin/calc", "bin/calc.cgi", "tests/helper", "nested/calc")
    calls = "".join(f"    assert runpy.run_path('{path}')['add'](1, 2) == 3\n" for path in ran)
    generated = "    exec(compile('\\n\\nx = 1', os.path.abspath('page.txt'), 'exec'))\n"
    repo = files_repo(
        {
            "tests/test_all.py": f"import os\nimport runpy\n\n\n# [utest->app-req-1]\ndef test_all():\n{calls}{generated}",
            **dict.fromkeys((*ran, "bin/idle"), script),
            "page.txt": "hello\n",
        }
    )
    (repo / "nested/openspec").mkdir()
    index = build_index(Specs(items=(Item(Id("app", "req", 1), "spec.md", 1),)), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    assert measured.hits == {"tests/test_all.py::test_all": frozenset()}
    findings, _ = coverage.compare(repo, measured, Record(), blocked=True)
    assert [(found.rule, found.path) for found in findings] == [
        ("earnest/unmeasured", "bin/calc"),
        ("earnest/unmeasured", "bin/calc.cgi"),
    ]
    assert "only in `.py` files" in findings[0].message


# [utest->earnest-req-51]
def test_a_production_file_named_like_a_test_is_a_source_once_a_case_ran_it(files_repo):
    repo = files_repo(
        {
            "speed_test.py": "def speed(fast):\n    if fast:\n        return 9\n    return 1\n",
            "idle_test.py": "def idle():\n    return 0\n",
            "tests/test_speed.py": "import idle_test\nfrom speed_test import speed\n\n\n"
            "def test_it():\n    assert speed(False) == 1\n",
        }
    )
    measured = discover(repo)
    assert coverage.gaps(measured) == {"speed_test.py": {3}}
    assert measured.sources.keys() == {"speed_test.py"}


# [utest->earnest-req-51]
@pytest.mark.parametrize("error", [RecursionError("too deep"), MemoryError()], ids=["deep", "memory"])
def test_a_file_too_large_to_parse_is_unmeasured(tmp_path, monkeypatch, error):
    def refuse(*_):
        raise error

    parser = coverage.Coverage(data_file=None, config_file=False)
    monkeypatch.setattr(parser, "analysis2", refuse)
    source = coverage._parsed_source(parser, tmp_path / "made.py", "made.py")
    assert (source.lines, type(error).__name__ in source.reason) == (frozenset(), True)


# [utest->earnest-req-51]
def test_a_definition_whose_body_a_case_ran_counts_as_run_without_its_load(files_repo):
    early = """from functools import cache

LIMIT = 1


@cache
def largest(
    value,
):
    if value:
        return value
    return 0


class Box:
    def get(self):
        return 1

    def untested(self):
        return 2
"""
    repo = files_repo(
        {
            "early.py": early,
            "pytest.ini": "[pytest]\naddopts = -p early\npythonpath = .\n",
            "tests/test_early.py": "from early import Box, largest\n\n\n"
            "def test_it():\n    assert largest(0) == 0\n    assert Box().get() == 1\n",
        }
    )
    assert coverage.gaps(discover(repo)) == {"early.py": {1, 3, 11, 19, 20}}


CODE = "def fee(express):\n    if express:\n        return 9\n    return 4\n"
WAS = {"type": "impl", "path": "a.py", "first": 1, "last": 4, "text": CODE.rstrip("\n")}
TEST_PART = {"type": "utest", "path": "tests/gone.py", "first": 1, "last": 1, "text": "gone"}
CHANGED = "the code that the main assessment measured in this file has changed"


def assessment(*regions, version=4, **others):
    entries = {"shop-req-1": {"regions": [*regions, TEST_PART]}, **others}
    return Record(version=version, judge={"requirements": entries})


def compared(
    root, main, source=CODE, *, path="a.py", lines=(1, 2, 3, 4), gap=(3,), ran_on_load=(), mixed=(), blocked=False
):
    write(root, path, source)
    hits = frozenset((path, line) for line in set(lines) - set(gap) - set(ran_on_load))
    sources = {path: Source(frozenset(lines), frozenset(ran_on_load), holds_declaration=frozenset(mixed))}
    measured = Measurement(build_index(Specs(items=()), []), (), {"tests/test_a.py::test_a": hits}, (), sources=sources)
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


def part(path, first, text):
    return {"type": "impl", "path": path, "first": first, "last": first + text.count("\n"), "text": text}


PY_BODY = "    if express:\n        return 9\n    return 4"
PY_FEE = f"def fee(express):\n    if express is None:\n        raise ValueError\n{PY_BODY}\n"
PY_TWIN = PY_FEE.replace("fee", "surcharge")
PY_EDITED = PY_FEE.replace(PY_BODY, "    return 9 if express else 4")
TS_FIND = 'export function find(k: string) {\n  if (k === "b") {\n    return "B";\n  }\n  return null;\n}\n'
TS_TWIN = TS_FIND.replace("find", "never").replace("b", "a")
TS_EDITED = TS_FIND.replace("  return null;", "  const none = null;\n  return none;")


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("source", "lines", "gap", "parts"),
    [
        (f"{PY_TWIN}{PY_EDITED}", (1, 2, 3, 4, 5, 6, 7, 8, 9, 10), 4, [(1, 1), (7, 8), (10, 12)]),
        (f"{PY_EDITED}{PY_TWIN}", (1, 2, 3, 4, 5, 6, 7, 8, 9, 10), 8, [(1, 2), (4, 6), (7, 7)]),
        (f"{TS_TWIN}{TS_EDITED}", (1, 2, 3, 5, 7, 8, 9, 11, 12), 5, [(7, 8), (11, 11)]),
        (f"{TS_EDITED}{TS_TWIN}", (1, 2, 3, 5, 6, 8, 9, 10, 12), 12, [(1, 2), (5, 5)]),
    ],
    ids=["Python above", "Python below", "TypeScript above", "TypeScript below"],
)
def test_an_untested_twin_of_edited_code_is_no_loss(tmp_path, source, lines, gap, parts):
    twin_first = source.startswith((PY_TWIN, TS_TWIN))
    old, twin = (PY_FEE, PY_TWIN) if "def " in source else (TS_FIND, TS_TWIN)
    before = (f"{twin}{old}" if twin_first else f"{old}{twin}").split("\n")
    saved = [part("a.py", first, "\n".join(before[first - 1 : last])) for first, last in parts]
    found, comparison, _ = compared(tmp_path, assessment(*saved), source, lines=lines, gap=(gap,))
    assert found == [("uncovered", gap)]
    assert comparison == Comparison("partial", (CHANGED,))


# [utest->earnest-req-52]
def test_a_new_python_twin_of_edited_code_is_no_loss_though_its_def_ran_on_load(tmp_path):
    saved = part("a.py", 2, "\n".join(PY_FEE.split("\n")[1:6]))
    found, comparison, _ = compared(
        tmp_path, assessment(saved), f"{PY_EDITED}{PY_TWIN}", lines=range(1, 11), ran_on_load=(1, 5), gap=(9,)
    )
    assert found == [("uncovered", 9)]
    assert comparison == Comparison("partial", (CHANGED,))


TS_ROUTE = 'get("/x", (v) => {\n  if (v) {\n    return 1;\n  }\n  return 2;\n});\n'


# [utest->earnest-req-52]
def test_a_moved_typescript_region_below_a_line_that_ran_on_load_is_a_loss(tmp_path):
    saved = part("a.ts", 2, "\n".join(TS_ROUTE.split("\n")[1:5]))
    found, comparison, _ = compared(
        tmp_path,
        assessment(saved),
        f"// route\n{TS_ROUTE}",
        path="a.ts",
        lines=(2, 3, 4, 6),
        ran_on_load=(2,),
        gap=(6,),
    )
    assert found == [("newly-uncovered", 6)]
    assert comparison == Comparison("available")


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("source", "parts"),
    [(PY_FEE, [(1, 2), (4, 6)]), (TS_FIND, [(1, 2), (5, 5)])],
    ids=["Python", "TypeScript"],
)
def test_split_regions_of_a_function_move_together(tmp_path, source, parts):
    text = source.split("\n")
    saved = [part("a.py", first, "\n".join(text[first - 1 : last])) for first, last in parts]
    overlapping = {"shop-req-2": {"regions": [saved[-1]]}}
    last = parts[-1][1]
    lines = [at + 2 for at, line in enumerate(text, 1) if line.strip(" }")]
    found, comparison, messages = compared(
        tmp_path, assessment(*saved, **overlapping), f"above = 1\n\n{source}", lines=(1, *lines), gap=(last + 2,)
    )
    assert found == [("newly-uncovered", last + 2)]
    assert comparison == Comparison("available")
    assert "`shop-req-1`, `shop-req-2`" in messages[0]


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
    first = {**WAS, "last": 2, "text": "def fee(express):\n    if express:"}
    found, comparison, messages = compared(tmp_path, assessment(first, kept))
    assert (found, comparison) == ([("uncovered", 3)], Comparison("available"))
    assert "comparison" not in messages[0]


# [utest->earnest-req-52]
@pytest.mark.parametrize("gap", [(), (3,)], ids=["alone", "beside a gap"])
@pytest.mark.parametrize("listed", [True, False], ids=["unmeasured", "left out as a test"])
def test_a_measured_file_without_a_measurement_now_makes_the_comparison_partial(tmp_path, gap, listed):
    write(tmp_path, "a.py", CODE)
    write(tmp_path, "b_test.py", CODE)
    sources = {"a.py": Source(frozenset({1, 2, 3, 4}), frozenset({1, 2, 3, 4} - set(gap)))}
    if listed:
        sources["b_test.py"] = Source(reason="Jest did not run")
    measured = Measurement(build_index(Specs(items=()), []), (), {}, (), sources=sources)
    main = assessment({**WAS, "path": "b_test.py"}, **{"shop-req-2": {"regions": [{**WAS, "path": "b_test.py"}]}})
    findings, comparison = coverage.compare(tmp_path, measured, main, blocked=False)
    assert [(f.rule, f.path) for f in findings] == [
        ("earnest/unmeasured", "b_test.py"),
        *(("earnest/uncovered", "a.py") for _ in gap),
    ]
    assert "tests of `shop-req-1`, `shop-req-2` ran it" in findings[0].message
    assert "gone" not in "".join(f.message for f in findings)
    assert comparison.status == "partial"
    assert "has no measurement now" in comparison.reasons[0]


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
        (
            assessment(WAS, **{"shop-req-2\n\x1b": {"regions": []}}),
            False,
            r"malformed regions of `shop-req-2\n\x1b`",
        ),
        (
            assessment(WAS, **{"shop-req-2": {"scope": "change:other", "regions": [WAS]}}),
            False,
            "wrong scope for `shop-req-2`",
        ),
        (assessment(WAS), True, "mandatory evidence"),
    ],
    ids=["none", "old", "position", "length", "path", "missing", "empty", "another scope", "blocked"],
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
