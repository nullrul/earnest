"""What one measurement gives each runner, and what it makes of their reports and of the project's pytest options."""

from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest

from earnest import adapters, coverage, evidence, jest_runner, pytest_runner
from earnest.index import BddExample, BddPair, BddScenario, Id, Item, Link, Region, build_index
from earnest.specs import Specs
from tests.sarif import write


ONE, TWO, SCENARIO = Id("app", "req", 1), Id("app", "req", 2), Id("app", "scn", 1)
ITEMS = (Item(ONE, "spec.md", 1), Item(TWO, "spec.md", 9))
NODE = "tests/test_calc.py::test_f"
CHANGE_SPEC = "openspec/changes/build/specs/cap/spec.md"


def project(root: Path, files: dict[str, str]) -> Path:
    for path, text in files.items():
        write(root, path, text)
    return root


def index_of(root: Path):
    return build_index(Specs(items=ITEMS), adapters.scan(root))


def measured_file(*contexts: tuple[int, str], statements=(1, 2), executed=(1, 2)):
    lines: dict[str, list[str]] = {}
    for number, name in contexts:
        lines.setdefault(str(number), []).append(name)
    return pytest_runner.FileCoverage(statements, frozenset(executed), lines)


@pytest.fixture
def pytest_runs(monkeypatch):
    """Stand in for pytest: record what each run was given, and answer with `.result`."""

    class Runs(list):
        result = pytest_runner.RunnerResult((), {}, (), set())

    runs = Runs()

    def run(copy, options, binding, folder=".", project=None):
        files = {path.relative_to(copy).as_posix() for path in copy.rglob("*") if path.is_file()}
        runs.append({"copy": copy, "options": options, "binding": binding, "folder": folder, "project": project})
        runs[-1]["files"] = files
        return runs.result

    monkeypatch.setattr(pytest_runner, "run", run)
    return runs


@pytest.fixture
def jest_runs(monkeypatch):
    """Stand in for Jest, which runs for this project, and answer with `.cases`."""

    class Runs(list):
        cases = ()

    runs = Runs()

    def prepare(root, index, required, version):
        return jest_runner.Inputs(root, version, index.scope, (), (), (), frozenset(), {}, {}, frozenset())

    def run(copy, inputs, binding, **_):
        files = {path.relative_to(copy).as_posix() for path in copy.rglob("*") if path.is_file()}
        runs.append({"copy": copy, "binding": binding, "files": files})
        return jest_runner.Result(inputs, {}, runs.cases, {})

    monkeypatch.setattr(jest_runner, "prepare", prepare)
    monkeypatch.setattr(jest_runner, "run", run)
    return runs


def jest_case(node, status="passed", hits=(), *, context=(), excluded=(), feature=None, loaded=()):
    return jest_runner.Case(
        node,
        node.partition("::")[0],
        status,
        None,
        False,
        "",
        frozenset(hits),
        frozenset(context),
        frozenset(excluded),
        (),
        feature,
        tuple(loaded),
    )


# [utest->earnest-req-33]
def test_each_runner_gets_this_attempt_and_a_private_copy_of_the_selected_scope(
    tmp_path, monkeypatch, pytest_runs, jest_runs
):
    monkeypatch.setattr(coverage, "uuid4", lambda: UUID(int=1))
    # A walk leaves a folder with this mark out, and nothing below `build/` is an input of the main scope. So only the
    # selected scope brings the change's spec into a copy and into its version.
    root = project(
        tmp_path / "project",
        {
            "calc.py": "x = 1\n",
            "web/sign.ts": "export const one = 1;\n",
            CHANGE_SPEC: "## ADDED Requirements\n",
            "openspec/changes/build/CACHEDIR.TAG": "",
        },
    )
    index = replace(index_of(root), scope="change:build")
    coverage.discover(root, index)
    version = evidence.input_version(root, "change:build")
    binding = coverage.attempt_binding(root, version, "change:build")
    (python,) = pytest_runs
    (jest,) = jest_runs
    assert (python["binding"], jest["binding"]) == (binding, binding)
    assert (python["options"], python["folder"], python["project"]) == ([], ".", root)
    assert python["copy"] != jest["copy"]
    for run in (python, jest):
        assert run["copy"].name == "tree"
        assert run["copy"].parent.name.startswith("earnest-coverage-")
        assert {"calc.py", "web/sign.ts", CHANGE_SPEC} <= run["files"]


