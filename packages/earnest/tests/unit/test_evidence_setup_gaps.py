"""How `earnest check` sets up its runs: the settings it reads, the copy it makes and the processes it starts.

A tag covers every test down to the next one, so the tests without a requirement come first.
"""

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mutmut.configuration import _load_config

from earnest import adapters, evidence, specs
from earnest.index import Id, Region, build_index
from tests.bdd_support import pair
from tests.judge_support import measured
from tests.open_changes_support import delta
from tests.sarif import write
from tests.spec_text import HEAD, requirement


@contextlib.contextmanager
def stdin_holding(data):
    """Give this process a standard input with data in it, which pytest's capture would else hide."""
    read, sent = os.pipe()
    os.write(sent, data)
    os.close(sent)
    saved = os.dup(0)
    os.dup2(read, 0)
    try:
        yield
    finally:
        os.dup2(saved, 0)
        os.close(saved)
        os.close(read)


ECHO = "import sys; sys.stdout.write(sys.stdin.read())"


def part(folder, *command):
    folder.mkdir(exist_ok=True)
    return evidence._Part(folder, folder, frozenset(), list(command), dict(os.environ))


def test_a_command_never_takes_the_input_of_whoever_called_earnest(tmp_path):
    with stdin_holding(b"the caller's input"):
        done = evidence._process([sys.executable, "-c", ECHO], tmp_path, {})
    assert done.stdout == b""


def test_a_mutation_worker_never_takes_the_input_of_whoever_called_earnest(tmp_path):
    with stdin_holding(b"the caller's input"):
        evidence._mutate([part(tmp_path, sys.executable, "-c", ECHO)], "shop-req-1", [], 30)
    assert (tmp_path / "output").read_bytes() == b""


