"""Run small projects as the check does, and hold what the run reports and what it leaves behind."""

import os
from types import SimpleNamespace

import pytest

from earnest import evidence, pytest_runner
from tests.sarif import write


_BINDING = "sha256:" + "a" * 64
_PASSING = {"test_slots.py": "def test_full():\n    assert 2 + 3 == 5\n"}


def _project(root, files):
    for path, text in files.items():
        write(root, path, text)
    return root


def _refused(run, message):
    with pytest.raises(evidence.EvidenceError) as caught:
        run()
    assert str(caught.value) == message


def _files(root):
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if "__pycache__" not in path.parts}


# [utest->earnest-req-60]
def test_a_run_in_a_named_folder_names_everything_from_the_root_and_leaves_no_file(tmp_path, monkeypatch):
    root = _project(
        tmp_path / "project",
        {
            "pkg/slots.py": "def free():\n    return 5\n",
            "pkg/slots.feature": "Feature: Slots\n  Scenario: Full\n    Then the slots are full\n",
            "pkg/test_slots.py": "from pytest_bdd import scenario, then\n"
            "from slots import free\n\n\n"
            "@scenario('slots.feature', 'Full')\n"
            "def test_full():\n    pass\n\n\n"
            "@then('the slots are full')\n"
            "def full():\n    assert free() == 5\n\n\n"
            "def test_free():\n    assert free() == 5\n",
        },
    )
    before = _files(root)
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")  # where Earnest itself runs must not matter

    result = pytest_runner.run(root, [], _BINDING, "pkg")

    full, free = "pkg/test_slots.py::test_full", "pkg/test_slots.py::test_free"
    assert {phase.node for phase in result.phases} == {full, free}
    assert {phase.location for phase in result.phases if phase.node == free} == {"pkg/test_slots.py"}
    assert result.failing == ()
    assert "pkg/test_slots.py" in result.tests
    assert result.files["pkg/slots.py"].contexts["1"] == [""]
    assert sorted(result.files["pkg/slots.py"].contexts["2"]) == [f"{free}|run", f"{full}|run"]
    (execution,) = result.bdd
    assert (execution.node, execution.path, execution.complete) == (full, "pkg/slots.feature", True)
    assert execution.paths == ("pkg/test_slots.py",)
    assert _files(root) == before


# [utest->earnest-req-70]
def test_a_run_keeps_the_callers_environment_and_reads_pythonpath_from_the_project(tmp_path, monkeypatch):
    checkout = _project(
        tmp_path / "checkout",
        {
            "project/src/inside.py": "VALUE = 1\n",
            "project/test_path.py": "import os\n\nimport inside\nimport outside\n\n\n"
            "def test_path():\n"
            "    assert os.environ['PYTHONCALLERSETTING'] == 'kept'\n"
            "    assert inside.VALUE == outside.VALUE\n",
            "shared/outside.py": "VALUE = 1\n",
        },
    )
    copy = _project(tmp_path / "copy", {})
    for name in ("src/inside.py", "test_path.py"):
        write(copy, name, (checkout / "project" / name).read_text(encoding="utf-8"))
    monkeypatch.setenv("PYTHONCALLERSETTING", "kept")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(("src", "../shared")))

    result = pytest_runner.run(copy, [], _BINDING, project=checkout / "project")

    assert result.failing == ()
    assert result.files["src/inside.py"].executed == {1}


# [utest->earnest-req-73]
def test_the_temporary_files_of_the_tests_go_to_a_private_folder_of_the_run(tmp_path):
    root = _project(
        tmp_path / "project",
        {
            "test_tmp.py": "import os\nfrom pathlib import Path\n\n\n"
            "def test_tmp(tmp_path):\n"
            "    private = Path(os.environ['PYTEST_DEBUG_TEMPROOT']).resolve()\n"
            f"    assert private.name.startswith({evidence.ORIGINAL_PREFIX!r})\n"
            "    assert tmp_path.is_relative_to(private)\n",
        },
    )
    assert pytest_runner.run(root, [], _BINDING).failing == ()


# [utest->earnest-req-33]
def test_what_a_report_holds_beside_its_outcome_does_not_change_the_case(tmp_path):
    root = _project(
        tmp_path / "project",
        {
            "test_noisy.py": "import sys\n\n\n"
            "def test_noisy(record_property):\n"
            "    record_property('slots', 5)\n"
            "    print('out')\n"
            "    print('err', file=sys.stderr)\n",
        },
    )
    result = pytest_runner.run(root, ["-o", "junit_logging=all"], _BINDING)
    assert [phase.outcome for phase in result.phases] == ["passed"] * 3


