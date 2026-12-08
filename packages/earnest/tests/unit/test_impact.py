"""Tests for earnest.impact: the coverage map that a stage check takes, and the impact it selects."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from earnest import adapters, git, impact, judge, reporter
from earnest.git import Hunk
from earnest.index import Source, build_index
from tests.sarif import git_output


PROJECT = {
    "pytest.ini": "[pytest]\npythonpath = src\n",
    "src/pkg/__init__.py": "",
    "src/pkg/core.py": "def one():\n    return 1\n\n\ndef two():\n    return 2\n",
    "tests/test_nested.py": (
        "class TestOuter:\n    def test_method(self):\n        def test_inner():\n            pass\n\n"
        "        test_inner()\n"
    ),
    "tests/test_core.py": (
        "from pkg.core import one, two\n\n\ndef test_one():\n    assert one() == 1\n\n\ndef test_two():\n"
        "    assert two() == 2\n\n\ndef test_both():\n    assert one() + two() == 3\n"
    ),
}


def taken(repo):
    commit = git.head_commit(repo)
    (repo / ".earnest").mkdir()
    (repo / ".earnest" / ".gitignore").write_text("*\n", encoding="utf-8")
    assert impact.take_map(repo, commit) is None
    return commit


def test_take_map_keeps_the_data_file_under_the_commit_and_writes_nothing_else(files_repo):
    repo = files_repo(PROJECT)
    commit = taken(repo)
    assert impact.map_file(repo, commit).is_file()
    ignored = git_output(repo, "status", "--porcelain", "--untracked-files=all", "--ignored").splitlines()
    assert all(line.startswith("!! .earnest/") for line in ignored), ignored
    assert not list(repo.rglob("__pycache__"))
    assert sorted(path.name for path in (repo / ".earnest" / "coverage").iterdir()) == [commit, f"{commit}.json"]


def test_read_map_gives_each_line_the_sorted_node_ids_that_ran_it(files_repo):
    repo = files_repo(PROJECT)
    found = impact.read_map(repo, taken(repo))
    assert found[("src/pkg/core.py", 2)] == ("tests/test_core.py::test_both", "tests/test_core.py::test_one")
    assert found[("src/pkg/core.py", 6)] == ("tests/test_core.py::test_both", "tests/test_core.py::test_two")
    assert ("src/pkg/core.py", 1) not in found  # run at import, under the empty context of collection
    assert found[("tests/test_core.py", 5)] == ("tests/test_core.py::test_one",)


def test_a_failing_test_still_gives_a_map(files_repo):
    repo = files_repo(
        {**PROJECT, "tests/test_fail.py": "from pkg.core import one\n\n\ndef test_fails():\n    assert one() == 2\n"}
    )
    found = impact.read_map(repo, taken(repo))
    assert found[("src/pkg/core.py", 2)] == (
        "tests/test_core.py::test_both",
        "tests/test_core.py::test_one",
        "tests/test_fail.py::test_fails",
    )


def untaken(repo, **options):
    commit = git.head_commit(repo)
    (repo / ".earnest").mkdir(exist_ok=True)
    (repo / ".earnest" / ".gitignore").write_text("*\n", encoding="utf-8")
    reason = impact.take_map(repo, commit, **options)
    assert impact.read_map(repo, commit) is None
    assert not impact.map_file(repo, commit).exists()
    assert sorted(path.name for path in (repo / ".earnest" / "coverage").iterdir()) == []
    return reason


def test_a_repository_without_tests_gives_no_map_and_says_why(files_repo):
    repo = files_repo({"a.md": "a\n"})
    assert untaken(repo) == "pytest exited 5 (no tests collected)"
    assert git_output(repo, "status", "--porcelain", "--untracked-files=all") == ""


def fake_python(tmp_path, script):
    fake = tmp_path / "python"
    fake.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    fake.chmod(0o755)
    return str(fake)


def test_an_interpreter_without_pytest_gives_no_map_and_says_why(files_repo, tmp_path):
    reason = untaken(files_repo(PROJECT), python=fake_python(tmp_path, "exit 1"))
    assert reason == "the test run gave no coverage data"


@pytest.mark.parametrize(("code", "meaning"), [(2, "interrupted"), (3, "internal error"), (4, "usage error")])
def test_pytest_exit_codes_2_to_5_give_no_map(files_repo, tmp_path, code, meaning):
    reason = untaken(files_repo(PROJECT), python=fake_python(tmp_path, f"exit {code}"))
    assert reason == f"pytest exited {code} ({meaning})"


def test_a_test_run_that_times_out_gives_no_map_and_says_so(files_repo, tmp_path, monkeypatch):
    monkeypatch.setattr(impact, "MAP_TIMEOUT", 1)
    reason = untaken(files_repo(PROJECT), python=fake_python(tmp_path, "sleep 5"))
    assert reason == "the test run timed out after 1 s"


def test_a_failed_run_leaves_an_earlier_map_at_the_commit_as_it_was(files_repo, tmp_path):
    repo = files_repo(PROJECT)
    commit = taken(repo)
    before = impact.read_map(repo, commit)
    assert impact.take_map(repo, commit, python=fake_python(tmp_path, "exit 4")) is not None
    assert impact.read_map(repo, commit) == before


def test_the_map_run_reads_no_stdin_and_has_a_generous_timeout(files_repo, tmp_path):
    assert impact.MAP_TIMEOUT == 900
    repo = files_repo(
        {**PROJECT, "tests/test_stdin.py": "import sys\n\n\ndef test_stdin():\n    assert sys.stdin.read() == ''\n"}
    )
    assert impact.read_map(repo, taken(repo))[("src/pkg/core.py", 2)]


def test_a_timed_out_run_kills_the_processes_its_command_started(tmp_path, monkeypatch):
    monkeypatch.setattr(impact, "MAP_TIMEOUT", 0.5)
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    assert impact._process(command, tmp_path, {}) is None
    grandchild = int(pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while _alive(grandchild) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(grandchild)


def test_a_terminated_earnest_kills_the_processes_its_command_started(tmp_path):
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    script = (
        "from earnest import cli, impact\n"
        f"cli._read = lambda: impact._process({command!r}, None, {{}})\n"
        "raise SystemExit(cli.main(['plan']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], stderr=subprocess.PIPE, text=True)
    grandchild = None
    try:
        deadline = time.monotonic() + 30
        while not (pid.exists() and pid.read_text(encoding="utf-8").strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        grandchild = int(pid.read_text(encoding="utf-8"))
        child.send_signal(signal.SIGTERM)
        _, err = child.communicate(timeout=10)
        assert child.returncode == 2
        assert err == "earnest: interrupted\n"
        deadline = time.monotonic() + 5
        while _alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _alive(grandchild)
    finally:
        child.kill()
        child.wait()
        if grandchild is not None and _alive(grandchild):
            os.kill(grandchild, signal.SIGKILL)


def test_an_earnest_terminated_while_its_command_starts_kills_the_processes_it_started(tmp_path):
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    script = (
        "import subprocess, time\n"
        "started = subprocess.Popen._execute_child\n"
        "def slow(self, *args, **kwargs):\n"
        "    started(self, *args, **kwargs)\n"
        "    time.sleep(2)  # the command runs, but Popen has not returned: a loaded machine\n"
        "subprocess.Popen._execute_child = slow\n"
        "from earnest import cli, impact\n"
        f"cli._read = lambda: impact._process({command!r}, None, {{}})\n"
        "raise SystemExit(cli.main(['plan']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], stderr=subprocess.PIPE, text=True)
    grandchild = None
    try:
        deadline = time.monotonic() + 30
        while not (pid.exists() and pid.read_text(encoding="utf-8").strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        grandchild = int(pid.read_text(encoding="utf-8"))
        child.send_signal(signal.SIGTERM)
        _, err = child.communicate(timeout=10)
        assert child.returncode == 2
        assert err == "earnest: interrupted\n"
        deadline = time.monotonic() + 5
        while _alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _alive(grandchild)
    finally:
        child.kill()
        child.wait()
        if grandchild is not None and _alive(grandchild):
            os.kill(grandchild, signal.SIGKILL)


def test_a_terminated_earnest_exits_2_when_the_reader_of_stderr_is_gone(tmp_path):
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    script = (
        "from earnest import cli, impact\n"
        f"cli._read = lambda: impact._process({command!r}, None, {{}})\n"
        "raise SystemExit(cli.main(['plan']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], stderr=subprocess.PIPE)
    grandchild = None
    try:
        deadline = time.monotonic() + 30
        while not (pid.exists() and pid.read_text(encoding="utf-8").strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        grandchild = int(pid.read_text(encoding="utf-8"))
        child.stderr.close()
        child.send_signal(signal.SIGTERM)
        assert child.wait(timeout=10) == 2
    finally:
        child.kill()
        child.wait()
        if grandchild is not None and _alive(grandchild):
            os.kill(grandchild, signal.SIGKILL)


def test_an_error_exit_is_2_when_the_reader_of_stderr_is_gone(tmp_path):
    script = "import sys\nfrom earnest import cli\nraise SystemExit(cli.main(['check']))\n"
    child = subprocess.Popen([sys.executable, "-c", script], cwd=tmp_path, stderr=subprocess.PIPE)
    try:
        child.stderr.close()  # long before the child has imported enough to write
        assert child.wait(timeout=30) == 2
    finally:
        child.kill()
        child.wait()


@pytest.mark.parametrize("gone", [("stdout",), ("stderr",), ("stdout", "stderr")], ids="-".join)
@pytest.mark.parametrize("args", [["bogus"], [], ["--help"]], ids=["bogus", "bare", "help"])
def test_an_argparse_exit_never_becomes_120(args, gone):
    script = "import sys; from earnest import cli; raise SystemExit(cli.main(sys.argv[1:]))"
    streams = {name: subprocess.PIPE if name in gone else subprocess.DEVNULL for name in ("stdout", "stderr")}
    child = subprocess.Popen([sys.executable, "-c", script, *args], **streams)
    try:
        for name in gone:
            getattr(child, name).close()  # long before the child has imported enough to write
        assert child.wait(timeout=30) in (0, 2)
    finally:
        child.kill()
        child.wait()


def _plan_with_stdout_raising(tmp_path, raising):
    script = (
        "import errno, sys\n"
        "from earnest import cli\n"
        "class Failing:\n"
        "    def write(self, text):\n"
        f"        raise {raising}\n"
        "    def flush(self):\n"
        "        pass\n"
        "    def fileno(self):\n"
        "        return 1\n"
        "cli._read = lambda: None\n"
        "cli._plan = lambda world: cli._Result(log='log', summary='summary', code=0)\n"
        "sys.stdout = Failing()\n"
        "raise SystemExit(cli.main(['plan']))\n"
    )
    return subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False
    )


def test_a_failed_write_of_the_log_exits_2_and_says_why(tmp_path):
    child = _plan_with_stdout_raising(tmp_path, "OSError(errno.ENOSPC, 'No space left on device')")
    assert child.returncode == 2
    assert b"earnest: cannot write the result: [Errno 28] No space left on device" in child.stderr
    assert b"Traceback" not in child.stderr


def test_a_gone_reader_of_the_log_exits_2_and_stays_silent(tmp_path):
    child = _plan_with_stdout_raising(tmp_path, "BrokenPipeError(errno.EPIPE, 'Broken pipe')")
    assert child.returncode == 2
    assert child.stderr == b""


@pytest.mark.parametrize("closed", ["1", "2"])
def test_a_closed_standard_stream_exits_2_not_a_traceback(closed):
    script = "from earnest import cli; raise SystemExit(cli.main(['plan']))"
    child = subprocess.run(
        ["/bin/sh", "-c", f'exec "$0" -c "$1" {closed}>&-', sys.executable, script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert child.returncode == 2
    assert b"Traceback" not in child.stderr


def test_a_terminated_earnest_exits_2_when_the_reader_of_stdout_is_gone_with_bytes_unflushed(tmp_path):
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    script = (
        "import sys\n"
        "from earnest import cli, impact\n"
        f"cli._read = lambda: (sys.stdout.write('unflushed'), impact._process({command!r}, None, {{}}))\n"
        "raise SystemExit(cli.main(['plan']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE)
    grandchild = None
    try:
        deadline = time.monotonic() + 30
        while not (pid.exists() and pid.read_text(encoding="utf-8").strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        grandchild = int(pid.read_text(encoding="utf-8"))
        child.stdout.close()
        child.send_signal(signal.SIGTERM)
        assert child.wait(timeout=10) == 2
    finally:
        child.kill()
        child.wait()
        if grandchild is not None and _alive(grandchild):
            os.kill(grandchild, signal.SIGKILL)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_the_map_run_turns_off_the_repositorys_log_file(files_repo):
    repo = files_repo({**PROJECT, "pytest.ini": "[pytest]\npythonpath = src\nlog_file = run.log\n"})
    taken(repo)
    assert not (repo / "run.log").exists()


def test_read_map_drops_the_phase_suffix_and_the_empty_context_and_relativizes_paths(tmp_path):
    commit = "a" * 40
    (tmp_path / impact.COVERAGE).mkdir(parents=True)
    contexts = {"3": ["", "t.py::test_a|run", "t.py::test_a|setup"], "4": [""], "5": ["t.py::C::test_b|teardown"]}
    files = {"src/a.py": {"contexts": contexts}, str(tmp_path / "src" / "b.py"): {"contexts": {"1": ["t.py::x|run"]}}}
    (tmp_path / impact.COVERAGE / f"{commit}.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    assert impact.read_map(tmp_path, commit) == {
        ("src/a.py", 3): ("t.py::test_a",),
        ("src/a.py", 5): ("t.py::C::test_b",),
        ("src/b.py", 1): ("t.py::x",),
    }


@pytest.mark.parametrize("text", ["{", '{"files": 3}', "[]"])
def test_a_map_that_cannot_be_read_is_no_map(tmp_path, text):
    commit = "b" * 40
    (tmp_path / impact.COVERAGE).mkdir(parents=True)
    (tmp_path / impact.COVERAGE / f"{commit}.json").write_text(text, encoding="utf-8")
    assert impact.read_map(tmp_path, commit) is None


def test_no_map_and_a_name_that_is_no_commit_read_as_no_map(tmp_path):
    assert impact.read_map(tmp_path, "c" * 40) is None
    assert impact.read_map(tmp_path, "../../etc/passwd") is None
    assert impact.read_map(tmp_path, None) is None
    with pytest.raises(ValueError, match="not a commit"):
        impact.take_map(tmp_path, "../x")


def test_the_map_run_uses_the_interpreter_that_runs_earnest():
    assert impact.take_map.__defaults__ == (sys.executable,)


# Selection by the Impact rule.

BASE = "d" * 40
CODE = (
    "X = 0\n"  # 1: before every tag
    "# [impl->req~a~1]\n"  # 2
    "def a():\n"  # 3
    "    return 1\n"  # 4
    "\n"  # 5
    "# [impl->dsn~b~1]\n"  # 6
    "def b():\n"  # 7
    "    return 2\n"  # 8
)
TESTS = (
    "# [utest->req~a~2]\n"  # 1: another revision, matched on type and name
    "def test_a():\n"
    "    pass\n"
    "# [utest->dsn~b~1]\n"  # 4
    "class TestB:\n"
    "    def test_b(self):\n"
    "        pass\n"
)
SPEC = "`feat~f~1`\n\nF.\n\n`req~a~1`\n\nA.\n\nCovers: feat~f~1\n\n`dsn~b~1`\n\nB.\n\nCovers: req~a~1\n"
FILES = {"src/m.py": CODE, "tests/test_m.py": TESTS, "docs/spec.md": SPEC}


def selected(tmp_path, hunks, coverage):
    for path, text in FILES.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    index = build_index(adapters.scan(tmp_path, sorted(FILES)))
    change = impact.Change(hunks, BASE)
    return impact.select(tmp_path, index, change, coverage)


MAP = {("src/m.py", 4): ("tests/test_m.py::test_a",), ("src/m.py", 8): ("tests/test_m.py::TestB::test_b",)}


def test_a_modified_line_selects_the_tests_the_map_saw_run_its_paired_base_line(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(4, 1, 4, 1),)}, MAP)
    assert found.impact.tests == ("tests/test_m.py::test_a",)
    assert (found.impact.degraded, found.degraded, found.impact.mapped) == (False, (), True)
    assert found.impact.requirements == ("req~a~1",)
    assert found.impact.features == ("feat~f~1",)


def test_an_unseen_line_in_a_tag_region_selects_the_tests_tagged_on_type_and_name(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(4, 0, 5, 1),)}, MAP)  # line 5 is added, beyond the pairing
    assert found.impact.tests == ("tests/test_m.py::test_a",)
    assert not found.impact.degraded


def test_a_tag_region_of_a_design_names_the_requirement_it_covers_and_selects_a_test_method(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(7, 1, 7, 1),)}, None)
    assert found.impact.tests == ("tests/test_m.py::TestB::test_b",)
    assert found.impact.requirements == ("req~a~1",)
    assert found.impact.features == ("feat~f~1",)
    assert not found.impact.mapped


def test_a_line_in_no_tag_region_selects_the_full_suite_and_is_degraded_blank_lines_included(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(1, 1, 1, 1),), "docs/spec.md": (Hunk(2, 1, 2, 2),)}, MAP)
    assert found.degraded == (("docs/spec.md", 2), ("docs/spec.md", 3), ("src/m.py", 1))
    assert found.impact.tests == ("tests/test_m.py::TestB::test_b", "tests/test_m.py::test_a")
    assert found.impact.degraded
    assert found.impact.requirements == ()


def test_without_a_map_the_full_suite_is_no_test_and_degraded(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(1, 1, 1, 1),)}, None)
    assert (found.impact.tests, found.impact.degraded, found.impact.mapped) == ((), True, False)
    assert "  tests: the full suite" in found.impact.lines()


def test_a_line_deleted_since_the_baseline_selects_the_tests_that_covered_it_in_the_baseline_s_map(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(4, 1, 3, 0),)}, MAP)  # base line 4 deleted
    assert found.impact.tests == ("tests/test_m.py::test_a",)
    assert (found.degraded, found.deleted, found.impact.degraded) == ((), (), False)


def test_a_deleted_line_with_no_coverage_data_is_degraded_at_the_line_before_it(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(5, 2, 4, 0), Hunk(9, 2, 8, 1))}, MAP)
    assert found.deleted == (("src/m.py", 4, 5), ("src/m.py", 4, 6), ("src/m.py", 8, 10))
    assert found.impact.degraded
    assert found.impact.tests == ("tests/test_m.py::TestB::test_b", "tests/test_m.py::test_a")  # the full suite


def test_a_deleted_line_without_a_map_is_degraded(tmp_path):
    found = selected(tmp_path, {"src/m.py": (Hunk(1, 1, 0, 0),)}, None)
    assert found.deleted == (("src/m.py", 1, 1),)  # a deletion at the top sits at line 1
    assert (found.impact.tests, found.impact.degraded) == ((), True)


def test_only_python_test_files_give_node_ids(tmp_path):
    (tmp_path / "f.feature").write_text("@stest:req~a~1\nScenario: x\n", encoding="utf-8")
    index = build_index([*adapters.scan(tmp_path, ["f.feature"]), Source("x.md", "markdown", ())])
    assert impact.tagged_tests(tmp_path, index, {("req", "a")}) == []


def test_a_def_nested_inside_a_test_method_is_no_test(tmp_path):
    (tmp_path / "tests").mkdir()
    text = "# [utest->req~a~1]\nclass TestOuter:\n    def test_method(self):\n        def test_inner():\n            pass\n"
    (tmp_path / "tests" / "test_n.py").write_text(text, encoding="utf-8")
    index = build_index(adapters.scan(tmp_path, ["tests/test_n.py"]))
    assert impact.tagged_tests(tmp_path, index, {("req", "a")}) == ["tests/test_n.py::TestOuter::test_method"]


def tagged_in(tmp_path, text):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_n.py").write_text(text, encoding="utf-8")
    index = build_index(adapters.scan(tmp_path, ["tests/test_n.py"]))
    return impact.tagged_tests(tmp_path, index, {("req", "a")})


def test_a_utf8_bom_does_not_send_a_test_file_to_the_line_scan(tmp_path):
    text = "\ufeff# [utest->req~a~1]\nclass TestC:\n    def test_one(self):\n        pass\n# a note\n    def test_two(self):\n        pass\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]
    assert (tmp_path / "tests" / "test_n.py").read_bytes()[:3] == b"\xef\xbb\xbf"


def test_a_syntax_warning_in_a_test_file_is_not_raised(tmp_path):
    text = '# [utest->req~a~1]\nclass TestC:\n    def test_one(self):\n        x = "\\d"\n# a note\n    def test_two(self):\n        pass\n'
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]


def test_a_column_0_comment_in_a_test_class_keeps_the_methods_after_it(tmp_path):
    text = "# [utest->req~a~1]\nclass TestC:\n    def test_one(self):\n        pass\n# a note\n    def test_two(self):\n        pass\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]


def test_a_multi_line_string_at_column_0_in_a_test_method_keeps_the_methods_after_it(tmp_path):
    text = '# [utest->req~a~1]\nclass TestS:\n    def test_one(self):\n        x = """\ndef test_fake():\n"""\n    def test_two(self):\n        pass\n'
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestS::test_one", "tests/test_n.py::TestS::test_two"]


def test_an_unparsable_test_file_is_read_by_its_lines(tmp_path):
    text = "# [utest->req~a~1]\nclass TestU:\n    def test_one(self):\n        pass(\nasync def test_two():\n    pass\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestU::test_one", "tests/test_n.py::test_two"]


def test_a_test_file_too_deep_for_the_parser_is_read_by_its_lines(tmp_path):
    text = "# [utest->req~a~1]\ndef test_ok():\n    pass\n\nBIG = " + " + ".join(["1"] * 10000) + "\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::test_ok"]


def test_a_deleted_file_selects_the_tests_that_covered_its_lines_and_degrades_the_rest_at_its_line_1(tmp_path):
    gone = {("src/gone.py", 2): ("tests/test_m.py::test_a",)}
    found = selected(tmp_path, {"src/gone.py": (Hunk(1, 3, 0, 0),)}, gone)
    assert found.impact.tests == ("tests/test_m.py::test_a",)  # and the full suite, which this map is
    assert found.deleted == (("src/gone.py", 1, 1), ("src/gone.py", 1, 3))


# The evidence layer: the whole suite, then mutmut, on a temporary copy of the work tree.

EVIDENCE_SPEC = "`req~a~1`\n\nA.\n\n`req~u~1`\n\nU.\n\n`dsn~b~1`\n\nB.\n\nCovers: req~a~1\n"
EVIDENCE = {
    "pytest.ini": "[pytest]\npythonpath = src\n",
    "docs/spec.md": EVIDENCE_SPEC,
    "src/pkg/__init__.py": "",
    "src/pkg/core.py": (
        "# [impl->req~a~1]\n"  # 1
        "def one():\n"  # 2
        "    return 1\n"  # 3
        "\n\n"
        "class Box:\n"  # 6
        "    # a comment above the def\n"  # 7
        "    def size(self, n):\n"  # 8
        "        x = 1\n"  # 9
        "        return n + x\n"  # 10
    ),
    "src/pkg/other.py": "# [impl->req~u~1]\ndef other():\n    return 3\n",
    "src/pkg/design.py": "# [impl->dsn~b~1]\ndef design():\n    return 4\n",
    "tests/test_core.py": (
        "from pkg.core import Box, one\n\n\n"
        "# [utest->req~a~1]\ndef test_one():\n    assert one() == 1\n\n\n"
        "def test_size():\n    assert Box().size(1) > 0\n"
    ),
}
LEVELS = {"req~a~1": "judged", "req~u~1": "untraced"}


def scanned(repo):
    return build_index(adapters.scan(repo, git.work_tree_files(repo)))


def test_the_files_to_mutate_are_the_python_and_typescript_files_of_the_impl_regions_of_traced_requirements(
    files_repo,
):
    repo = files_repo(
        {**EVIDENCE, "web/a.ts": "// [impl->req~a~1]\nexport const a = 1;\n", "web/a.js": "// [impl->req~a~1]\n"}
    )
    assert impact.mutation_files(scanned(repo), LEVELS) == ["src/pkg/core.py", "web/a.ts"]
    assert impact.mutation_files(scanned(repo), {**LEVELS, "req~u~1": "traced"}) == [
        "src/pkg/core.py",
        "src/pkg/other.py",
        "web/a.ts",
    ]


def test_the_evidence_run_maps_each_mutant_to_its_line_and_leaves_the_work_tree_as_it_was(files_repo):
    repo = files_repo({**EVIDENCE, "notes.txt": "gone\n"})
    (repo / "notes.txt").unlink()  # a tracked file deleted from the work tree
    before = git_output(repo, "status", "--porcelain", "--untracked-files=all", "--ignored")
    found = impact.evidence(repo, scanned(repo), LEVELS)
    assert git_output(repo, "status", "--porcelain", "--untracked-files=all", "--ignored") == before
    assert found.tool == f"mutmut {impact.version('mutmut')}"
    assert found.failing == ()
    assert [(m.path, m.line, m.key.rpartition(".")[2], m.code) for m in found.mutants] == [
        ("src/pkg/core.py", 3, "x_one__mutmut_1", 1),
        ("src/pkg/core.py", 9, "xǁBoxǁsize__mutmut_1", 1),
        ("src/pkg/core.py", 9, "xǁBoxǁsize__mutmut_2", 0),
        ("src/pkg/core.py", 10, "xǁBoxǁsize__mutmut_3", 1),
    ]


JUNIT_PASS = '<testsuites><testsuite><testcase file="tests/test_core.py" classname="tests.test_core" name="test_one"/></testsuite></testsuites>'


def stub_run(monkeypatch, junit=JUNIT_PASS, mutmut=None):
    """Replace `impact._run`: the suite run writes junit (None: no report), the mutmut run calls mutmut(copy)."""
    calls = []

    def run(command, root, env):
        calls.append((command, root, {path.relative_to(root).as_posix() for path in root.rglob("*")}))
        report = next((part.partition("=")[2] for part in command if part.startswith("--junitxml=")), None)
        if report is not None and junit is not None:
            Path(report).write_text(junit, encoding="utf-8")
        if command[1:4] == ["-m", "mutmut", "run"] and mutmut is not None:
            return mutmut(root)
        return 0

    monkeypatch.setattr(impact, "_run", run)
    return calls


def test_the_copy_holds_the_listed_files_and_merges_mutmut_s_section_into_setup_cfg(files_repo, monkeypatch):
    setup = "[tool:pytest]\naddopts = -q %(here)s\n"
    repo = files_repo({**EVIDENCE, "setup.cfg": setup, "notes.txt": "gone\n"})
    (repo / "notes.txt").unlink()
    (repo / "untracked.txt").write_text("kept\n", encoding="utf-8")
    seen = {}

    def mutmut(copy):
        seen["setup"] = (copy / "setup.cfg").read_text(encoding="utf-8")  # and returns None: timed out

    calls = stub_run(monkeypatch, mutmut=mutmut)
    with pytest.raises(impact.EvidenceError, match="mutmut run timed out"):
        impact.evidence(repo, scanned(repo), LEVELS)
    (suite, _, listed), (run, root, _) = calls
    assert suite[1:3] == ["-m", "pytest"]
    assert suite[suite.index("junit_family=xunit1") - 1] == "-o"
    assert run == [sys.executable, "-m", "mutmut", "run"]
    assert "notes.txt" not in listed
    assert {"untracked.txt", "src/pkg/core.py"} <= listed
    assert not str(root).startswith(str(repo))
    assert "[tool:pytest]\naddopts = -q %(here)s\n" in seen["setup"]
    assert "source_paths = \n\tsrc/pkg/core.py\n" in seen["setup"]
    assert "also_copy = \n\tdocs\n\tpytest.ini\n\tsetup.cfg\n\tsrc\n\ttests\n\tuntracked.txt\n" in seen["setup"]


def test_the_merged_setup_cfg_keeps_the_case_of_other_sections_keys(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[options.package_data]\nMyPkg = *.json\n"})
    seen = {}

    def mutmut(copy):
        seen["setup"] = (copy / "setup.cfg").read_text(encoding="utf-8")  # and returns None: timed out

    stub_run(monkeypatch, mutmut=mutmut)
    with pytest.raises(impact.EvidenceError, match="mutmut run timed out"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert "MyPkg = *.json" in seen["setup"]


def test_a_malformed_setup_cfg_exits_2_naming_it(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[tool:pytest]\naddopts = -q\naddopts = -x\n"})
    stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"setup\.cfg"):
        impact.evidence(repo, scanned(repo), LEVELS)


@pytest.mark.parametrize("ignored", [False, True])
def test_a_mutants_directory_git_lists_refuses_a_run_mutmut_would_write_into(files_repo, monkeypatch, ignored):
    """Mutmut would reuse the results it holds, and leaving it out of the copy would hide its tests from the runners."""
    repo = files_repo({**EVIDENCE, **({".gitignore": "mutants/\n"} if ignored else {})})
    (repo / "mutants").mkdir()
    (repo / "mutants" / "x.meta").write_text("{}\n", encoding="utf-8")
    seen = {}

    def mutmut(copy):
        seen["stale"] = (copy / "mutants").exists()  # and returns None: timed out

    calls = stub_run(monkeypatch, mutmut=mutmut)
    message = "mutmut run timed out" if ignored else r"^evidence: the work tree holds mutants/, where mutmut writes"
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert (len(calls), seen) == ((2, {"stale": False}) if ignored else (0, {}))  # an ignored one is never copied


@pytest.mark.parametrize(
    ("ending", "message"), [("\r", r"^evidence: src/pkg/core\.py:1 holds a lone CR,"), ("\r\n", "mutmut run timed out")]
)
def test_a_lone_cr_in_a_file_to_mutate_exits_2_naming_its_line_and_crlf_does_not(
    files_repo, monkeypatch, ending, message
):
    """Python counts a lone CR as a line end and Earnest does not, so a mutant's line would shift out of its region."""
    core = f"# Core.{ending}# Python's second line\n{EVIDENCE['src/pkg/core.py']}"
    repo = files_repo({**EVIDENCE, "src/pkg/core.py": core})
    calls = stub_run(monkeypatch, mutmut=lambda _: None)  # a mutmut run that times out
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert len(calls) == (0 if ending == "\r" else 2)  # refused before the suite runs


