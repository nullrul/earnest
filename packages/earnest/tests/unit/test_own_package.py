"""Measure projects that hold Earnest's own package, or a package below the top folder."""

import json

import pytest

from earnest import adapters, cli, coverage, evidence, jest_runner, judge, pytest_runner
from tests.own_package_support import CALL, CASE, EMPTY, FOLDER, UNIT, own_package, small_package
from tests.sarif import read, record, results, run_earnest, sarif_run, write


def _hits(root):
    index, levels, _, _ = cli._read(root)
    return coverage.discover(root, index, cli._expected(root, index, levels)).hits


# [utest->earnest-req-59]
@pytest.mark.parametrize("path", [None, "src"])
def test_the_observer_of_the_run_never_supplies_hits(tmp_path, monkeypatch, path):
    if path:
        monkeypatch.setenv("PYTHONPATH", path)  # the subject is importable before pytest reads its settings
    assert _hits(own_package(tmp_path / "project", EMPTY, ".")) == {UNIT: frozenset(), CASE: frozenset()}


# [utest->earnest-req-59]
def test_a_direct_call_of_observer_code_supplies_hits(tmp_path):
    hits = _hits(own_package(tmp_path / "project", CALL, "."))
    assert all(("src/earnest/pytest_observer.py" in {path for path, _ in hits[node]}) for node in (UNIT, CASE))


# [utest->earnest-req-60]
def test_nested_results_are_named_from_the_top_folder(tmp_path):
    root = small_package(tmp_path / "project")
    result = pytest_runner.run(root, [], "sha256:" + "a" * 64, FOLDER)
    assert {phase.node for phase in result.phases} == {f"{FOLDER}/{UNIT}", f"{FOLDER}/{CASE}"}
    assert {f"{FOLDER}/tests/test_unit.py", f"{FOLDER}/tests/steps/test_work.py"} <= result.tests
    assert [case.node for case in result.bdd] == [f"{FOLDER}/{CASE}"]
    labels = {label for names in result.files[f"{FOLDER}/src/pkg/value.py"].contexts.values() for label in names}
    assert labels >= {f"{FOLDER}/{UNIT}|run", f"{FOLDER}/{CASE}|run"}


# [utest->earnest-req-60]
def test_a_test_that_replaces_the_environment_keeps_the_observation(tmp_path):
    root = small_package(tmp_path / "project")
    write(
        root,
        f"{FOLDER}/tests/conftest.py",
        "import os\n\nimport pytest\n\n\n@pytest.fixture(autouse=True)\ndef bare(monkeypatch):\n"
        '    monkeypatch.setattr(os, "environ", {})\n',
    )
    result = pytest_runner.run(root, [], "sha256:" + "a" * 64, FOLDER)
    assert result.failing == ()
    assert {phase.node for phase in result.phases} == {f"{FOLDER}/{UNIT}", f"{FOLDER}/{CASE}"}
    (case,) = result.bdd
    assert case.complete
    assert sorted(case.paths) == [f"{FOLDER}/tests/steps/test_work.py"]


# [utest->earnest-req-60]
def test_a_failing_nested_test_is_named_from_the_top_folder(tmp_path):
    root = small_package(tmp_path / "project")
    write(root, f"{FOLDER}/src/pkg/value.py", "def value():\n    return 2\n")
    result = pytest_runner.run(root, [], "sha256:" + "a" * 64, FOLDER)
    assert result.failing == (f"{FOLDER}/{CASE}", f"{FOLDER}/{UNIT}")


# [utest->earnest-req-60]
def test_nested_code_outside_the_test_folder_cannot_be_mutated(tmp_path):
    with pytest.raises(evidence.EvidenceError, match=r"scripts/tool\.py lies outside packages/tool"):
        evidence.within(FOLDER, "scripts/tool.py")
    assert evidence.within(FOLDER, f"{FOLDER}/{UNIT}") == UNIT
    assert evidence.within(".", UNIT) == UNIT


# [utest->earnest-req-60]
@pytest.mark.parametrize("text", [None, "", "[pytest]\n", '[pytest]\nfolder = "."\n'])
def test_without_a_named_folder_tests_run_at_the_top(tmp_path, text):
    if text is not None:
        write(tmp_path, "earnest.toml", text)
    assert evidence.test_folder(tmp_path) == "."


# [utest->earnest-req-60]
def test_a_named_folder_is_normalized_and_bound_to_the_input_version(tmp_path):
    root = small_package(tmp_path / "project")
    before = evidence.input_version(root)
    write(root, "earnest.toml", f'[pytest]\nfolder = "./{FOLDER}/"\n')
    assert evidence.test_folder(root) == FOLDER
    assert evidence.input_version(root) != before


# [utest->earnest-req-60]
def test_a_linked_folder_is_refused(tmp_path):
    root = small_package(tmp_path / "project")
    (root / "link").symlink_to(root / FOLDER, target_is_directory=True)
    write(root, "earnest.toml", '[pytest]\nfolder = "link"\n')
    with pytest.raises(evidence.EvidenceError, match="link"):
        evidence.test_folder(root)