# [utest->earnest-req-33]
def test_a_link_to_a_spec_of_the_selected_change_is_a_bound_input(tmp_path, pytest_runs, jest_runs):
    # Nothing below a `reports` folder is an input of the main scope, so a link into the change is sound only while the
    # change is selected.
    spec = "openspec/changes/reports/specs/cap/spec.md"
    root = project(tmp_path, {"web/sign.ts": "export const one = 1;\n", spec: "## ADDED Requirements\n"})
    (root / "docs").mkdir()
    (root / "docs/spec.md").symlink_to(f"../{spec}")
    coverage.discover(root, replace(index_of(root), scope="change:reports"))
    assert len(jest_runs) == 1
    assert not pytest_runs


# [utest->earnest-req-33]
def test_a_full_jest_run_that_edits_an_input_of_its_copy_is_refused(tmp_path, monkeypatch, jest_runs):
    root = project(tmp_path, {"web/sign.ts": "export const one = 1;\n"})

    def run(copy, inputs, binding, **_):
        (copy / "web/sign.ts").write_text("export const one = 2;\n")
        return jest_runner.Result(inputs, {}, (), {})

    monkeypatch.setattr(jest_runner, "run", run)
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        coverage.discover(root, index_of(root))


# [utest->earnest-req-33]
def test_an_attempt_is_bound_to_its_project(tmp_path, monkeypatch):
    monkeypatch.setattr(coverage, "uuid4", lambda: UUID(int=1))
    first = coverage.attempt_binding(tmp_path / "one", "v1")
    assert first == coverage.attempt_binding(tmp_path / "one", "v1", "main")
    assert first != coverage.attempt_binding(tmp_path / "two", "v1")
    assert first != coverage.attempt_binding(tmp_path / "one", "v2")


# [utest->earnest-req-33]
def test_a_project_without_python_runs_no_pytest(tmp_path, pytest_runs, jest_runs):
    # None of the Python files is an input of the check, so none makes the project a Python project. The last one lies
    # in a cache folder, which the scan for sources still reads.
    root = project(
        tmp_path,
        {
            "web/sign.ts": "export const one = 1;\n",
            "build/made.py": "x = 1\n",
            ".env.py": "x = 1\n",
            "cache/made.py": "x = 1\n",
            "cache/CACHEDIR.TAG": "",
        },
    )
    jest_runs.cases = (
        jest_case("a.test.ts::1:1", "passed", {("web/sign.ts", 1)}),
        jest_case("a.test.ts::2:1", "failed", {("web/sign.ts", 1)}),
        jest_case("a.test.ts::3:1", "skipped"),
    )
    measured = coverage.discover(root, index_of(root))
    assert not pytest_runs
    assert measured.hits == {
        "a.test.ts::1:1": {("web/sign.ts", 1)},
        "a.test.ts::2:1": {("web/sign.ts", 1)},
    }


# [utest->earnest-req-33]
def test_a_pytest_report_becomes_the_measurement_of_its_own_cases(tmp_path, pytest_runs):
    root = project(
        tmp_path,
        {
            "calc.py": "def f():\n    return 1\n",
            "web/app.ts": "export const one = 1;\n",
            "tests/test_calc.py": "# [utest->app-req-1]\ndef test_f():\n    pass\n",
        },
    )
    scenario = BddScenario("tests/a.feature", 2, "Works", (), ())
    pair = BddPair(ITEMS[1], Item(SCENARIO, "spec.md", 11), scenario, 1)
    row, unfinished = BddExample(3, "Works", ("it works",)), BddExample(4, "Works", ("it works twice",))
    link = Link("utest", ONE, "tests/test_calc.py", 1)
    required = (
        evidence.RequiredCase(ITEMS[0], "utest", link, NODE),
        evidence.RequiredCase(ITEMS[1], "bdd", None, None, pair, row),
        evidence.RequiredCase(ITEMS[1], "bdd", None, None, pair, unfinished),
    )
    bdd_node, half_node = "tests/test_a.py::test_works", "tests/test_a.py::test_half"
    paths = ("tests/test_a.py",)
    pytest_runs.result = pytest_runner.RunnerResult(
        (),
        {"calc.py": measured_file((2, f"{NODE}|run"), (2, f"{bdd_node}|run"))},
        ("tests/test_x.py::test_x",),
        {"tests/test_calc.py", "tests/test_a.py"},
        (
            pytest_runner.BddExecution(bdd_node, "tests/a.feature", 2, ("app-scn-1",), "Works", row.steps, paths, True),
            pytest_runner.BddExecution(
                half_node, "tests/a.feature", 2, ("app-scn-1",), "Works", unfinished.steps, paths, False
            ),
        ),
    )
    measured = coverage.discover(root, index_of(root), required)
    assert measured.failing == ("tests/test_x.py::test_x",)
    assert measured.incomplete == {(TWO, SCENARIO, 4): half_node}
    assert [(node.owner, node.node) for node in measured.index.bdd_nodes] == [(TWO, bdd_node)]
    assert set(measured.index.regions) >= {Region(ONE, "calc.py", 2, 2), Region(TWO, "calc.py", 2, 2)}
    assert measured.hits == {NODE: {("calc.py", 2)}, bdd_node: {("calc.py", 2)}}
    assert measured.sources["web/app.ts"] == evidence.Source(
        reason="no tag or feature binding names a Jest test, so Jest did not run"
    )