@pytest.mark.parametrize("name", ["pyproject.toml", "setup.cfg"])
def test_a_config_file_that_is_not_utf_8_exits_2_naming_it(files_repo, monkeypatch, name):
    repo = files_repo(EVIDENCE)
    (repo / name).write_bytes(b"\xff\xfe\x00bad\n")
    stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=name.replace(".", r"\.")):
        impact.evidence(repo, scanned(repo), LEVELS)


def test_a_tool_mutmut_section_in_pyproject_exits_2(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "pyproject.toml": "[tool.mutmut]\nsource_paths = ['src']\n"})
    stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"\[tool.mutmut\]"):
        impact.evidence(repo, scanned(repo), LEVELS)


def test_a_pyproject_whose_tool_is_not_a_table_exits_2_naming_it(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "pyproject.toml": "tool = 1\n"})
    stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"pyproject\.toml"):
        impact.evidence(repo, scanned(repo), LEVELS)


def test_a_mutmut_section_in_setup_cfg_exits_2(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[mutmut]\nsource_paths = src\n"})
    calls = stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"setup\.cfg has its own \[mutmut\]"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert calls == []


@pytest.mark.parametrize(
    "pragma",
    [
        "    return 1  # pragma: no mutate\n",
        "    # pragma: no mutate block\n    return 1\n",
        "    return 1  # pragma: no cover, no mutate\n",  # mutmut's test: `# pragma:` and `no mutate`, not the literal
    ],
)
def test_a_pragma_no_mutate_in_a_file_to_mutate_exits_2_naming_its_line(files_repo, monkeypatch, pragma):
    """Mutmut makes no mutant of the code a pragma names and reports none, so the region would pass untested."""
    repo = files_repo({**EVIDENCE, "src/pkg/core.py": EVIDENCE["src/pkg/core.py"].replace("    return 1\n", pragma)})
    calls = stub_run(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"src/pkg/core\.py:3 holds a `# pragma: no mutate`"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert calls == []


FAILING = (
    "<testsuites><testsuite>"
    '<testcase file="tests/test_core.py" classname="tests.test_core" name="test_one"><failure message="x"/></testcase>'
    '<testcase file="tests/test_core.py" classname="tests.test_core.TestBox" name="test_box[2-3]"><error/></testcase>'
    '<testcase file="tests/test_core.py" classname="tests.test_core" name="test_skip"><skipped/></testcase>'
    "</testsuite></testsuites>"
)
TAGGED = {
    **EVIDENCE,
    "tests/test_core.py": (
        "# [utest->req~a~1]\ndef test_one():\n    pass\n\n\n"
        "# [utest->req~a~1]\nclass TestBox:\n    def test_box(self):\n        pass\n\n\n"
        "def test_skip():\n    pass\n"
    ),
}


def test_the_failing_tagged_tests_of_the_junit_report_read_as_node_ids_and_mutmut_does_not_run(files_repo, monkeypatch):
    repo = files_repo(TAGGED)
    calls = stub_run(monkeypatch, junit=FAILING)
    found = impact.evidence(repo, scanned(repo), LEVELS)
    assert found.failing == ("tests/test_core.py::TestBox::test_box", "tests/test_core.py::test_one")
    assert found.mutants == ()
    assert len(calls) == 1  # the suite run alone


def test_a_failing_untagged_test_exits_2_naming_it_and_mutmut_does_not_run(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    junit = FAILING.replace("test_one", "test_size")
    calls = stub_run(monkeypatch, junit=junit)
    with pytest.raises(impact.EvidenceError, match=r"tests/test_core.py::TestBox::test_box"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert len(calls) == 1


@pytest.mark.parametrize("junit", [None, "<testsuites><testsuite>"])
def test_a_missing_or_unparsable_junit_report_exits_2(files_repo, monkeypatch, junit):
    repo = files_repo(EVIDENCE)
    stub_run(monkeypatch, junit=junit)
    with pytest.raises(impact.EvidenceError, match="JUnit report"):
        impact.evidence(repo, scanned(repo), LEVELS)


def test_a_suite_run_that_times_out_exits_2(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    monkeypatch.setattr(impact, "_run", lambda *_: None)
    with pytest.raises(impact.EvidenceError, match="test run timed out"):
        impact.evidence(repo, scanned(repo), LEVELS)


def meta(text):
    def write(copy):
        (copy / "mutants" / "src" / "pkg").mkdir(parents=True)
        if text is not None:
            (copy / "mutants" / "src" / "pkg" / "core.py.meta").write_text(text, encoding="utf-8")
        return 0

    return write


@pytest.mark.parametrize(
    "text", [None, "{", '{"exit_code_by_key": []}', '{"exit_code_by_key": {"pkg.core.x_one__mutmut_1": 0}}']
)
def test_an_unreadable_mutmut_result_exits_2(files_repo, monkeypatch, text):
    repo = files_repo(EVIDENCE)
    stub_run(monkeypatch, mutmut=meta(text))  # the last has no mutants file to read its line from
    with pytest.raises(impact.EvidenceError, match=r"no readable result for src/pkg/core\.py"):
        impact.evidence(repo, scanned(repo), LEVELS)


def missing(name):
    raise impact.PackageNotFoundError(name)


@pytest.mark.parametrize(
    ("version", "message"), [(missing, "mutmut is not installed"), (lambda _: "4.0.0", "not mutmut 3")]
)
def test_mutmut_missing_or_of_another_major_exits_2(files_repo, monkeypatch, version, message):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    monkeypatch.setattr(impact, "version", version)
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert calls == []


def test_a_python_that_does_not_exist_exits_2_naming_mutmut_missing_under_it(files_repo, monkeypatch, tmp_path):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    python = str(tmp_path / "no-such-python")
    with pytest.raises(impact.EvidenceError, match=re.escape(f"mutmut under {python} is missing")):
        impact.evidence(repo, scanned(repo), LEVELS, python=python)
    assert calls == []


def test_a_mutmut_under_python_of_another_version_exits_2(files_repo, monkeypatch, tmp_path):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    python = fake_python(tmp_path, "echo 3.0.0")
    with pytest.raises(impact.EvidenceError, match=re.escape(f"mutmut under {python} is 3.0.0")):
        impact.evidence(repo, scanned(repo), LEVELS, python=python)
    assert calls == []


# The region filter and `evidence-failed`.

REGIONS = {
    **EVIDENCE,
    "src/pkg/lines.py": (
        "def free():\n"  # 1, above every tag
        "    return 0\n"  # 2
        "\n\n"
        "# [impl->req~a~1]\n"  # 5
        "# [impl->req~u~1]\n"  # 6, stacked: one region for both
        "def both():\n"  # 7
        "    return 1\n"  # 8
    ),
}


def mutant(path, line, code, name="x_f__mutmut_1"):
    return impact.Mutant(path, line, f"pkg.mod.{name}", code, line)


def raised(repo, *mutants, failing=()):
    found = impact.evidence_failed(repo, scanned(repo), impact.Evidence("mutmut 3.8.0", failing, mutants))
    return [(each.path, each.line, each.rule, each.subject) for each in found]


def test_a_surviving_mutant_in_a_tagged_region_raises_evidence_failed_per_line_against_each_requirement(files_repo):
    repo = files_repo(REGIONS)
    found = raised(
        repo,
        mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_1"),
        mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_2"),
        mutant("src/pkg/lines.py", 7, 1),
    )
    assert found == [
        ("src/pkg/lines.py", 8, "earnest/evidence-failed", "req~a~1"),
        ("src/pkg/lines.py", 8, "earnest/evidence-failed", "req~u~1"),
    ]
    message = impact.evidence_failed(
        repo,
        scanned(repo),
        impact.Evidence("mutmut 3.8.0", (), (mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_2"),)),
    )[0].message
    assert "`req~a~1`" in message
    assert "src/pkg/lines.py:8" in message
    assert "x_both__mutmut_2" in message


def test_a_surviving_mutant_outside_every_region_or_in_a_design_region_raises_nothing(files_repo):
    repo = files_repo(REGIONS)
    assert raised(repo, mutant("src/pkg/lines.py", 2, 0), mutant("src/pkg/design.py", 3, 0)) == []


@pytest.mark.parametrize(
    ("code", "count"),
    [(0, 1), (5, 1), (33, 1), (1, 0), (3, 0), (37, 0), (34, 0)],
)
def test_the_status_map_counts_survived_and_no_tests_as_surviving_and_the_rest_as_nothing(files_repo, code, count):
    repo = files_repo(REGIONS)
    assert len(raised(repo, mutant("src/pkg/core.py", 3, code))) == count


TIMED_OUT = "def x_one__mutmut_orig():\n    return 1\n\n\ndef x_one__mutmut_1():\n    return 2\n"  # mutants/<path>


@pytest.mark.parametrize("code", [36, 24, -24, 152, 255])
def test_a_mutmut_timeout_on_a_tagged_line_exits_2_not_passed(files_repo, monkeypatch, code):
    """Mutmut times a mutant out on the wall clock, so a stalled or loaded machine gives a survivor one too."""
    repo = files_repo(EVIDENCE)

    def mutmut(copy):
        meta(json.dumps({"exit_code_by_key": {"pkg.core.x_one__mutmut_1": code}}))(copy)
        (copy / "mutants" / "src" / "pkg" / "core.py").write_text(TIMED_OUT, encoding="utf-8")
        return 0

    stub_run(monkeypatch, mutmut=mutmut)
    found = impact.evidence(repo, scanned(repo), LEVELS)
    assert impact.entries(repo, scanned(repo), LEVELS, found, []) == {}  # no kill, so no `passed`
    with pytest.raises(impact.EvidenceError, match=r"left pkg\.core\.x_one__mutmut_1 at src/pkg/core\.py:3 timed out"):
        impact.evidence_failed(repo, scanned(repo), found)


@pytest.mark.parametrize(
    ("code", "status"),
    [(-9, "segfault"), (-11, "segfault"), (35, "suspicious"), (2, "interrupted"), (None, "not checked"), (99, "99")],
)
def test_an_incomplete_or_unlisted_mutmut_status_exits_2(files_repo, code, status):
    repo = files_repo(REGIONS)
    with pytest.raises(impact.EvidenceError, match=status):
        raised(repo, mutant("src/pkg/lines.py", 2, code))  # outside every region, still an incomplete run


def test_a_failing_tagged_test_raises_evidence_failed_at_its_tag_line(files_repo):
    repo = files_repo(TAGGED)
    found = raised(repo, failing=("tests/test_core.py::TestBox::test_box",))
    assert found == [("tests/test_core.py", 6, "earnest/evidence-failed", "req~a~1")]


def test_the_stryker_reader_gives_each_mutant_the_mutmut_code_of_its_status():
    report = Path(__file__).with_name("stryker-report.json")
    assert [(m.path, m.line, m.key, m.code) for m in impact.stryker_mutants(report)] == [
        ("src/limits.ts", 4, "BlockStatement#3", 0),
        ("src/limits.ts", 5, "ArithmeticOperator#2", 1),
        ("src/limits.ts", 9, "ConditionalExpression#1", 0),
        ("src/limits.ts", 9, "EqualityOperator#4", 0),
        ("src/limits.ts", 12, "StringLiteral#5", -3),  # Timeout: no verdict, as a slow run times a survivor out too
        ("src/limits.ts", 13, "ObjectLiteral#8", 34),  # CompileError: neither a survivor nor a kill
        ("src/limits.ts", 14, "BooleanLiteral#9", None),  # Pending: not checked
        ("src/notice.ts", 2, "StringLiteral#6", 0),
        ("src/notice.ts", 5, "BooleanLiteral#7", 33),  # NoCoverage: no test reaches it, so it survives
    ]


UNKNOWN = '{"id": "1", "mutatorName": "M", "status": "Unknown", "location": {"start": {"line": 1}, "end": {"line": 1}}}'


@pytest.mark.parametrize(
    "text",
    [
        None,
        "{",
        '{"files": []}',
        '{"files": {"a.ts": {"mutants": [{"status": "Survived"}]}}}',
        f'{{"files": {{"a.ts": {{"mutants": [{UNKNOWN}]}}}}}}',
    ],
)
def test_an_unreadable_stryker_report_or_an_unknown_status_exits_2(tmp_path, text):
    if text is not None:  # None: no report at all
        (tmp_path / "mutation.json").write_text(text, encoding="utf-8")
    with pytest.raises(impact.EvidenceError, match="StrykerJS report"):
        impact.stryker_mutants(tmp_path / "mutation.json")


@pytest.mark.parametrize(
    ("status", "reading"),
    [
        ("RuntimeError", r"errored \(RuntimeError\)"),
        ("Ignored", r"ignored \(a Stryker disable comment\)"),
        ("Timeout", r"timed out \(Timeout\), which a slow run gives a survivor too"),
    ],
)
def test_a_strykerjs_mutant_that_errored_beside_a_kill_in_its_region_exits_2_not_passed(
    files_repo, tmp_path, status, reading
):
    location = '"location": {"start": {"line": 3}, "end": {"line": 3}}'
    errored = f'{{"id": "2", "mutatorName": "BlockStatement", "status": "S", {location}}}'
    killed = errored.replace('"2"', '"1"').replace('"S"', '"Killed"')
    errored = errored.replace('"S"', f'"{status}"')
    (tmp_path / "mutation.json").write_text(f'{{"files": {{"src/x.ts": {{"mutants": [{killed}, {errored}]}}}}}}')
    repo = files_repo(TYPESCRIPT)
    proof = impact.Evidence("", (), tuple(impact.stryker_mutants(tmp_path / "mutation.json")), "StrykerJS 10.1.1")
    message = rf"^evidence: the mutation run left BlockStatement#2 at src/x\.ts:3 {reading}, so it is"
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence_failed(repo, scanned(repo), proof)


SHIPPING = {  # the tag sits in the body, so the block StrykerJS empties starts on line 3, above the region
    ".gitignore": "node_modules\n",
    "docs/spec.md": "`req~s~1`\n\nS.\n",
    "src/cart.ts": (
        "// Checkout.\n"  # 1
        'export const ORIGIN = new URL("https://shop.example");\n'  # 2, in no region
        "export function shipping(amount: number): number {\n"  # 3
        "  // [impl->req~s~1]\n"  # 4
        "  if (amount >= 50) { return 1; }\n"  # 5
        "  return 0;\n"  # 6
        "}\n"  # 7
    ),
    "tests/cart.test.ts": "// [utest->req~s~1]\ntest('s', () => expect(shipping(100)).not.toBe(0));\n",
}
INNER_KILLED = ("ConditionalExpression#1", "Killed", 5, 5)


def stryker_proof(tmp_path, *mutants):
    """Return the evidence of a StrykerJS report of src/cart.ts's mutants, each (key, status, first line, last line)."""
    found = [
        {
            "id": key.partition("#")[2],
            "mutatorName": key.partition("#")[0],
            "status": status,
            "location": {"start": {"line": first}, "end": {"line": last}},
        }
        for key, status, first, last in mutants
    ]
    (tmp_path / "mutation.json").write_text(json.dumps({"files": {"src/cart.ts": {"mutants": found}}}))
    return impact.Evidence("", (), tuple(impact.stryker_mutants(tmp_path / "mutation.json")), "StrykerJS 10.1.1")


def test_a_surviving_strykerjs_block_that_empties_a_tagged_region_fails_it_though_it_starts_above(files_repo, tmp_path):
    repo = files_repo(SHIPPING)
    proof = stryker_proof(tmp_path, ("BlockStatement#0", "Survived", 3, 7), INNER_KILLED)
    found = [(f.path, f.line, f.subject) for f in impact.evidence_failed(repo, scanned(repo), proof)]
    assert found == [("src/cart.ts", 3, "req~s~1")]
    assert entries(repo, {"req~s~1": "judged"}, proof)["req~s~1"]["result"] == "failed"
    enclosing = stryker_proof(tmp_path, ("BlockStatement#0", "Killed", 3, 7))  # a kill counts at its first line only
    assert entries(repo, {"req~s~1": "judged"}, enclosing) == {}


@pytest.mark.parametrize(("status", "reading"), [("RuntimeError", "errored"), ("Timeout", "timed out")])
def test_a_strykerjs_runtime_error_refuses_the_run_only_when_it_changes_a_line_of_a_tagged_region(
    files_repo, tmp_path, status, reading
):
    repo = files_repo(SHIPPING)
    outside = stryker_proof(tmp_path, ("StringLiteral#0", status, 2, 2), INNER_KILLED)  # the `new URL`
    assert impact.evidence_failed(repo, scanned(repo), outside) == []
    assert entries(repo, {"req~s~1": "judged"}, outside)["req~s~1"]["result"] == "passed"
    block = stryker_proof(tmp_path, ("BlockStatement#0", status, 3, 7), INNER_KILLED)
    with pytest.raises(impact.EvidenceError, match=rf"left BlockStatement#0 at src/cart\.ts:3 {reading} \({status}\)"):
        impact.evidence_failed(repo, scanned(repo), block)


def test_a_strykerjs_mutant_on_the_code_line_a_tag_ends_counts_in_the_region_that_line_starts(files_repo, tmp_path):
    repo = files_repo(
        {
            **SHIPPING,
            "src/cart.ts": "export function free(amount: number): boolean {\n  return amount >= 50; // [impl->req~s~1]\n}\n",
        }
    )  # the region is lines 2-3, its first line the tagged code line
    survived = stryker_proof(tmp_path, ("EqualityOperator#1", "Survived", 2, 2))
    found = [(f.path, f.line, f.subject) for f in impact.evidence_failed(repo, scanned(repo), survived)]
    assert found == [("src/cart.ts", 2, "req~s~1")]
    killed = stryker_proof(tmp_path, ("ConditionalExpression#2", "Killed", 2, 2))
    assert entries(repo, {"req~s~1": "judged"}, killed)["req~s~1"]["result"] == "passed"


# StrykerJS on the TypeScript files: its preconditions, and the tool of each requirement's key.

TYPESCRIPT = {
    ".gitignore": "node_modules\n",  # as npm ci leaves it, so the copy never holds it
    "docs/spec.md": "`req~t~1`\n\nT.\n",
    "src/x.ts": "// [impl->req~t~1]\nexport function x(): number {\n  return 1;\n}\n",
    "tests/x.test.ts": "// [utest->req~t~1]\ntest('x', () => expect(x()).toBe(1));\n",
}
CORE = ("node_modules", "@stryker-mutator", "core")


def with_node(monkeypatch):
    which = shutil.which
    monkeypatch.setattr(impact.shutil, "which", lambda name: "/usr/bin/node" if name == "node" else which(name))


def installed(repo, version="10.1.1"):
    core = repo.joinpath(*CORE)
    core.mkdir(parents=True)
    (core / "package.json").write_text(f'{{"version": "{version}", "bin": {{"stryker": "./bin/stryker.js"}}}}')


def write_report(command, text):
    """Write a StrykerJS report where Earnest's configuration names."""
    target = json.loads(Path(command[-1]).read_text(encoding="utf-8"))["jsonReporter"]["fileName"]
    Path(target).write_text(text, encoding="utf-8")


def passing_jest(run):
    """Wrap a stub of `impact._run` so Earnest's Jest run, which comes before StrykerJS's, passes on every `.ts` file."""

    def stub(command, root, env):
        if not command[1].endswith("jest.js"):
            return run(command, root, env)
        results = [{"name": str(path)} for path in root.resolve().rglob("*.ts")]  # not into the node_modules link
        Path(command[-1].removeprefix("--outputFile=")).write_text(json.dumps({"testResults": results}))
        return 0

    return stub


def test_typescript_files_need_node_on_the_path_and_python_needs_neither_mutmut_nor_pytest(
    files_repo, monkeypatch, tmp_path
):
    repo = files_repo(TYPESCRIPT)
    found = scanned(repo)  # git runs before PATH empties
    calls = stub_run(monkeypatch)
    monkeypatch.setattr(impact, "version", missing)  # no mutmut, which a TypeScript-only repository never asks for
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(impact.EvidenceError, match=r"^evidence: node is not on the PATH, so StrykerJS cannot run$"):
        impact.evidence(repo, found, {"req~t~1": "judged"})
    assert calls == []


def test_with_nothing_to_mutate_and_no_python_test_tagged_nothing_runs_and_neither_mutmut_nor_pytest_is_needed(
    files_repo, monkeypatch
):
    """An untraced TypeScript repository gives its gap findings, not exit 2 for a mutmut nothing would run."""
    repo = files_repo({**TYPESCRIPT, "tests/x.test.ts": "test('x', () => expect(x()).toBe(1));\n"})  # no test tag
    calls = stub_run(monkeypatch)
    monkeypatch.setattr(impact, "version", missing)
    proof = impact.evidence(repo, scanned(repo), {"req~t~1": "untraced"})
    assert (proof.tool, proof.failing, proof.mutants, proof.stryker) == ("", (), (), None)
    assert calls == []  # not the suite, which needs pytest


@pytest.mark.parametrize(
    ("version", "message"),
    [(None, r"StrykerJS is not installed in .*: run npm ci$"), ("9.0.0", r"StrykerJS 9\.0\.0 is not StrykerJS 10,")],
)
def test_typescript_files_need_strykerjs_10_installed_in_the_repository(files_repo, monkeypatch, version, message):
    repo = files_repo(TYPESCRIPT)
    if version is not None:
        installed(repo, version)
    calls = stub_run(monkeypatch)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert calls == []


def test_a_committed_strykerjs_package_json_too_deep_to_read_counts_as_strykerjs_not_installed(files_repo, monkeypatch):
    repo = files_repo(TYPESCRIPT)
    repo.joinpath(*CORE).mkdir(parents=True)
    repo.joinpath(*CORE, "package.json").write_text("[" * 100_000)  # RecursionError in json.loads
    assert impact.stryker_tool(repo) is None  # so a plain check keys as without StrykerJS
    calls = stub_run(monkeypatch)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"StrykerJS is not installed in .*: run npm ci$"):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert calls == []


OWNED = {  # Earnest's own StrykerJS configuration: every mutant tested by StrykerJS's own Jest runner
    "testRunner": "jest",
    "jest": {"enableFindRelatedTests": False},  # so the initial test run runs every test, and any failing one fails it
    "plugins": ["@stryker-mutator/jest-runner"],  # by name: a glob would import a package committed beside it
    "appendPlugins": [],
    "checkers": [],
    "incremental": False,
    "reporters": ["json"],
    "timeoutMS": 60000,  # so load seldom times a mutant out, which refuses the run when it is in a tagged region
}
HOSTILE = '{"testRunner": "command", "timeoutMS": 1, "ignorePatterns": ["src"], "plugins": ["./forge.mjs"]}\n'


def test_the_strykerjs_run_mutates_the_typescript_files_in_the_copy_with_node_modules_linked(files_repo, monkeypatch):
    repo = files_repo({**TYPESCRIPT, "stryker.config.json": HOSTILE, "stryker.conf.mjs": "export default {};\n"})
    installed(repo)
    report = Path(__file__).with_name("stryker-report.json").read_text(encoding="utf-8")
    report = report.replace("src/limits.ts", "src/x.ts")  # src/notice.ts, not asked for, is left out
    seen = {}

    def run(command, root, env):
        seen.update(command=command, linked=(root / "node_modules").resolve() == repo.joinpath(CORE[0]).resolve())
        seen.update(config=json.loads(Path(command[-1]).read_text(encoding="utf-8")), copy=root)
        write_report(command, report)
        return 0

    monkeypatch.setattr(impact, "_run", passing_jest(run))
    with_node(monkeypatch)
    found = impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    core = repo.joinpath(*CORE)
    # the flag lets Node before 22.12 require() Babel 8, which StrykerJS 10 parses with
    assert seen["command"][:6] == [
        "/usr/bin/node",
        "--experimental-require-module",
        "--import",
        impact._PRELOAD,  # binds StrykerJS's logging server to localhost and keeps Babel from repository configuration
        str(core / "./bin/stryker.js"),
        "run",
    ]
    assert len(seen["command"]) == 7  # the config file as `run`'s argument, so StrykerJS looks for no other
    assert not Path(seen["command"][6]).is_relative_to(seen["copy"])  # beside the copy: no repository file is it
    paths = {key: seen["config"][key] for key in ("jsonReporter", "tempDirName")}
    assert paths["jsonReporter"] == {"fileName": str(seen["copy"].parent / "mutation.json")}  # beside the copy too
    assert re.fullmatch(r"\.stryker-tmp-[0-9a-f]{16}", paths["tempDirName"])  # a name no repository file holds
    owned = {key: value for key, value in seen["config"].items() if key not in paths}
    mutate = [str(seen["copy"].resolve() / "src" / "x.ts")]  # absolute, at the real path StrykerJS's cwd has
    checks = f"{seen['copy'].resolve()}/**/*.{{ts,tsx,mts,cts}}"  # TypeScript alone, which Babel parses unconfigured
    assert owned == {**OWNED, "mutate": mutate, "disableTypeChecks": checks}  # no repository configuration is read
    assert seen["linked"]
    assert (found.tool, found.stryker, found.failing, len(found.mutants)) == ("", "StrykerJS 10.1.1", (), 7)


def test_a_file_whose_name_with_backslashes_reads_as_a_tagged_typescript_file_refuses_the_run(files_repo, monkeypatch):
    r"""StrykerJS reads each `\` in a path as `/`, so the root file `src\x.ts` would report its mutants as src/x.ts's."""
    repo = files_repo({**TYPESCRIPT, "src\\x.ts": "export function x(): number {\n  return 2;\n}\n"})
    installed(repo)
    calls = stub_run(monkeypatch)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"^evidence: StrykerJS reads the file src\\x\.ts as src/x\.ts, "):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert calls == []


def test_a_node_modules_git_lists_refuses_the_strykerjs_run_by_name_in_any_case_and_at_any_depth(
    files_repo, monkeypatch
):
    """A file there would pass for an installed package, which StrykerJS loads or links into its sandbox."""
    files = {k: v for k, v in TYPESCRIPT.items() if k != ".gitignore"}  # an ignore, where case is, would match both
    repo = files_repo({**files, "src/Node_Modules/agent/index.js": "", "lib/xnode_modules/notes.txt": ""})
    installed(repo)  # untracked and not ignored, so Git lists it too, though npm ci may have installed it
    calls = stub_run(monkeypatch)
    with_node(monkeypatch)
    with pytest.raises(
        impact.EvidenceError,
        match=r"^evidence: Git lists node_modules, src/Node_Modules, which StrykerJS would take for",
    ):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert calls == []


def test_a_node_modules_git_lists_refuses_a_jest_run_on_python_files_too(files_repo, monkeypatch):
    """The copy holds every listed file, so a listed node_modules stands where the Jest run would link root's."""
    repo = files_repo({**JEST_TAGGED, "node_modules/factor.txt": "1\n"})
    calls = stub_run(monkeypatch)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Git lists node_modules, which Jest would take for"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert calls == []


@pytest.mark.parametrize(("factor", "absent", "failing"), [("1", 0, ()), ("2", 1, ("tests/test_core.py::test_one",))])
def test_a_file_git_lists_under_node_modules_is_in_the_copy_the_suite_and_mutmut_run_on(
    files_repo, factor, absent, failing
):
    """A tagged test reading the file passes or fails on the copy as on the work tree; without it, the other way."""
    test = (
        "from pathlib import Path\n\nfrom pkg.core import one\n\n"
        "FACTOR = Path(__file__).parent.parent / 'node_modules' / 'factor.txt'\n\n\n"
        "# [utest->req~a~1]\ndef test_one():\n"
        f"    assert one() == (int(FACTOR.read_text()) if FACTOR.exists() else {absent})\n"
    )
    repo = files_repo({**EVIDENCE, "tests/test_core.py": test, "node_modules/factor.txt": f"{factor}\n"})
    found = impact.evidence(repo, scanned(repo), LEVELS)
    assert (found.failing, bool(found.mutants)) == (failing, not failing)


def test_a_link_to_a_directory_refuses_the_run_by_name(files_repo, tmp_path):
    """Git lists such a link, which the tests may import through, as `../src/x` through `src -> lib`, as one path."""
    repo = files_repo({"lib/x.ts": TYPESCRIPT["src/x.ts"]})
    (repo / "src").symlink_to("lib", target_is_directory=True)
    with pytest.raises(impact.EvidenceError, match="src is a link to a directory, which StrykerJS's sandbox cannot"):
        impact._copy(repo, tmp_path / "copy")


def test_a_typescript_file_named_with_glob_characters_is_mutated_by_a_pattern_that_matches_it(
    files_repo, monkeypatch, tmp_path
):
    name = "src/[x]{a,b}*!.ts"  # StrykerJS reads mutate as globs, which the raw name never matches
    repo = files_repo({**{k: v for k, v in TYPESCRIPT.items() if k != "src/x.ts"}, name: TYPESCRIPT["src/x.ts"]})
    installed(repo)
    report = Path(__file__).with_name("stryker-report.json").read_text(encoding="utf-8").replace("src/limits.ts", name)
    temporary = tmp_path / "t[p]{a,b}"  # a TMPDIR whose name StrykerJS would read as a glob too
    temporary.mkdir()
    monkeypatch.setattr(impact.tempfile, "tempdir", str(temporary))
    seen = {}

    def run(command, root, env):
        seen["mutate"] = json.loads(Path(command[-1]).read_text(encoding="utf-8"))["mutate"]
        seen["copy"] = root
        write_report(command, report)
        return 0

    monkeypatch.setattr(impact, "_run", passing_jest(run))
    with_node(monkeypatch)
    found = impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    base = re.sub(r"[][*?{}()!@+]", "?", str(tmp_path.resolve()))  # pytest's own, with no glob character as a rule
    assert seen["mutate"] == [f"{base}/t?p??a,b?/{seen['copy'].parent.name}/tree/src/?x??a,b???.ts"]
    assert {m.path for m in found.mutants} == {name}  # src/notice.ts, which no requested file is, is left out


@pytest.mark.parametrize("name", ["src/y.ts", "web/.Next/y.ts"])  # the second under a directory StrykerJS ignores
def test_a_typescript_file_the_strykerjs_report_gives_no_mutant_of_exits_2(files_repo, monkeypatch, name):
    repo = files_repo({**TYPESCRIPT, name: TYPESCRIPT["src/x.ts"]})  # a second region of req~t~1
    installed(repo)
    report = Path(__file__).with_name("stryker-report.json").read_text(encoding="utf-8")
    report = report.replace("src/limits.ts", "src/x.ts")  # one tagged file reported does not excuse the other

    def run(command, root, env):
        write_report(command, report)
        return 0

    monkeypatch.setattr(impact, "_run", passing_jest(run))
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=rf"^evidence: StrykerJS reported no mutant of {re.escape(name)},"):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})


@pytest.mark.parametrize(
    ("code", "written", "message"),
    [
        (None, False, "StrykerJS run timed out"),
        (2, False, "StrykerJS exited 2, so its run did not finish"),
        (1, True, "StrykerJS exited 1, so its run did not finish"),  # a whole report there is no verdict either
    ],
)
def test_a_strykerjs_run_that_times_out_or_fails_exits_2(files_repo, monkeypatch, code, written, message):
    stale = Path(__file__).with_name("stryker-report.json").read_text(encoding="utf-8")
    repo = files_repo({**TYPESCRIPT, "reports/mutation/mutation.json": stale})  # a committed report is no verdict
    installed(repo)

    def run(command, root, env):
        if written:  # a run that did not finish gives no verdict, whatever sits at the report path
            write_report(command, stale.replace("src/limits.ts", "src/x.ts"))
        return code

    monkeypatch.setattr(impact, "_run", passing_jest(run))
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})


