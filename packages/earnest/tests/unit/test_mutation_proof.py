"""Only a failed test of a mutation run detects its mutant, under real pytest and mutmut."""

import os
import tempfile
from pathlib import Path

import pytest

from earnest import evidence
from tests.mutation_proof_support import (
    DEEP_TREE,
    EVERY_SECOND,
    KEEP,
    LEFTOVER,
    NO_FAILURE,
    ORDER,
    TEARDOWN,
    UNIT,
    deep_tree,
    ended_without_failure,
    failing_fixture,
    order_dependent,
    order_dependent_rows,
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


def _unproven_order(root, test):
    done = run_earnest(root, "check")
    assert done.returncode == 2, done.stderr
    assert "so its run is incomplete" in done.stderr
    assert "on the unchanged code" in done.stderr
    assert test in done.stderr
    assert not (root / ".earnest").exists()


# [utest->earnest-req-72]
@pytest.mark.parametrize("case", ORDER)
def test_a_test_that_depends_on_what_ran_before_it_detects_nothing(tmp_path, case):
    test = "test_work_works" if case == "fails after a test that then runs earlier" else "test_unit"
    _unproven_order(order_dependent(tmp_path / "project", *ORDER[case]), test)


# [utest->earnest-req-72]
def test_a_test_that_fails_every_second_time_detects_nothing_when_each_worker_has_one_mutant(tmp_path):
    root = order_dependent(tmp_path / "project", *ORDER[EVERY_SECOND])
    source = f"{FOLDER}/src/pkg/value.py"
    write(root, source, read(root, source).replace("return 1", "return 1 + 2 + 3", 1))
    write(root, "earnest.toml", read(root, "earnest.toml") + "[mutation]\nworkers = 6\n")
    _unproven_order(root, "test_unit")


# [utest->earnest-req-72]
def test_a_bdd_row_that_needs_another_row_detects_nothing(tmp_path):
    _unproven_order(order_dependent_rows(tmp_path / "project"), "test_work_works[2]")


# [utest->earnest-req-72]
def test_state_that_every_mutation_run_inherits_detects_nothing(tmp_path):
    # mutmut runs the tests in its own process first, and each mutation run starts as a copy of that process
    needs = "import builtins; assert hasattr(builtins, 'ran_before'); from pkg.value import value; value()"
    leaves = "import builtins, time; time.sleep(0.1); builtins.ran_before = True; from pkg.value import value; value()"
    done = run_earnest(order_dependent(tmp_path / "project", needs, leaves, ""), "check")
    assert done.returncode == 1, done.stderr
    assert "survives the tests" in done.stderr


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
    with evidence.PrivateFolder("x-") as folder:
        assert Path(folder).is_dir()
    body = OSError("body")
    with pytest.raises(OSError, match="body"), evidence.PrivateFolder("x-"):
        raise body


# [utest->earnest-req-73]
def test_a_private_folder_has_its_prefix_and_is_gone_after_the_block():
    with evidence.PrivateFolder("own-") as folder:
        assert Path(folder).name.startswith("own-")
        write(Path(folder), "sub/file", "")
    assert not Path(folder).exists()


# [utest->earnest-req-73]
@pytest.mark.parametrize("error", [OSError, RecursionError, KeyError])
def test_an_error_of_the_body_leaves_a_private_folder_that_is_gone(error):
    body = error("body")
    with pytest.raises(error) as raised, evidence.PrivateFolder("x-") as folder:
        raise body
    assert raised.value is body
    assert not Path(folder).exists()


# [utest->earnest-req-73]
def test_a_private_folder_deletes_what_it_can_past_an_entry_that_it_cannot(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    unlink, refused = os.unlink, []

    def refuse_the_first(path, *args, **kwargs):
        if not refused:
            refused.append(Path(path).name)
            raise OSError
        unlink(path, *args, **kwargs)

    with evidence.PrivateFolder("x-") as folder:
        write(Path(folder), "one", "")
        write(Path(folder), "two", "")
        monkeypatch.setattr(os, "unlink", refuse_the_first)
    assert [left.name for left in Path(folder).iterdir()] == refused


# [utest->earnest-req-73]
def test_a_private_folder_hides_no_other_error_of_its_cleanup(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        msg = "cleanup"
        raise ValueError(msg)

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(tempfile.TemporaryDirectory, "_rmtree", fail)
    with pytest.raises(ValueError, match="cleanup"), evidence.PrivateFolder("x-"):
        pass


# [utest->earnest-req-73]
def test_the_campaign_s_folder_name_leaves_room_for_more_digits_of_pytest_s_folders():
    assert len(evidence.ORIGINAL_PREFIX) - len(evidence.CAMPAIGN_PREFIX) >= 3