# [utest->earnest-req-33]
def test_without_given_cases_the_tags_of_the_project_name_them(tmp_path, pytest_runs):
    root = project(
        tmp_path,
        {
            "calc.py": "def f():\n    return 1\n",
            "tests/test_calc.py": "# [utest->app-req-1]\ndef test_f():\n    pass\n",
        },
    )
    pytest_runs.result = pytest_runner.RunnerResult(
        (), {"calc.py": measured_file((2, f"{NODE}[a]|run"))}, (), {"tests/test_calc.py"}
    )
    measured = coverage.discover(root, index_of(root))
    # A parametrized case counts for the tag of its function.
    assert Region(ONE, "calc.py", 2, 2) in measured.index.regions


# [utest->earnest-req-33]
def test_an_outline_without_a_usable_row_matches_no_execution():
    scenario = BddScenario("tests/a.feature", 2, "Works", (), ())
    pair = BddPair(ITEMS[1], Item(SCENARIO, "spec.md", 11), scenario, 1)
    required = (evidence.RequiredCase(ITEMS[1], "bdd", None, None, pair, None),)
    assert coverage._bdd_nodes(required, pytest_runner.RunnerResult((), {}, (), set())) == ((), {})


# [utest->earnest-req-33]
def test_the_text_of_one_runner_claims_no_row_in_the_other():
    scenario = BddScenario("tests/a.feature", 2, "Works", (), ())
    pair = BddPair(ITEMS[1], Item(SCENARIO, "spec.md", 11), scenario, 1)
    one, two = ("reads a\\b",), ("reads a\\\\b",)  # as the table writes them: one backslash and two
    rows = (
        BddExample(3, "Works", two, ("Works", one)),
        BddExample(4, "Works", ("reads a\\\\\\\\b",), ("Works", two)),
    )
    required = tuple(evidence.RequiredCase(ITEMS[1], "bdd", None, None, pair, row) for row in rows)

    def ran(node, steps):
        return pytest_runner.BddExecution(node, "tests/a.feature", 2, ("app-scn-1",), "Works", steps, (), True)

    def bound(pytest_bdd, jest):
        result = pytest_runner.RunnerResult((), {}, (), set(), pytest_bdd)
        return [(node.example, node.node) for node in coverage._bdd_nodes(required, result, jest)[0]]

    # The first row in pytest-bdd and the second in Jest have the same text.
    assert bound((ran("pytest", two),), ()) == [(3, "pytest")]
    assert bound((), (ran("jest", two),)) == [(4, "jest")]
    assert bound((ran("pytest", two),), (ran("jest", one),)) == []  # both runners claim the first row


# [utest->earnest-req-33]
@pytest.mark.parametrize(("line", "title"), [(None, "Works"), (3, None)], ids=["no line", "no title"])
def test_a_jest_scenario_without_its_whole_expected_row_binds_nothing(line, title):
    feature = jest_runner.Feature("tests/a.feature", line, "app-scn-1", 3, title, ("it works",), ("it works",))
    case = jest_case("a.test.ts::1:1", feature=feature)
    assert coverage._jest_executions(jest_runner.Result(None, {}, (case,), {})) == ()


# [utest->earnest-req-33]
def test_a_binding_that_loads_plain_javascript_is_refused():
    feature = jest_runner.Feature("tests/a.feature", 3, "app-scn-1", 3, "Works", ("it works",), ("it works",))
    case = jest_case("a.test.ts::1:1", feature=feature, loaded=("src/a.ts", "src/b.mjs"))
    with pytest.raises(evidence.EvidenceError) as caught:
        coverage._jest_executions(jest_runner.Result(None, {}, (case,), {}))
    assert str(caught.value) == (
        "jest: the binding of app-scn-1 in a.test.ts loads src/b.mjs, which is no TypeScript file,"
        " so Earnest cannot tell when its code changes"
    )


