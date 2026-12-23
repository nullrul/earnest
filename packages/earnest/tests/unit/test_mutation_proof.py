"""Only a failed test of a mutation run detects its mutant, under real pytest and mutmut."""

import tempfile
from pathlib import Path

import pytest

from earnest import evidence
from tests.mutation_proof_support import (
    DEEP_TREE,
    KEEP,
    LEFTOVER,
    NO_FAILURE,
    TEARDOWN,
    UNIT,
    deep_tree,
    ended_without_failure,
    failing_fixture,
    remove_leftover,
    unremovable_leftover,
)
from tests.own_package_support import FOLDER, small_package
from tests.project_hooks_support import unchecked_project
from tests.sarif import read, results, run_earnest, sarif_run, write


@pytest.fixture(autouse=True)
def judge(monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")


# [utest->earnest-req-72]
@pytest.mark.parametrize("conftest", NO_FAILURE.values(), ids=NO_FAILURE)
def test_a_mutation_run_that_ends_without_a_failed_test_is_incomplete(tmp_path, conftest):
    root = ended_without_failure(tmp_path / "project", conftest)
    done = run_earnest(root, "check")
    assert done.returncode == 2, done.stderr
    assert "pkg.value.x_value__mutmut_1 at src/pkg/value.py:2" in done.stderr
    assert "so its run is incomplete" in done.stderr
    assert not (root / ".earnest").exists()


_VALUE = "    from pkg.value import value\n"
_FIXTURES = {
    "setup": f"{_VALUE}    assert value() == 1\n",
    "teardown": TEARDOWN,
    "strict xfail": f"{_VALUE}    if value() != 1:\n        request.applymarker(pytest.mark.xfail(strict=True))\n",
}


def _evidenced(root):
    done = run_earnest(root, "check")
    assert done.returncode == 0, done.stderr
    assert sarif_run(done.stdout)["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}


# [utest->earnest-req-72]
@pytest.mark.parametrize("check", _FIXTURES.values(), ids=_FIXTURES)
def test_a_failure_in_any_phase_of_a_test_detects_the_mutation(tmp_path, check):
    _evidenced(failing_fixture(tmp_path / "project", check))


# [utest->earnest-req-72]
def test_a_failed_bdd_step_alone_detects_the_mutation(tmp_path):
    root = small_package(tmp_path / "project")
    write(root, UNIT, read(root, UNIT).replace("assert value() == 1", KEEP))
    settings = f"{FOLDER}/pyproject.toml"
    write(root, settings, read(root, settings) + 'addopts = "--maxfail=5"\n')
    _evidenced(root)


# [utest->earnest-req-72]
def test_a_test_that_replaces_the_environment_still_detects_the_mutation(tmp_path):
    root = unchecked_project(tmp_path / "project", KEEP)
    body = "import os; os.environ = {}\n    assert value() == 1"
    write(root, UNIT, read(root, UNIT).replace(KEEP, body))
    _evidenced(root)


# [utest->earnest-req-72]
def test_a_process_that_the_tested_code_ends_is_no_failed_test(tmp_path):
    root = unchecked_project(tmp_path / "project", "import os\n    if value() != 1:\n        os._exit(1)")
    done = run_earnest(root, "check")
    assert done.returncode == 2, done.stderr
    assert "stopped with exit 1 although no test reported a failure" in done.stderr


# [utest->earnest-req-72]
def test_only_a_line_of_this_run_s_plugin_for_the_same_mutant_proves_a_kill(tmp_path):
    found = [evidence.Mutant("a.py", 1, key, code, "shop-req-1") for key, code in (("m.a", 1), ("m.b", 1), ("m.c", 0))]
    observer = tmp_path / "plugin"
    assert [each.code for each in evidence._proven(found, observer)] == [256, 256, 0]  # it never loaded
    observer.mkdir()
    write(observer, "failures", "plugin m.a\nother m.b\nm.b\nplugin m.c\nplugin fail\n")
    assert [each.code for each in evidence._proven(found, observer)] == [1, 256, 0]


# [utest->earnest-req-72]
def test_a_mutation_that_every_test_passes_survives(tmp_path):
    done = run_earnest(unchecked_project(tmp_path / "project", KEEP), "check")
    assert done.returncode == 1, done.stderr
    assert {each["ruleId"] for each in results(done)} == {"earnest/evidence-failed"}


# [utest->earnest-req-73]
@pytest.mark.parametrize("when", LEFTOVER.values(), ids=LEFTOVER)
def test_a_leftover_of_another_pytest_run_changes_no_result(tmp_path, monkeypatch, when):
    shared = tmp_path / "shared"
    root = unremovable_leftover(tmp_path / "project", shared, when)
    monkeypatch.setenv("TMPDIR", str(shared))
    try:
        done = run_earnest(root, "check")
    finally:
        remove_leftover(shared)
    assert done.returncode == 1, done.stderr
    assert {each["ruleId"] for each in results(done)} == {"earnest/evidence-failed"}


# [utest->earnest-req-73]
@pytest.mark.parametrize("when", DEEP_TREE.values(), ids=DEEP_TREE)
def test_a_tree_that_cleanup_cannot_delete_changes_no_result(tmp_path, monkeypatch, when):
    shared = tmp_path / "shared"
    shared.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(shared))  # what stays behind lands where this test removes it
    try:
        _evidenced(deep_tree(tmp_path / "project", when))
    finally:
        remove_leftover(shared)


# [utest->earnest-req-73]
@pytest.mark.parametrize("error", [PermissionError, RecursionError])
def test_a_failed_cleanup_neither_raises_nor_hides_an_error_of_the_body(tmp_path, monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(tempfile.TemporaryDirectory, "_rmtree", fail)  # what every Python version deletes with
    with evidence.private_folder("x-") as folder:
        assert Path(folder).is_dir()
    body = OSError("body")
    with pytest.raises(OSError, match="body"), evidence.private_folder("x-"):
        raise body


# [utest->earnest-req-73]
def test_the_campaign_s_folder_name_leaves_room_for_more_digits_of_pytest_s_folders():
    assert len(evidence.ORIGINAL_PREFIX) - len(evidence.CAMPAIGN_PREFIX) >= 3