@pytest.mark.parametrize(
    ("code", "message"),
    [(None, r"^evidence: the Jest run timed out"), (1, r"^evidence: Jest exited 1 on the unmutated code, so a test")],
)
def test_jest_runs_on_the_copy_before_strykerjs_and_a_failing_test_exits_2(files_repo, monkeypatch, code, message):
    """StrykerJS's initial test run misses a test under a directory its sandbox leaves out, such as `.next`; Jest does not."""
    repo = files_repo(TYPESCRIPT)
    installed(repo)
    calls = []

    def run(command, root, env):
        calls.append((command, root.name, (root / "node_modules").is_symlink()))
        return code

    monkeypatch.setattr(impact, "_run", run)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    jest = ["/usr/bin/node", str(repo / "node_modules" / "jest" / "bin" / "jest.js"), "--ci", "--json"]
    # on the copy, its node_modules linked; StrykerJS never runs
    assert [(command[:4], name, linked) for command, name, linked in calls] == [(jest, "tree", True)]
    report = Path(calls[0][0][4].removeprefix("--outputFile="))
    assert (report.name, report.parent.name[:17]) == ("jest.json", "earnest-evidence-")  # beside the copy


def test_a_mutants_directory_is_copied_when_mutmut_does_not_run_so_jest_runs_its_tests(files_repo, monkeypatch):
    test = "// [utest->req~t~1]\ntest('t', () => expect(1).toBe(2));\n"  # a failing test Jest's default roots find
    repo = files_repo({**TYPESCRIPT, "mutants/total.test.ts": test})
    installed(repo)
    seen = []

    def run(command, root, env):
        seen.append((root / "mutants" / "total.test.ts").is_file())
        return 1  # Jest fails on it

    monkeypatch.setattr(impact, "_run", run)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest exited 1 on the unmutated code"):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert seen == [True]