# [utest->earnest-req-33]
def test_jest_regions_and_unresolved_lines_come_in_the_order_of_their_requirements():
    arm = ("src/a.ts", 1, 2)
    owned = {
        TWO: [jest_case("a.test.ts::1:1", hits={("src/a.ts", 2)}, excluded={arm})],
        ONE: [jest_case("b.test.ts::1:1", hits={("src/a.ts", 2)}, context={("src/a.ts", 3)}, excluded={arm})],
    }
    assert list(coverage._jest_regions(owned)) == [Region(ONE, "src/a.ts", 2, 3), Region(TWO, "src/a.ts", 2, 2)]
    tail = "holds a branch that the tests of {} run and one that they do not:"
    assert list(coverage._unresolved(owned)) == [
        f"jest: src/a.ts:2 {tail.format(owner)} cover both branches or put them on separate lines"
        for owner in ("app-req-1", "app-req-2")
    ]


def options(tmp_path: Path, name: str, text: str, folder: str = ".") -> list[str]:
    write(tmp_path, name, text)
    return coverage._project_options(tmp_path, folder)


# [utest->earnest-req-33]
def test_the_projects_pytest_options_stay_except_its_coverage_settings(tmp_path):
    dropped = (
        "--cov=pkg --cov-report=term --cov-report term --cov-config=missing --cov-fail-under=3 --cov-precision 2"
        " --cov-context=test --cov --cov-reset --no-cov-on-fail --no-cov --cov-append --cov-branch"
    )
    # `--cov-rep` is no coverage setting written out, and `-h` is no option of this filter.
    kept = "-q --cov-rep=x -h --strict-markers"
    assert options(tmp_path, "pytest.ini", f"[pytest]\naddopts = {dropped} {kept}\n") == kept.split()


# [utest->earnest-req-33]
def test_a_project_cannot_switch_off_the_coverage_plugin(tmp_path):
    off = [f"no:{name}" for name in ("cov", "pytest_cov", "pytest_cov.plugin")]
    addopts = [*(word for name in off for word in ("-p", name)), *(f"-p{name}" for name in off)]
    # An empty plugin name stays a word of its own, also for a `-p` at the end. Without it `-p` would take the next word.
    addopts += ["-p", "no:randomly", "-pno:doctest", "-p", "", "-q", "-p"]
    text = f"[tool.pytest.ini_options]\naddopts = {addopts!r}\n"
    kept = ["-p", "no:randomly", "-pno:doctest", "-p", "", "-q", "-p", ""]
    assert options(tmp_path, "pyproject.toml", text) == kept


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        (
            "pytest.ini",
            "[pytest]\naddopts = --cov-report\n",
            "coverage: cannot read pytest options: argument --cov-report: expected one argument",
        ),
        ("pytest.ini", '[pytest]\naddopts = -k "a\n', "coverage: cannot read pytest options: No closing quotation"),
        (
            "pyproject.toml",
            "[tool.pytest.ini_options]\naddopts = [1]\n",
            "coverage: pytest addopts must contain strings",
        ),
    ],
    ids=["option without value", "unclosed quote", "number"],
)
def test_pytest_options_that_cannot_be_read_stop_the_check(tmp_path, name, text, message):
    with pytest.raises(evidence.EvidenceError) as caught:
        options(tmp_path, name, text)
    assert str(caught.value) == message


# [utest->earnest-req-60]
def test_settings_above_the_project_root_are_not_refused_when_no_folder_is_named(tmp_path):
    write(tmp_path, "pytest.ini", "[pytest]\naddopts = -q\n")
    (tmp_path / "tree").mkdir()
    assert coverage._project_options(tmp_path / "tree", ".") == ["-q"]


# [utest->earnest-req-60]
def test_the_refusal_of_settings_above_the_folder_says_where_to_move_them(tmp_path):
    (tmp_path / "packages").mkdir()
    with pytest.raises(evidence.EvidenceError) as caught:
        options(tmp_path, "pytest.ini", "[pytest]\naddopts = -q\n", "packages")
    assert str(caught.value) == (
        "coverage: the pytest settings in pytest.ini lie above packages, the folder in earnest.toml:"
        " move them into that folder, with paths that hold from there"
    )
