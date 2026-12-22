"""Measure projects that hold Earnest's own package, or a package below the top folder."""

import pytest

from earnest import cli, coverage, evidence, pytest_runner
from tests.own_package_support import CALL, CASE, EMPTY, FOLDER, UNIT, own_package, small_package
from tests.sarif import write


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