# [utest->earnest-req-33]
def test_the_file_of_a_case_and_the_file_of_its_function_are_both_test_files(tmp_path):
    root = _project(
        tmp_path / "project",
        {
            "shared_cases.py": "def test_shared():\n    assert True\n",
            "test_slots.py": "from shared_cases import test_shared\n",
        },
    )
    assert pytest_runner.run(root, [], _BINDING).tests == {"test_slots.py", "shared_cases.py"}


# [utest->earnest-req-33]
def test_a_case_in_a_class_is_read_as_part_of_its_file(tmp_path):
    test = "class TestSlots:\n    def test_in_a_class(self):\n        assert True\n"
    root = _project(tmp_path / "project", {"test_slots.py": test})
    assert pytest_runner.run(root, [], _BINDING).tests == {"test_slots.py"}


# [utest->earnest-req-33]
def test_every_way_a_case_can_end_is_read_and_only_failures_are_named(tmp_path):
    root = _project(
        tmp_path / "project",
        {
            "test_ends.py": "import pytest\n\n\n"
            "@pytest.fixture\n"
            "def broken():\n    pytest.fail('setup')\n\n\n"
            "@pytest.fixture\n"
            "def dirty():\n    yield\n    pytest.fail('cleanup')\n\n\n"
            "@pytest.fixture\n"
            "def optional():\n    yield\n    pytest.skip('cleanup')\n\n\n"
            "def test_call():\n    assert False\n\n\n"
            "def test_setup(broken):\n    pass\n\n\n"
            "def test_teardown(dirty):\n    pass\n\n\n"
            "def test_both(dirty):\n    assert False\n\n\n"
            "def test_skipped():\n    pytest.skip('optional')\n\n\n"
            "def test_left(optional):\n    pass\n",
        },
    )
    result = pytest_runner.run(root, [], _BINDING)
    assert result.failing == tuple(f"test_ends.py::test_{name}" for name in ("both", "call", "setup", "teardown"))
    assert result.tests == {"test_ends.py"}


# [utest->earnest-req-33]
def test_a_project_without_a_test_gives_an_empty_result(tmp_path):
    root = _project(tmp_path / "project", {"slots.py": "FREE = 5\n"})
    assert pytest_runner.run(root, [], _BINDING) == pytest_runner.RunnerResult((), {}, (), set())


# [utest->earnest-req-33]
def test_an_unfinished_run_is_refused_with_the_end_of_its_output(tmp_path):
    root = _project(
        tmp_path / "project",
        {
            # Written after pytest's own report, with a byte that is no UTF-8 ahead of the part that is kept.
            "conftest.py": "import atexit\nimport os\n\natexit.register(os.write, 2, b'\\xffa' + b'x' * 1000)\n",
            "test_broken.py": "def test_broken(:\n",
        },
    )
    _refused(lambda: pytest_runner.run(root, [], _BINDING), "coverage: pytest exited 2: " + "x" * 1000)


# [utest->earnest-req-33]
def test_a_run_that_takes_too_long_is_refused_as_such(tmp_path, monkeypatch):
    root = _project(tmp_path / "project", {"test_slow.py": "import time\n\n\ndef test_slow():\n    time.sleep(60)\n"})
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 1)
    _refused(
        lambda: pytest_runner.run(root, [], _BINDING), "coverage: pytest timed out: it finished no test phase for 1 s"
    )


# [utest->earnest-req-33]
def test_a_run_whose_contexts_cannot_be_reported_is_refused_as_such(tmp_path, monkeypatch):
    root = _project(tmp_path / "project", _PASSING)
    run = evidence._process

    def process(command, *rest):
        return SimpleNamespace(returncode=1) if "--show-contexts" in command else run(command, *rest)

    monkeypatch.setattr(evidence, "_process", process)
    _refused(
        lambda: pytest_runner.run(root, [], _BINDING),
        "coverage: could not read test contexts for the coverage report",
    )


# [utest->earnest-req-71]
def test_the_refusal_of_project_hooks_names_each_one_and_says_what_to_do(tmp_path):
    hooks = "def pytest_runtest_setup(item):\n    pass\n\n\ndef pytest_runtest_call(item):\n    pass\n"
    root = _project(tmp_path / "project", {"conftest.py": hooks, **_PASSING})
    _refused(
        lambda: pytest_runner.run(root, [], _BINDING),
        "coverage: the project defines pytest hooks that can earn credit for a test that checks nothing:"
        " pytest_runtest_call in conftest.py, pytest_runtest_setup in conftest.py."
        " Move their work into fixtures or the tests, or use an installed plugin."
        " A project may define only the hooks of session start and collection",
    )