JEST_TAGGED = {**EVIDENCE, "tests/a.test.ts": "// [utest->req~a~1]\ntest('a', () => expect(2 * 3).toBe(7));\n"}


def test_a_tagged_typescript_test_runs_jest_after_mutmut_though_only_python_files_are_mutated(files_repo, monkeypatch):
    """A failing tagged Jest test refuses the run as it does with a TypeScript file to mutate, not passed over."""
    repo = files_repo(JEST_TAGGED)
    real, calls = impact._run, []

    def run(command, root, env):
        calls.append(command)
        if command[0] != "/usr/bin/node":  # the suite and mutmut, run for real
            return real(command, root, env)
        assert (root / "node_modules").is_symlink()
        return 1  # Jest fails on the tagged test

    monkeypatch.setattr(impact, "_run", run)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest exited 1 on the unmutated code"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert calls[-2][1:4] == ["-m", "mutmut", "run"]  # after mutmut, whose `also_copy` never takes the link
    jest = ["/usr/bin/node", str(repo / "node_modules" / "jest" / "bin" / "jest.js"), "--ci", "--json"]
    assert calls[-1][:4] == jest
    assert calls[-1][4].startswith("--outputFile=")


def test_a_node_modules_symlink_loop_refuses_the_jest_run_with_no_traceback(files_repo, monkeypatch):
    """Python 3.12's `resolve()` raises RuntimeError on the loop, which `check` would print as a traceback."""
    repo = files_repo({**JEST_TAGGED, ".gitignore": "node_modules\n"})  # ignored, as a listed one refuses the run
    (repo / "node_modules").symlink_to("node_modules")  # a loop, as a committed symlink can be
    real, linked = impact._run, []

    def run(command, root, env):
        if command[0] != "/usr/bin/node":  # the suite and mutmut, run for real
            return real(command, root, env)
        linked.append((root / "node_modules").readlink())
        return 1  # node cannot load jest.js through the loop

    monkeypatch.setattr(impact, "_run", run)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest exited 1 on the unmutated code"):
        impact.evidence(repo, scanned(repo), LEVELS)
    assert linked == [repo / "node_modules"]