# A command whose own child outlives the limit that the test sets, and shares its pipes.
SLOW = "sleep 8 & echo $! > {}; wait"


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def assert_stopped_at_once(started, pid):
    assert time.monotonic() - started < 6
    child = int(pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while alive(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not alive(child)


# [utest->earnest-req-60]
def test_a_tool_runs_in_the_folder_it_is_given_and_not_in_that_of_the_caller(tmp_path):
    done = evidence._process([sys.executable, "-c", "import os; print(os.getcwd())"], tmp_path, {})
    assert Path(done.stdout.decode().strip()) == tmp_path.resolve()


# [utest->earnest-req-106]
def test_a_tool_run_over_its_time_is_stopped_at_once_with_all_that_it_started(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 1)
    pid = tmp_path / "pid"
    started = time.monotonic()
    assert evidence._process(["/bin/sh", "-c", SLOW.format(pid)], tmp_path, {}) is None
    assert_stopped_at_once(started, pid)


# [utest->earnest-req-106]
def test_a_silent_mutation_worker_is_stopped_at_once_with_all_that_it_started(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 1)
    monkeypatch.setattr(evidence, "_POLL", 0.05)
    pid = tmp_path / "pid"
    worker = part(tmp_path / "worker", "/bin/sh", "-c", SLOW.format(pid))
    started = time.monotonic()
    with pytest.raises(evidence.EvidenceError, match="timed out"):
        evidence._mutate([worker], "shop-req-1", [], 30)
    assert_stopped_at_once(started, pid)


# [utest->earnest-req-103]
@pytest.mark.parametrize(
    ("count", "named"),
    [
        (3, "shop-req-1, shop-req-2, shop-req-3"),
        (4, "shop-req-1, shop-req-2, shop-req-3 and 1 more"),
        (6, "shop-req-1, shop-req-2, shop-req-3 and 3 more"),
    ],
)
def test_a_message_about_a_run_names_up_to_three_requirements_and_counts_the_rest(count, named):
    reqs = [f"shop-req-{number}" for number in range(1, count + 1)]
    left_out = evidence.Mutant("src/a.py", 1, "a.x_f__mutmut_1", evidence._UNTRIED, reqs[0])
    holders = {left_out.key: reqs}
    with pytest.raises(evidence.EvidenceError) as error:
        evidence._require_reasons([left_out], evidence._Lines(holders, holders), 20)
    assert f" although {named} had not failed yet" in str(error.value)


# [utest->earnest-req-105]
def test_three_workers_get_three_copies_that_are_laid_out_alike(tmp_path):
    tree = tmp_path / "work" / "tree"
    write(tree, "src/a.py", "x\n")
    wanted = [evidence.Mutant("src/a.py", 1, f"a.x_f{at}__mutmut_1", None, "shop-req-1") for at in range(3)]
    tests = evidence._Selection(("test_a.py::test_a",), frozenset(), effort=evidence._Effort(workers=3))
    owners = {"shop-req-1": evidence._Owner((), tests)}
    parts = evidence._parts(tree, "plugin", wanted, (owners, evidence._Lines.of(wanted, owners, tests.effort)), tests)
    copies = [each.copy for each in parts]
    assert len(set(copies)) == 3
    assert [(copy / "src/a.py").read_text() for copy in copies] == ["x\n"] * 3
    # A test that looks at the name of its project folder must not tell the workers apart.
    assert {copy.name for copy in copies} == {tree.name}
    assert all(Path(each.command[-2]).is_file() for each in parts)  # each worker has its own mutation runner


# [utest->earnest-req-4]
def test_only_the_code_of_traced_requirements_is_mutated(files_repo):
    spec = "# pkg Specification\n\n## Requirements\n\n" + "".join(
        f"### Requirement: {number}\n\n`shop-req-{number}`\n\nThe package SHALL work.\n\n" for number in (1, 2, 3)
    )
    repo = files_repo({"openspec/specs/pkg/spec.md": spec, **{f"src/m{number}.py": "x = 1\n" for number in (1, 2, 3)}})
    index = measured(
        build_index(specs.read(repo), adapters.scan(repo)),
        [Region(Id("shop", "req", number), f"src/m{number}.py", 1, 1) for number in (1, 2, 3)],
    )
    # The third requirement has no level at all, which counts as untraced.
    levels = {"shop-req-1": "traced", "shop-req-2": "untraced"}
    found = evidence.measured_code(index, levels, {".py"})
    assert [region.path for _, code in found.values() for region in code] == ["src/m1.py"]


# [utest->earnest-req-60]
@pytest.mark.parametrize(
    "folder",
    ['""', "3", '"../outside"', '"{root}/pkg"', '"link/a/b"'],
    ids=["empty", "number", "above", "absolute", "below a link"],
)
def test_a_folder_setting_that_names_no_folder_of_the_project_is_refused(tmp_path, folder):
    root = tmp_path / "project"
    write(root, "pkg/a.py", "")
    write(root, "real/a/b/c.py", "")
    write(tmp_path, "outside/a.py", "")
    (root / "link").symlink_to("real", target_is_directory=True)
    write(root, "earnest.toml", f"[pytest]\nfolder = {folder.format(root=root)}\n")
    with pytest.raises(evidence.EvidenceError, match=r"earnest\.toml: `folder`"):
        evidence.settings(root)


# [utest->earnest-req-70]
def test_only_a_folder_of_the_tree_on_pythonpath_moves_to_where_the_mutants_are(tmp_path):
    tree = tmp_path / "tree"
    write(tree, "src/a.py", "")
    write(tree, "lib.zip", "")
    (tmp_path / "other").mkdir()
    entries = [str(tree / "src"), str(tree), str(tree / "lib.zip"), str(tmp_path / "other")]
    assert [evidence._in_mutants(tree, entry) for entry in entries] == [
        str(tree / "mutants/src"),
        str(tree / "mutants"),
        str(tree / "lib.zip"),  # an archive stays a file: a folder in its place would hide it
        str(tmp_path / "other"),
    ]


# [utest->earnest-req-70]
def test_pythonpath_folders_inside_one_another_are_both_made_for_the_mutants(tmp_path):
    tree = tmp_path / "work" / "tree"
    write(tree, "src/a.py", "x\n")
    wanted = [evidence.Mutant("src/a.py", 1, "a.x_f__mutmut_1", None, "shop-req-1")]
    # What `PYTHONPATH=src:.` becomes: the second folder is there as soon as the first one is made.
    paths = (str(tree / "mutants/src"), str(tree / "mutants"))
    tests = evidence._Selection(("test_a.py::test_a",), frozenset(), paths)
    owners = {"shop-req-1": evidence._Owner((), tests)}
    (only,) = evidence._parts(tree, "plugin", wanted, (owners, evidence._Lines.of(wanted, owners, tests.effort)), tests)
    assert only.env["PYTHONPATH"].split(os.pathsep)[1:] == list(paths)
    assert (tree / "mutants/src").is_dir()


# [utest->earnest-req-103]
# [utest->earnest-req-127]
def test_mutmut_changes_the_measured_files_and_runs_the_linked_tests_alone(tmp_path, monkeypatch):
    for name in ("src/a%.py", "src/b.py", "data/prices.csv", "notes 100%.txt", "pytest.ini"):
        write(tmp_path, name, "")
    files = ["src/a%.py", "src/b.py"]
    tests = ["tests/test_100%.py::test_a", "tests/test_b.py::test_b"]
    evidence._configure(tmp_path, files, tests, ("-p", "observer"))
    monkeypatch.chdir(tmp_path)
    config = _load_config()  # as mutmut itself reads the copy
    assert config.source_paths == [Path(name) for name in files]
    assert config.pytest_add_cli_args_test_selection == [f"./{node}" for node in tests]
    assert config.pytest_add_cli_args == ["-p", "observer"]
    # Every top-level entry, so that the tests find their files beside the mutants.
    assert set(config.also_copy) >= {Path(name) for name in ("src", "data", "notes 100%.txt", "pytest.ini")}


# [utest->earnest-req-127]
@pytest.mark.parametrize(
    ("name", "content", "said"),
    [
        (
            "pyproject.toml",
            b"[tool.mutmut]\nsource_paths = ['src']\n",
            "pyproject.toml has its own [tool.mutmut], which mutmut would read instead of Earnest's",
        ),
        (
            "setup.cfg",
            b"[mutmut]\nsource_paths = src\n",
            "setup.cfg has its own [mutmut], which Earnest's section would replace",
        ),
        (
            "pyproject.toml",
            b"tool = 1\n",
            "pyproject.toml's tool is not a table, so [tool.mutmut] cannot be looked for",
        ),
        ("pyproject.toml", b"\xff\n", "pyproject.toml is not UTF-8, so [tool.mutmut] cannot be looked for"),
        ("setup.cfg", b"\xff\n", "setup.cfg cannot be read, so mutmut's section cannot be merged into it"),
    ],
    ids=["own in pyproject", "own in setup.cfg", "tool no table", "pyproject unreadable", "setup.cfg unreadable"],
)
def test_settings_that_could_hide_another_test_selection_are_refused_and_named(tmp_path, name, content, said):
    (tmp_path / name).write_bytes(content)
    with pytest.raises(evidence.EvidenceError) as error:
        evidence._configure(tmp_path, ["a.py"], ["test_a.py::test_a"])
    assert str(error.value).split(" (")[0] == f"evidence: {said}"  # after that comes the reader's own detail
    assert (tmp_path / name).read_bytes() == content


# [utest->earnest-req-127]
@pytest.mark.parametrize(
    "node", ["test_a.py::test_a[\n]", "test_a.py::test_a[\r]"], ids=["line feed", "carriage return"]
)
def test_a_test_name_that_would_split_into_another_selection_is_refused(tmp_path, node):
    with pytest.raises(evidence.EvidenceError) as error:
        evidence._configure(tmp_path, ["a.py"], [node])
    assert str(error.value) == "evidence: mutmut cannot represent a path containing a line break"
    assert not (tmp_path / "setup.cfg").exists()


# [utest->earnest-req-60]
@pytest.mark.parametrize("pyproject", ['[project]\nname = "shop"\n', "[tool.pytest.ini_options]\naddopts = '-q'\n"])
def test_a_projects_own_pytest_settings_stay_beside_mutmuts(tmp_path, pyproject):
    write(tmp_path, "pyproject.toml", pyproject)
    write(tmp_path, "setup.cfg", "[tool:pytest]\naddopts = -q\n")
    evidence._configure(tmp_path, ["a.py"], ["test_a.py::test_a"])
    assert (tmp_path / "pyproject.toml").read_text() == pyproject
    assert "[tool:pytest]\naddopts = -q\n" in (tmp_path / "setup.cfg").read_text()


# [utest->earnest-req-60]
def test_settings_in_utf_8_are_kept_on_a_system_with_another_encoding(tmp_path):
    here, there = tmp_path / "here", tmp_path / "there"
    for folder in (here, there):
        folder.mkdir()
        (folder / "pyproject.toml").write_text('[project]\nname = "shop"  # Prüfung\n', encoding="utf-8")
        (folder / "setup.cfg").write_text("[tool:pytest]\n# Prüfung\naddopts = -k Prüfung\n", encoding="utf-8")
    script = (
        "import locale, sys\n"
        "from pathlib import Path\n"
        "from earnest import evidence\n"
        "assert locale.getencoding() != 'UTF-8'\n"
        "evidence._configure(Path(sys.argv[1]), ['a.py'], ['test_a.py::test_a'])\n"
    )
    environment = {
        **os.environ,
        "LC_ALL": "C",
        "PYTHONUTF8": "0",
        "PYTHONCOERCECLOCALE": "0",
        "PYTHONPATH": str(Path(evidence.__file__).parents[1]),
    }
    done = subprocess.run(
        [sys.executable, "-c", script, str(there)], env=environment, capture_output=True, text=True, check=False
    )
    evidence._configure(here, ["a.py"], ["test_a.py::test_a"])
    assert done.returncode == 0, done.stderr
    written = (there / "setup.cfg").read_text(encoding="utf-8")
    assert "addopts = -k Prüfung" in written
    assert written == (here / "setup.cfg").read_text(encoding="utf-8")


# [utest->earnest-req-33]
def test_what_the_check_leaves_out_is_neither_copied_nor_a_changed_input(files_repo, tmp_path):
    left_out = [
        ".agent/tool.py",
        "env/lib/a.py",
        "vendored/clone/a.py",
        "src/__pycache__/a.cpython-312.pyc.1234",  # what Python leaves when it is stopped while it writes a cache
    ]
    markers = ["env/pyvenv.cfg", "vendored/clone/.git/config"]
    # the workflow is no input, yet tests may read it
    kept = [".github/tool.py", ".github/workflows/ci.yml", "src/a.py"]
    repo = files_repo(dict.fromkeys([*kept, *left_out, *markers], "x = 1\n"))
    version = evidence.input_version(repo)
    copy = evidence._copy(repo, tmp_path / "copy")
    assert sorted(path.relative_to(copy).as_posix() for path in copy.rglob("*") if path.is_file()) == kept
    for path in left_out:
        write(repo, path, "x = 2\n")
    evidence.verify_inputs(repo, version)
    write(repo, ".github/tool.py", "x = 2\n")  # the one hidden folder whose files tests read
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        evidence.verify_inputs(repo, version)


# [utest->earnest-req-33]
def test_the_copy_for_a_change_holds_its_specs_also_in_a_folder_that_is_else_left_out(files_repo, tmp_path):
    added = "## ADDED Requirements\n" + requirement(2, "Modules").removeprefix("## Requirements\n")
    repo = files_repo(
        {"openspec/specs/total/spec.md": HEAD + requirement(), delta("two", "node_modules"): added},
    )
    version = evidence.input_version(repo, "change:two")
    copy = evidence._copy(repo, tmp_path / "copy", "change:two")
    evidence.verify_inputs(copy, version, "change:two")


# [utest->earnest-req-33]
def test_a_scope_that_names_no_change_is_refused_and_named(tmp_path):
    write(tmp_path, "openspec/specs/total/spec.md", HEAD + requirement())
    with pytest.raises(evidence.EvidenceError) as error:
        evidence.input_version(tmp_path, "two")
    assert str(error.value) == "evidence: invalid scope 'two'"


# [utest->earnest-req-15]
# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("binding", "advice"),
    [
        (None, "Check the pytest-bdd plugin"),
        ("earnestScenario", "Check the pytest-bdd plugin or the `earnestScenario` arguments"),
    ],
    ids=["pytest-bdd", "Jest"],
)
def test_a_scenario_without_an_execution_says_which_binding_to_check(tmp_path, binding, advice):
    write(tmp_path, "openspec/specs/total/spec.md", HEAD + requirement())
    pair(tmp_path, "shop-scn-1", "Work works")
    if binding:
        write(tmp_path, "tests/steps.test.ts", f"// [utest->shop-req-1]\n{binding}('shop-scn-1', () => {{}});\n")
    index = build_index(specs.read(tmp_path), adapters.scan(tmp_path))
    nothing_ran = evidence.Measurement(index, (), {}, ())
    result = evidence.validate(
        tmp_path, evidence.input_version(tmp_path), evidence.required_cases(tmp_path, index), nothing_ran
    )
    said = f"no unique execution. {advice} and bind the scenario exactly once"
    assert result.blocked
    assert any(said in finding.message for finding in result.findings), json.dumps([f.message for f in result.findings])