# [utest->earnest-req-60]
@pytest.mark.parametrize("own", ["assert False", EMPTY])
def test_a_namesake_outside_the_test_folder_cannot_stand_in_for_a_required_test(tmp_path, monkeypatch, own):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    root = small_package(tmp_path / "project")
    settings = read(root, f"{FOLDER}/pyproject.toml")
    outside = settings.replace('testpaths = ["tests"]', 'testpaths = ["tests/steps", "../../other"]')
    write(root, f"{FOLDER}/pyproject.toml", outside)
    write(root, "other/tests/test_unit.py", read(root, f"{FOLDER}/tests/test_unit.py").partition("\n")[2])
    write(root, f"{FOLDER}/tests/test_unit.py", f"# [utest->shop-req-1]\ndef test_unit():\n    {own}\n    # end\n")
    run = run_earnest(root, "check")
    assert run.returncode == 2, run.stderr
    assert "other/tests/test_unit.py lies outside the folder in which pytest runs" in run.stderr
    assert not (root / ".earnest").exists()


# [utest->earnest-req-60]
def test_the_results_of_a_hand_run_in_the_test_folder_are_no_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    root = small_package(tmp_path / "project")
    assert run_earnest(root, "check").returncode == 0
    for name in ("tests/test_unit.py", "tests/steps/test_work.py"):  # the tests no longer check the value
        write(root, f"{FOLDER}/{name}", read(root, f"{FOLDER}/{name}").replace("assert value() == 1", "value()"))
    before = evidence.input_version(root)
    # What mutmut keeps of a kill. It reuses the result while the function's hash is the same.
    kill = {
        "exit_code_by_key": {"pkg.value.x_value__mutmut_1": 1},
        "hash_by_function_name": {"x_value": "957b3918350d"},
        "type_check_error_by_key": {},
        "durations_by_key": {"pkg.value.x_value__mutmut_1": 0.1},
        "estimated_durations_by_key": {"pkg.value.x_value__mutmut_1": 0.1},
    }
    write(root, f"{FOLDER}/mutants/src/pkg/value.py.meta", json.dumps(kill))
    write(root, f"{FOLDER}/mutants/tests/test_unit.py", read(root, f"{FOLDER}/tests/test_unit.py"))
    assert evidence.input_version(root) == before
    assert not [path for path in adapters.source_paths(root) if "mutants" in path]
    run = run_earnest(root, "check")
    assert run.returncode == 1, run.stderr
    (survivor,) = [row for row in results(run) if row["level"] == "error"]
    assert "survives the tests" in survivor["message"]["text"]
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {"shop-req-1": "judged"}
    assert record(root)["evidence"]["shop-req-1"]["result"] != "passed"


# [utest->earnest-req-60]
@pytest.mark.parametrize(
    "text", ["[pytest\n", "pytest = 3\n", '[pytest]\nfolder = "."\n', '[pytest]\nfolder = "tool"\n']
)
def test_other_folders_named_mutants_stay_sources(tmp_path, text):
    write(tmp_path, "earnest.toml", text)
    for folder in ("", "tool/", "lib/"):
        write(tmp_path, f"{folder}mutants/code.py", "")
    left = ["lib/mutants/code.py"] if "tool" in text else ["lib/mutants/code.py", "tool/mutants/code.py"]
    assert list(adapters.source_paths(tmp_path)) == left
    assert [path for path in evidence._project_paths(tmp_path) if path.endswith(".py")] == left


# [utest->earnest-req-60]
@pytest.mark.parametrize("target", ["nowhere.toml", "real.toml"])
def test_a_linked_settings_file_is_refused(tmp_path, target):
    root = small_package(tmp_path / "project")
    (root / "earnest.toml").rename(root / "real.toml")
    (root / "earnest.toml").symlink_to(target)
    with pytest.raises(evidence.EvidenceError, match=r"earnest\.toml: it must be a file of its own, not a link"):
        evidence.test_folder(root)


# [utest->earnest-req-60]
def test_a_wrong_setting_stops_before_jest(tmp_path, monkeypatch):
    root = small_package(tmp_path / "project")
    index, _, _, _ = cli._read(root)
    write(root, "earnest.toml", '[judge]\nmodel = "x"\n')
    monkeypatch.setattr(jest_runner, "prepare", lambda *_: pytest.fail("Jest was prepared"))
    with pytest.raises(evidence.EvidenceError, match=r"earnest\.toml: .*judge"):
        coverage.discover(root, index, ())


# [utest->earnest-req-60]
def test_pytest_settings_above_the_test_folder_are_refused(tmp_path):
    root = small_package(tmp_path / "project")
    (root / FOLDER / "pyproject.toml").rename(root / "pyproject.toml")
    with pytest.raises(evidence.EvidenceError, match=r"pyproject\.toml lie above packages/tool.*move them"):
        _hits(root)


# [utest->earnest-req-60]
def test_settings_of_other_tools_above_the_test_folder_are_allowed(tmp_path):
    root = small_package(tmp_path / "project")
    write(root, "pyproject.toml", "[tool.ruff]\nline-length = 100\n")
    assert coverage._project_options(root, FOLDER) == []
    (root / FOLDER / "pyproject.toml").unlink()
    assert coverage._project_options(root, FOLDER) == []


# [utest->earnest-req-60]
def test_code_that_mutmut_cannot_change_stops_before_the_judge(tmp_path, monkeypatch):
    root = small_package(tmp_path / "project")
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{root / 'stub.json'}")
    (root / "lib").mkdir()
    (root / FOLDER / "src/pkg").rename(root / "lib/pkg")
    settings = read(root, f"{FOLDER}/pyproject.toml").replace('["src"]', '["../../lib"]')
    write(root, f"{FOLDER}/pyproject.toml", settings)
    monkeypatch.setattr(judge, "judge", lambda *_: pytest.fail("the judge was asked"))
    with pytest.raises(evidence.EvidenceError, match=r"lib/pkg/value\.py lies outside packages/tool"):
        cli._check(root)