def test_a_tagged_typescript_test_needs_node_though_only_python_files_are_mutated(files_repo, monkeypatch, tmp_path):
    repo = files_repo(JEST_TAGGED)
    found = scanned(repo)  # git runs before PATH empties
    calls = stub_run(monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(impact.EvidenceError, match=r"^evidence: node is not on the PATH, so Jest cannot run$"):
        impact.evidence(repo, found, LEVELS)
    assert calls == []


API = "# [utest->req~t~1]\ndef test_api():\n    assert False\n"  # a Python test of a TypeScript requirement
API_FAILING = (
    '<testsuites><testsuite><testcase file="tests/test_api.py" classname="tests.test_api" name="test_api">'
    "<failure/></testcase></testsuite></testsuites>"
)


def test_a_failing_tagged_python_test_counts_though_only_typescript_files_are_mutated(files_repo, monkeypatch):
    repo = files_repo({**TYPESCRIPT, "tests/test_api.py": API})
    installed(repo)
    calls = stub_run(monkeypatch, junit=API_FAILING)
    monkeypatch.setattr(impact, "_run", passing_jest(impact._run))
    monkeypatch.setattr(impact, "version", missing)  # no mutmut, which no Python file to mutate asks for
    with_node(monkeypatch)
    found = scanned(repo)
    proof = impact.evidence(repo, found, {"req~t~1": "judged"})
    assert (proof.tool, proof.failing, proof.mutants, proof.stryker) == ("", ("tests/test_api.py::test_api",), (), None)
    assert [command[1:3] for command, _, _ in calls] == [["-m", "pytest"]]  # then Jest: neither mutmut nor StrykerJS
    failed = impact.evidence_failed(repo, found, proof)
    assert [(f.path, f.line, f.rule, f.subject) for f in failed] == [
        ("tests/test_api.py", 1, "earnest/evidence-failed", "req~t~1")
    ]


UNNAMED = (  # a tagged Python test whose node id `tagged_tests` does not give: no `Test` prefix on its class
    "import unittest\n\n\n# [utest->req~t~1]\nclass CartTests(unittest.TestCase):\n"
    "    def test_total(self):\n        self.assertEqual(1, 2)\n"
)
UNNAMED_FAILING = (
    '<testsuites><testsuite><testcase file="tests/test_cart.py" classname="tests.test_cart.CartTests" '
    'name="test_total"><failure/></testcase></testsuite></testsuites>'
)


def test_a_failing_python_test_tagged_where_no_node_id_is_named_still_runs_and_exits_2(files_repo, monkeypatch):
    """The suite runs on the tag alone, so a failing test there refuses the run rather than StrykerJS evidencing it."""
    repo = files_repo({**TYPESCRIPT, "tests/test_cart.py": UNNAMED})
    installed(repo)
    calls = stub_run(monkeypatch, junit=UNNAMED_FAILING)
    monkeypatch.setattr(impact, "version", missing)
    with_node(monkeypatch)
    found = scanned(repo)
    assert impact.tagged_tests(repo, found, impact._req_keys(found)) == []
    with pytest.raises(impact.EvidenceError, match=r"untagged test tests/test_cart\.py::CartTests::test_total fails"):
        impact.evidence(repo, found, {"req~t~1": "judged"})
    assert [command[1:3] for command, _, _ in calls] == [["-m", "pytest"]]  # the suite alone: StrykerJS never runs


SCENARIO = "Feature: Cart\n\n  @utest:req~t~1\n  Scenario: The total\n    Then the total is right\n"
SCENARIO_FAILING = (
    '<testsuites><testsuite><testcase file="tests/steps/test_cart.py" classname="tests.steps.test_cart" '
    'name="test_the_total"><failure/></testcase></testsuite></testsuites>'
)


def test_a_failing_gherkin_scenario_tagged_runs_the_suite_though_only_typescript_files_are_mutated(
    files_repo, monkeypatch
):
    """Pytest runs the scenario, so a failing one refuses the run rather than StrykerJS evidencing its requirement."""
    repo = files_repo({**TYPESCRIPT, "tests/features/cart.feature": SCENARIO})
    installed(repo)
    calls = stub_run(monkeypatch, junit=SCENARIO_FAILING)
    monkeypatch.setattr(impact, "version", missing)
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=r"untagged test tests/steps/test_cart\.py::test_the_total fails"):
        impact.evidence(repo, scanned(repo), {"req~t~1": "judged"})
    assert [command[1:3] for command, _, _ in calls] == [["-m", "pytest"]]  # the suite alone: StrykerJS never runs


MIXED = {**TYPESCRIPT, **EVIDENCE, "docs/ts.md": TYPESCRIPT["docs/spec.md"]}  # a Python and a TypeScript requirement
BOTH = {"req~a~1": "judged", "req~t~1": "judged"}


def test_with_python_and_typescript_files_a_failing_tagged_test_runs_neither_mutmut_nor_strykerjs(
    files_repo, monkeypatch
):
    repo = files_repo({**MIXED, "tests/test_core.py": TAGGED["tests/test_core.py"]})
    installed(repo)
    calls = stub_run(monkeypatch, junit=FAILING)
    monkeypatch.setattr(impact, "_run", passing_jest(impact._run))
    with_node(monkeypatch)
    proof = impact.evidence(repo, scanned(repo), BOTH)
    assert proof.failing == ("tests/test_core.py::TestBox::test_box", "tests/test_core.py::test_one")
    assert (proof.mutants, proof.stryker) == ((), None)
    assert len(calls) == 1  # the suite run alone, then Jest


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (MIXED, r"^evidence: Jest exited 1 on the unmutated code"),
        ({**JEST_TAGGED, ".gitignore": "node_modules\n"}, r"^evidence: Jest exited 1 on the unmutated code"),
        (
            {**MIXED, "src/x.ts": "/* a\r b */\n" + TYPESCRIPT["src/x.ts"]},
            r"^evidence: src/x\.ts:1 holds a line terminator that StrykerJS",
        ),
    ],
    ids=["StrykerJS's Jest", "Jest alone", "lone CR"],
)
def test_a_failing_tagged_python_test_still_runs_jest_and_the_checks_before_strykerjs(
    files_repo, monkeypatch, files, message
):
    """A failing Jest test, or a line end only StrykerJS counts, refuses the run though a tagged pytest test fails."""
    repo = files_repo({**files, "tests/test_core.py": TAGGED["tests/test_core.py"]})
    installed(repo)
    calls = stub_run(monkeypatch, junit=FAILING)
    run = impact._run
    monkeypatch.setattr(
        impact, "_run", lambda command, root, env: 1 if command[1].endswith("jest.js") else run(command, root, env)
    )
    with_node(monkeypatch)
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, scanned(repo), BOTH)
    assert len(calls) == 1  # the suite run alone: neither mutmut nor StrykerJS


def test_with_python_and_typescript_files_the_mutants_are_mutmut_s_and_strykerjs_s(files_repo, monkeypatch):
    repo = files_repo(MIXED)
    installed(repo)
    report = Path(__file__).with_name("stryker-report.json").read_text(encoding="utf-8")
    real = impact._run

    def run(command, root, env):
        if command[0] != "/usr/bin/node":  # the suite and mutmut, run for real
            return real(command, root, env)
        write_report(command, report.replace("src/limits.ts", "src/x.ts"))
        return 0

    monkeypatch.setattr(impact, "_run", passing_jest(run))
    with_node(monkeypatch)
    proof = impact.evidence(repo, scanned(repo), BOTH)
    assert (proof.tool, proof.failing, proof.stryker) == (f"mutmut {impact.version('mutmut')}", (), "StrykerJS 10.1.1")
    assert [(m.path, m.line) for m in proof.mutants if m.path.endswith(".py")] == [
        ("src/pkg/core.py", 3),
        ("src/pkg/core.py", 9),
        ("src/pkg/core.py", 9),
        ("src/pkg/core.py", 10),
    ]
    assert len([m for m in proof.mutants if m.path == "src/x.ts"]) == 7


MIXED_REQUIREMENT = {  # req~m~1, with an `impl` region in a Python file and one in a TypeScript file
    "docs/m.md": "`req~m~1`\n\nM.\n",
    "src/pkg/m.py": "# [impl->req~m~1]\ndef m():\n    return 5\n",
    "src/m.ts": "// [impl->req~m~1]\nexport function m(): number {\n  return 5;\n}\n",
}


def test_a_typescript_requirement_is_keyed_by_strykerjs_and_a_python_one_by_mutmut(files_repo, monkeypatch):
    repo = files_repo({**TYPESCRIPT, **EVIDENCE, **MIXED_REQUIREMENT, "docs/ts.md": TYPESCRIPT["docs/spec.md"]})
    found = scanned(repo)
    levels = {"req~a~1": "judged", "req~t~1": "judged", "req~m~1": "judged"}
    typescript = (impact.Mutant("src/x.ts", 3, "M#1", 1, 3), impact.Mutant("src/m.ts", 3, "M#2", 1, 3))
    proof = impact.Evidence(
        "mutmut 3.8.0", (), (*KILLED, mutant("src/pkg/m.py", 3, 1), *typescript), "StrykerJS 10.1.1"
    )
    held = impact.entries(repo, found, levels, proof, [])
    assert {req: entry["key"]["tool"] for req, entry in held.items()} == {
        "req~a~1": "mutmut 3.8.0",
        "req~t~1": "StrykerJS 10.1.1",
        "req~m~1": "StrykerJS 10.1.1 + mutmut 3.8.0",
    }
    monkeypatch.setattr(impact, "tool", lambda: "mutmut 3.8.0")
    # no StrykerJS installed: the TypeScript one is stale, and so is the mixed one, whose TypeScript half went untested
    assert set(impact.keys(repo, found, held)) == {"req~a~1"}
    installed(repo)
    assert impact.keys(repo, found, held) == {req: entry["key"] for req, entry in held.items()}
    no_stryker = impact.Evidence("mutmut 3.8.0", (), proof.mutants)
    assert set(impact.entries(repo, found, levels, no_stryker, [])) == {"req~a~1"}


# The evidenced level and the evidence entries of E1.


def requirement(found, name):
    return next(item for item in found.defined.values() if str(item.id) == name)


KILLED = (mutant("src/pkg/core.py", 3, 1), mutant("src/pkg/other.py", 3, 1))  # one killed in each requirement


def entries(repo, levels, proof):
    found = scanned(repo)
    return impact.entries(repo, found, levels, proof, impact.evidence_failed(repo, found, proof))


def test_each_requirement_the_run_mutated_gets_an_entry_keyed_by_its_regions_its_tests_and_the_tool(files_repo):
    repo = files_repo(EVIDENCE)
    found = scanned(repo)
    proof = impact.Evidence("mutmut 3.8.0", (), (*KILLED, mutant("src/pkg/other.py", 3, 0)))  # survives in req~u~1
    held = entries(repo, {"req~a~1": "judged", "req~u~1": "judged"}, proof)
    item = requirement(found, "req~a~1")
    code = judge.region_hash(repo, judge.regions(found, item, judge.KINDS["implemented"]))
    tests = judge.region_hash(repo, judge.regions(found, item, judge.KINDS["tested"]))
    assert held["req~a~1"] == {"key": {"regions": code, "tests": tests, "tool": "mutmut 3.8.0"}, "result": "passed"}
    assert held["req~u~1"]["result"] == "failed"
    assert set(held) == {"req~a~1", "req~u~1"}


def test_only_a_judged_requirement_with_no_failure_passes_and_one_the_run_reached_no_verdict_on_has_no_entry(
    files_repo,
):
    repo = files_repo(EVIDENCE)
    clean = impact.Evidence("mutmut 3.8.0", (), KILLED)
    assert set(entries(repo, {"req~a~1": "traced", "req~u~1": "judged"}, clean)) == {"req~u~1"}
    failing = impact.Evidence("mutmut 3.8.0", ("tests/test_core.py::test_one",), ())  # so mutmut never ran
    held = entries(repo, {"req~a~1": "judged", "req~u~1": "judged"}, failing)
    assert {req: entry["result"] for req, entry in held.items()} == {"req~a~1": "failed"}


def test_a_judged_requirement_passes_only_with_a_killed_mutant_in_its_impl_regions(files_repo):
    repo = files_repo(EVIDENCE)
    levels = {"req~a~1": "judged", "req~u~1": "judged"}
    outside = impact.Evidence("mutmut 3.8.0", (), (mutant("src/pkg/other.py", 3, 1),))  # killed, in req~u~1 only
    assert {req: entry["result"] for req, entry in entries(repo, levels, outside).items()} == {"req~u~1": "passed"}
    assert entries(repo, levels, impact.Evidence("mutmut 3.8.0", (), ())) == {}


def test_a_kill_in_one_requirement_s_region_passes_no_other_requirement_of_its_file(files_repo):
    two = "// [impl->req~t~1]\nexport const LIMIT = 50;\n\n// [impl->req~v~1]\nexport function v(): number {\n  return 2;\n}\n"
    repo = files_repo({**TYPESCRIPT, "docs/spec.md": "`req~t~1`\n\nT.\n\n`req~v~1`\n\nV.\n", "src/x.ts": two})
    killed = impact.Mutant("src/x.ts", 5, "BlockStatement#1", 1, 7)  # in req~v~1 only: StrykerJS mutates no number
    proof = impact.Evidence("", (), (killed,), "StrykerJS 10.1.1")
    held = entries(repo, {"req~t~1": "judged", "req~v~1": "judged"}, proof)
    assert {req: entry["result"] for req, entry in held.items()} == {"req~v~1": "passed"}


def test_a_skipped_mutant_is_no_kill(files_repo):
    repo = files_repo(EVIDENCE)
    skipped = impact.Evidence("mutmut 3.8.0", (), (mutant("src/pkg/core.py", 3, 34),))
    assert entries(repo, {"req~a~1": "judged", "req~u~1": "judged"}, skipped) == {}


def test_a_requirement_with_no_impl_region_of_a_mutated_file_gets_no_entry(files_repo):
    repo = files_repo(
        {**EVIDENCE, "src/pkg/other.py": "def other():\n    return 3\n", "web/u.ts": "// [impl->req~u~1]\n"}
    )
    held = entries(repo, {"req~a~1": "judged", "req~u~1": "judged"}, impact.Evidence("mutmut 3.8.0", (), KILLED))
    assert set(held) == {"req~a~1"}


PASSED = {"key": {}, "result": "passed"}
FAILED = {"key": {}, "result": "failed"}


def test_with_a_model_a_judged_requirement_with_a_passed_entry_for_its_id_and_revision_is_evidenced():
    levels = {"req~a~1": "judged", "req~b~1": "judged", "req~c~1": "traced", "req~d~1": "judged", "req~e~1": "untraced"}
    entries = {"req~a~1": PASSED, "req~b~1": FAILED, "req~c~1": PASSED, "req~d~2": PASSED, "req~e~1": PASSED}
    assert impact.evidenced(levels, entries, {req: {} for req in entries}, judged=True) == {
        "req~a~1": "evidenced",
        "req~b~1": "judged",
        "req~c~1": "traced",
        "req~d~1": "judged",  # the entry is for another revision
        "req~e~1": "untraced",
    }


def test_with_no_model_a_traced_requirement_with_a_passed_entry_is_evidenced():
    levels = {"req~a~1": "traced", "req~b~1": "traced", "req~e~1": "untraced"}
    entries = {"req~a~1": PASSED, "req~b~1": FAILED, "req~e~1": PASSED}
    assert impact.evidenced(levels, entries, {req: {} for req in entries}, judged=False) == {
        "req~a~1": "evidenced",
        "req~b~1": "traced",
        "req~e~1": "untraced",
    }


def test_each_requirement_keeps_exactly_one_level():
    levels = {"req~a~1": "judged", "req~b~1": "traced", "req~c~1": "untraced"}
    raised = impact.evidenced(levels, dict.fromkeys(levels, PASSED), {req: {} for req in levels}, judged=True)
    assert list(raised) == list(levels)
    assert all(level in reporter.LEVELS for level in raised.values())


STALE = {
    "code": ("src/pkg/core.py", "    return 1\n", "    return 1  # edited\n", "mutmut 3.8.0"),
    "test": ("tests/test_core.py", "    assert one() == 1\n", "    assert one() == 1  # edited\n", "mutmut 3.8.0"),
    "tool": ("src/pkg/core.py", "", "", "mutmut 3.9.0"),
    "no mutmut": ("src/pkg/core.py", "", "", None),
}


@pytest.mark.parametrize("judged", [True, False], ids=["model", "no model"])
@pytest.mark.parametrize("stale", list(STALE))
def test_an_entry_counts_only_under_the_key_of_the_current_work_tree_and_the_installed_mutmut(
    files_repo, monkeypatch, stale, judged
):
    repo = files_repo(EVIDENCE)
    floor = "judged" if judged else "traced"
    held = entries(repo, {"req~a~1": "judged"}, impact.Evidence("mutmut 3.8.0", (), KILLED))
    assert held["req~a~1"]["result"] == "passed"

    def level():
        found = scanned(repo)
        return impact.evidenced({"req~a~1": floor}, held, impact.keys(repo, found, held), judged=judged)["req~a~1"]

    monkeypatch.setattr(impact, "tool", lambda: "mutmut 3.8.0")
    assert level() == "evidenced"  # the key the run wrote matches the tree it ran on
    path, old, new, name = STALE[stale]
    text = (repo / path).read_text(encoding="utf-8")
    (repo / path).write_text(text.replace(old, new, 1) if old else text, encoding="utf-8")
    monkeypatch.setattr(impact, "tool", lambda: name)
    assert level() == floor
