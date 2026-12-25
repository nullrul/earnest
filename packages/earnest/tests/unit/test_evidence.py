"""Tests for earnest.evidence: the evidence layer, which runs the tagged tests and mutmut on a copy of the work tree."""

import configparser
import json
import os
import re
import signal
import subprocess
import sys
import time
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from earnest import adapters, evidence, judge, reporter, specs
from earnest.index import BddNode, Id, Item, Region, build_index
from earnest.specs import Specs
from tests.bdd_support import pair
from tests.judge_support import measured
from tests.sarif import child_env, write


def fake_python(tmp_path, script):
    fake = tmp_path / "python"
    fake.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    fake.chmod(0o755)
    return str(fake)


def test_a_command_reads_no_stdin_and_has_a_generous_timeout(tmp_path):
    assert evidence.RUN_TIMEOUT == 900
    done = evidence._process([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], tmp_path, {})
    assert done is not None
    assert done.stdout == b"''\n"


def test_a_timed_out_run_kills_the_processes_its_command_started(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 0.5)
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    assert evidence._process(command, tmp_path, {}) is None
    grandchild = int(pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while _alive(grandchild) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(grandchild)


def test_a_terminated_earnest_kills_the_processes_its_command_started(tmp_path):
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    script = (
        "from earnest import cli, evidence\n"
        f"cli._check = lambda *_, **_options: evidence._process({command!r}, None, {{}})\n"
        "raise SystemExit(cli.main(['check']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], env=child_env(), stderr=subprocess.PIPE, text=True)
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
        "from earnest import cli, evidence\n"
        f"cli._check = lambda *_, **_options: evidence._process({command!r}, None, {{}})\n"
        "raise SystemExit(cli.main(['check']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], env=child_env(), stderr=subprocess.PIPE)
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
    write(tmp_path, ".earnest/assessment.json", "{not json")
    child = subprocess.Popen([sys.executable, "-c", script], cwd=tmp_path, env=child_env(), stderr=subprocess.PIPE)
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
    child = subprocess.Popen([sys.executable, "-c", script, *args], env=child_env(), **streams)
    try:
        for name in gone:
            getattr(child, name).close()  # long before the child has imported enough to write
        assert child.wait(timeout=30) in (0, 2)
    finally:
        child.kill()
        child.wait()


def _check_with_stdout_raising(tmp_path, raising):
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
        "cli._check = lambda *_, **_options: cli._Result(log='log', summary='summary', code=0)\n"
        "sys.stdout = Failing()\n"
        "raise SystemExit(cli.main(['check']))\n"
    )
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=child_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )


def test_a_failed_write_of_the_log_exits_2_and_says_why(tmp_path):
    child = _check_with_stdout_raising(tmp_path, "OSError(errno.ENOSPC, 'No space left on device')")
    assert child.returncode == 2
    assert b"earnest: cannot write the result: [Errno 28] No space left on device" in child.stderr
    assert b"Traceback" not in child.stderr


def test_a_gone_reader_of_the_log_exits_2_and_stays_silent(tmp_path):
    child = _check_with_stdout_raising(tmp_path, "BrokenPipeError(errno.EPIPE, 'Broken pipe')")
    assert child.returncode == 2
    assert child.stderr == b""


@pytest.mark.parametrize("closed", ["1", "2"])
def test_a_closed_standard_stream_exits_2_not_a_traceback(closed):
    script = "from earnest import cli; raise SystemExit(cli.main(['check']))"
    child = subprocess.run(
        ["/bin/sh", "-c", f'exec "$0" -c "$1" {closed}>&-', sys.executable, script],
        env=child_env(),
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
        "from earnest import cli, evidence\n"
        f"cli._check = lambda *_, **_options: (sys.stdout.write('unflushed'), evidence._process({command!r}, None, {{}}))\n"
        "raise SystemExit(cli.main(['check']))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script], env=child_env(), stdout=subprocess.PIPE)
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


ITEMS = Specs(items=(Item(Id("shop", "req", 1), "openspec/specs/a/spec.md", 9),))


def test_only_python_test_files_give_node_ids(tmp_path):
    (tmp_path / "a.test.ts").write_text("// [utest->shop-req-1]\ntest('x', () => {});\n", encoding="utf-8")
    index = build_index(ITEMS, adapters.scan(tmp_path))
    assert [link.path for link in index.links] == ["a.test.ts"]
    assert evidence.tagged_tests(tmp_path, index, {("req", 1)}) == []


def test_a_def_nested_inside_a_test_method_is_no_test(tmp_path):
    (tmp_path / "tests").mkdir()
    text = "# [utest->shop-req-1]\nclass TestOuter:\n    def test_method(self):\n        def test_inner():\n            pass\n"
    (tmp_path / "tests" / "test_n.py").write_text(text, encoding="utf-8")
    index = build_index(ITEMS, adapters.scan(tmp_path))
    assert evidence.tagged_tests(tmp_path, index, {("req", 1)}) == ["tests/test_n.py::TestOuter::test_method"]


def tagged_in(tmp_path, text):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_n.py").write_text(text, encoding="utf-8")
    index = build_index(ITEMS, adapters.scan(tmp_path))
    return evidence.tagged_tests(tmp_path, index, {("req", 1)})


@pytest.mark.parametrize("kind", ["utest", "itest"])
def test_unit_and_integration_test_tags_both_give_node_ids(tmp_path, kind):
    assert tagged_in(tmp_path, f"# [{kind}->shop-req-1]\ndef test_one():\n    pass\n") == ["tests/test_n.py::test_one"]


def test_a_test_tag_of_another_project_than_its_items_gives_no_node_ids(tmp_path):
    assert tagged_in(tmp_path, "# [utest->zz-req-1]\ndef test_one():\n    pass\n") == []


def test_an_impl_tag_gives_no_node_ids(tmp_path):
    assert tagged_in(tmp_path, "# [impl->shop-req-1]\ndef test_one():\n    pass\n") == []


def test_a_utf8_bom_does_not_send_a_test_file_to_the_line_scan(tmp_path):
    text = "\ufeff# [utest->shop-req-1]\nclass TestC:\n    def test_one(self):\n        pass\n# a note\n    def test_two(self):\n        pass\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]
    assert (tmp_path / "tests" / "test_n.py").read_bytes()[:3] == b"\xef\xbb\xbf"


def test_a_syntax_warning_in_a_test_file_is_not_raised(tmp_path):
    text = '# [utest->shop-req-1]\nclass TestC:\n    def test_one(self):\n        x = "\\d"\n# a note\n    def test_two(self):\n        pass\n'
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]


def test_a_column_0_comment_in_a_test_class_keeps_the_methods_after_it(tmp_path):
    text = "# [utest->shop-req-1]\nclass TestC:\n    def test_one(self):\n        pass\n# a note\n    def test_two(self):\n        pass\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestC::test_one", "tests/test_n.py::TestC::test_two"]


def test_a_multi_line_string_at_column_0_in_a_test_method_keeps_the_methods_after_it(tmp_path):
    text = '# [utest->shop-req-1]\nclass TestS:\n    def test_one(self):\n        x = """\ndef test_fake():\n"""\n    def test_two(self):\n        pass\n'
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestS::test_one", "tests/test_n.py::TestS::test_two"]


def test_an_unparsable_test_file_is_read_by_its_lines(tmp_path):
    text = (
        "# [utest->shop-req-1]\nclass TestU:\n    def test_one(self):\n        pass(\nasync def test_two():\n    pass\n"
    )
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::TestU::test_one", "tests/test_n.py::test_two"]


def test_a_test_file_too_deep_for_the_parser_is_read_by_its_lines(tmp_path):
    text = "# [utest->shop-req-1]\ndef test_ok():\n    pass\n\nBIG = " + " + ".join(["1"] * 10000) + "\n"
    assert tagged_in(tmp_path, text) == ["tests/test_n.py::test_ok"]


# The evidence layer: mutmut on a temporary copy of the work tree, after the original run.

EVIDENCE_SPEC = (
    "# pkg Specification\n\n## Purpose\n\nA package.\n\n## Requirements\n\n"
    "### Requirement: A\n\n`shop-req-1`\n\nThe package SHALL do A.\n\n"
    "#### Scenario: A works\n\n`shop-scn-1`\n\nA happens.\n\n"
    "### Requirement: U\n\n`shop-req-2`\n\nThe package SHALL do U.\n\n"
    "#### Scenario: U works\n\n`shop-scn-2`\n\nU happens.\n"
)
EVIDENCE = {
    "pytest.ini": "[pytest]\npythonpath = src\n",
    "openspec/specs/pkg/spec.md": EVIDENCE_SPEC,
    "src/pkg/__init__.py": "",
    "src/pkg/core.py": (
        "\n"  # 1
        "def one():\n"  # 2
        "    return 1\n"  # 3
        "\n\n"
        "class Box:\n"  # 6
        "    # a comment above the def\n"  # 7
        "    def size(self, n):\n"  # 8
        "        x = 1\n"  # 9
        "        return n + x\n"  # 10
    ),
    "src/pkg/other.py": "\ndef other():\n    return 3\n",
    "src/pkg/design.py": "\ndef design():\n    return 4\n",
    "web/a.ts": "export const a = 1;\n",
    "tests/test_core.py": (
        "from pkg.core import Box, one\n\n\n"
        "# [utest->shop-req-1]\ndef test_one():\n    assert one() == 1\n\n\n"
        "def test_size():\n    assert Box().size(1) > 0\n"
    ),
}
LEVELS = {"shop-req-1": "judged", "shop-req-2": "untraced"}


def scanned(repo):
    # These tests consume coverage; the discovery tests exercise pytest's run and its mapping to lines.
    found = build_index(specs.read(repo), adapters.scan(repo))
    ranges = [
        ("src/pkg/core.py", 3, 3, 1),
        ("src/pkg/other.py", 3, 3, 2),
        ("web/a.ts", 1, 1, 1),
        ("web/u.ts", 1, 1, 2),
        ("src/pkg/lines.py", 8, 8, 1),
        ("src/pkg/lines.py", 8, 8, 2),
    ]
    regions = [
        Region(Id("shop", "req", number), path, first, last)
        for path, first, last, number in ranges
        if (repo / path).is_file() and len((repo / path).read_bytes().splitlines()) >= last
    ]
    return measured(found, regions)


def test_the_files_to_mutate_are_the_python_files_of_the_impl_regions_of_traced_requirements(files_repo):
    repo = files_repo(EVIDENCE)
    assert evidence.mutation_files(scanned(repo), LEVELS) == ["src/pkg/core.py"]
    assert evidence.mutation_files(scanned(repo), {**LEVELS, "shop-req-2": "traced"}) == [
        "src/pkg/core.py",
        "src/pkg/other.py",
    ]


def tree(root):
    """Return the bytes of each file below root, by path."""
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_the_evidence_run_maps_each_mutant_to_its_line_and_leaves_the_project_as_it_was(files_repo):
    test_file = "tests/test_core.py"
    tests = EVIDENCE[test_file].replace("def test_size()", "# [utest->shop-req-1]\ndef test_size()")
    repo = files_repo({**EVIDENCE, test_file: tests})
    before = tree(repo)
    whole = measured(scanned(repo), [Region(Id("shop", "req", 1), "src/pkg/core.py", 8, 10)])
    found = evidence.gather(repo, whole, LEVELS, failing=())
    assert tree(repo) == before
    assert found.tool == f"mutmut {evidence.version('mutmut')}"
    assert found.failing == ()
    assert [(m.path, m.line, m.key.rpartition(".")[2], m.code) for m in found.mutants] == [
        ("src/pkg/core.py", 3, "x_one__mutmut_1", 1),
        ("src/pkg/core.py", 9, "xǁBoxǁsize__mutmut_1", 1),
        ("src/pkg/core.py", 9, "xǁBoxǁsize__mutmut_2", 0),
        ("src/pkg/core.py", 10, "xǁBoxǁsize__mutmut_3", 1),
    ]


def stub_run(monkeypatch, mutmut=None):
    """Replace mutmut's process by mutmut(copy), whose None stands for a run that takes too long."""
    calls = []

    def mutate(parts, label, files, time_limit):
        for part in parts:
            root = part.copy
            calls.append((part.command, root, {path.relative_to(root).as_posix() for path in root.rglob("*")}))
            if mutmut is not None and mutmut(root) is None:
                message = "the mutmut run timed out"
                raise evidence.EvidenceError(message)

    monkeypatch.setattr(evidence, "_mutate", mutate)
    return calls


def test_the_copy_holds_the_project_s_files_and_merges_mutmut_s_section_into_setup_cfg(files_repo, monkeypatch):
    setup = "[tool:pytest]\naddopts = -q %(here)s\n"
    repo = files_repo({**EVIDENCE, "setup.cfg": setup, "notes.txt": "kept\n"})
    seen = {}

    def mutmut(copy):
        seen["setup"] = (copy / "setup.cfg").read_text(encoding="utf-8")  # and returns None: timed out

    calls = stub_run(monkeypatch, mutmut=mutmut)
    with pytest.raises(evidence.EvidenceError, match="mutmut run timed out"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    ((run, root, listed),) = calls
    assert run[:3] == [sys.executable, "-P", "-s"]
    assert not {Path(run[3]), Path(run[4])} & set(root.rglob("*"))
    assert {"notes.txt", "src/pkg/core.py"} <= listed
    assert not str(root).startswith(str(repo))
    assert "[tool:pytest]\naddopts = -q %(here)s\n" in seen["setup"]
    assert "pytest_add_cli_args_test_selection = \n\t./tests/test_core.py::test_one\n" in seen["setup"]
    assert "source_paths = \n\tsrc/pkg/core.py\n" in seen["setup"]
    assert "also_copy = \n\tnotes.txt\n\topenspec\n\tpytest.ini\n\tsetup.cfg\n\tsrc\n\ttests\n\tweb\n" in seen["setup"]


def test_a_targetless_file_does_not_hide_a_second_files_mutations(files_repo):
    source = "src/pkg/identity.py"
    test = "tests/test_core.py"
    body = EVIDENCE[test].replace("assert one()", "assert identity(one())")
    repo = files_repo(
        {
            **EVIDENCE,
            source: "def identity(value):\n    return value\n",
            test: "from pkg.identity import identity\n" + body,
        }
    )
    item = Id("shop", "req", 1)
    index = measured(
        build_index(specs.read(repo), adapters.scan(repo)),
        [Region(item, source, 2, 2), Region(item, "src/pkg/core.py", 3, 3)],
    )
    found = evidence.gather(repo, index, LEVELS, failing=())
    assert {mutant.path for mutant in found.mutants} == {"src/pkg/core.py"}
    failed = evidence.evidence_failed(repo, index, found)
    assert not failed
    assert evidence.entries(repo, index, LEVELS, found, failed)["shop-req-1"]["result"] == "passed"


def test_a_kill_in_one_file_cannot_cover_missing_variants_in_another(files_repo, monkeypatch):
    core, other = "src/pkg/core.py", "src/pkg/other.py"
    test = "tests/test_core.py"
    body = EVIDENCE[test].replace("assert one() == 1", "assert (one(), other()) == (1, 3)")
    repo = files_repo({**EVIDENCE, test: "from pkg.other import other\n" + body})
    item = Id("shop", "req", 1)
    index = measured(
        build_index(specs.read(repo), adapters.scan(repo)),
        [Region(item, path, 3, 3) for path in (core, other)],
    )
    run = evidence._mutate

    def incomplete(parts, *args):
        run(parts, *args)
        ((root, *_),) = parts
        results = root / "mutants"
        first = json.loads((results / f"{core}.meta").read_text(encoding="utf-8"))
        assert first["exit_code_by_key"]["pkg.core.x_one__mutmut_1"] == 1
        report = results / f"{other}.meta"
        data = json.loads(report.read_text(encoding="utf-8"))
        assert data["exit_code_by_key"] == {"pkg.other.x_other__mutmut_1": 1}
        # Omit the same file's variants from both outputs of the disposable job.
        (results / other).write_bytes((root / other).read_bytes())
        data["exit_code_by_key"] = {}
        report.write_text(json.dumps(data), encoding="utf-8")

    monkeypatch.setattr(evidence, "_mutate", incomplete)
    with pytest.raises(evidence.EvidenceError, match=r"other\.py.*incomplete"):
        evidence.gather(repo, index, LEVELS, failing=())


def test_an_excluded_line_and_unmeasured_mutable_lines_give_no_credit(files_repo, monkeypatch):
    core = EVIDENCE["src/pkg/core.py"].replace("return 1", "return 1  # pragma: no mutate")
    repo = files_repo({**EVIDENCE, "src/pkg/core.py": core})
    calls = stub_run(monkeypatch)
    index = scanned(repo)
    found = evidence.gather(repo, index, LEVELS, failing=())
    assert calls == []
    assert found.mutants == ()
    assert evidence.entries(repo, index, LEVELS, found, []) == {}


@pytest.mark.parametrize(
    "done",
    [
        None,
        subprocess.CompletedProcess([], 1, b"False\n", b""),
        subprocess.CompletedProcess([], 0, b"unknown\n", b""),
    ],
)
def test_an_unconfirmed_mutation_target_check_stops_before_a_job(files_repo, monkeypatch, done):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    process = evidence._process

    def target_check(command, root, env, *over):
        return done if evidence._TARGETS in command else process(command, root, env, *over)

    monkeypatch.setattr(evidence, "_process", target_check)
    with pytest.raises(evidence.EvidenceError, match=r"mutmut.*target.*incomplete"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert calls == []


@pytest.mark.parametrize("status", [-15, 1])
def test_a_failed_mutation_process_invalidates_even_readable_results(files_repo, monkeypatch, status):
    repo = files_repo(EVIDENCE)
    ending = "import os; os.kill(os.getpid(), 15)" if status < 0 else f"raise SystemExit({status})"
    (repo.parent / "ending.py").write_text(ending, encoding="utf-8")
    monkeypatch.setattr(evidence, "_RUNNER", repo.parent / "ending.py")
    monkeypatch.setattr(evidence, "_tried", lambda *_: [mutant("src/pkg/core.py", 3, 1)])
    with pytest.raises(evidence.EvidenceError, match=rf"mutmut.*{status}.*incomplete"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


@pytest.mark.parametrize("observed", [None, {}, {"tests/test_other.py::test_unrelated": 0.1}])
def test_a_mutation_result_requires_the_linked_campaign(files_repo, monkeypatch, observed):
    repo = files_repo(EVIDENCE)

    def unrelated(copy):
        if observed is not None:
            write(copy, "mutants/mutmut-stats.json", json.dumps({"duration_by_test": observed}))
        return 0

    stub_run(monkeypatch, mutmut=unrelated)
    monkeypatch.setattr(evidence, "_tried", lambda *_: [mutant("src/pkg/core.py", 3, 1)])
    with pytest.raises(evidence.EvidenceError, match=r"mutmut.*test scope.*incomplete"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


def test_a_mutation_campaign_keeps_literal_brackets_and_percent_in_paths(tmp_path):
    node = "tests/[example]/test_100%.py::test_value"
    evidence._configure(tmp_path, ["src/100%.py"], [node])
    cfg = configparser.ConfigParser()
    cfg.read(tmp_path / "setup.cfg")
    assert cfg["mutmut"]["source_paths"].strip() == "src/100%.py"
    assert cfg["mutmut"]["pytest_add_cli_args_test_selection"].strip() == f"./{node}"
    write(tmp_path, "mutants/mutmut-stats.json", json.dumps({"duration_by_test": {node: 0.1}}))
    evidence._check_campaign(tmp_path, "shop-req-1", [node])


def test_mutation_settings_refuse_line_breaks_in_paths(tmp_path):
    with pytest.raises(evidence.EvidenceError, match="line break"):
        evidence._configure(tmp_path, ["src/value.py"], ["tests/example\ncopy.py::test_value"])
    assert not (tmp_path / "setup.cfg").exists()


def test_the_merged_setup_cfg_keeps_the_case_of_other_sections_keys(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[options.package_data]\nMyPkg = *.json\n"})
    seen = {}

    def mutmut(copy):
        seen["setup"] = (copy / "setup.cfg").read_text(encoding="utf-8")  # and returns None: timed out

    stub_run(monkeypatch, mutmut=mutmut)
    with pytest.raises(evidence.EvidenceError, match="mutmut run timed out"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert "MyPkg = *.json" in seen["setup"]


def test_a_malformed_setup_cfg_exits_2_naming_it(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[tool:pytest]\naddopts = -q\naddopts = -x\n"})
    stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=r"setup\.cfg"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


@pytest.mark.parametrize("git", [".git", ".git/config"])
def test_the_copy_holds_what_a_test_may_read_and_no_environment_or_result_of_a_run(files_repo, tmp_path, git):
    kept = [
        ".coveragerc",
        ".env.example",
        ".github/workflows/ci.yml",
        "build/out.txt",
        "src/a.py",
        "src/mutants/b.py",
        "tests/fixtures/shop/.agent/a.md",
        "tests/fixtures/shop/.earnest/assessment.json",
        "tests/fixtures/shop/openspec/config.yaml",
    ]
    left = [
        git,  # a worktree's link to its real repository, or a checkout's folder
        ".agent/worktrees/b/.git",
        ".agent/worktrees/b/src/a.py",
        ".aws/credentials",
        ".earnest/assessment.json",
        ".env",
        "__pycache__/top.pyc",
        "env/lib/a.py",
        "env/pyvenv.cfg",  # a virtual environment, whatever its name
        "mutants/x.meta",  # a hand-run's results, whose mtimes would let mutmut reuse them
        "src/__pycache__/a.pyc",
        "vendored/clone/.git/config",
        "vendored/clone/a.py",
        "vendored/submodule/.git",
        "vendored/submodule/a.py",
        "web/.env",
        "web/cache/CACHEDIR.TAG",
        "web/cache/a.bin",
        "web/node_modules/a.js",
    ]
    repo = files_repo(dict.fromkeys([*kept, *left], "x\n"))
    (repo / "linked.py").symlink_to("src/a.py")
    (repo / "dangling.py").symlink_to("gone.py")
    (repo / "loop").symlink_to(repo)
    assert tree(evidence._copy(repo, tmp_path / "copy")) == dict.fromkeys([*kept, "linked.py"], b"x\n")


@pytest.mark.parametrize("name", ["pyproject.toml", "setup.cfg"])
def test_a_config_file_that_is_not_utf_8_exits_2_naming_it(files_repo, monkeypatch, name):
    repo = files_repo(EVIDENCE)
    (repo / name).write_bytes(b"\xff\xfe\x00bad\n")
    stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=name.replace(".", r"\.")):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


def test_a_tool_mutmut_section_in_pyproject_exits_2(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "pyproject.toml": "[tool.mutmut]\nsource_paths = ['src']\n"})
    stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=r"\[tool.mutmut\]"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


def test_a_pyproject_whose_tool_is_not_a_table_exits_2_naming_it(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "pyproject.toml": "tool = 1\n"})
    stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=r"pyproject\.toml"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


def test_a_mutmut_section_in_setup_cfg_exits_2(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "setup.cfg": "[mutmut]\nsource_paths = src\n"})
    calls = stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=r"setup\.cfg has its own \[mutmut\]"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert calls == []


TAGGED = {
    **EVIDENCE,
    "tests/test_core.py": (
        "# [utest->shop-req-1]\ndef test_one():\n    pass\n\n\n"
        "# [utest->shop-req-1]\nclass TestBox:\n    def test_box(self):\n        pass\n\n\n"
        "def test_skip():\n    pass\n"
    ),
}


def test_failing_tagged_tests_are_the_result_and_mutmut_does_not_run(files_repo, monkeypatch):
    repo = files_repo(TAGGED)
    calls = stub_run(monkeypatch)
    failing = ("tests/test_core.py::TestBox::test_box", "tests/test_core.py::test_one")
    found = evidence.gather(repo, scanned(repo), LEVELS, failing=failing)
    assert found.failing == failing
    assert found.mutants == ()
    assert calls == []


def test_a_failing_untagged_test_exits_2_naming_it_and_mutmut_does_not_run(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    failing = ("tests/test_core.py::TestBox::test_box", "tests/test_core.py::test_one")
    with pytest.raises(evidence.EvidenceError, match=r"the untagged test tests/test_core.py::TestBox::test_box fails"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=failing)
    assert calls == []


def test_a_failing_test_tagged_with_an_id_nobody_defines_is_untagged(files_repo, monkeypatch):
    tests = EVIDENCE["tests/test_core.py"].replace("[utest->shop-req-1]", "[utest->shop-req-99]")
    repo = files_repo({**EVIDENCE, "tests/test_core.py": tests})
    calls = stub_run(monkeypatch)
    with pytest.raises(evidence.EvidenceError, match=r"the untagged test tests/test_core.py::test_one fails"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=("tests/test_core.py::test_one",))
    assert calls == []


@pytest.mark.parametrize("junit", [None, "<testsuites><testsuite>"])
def test_a_missing_or_unparsable_junit_report_exits_2(tmp_path, junit):
    report = tmp_path / "junit.xml"
    if junit is not None:
        report.write_text(junit, encoding="utf-8")
    with pytest.raises(evidence.EvidenceError, match="JUnit report"):
        evidence.junit_suite(report)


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
    with pytest.raises(evidence.EvidenceError, match=r"no readable result for src/pkg/core\.py"):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())


def missing(name):
    raise evidence.PackageNotFoundError(name)


@pytest.mark.parametrize(
    ("version", "message"), [(missing, "mutmut is not installed"), (lambda _: "4.0.0", "not mutmut 3")]
)
def test_mutmut_missing_or_of_another_major_exits_2(files_repo, monkeypatch, version, message):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    monkeypatch.setattr(evidence, "version", version)
    with pytest.raises(evidence.EvidenceError, match=message):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert calls == []


def test_the_default_python_must_have_the_same_mutmut_in_isolated_mode(monkeypatch):
    def isolated(command, root, env):
        assert command == [sys.executable, "-I", "-c", evidence._VERSION]
        return subprocess.CompletedProcess(command, 0, b"3.0.0\n", b"")

    monkeypatch.setattr(evidence, "_process", isolated)
    with pytest.raises(evidence.EvidenceError, match=re.escape(f"mutmut under {sys.executable} is 3.0.0")):
        evidence._tool()


def test_a_python_that_does_not_exist_exits_2_naming_mutmut_missing_under_it(files_repo, monkeypatch, tmp_path):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    python = str(tmp_path / "no-such-python")
    monkeypatch.setattr(sys, "executable", python)
    with pytest.raises(evidence.EvidenceError, match=re.escape(f"mutmut under {python} is missing")):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert calls == []


def test_a_mutmut_under_python_of_another_version_exits_2(files_repo, monkeypatch, tmp_path):
    repo = files_repo(EVIDENCE)
    calls = stub_run(monkeypatch)
    python = fake_python(tmp_path, "echo 3.0.0")
    monkeypatch.setattr(sys, "executable", python)
    with pytest.raises(evidence.EvidenceError, match=re.escape(f"mutmut under {python} is 3.0.0")):
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    assert calls == []


# The region filter and `evidence-failed`.

REGIONS = {
    **EVIDENCE,
    "src/pkg/lines.py": (
        "def free():\n"  # 1, above every tag
        "    return 0\n"  # 2
        "\n\n"
        "\n"  # 5
        "\n"  # 6
        "def both():\n"  # 7
        "    return 1\n"  # 8
    ),
}


def mutant(path, line, code, name="x_f__mutmut_1", *, subject="shop-req-1"):
    return evidence.Mutant(path, line, f"pkg.mod.{name}", code, subject)


def raised(repo, *mutants, failing=()):
    found = evidence.evidence_failed(repo, scanned(repo), evidence.Evidence("mutmut 3.8.0", failing, mutants))
    return [(each.path, each.line, each.rule, each.subject) for each in found]


def test_a_surviving_mutant_in_a_tagged_region_raises_evidence_failed_per_line_against_each_requirement(files_repo):
    repo = files_repo(REGIONS)
    found = raised(
        repo,
        mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_1"),
        mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_2"),
        mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_1", subject="shop-req-2"),
        mutant("src/pkg/lines.py", 7, 1),
    )
    assert found == [
        ("src/pkg/lines.py", 8, "earnest/evidence-failed", "shop-req-1"),
        ("src/pkg/lines.py", 8, "earnest/evidence-failed", "shop-req-2"),
    ]
    message = evidence.evidence_failed(
        repo,
        scanned(repo),
        evidence.Evidence("mutmut 3.8.0", (), (mutant("src/pkg/lines.py", 8, 0, "x_both__mutmut_2"),)),
    )[0].message
    assert "`shop-req-1`" in message
    assert "src/pkg/lines.py:8" in message
    assert "x_both__mutmut_2" in message


def test_a_surviving_mutant_outside_every_region_or_in_a_design_region_raises_nothing(files_repo):
    repo = files_repo(REGIONS)
    assert raised(repo, mutant("src/pkg/lines.py", 2, 0), mutant("src/pkg/design.py", 3, 0)) == []


@pytest.mark.parametrize(
    ("code", "count"),
    [(0, 1), (5, 1), (33, 1), (1, 0)],
)
def test_the_status_map_counts_survived_and_no_tests_as_surviving_and_a_kill_as_nothing(files_repo, code, count):
    repo = files_repo(REGIONS)
    assert len(raised(repo, mutant("src/pkg/core.py", 3, code))) == count


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (-9, "segfault"),
        (-11, "segfault"),
        (34, "skipped"),
        (35, "suspicious"),
        (2, "interrupted"),
        (None, "not checked"),
        (99, "99"),
    ],
)
def test_an_incomplete_or_unlisted_mutmut_status_exits_2(files_repo, code, status):
    repo = files_repo(REGIONS)
    with pytest.raises(evidence.EvidenceError, match=status):
        raised(repo, mutant("src/pkg/lines.py", 2, code))  # outside every region, still an incomplete run


@pytest.mark.parametrize(
    ("code", "status"),
    [(3, "internal error"), (37, "type check"), *[(code, "timeout") for code in (36, 24, -24, 152, 255)]],
)
def test_a_tool_failure_cannot_establish_detection_even_among_completed_mutations(files_repo, code, status):
    repo = files_repo(REGIONS)
    path = "src/pkg/core.py"
    with pytest.raises(evidence.EvidenceError, match=rf"{path}:3 .*{status}.*incomplete"):
        raised(repo, mutant(path, 3, 0), mutant(path, 3, 1), mutant(path, 3, code))


def test_a_failing_tagged_test_raises_evidence_failed_at_its_tag_line(files_repo):
    repo = files_repo(TAGGED)
    found = raised(repo, failing=("tests/test_core.py::TestBox::test_box",))
    assert found == [("tests/test_core.py", 6, "earnest/evidence-failed", "shop-req-1")]


# The evidenced level and the evidence entries of E1.


def requirement(found, name):
    return next(item for item in found.defined.values() if str(item.id) == name)


KILLED = (mutant("src/pkg/core.py", 3, 1), mutant("src/pkg/other.py", 3, 1, subject="shop-req-2"))


def proven(*mutants):
    """Return the evidence of a run in which each requirement with a killed mutant caught one itself."""
    own = {each.subject: True for each in mutants if each.code == 1}
    return evidence.Evidence("mutmut 3.8.0", (), mutants, own=own)


def entries(repo, levels, proof):
    found = scanned(repo)
    return evidence.entries(repo, found, levels, proof, evidence.evidence_failed(repo, found, proof))


def test_each_requirement_the_run_mutated_gets_an_entry_keyed_by_its_regions_its_tests_and_the_tool(files_repo):
    repo = files_repo(EVIDENCE)
    found = scanned(repo)
    proof = proven(*KILLED, mutant("src/pkg/other.py", 3, 0, subject="shop-req-2"))
    held = entries(repo, {"shop-req-1": "judged", "shop-req-2": "judged"}, proof)
    item = requirement(found, "shop-req-1")
    code = evidence.region_hash(repo, judge.regions(found, item, judge.KINDS["implemented"]))
    tests = evidence.region_hash(repo, judge.regions(found, item, judge.KINDS["tested"]))
    assert held["shop-req-1"] == {
        "key": {
            "regions": code,
            "tests": tests,
            "tool": "mutmut 3.8.0",
            "detection": "linked-test-failure-v8",
            "pool": {"tests": held["shop-req-2"]["key"]["pool"]["tests"], "files": []},
        },
        "result": "passed",
    }
    assert held["shop-req-2"]["result"] == "failed"
    assert set(held) == {"shop-req-1", "shop-req-2"}


def test_only_a_judged_requirement_with_no_failure_passes_and_one_the_run_reached_no_verdict_on_has_no_entry(
    files_repo,
):
    repo = files_repo(EVIDENCE)
    clean = proven(*KILLED)
    assert set(entries(repo, {"shop-req-1": "traced", "shop-req-2": "judged"}, clean)) == {"shop-req-2"}
    failing = evidence.Evidence("mutmut 3.8.0", ("tests/test_core.py::test_one",), ())  # so mutmut never ran
    held = entries(repo, {"shop-req-1": "judged", "shop-req-2": "judged"}, failing)
    assert {req: entry["result"] for req, entry in held.items()} == {"shop-req-1": "failed"}


def test_a_judged_requirement_passes_only_with_a_killed_mutant_in_its_impl_regions(files_repo):
    repo = files_repo(EVIDENCE)
    levels = {"shop-req-1": "judged", "shop-req-2": "judged"}
    outside = proven(mutant("src/pkg/other.py", 3, 1, subject="shop-req-2"))
    assert {req: entry["result"] for req, entry in entries(repo, levels, outside).items()} == {"shop-req-2": "passed"}
    assert entries(repo, levels, evidence.Evidence("mutmut 3.8.0", (), ())) == {}


def test_a_mutant_that_mutmut_calls_skipped_gives_no_entry(files_repo):
    repo = files_repo(EVIDENCE)
    skipped = proven(*KILLED, mutant("src/pkg/core.py", 3, 34))
    with pytest.raises(evidence.EvidenceError, match="skipped, so its run is incomplete"):
        entries(repo, {"shop-req-1": "judged", "shop-req-2": "judged"}, skipped)


def test_a_requirement_with_no_impl_region_of_a_mutated_file_gets_no_entry(files_repo):
    repo = files_repo(
        {**EVIDENCE, "src/pkg/other.py": "def other():\n    return 3\n", "web/u.ts": "export const u = 2;\n"}
    )
    held = entries(repo, {"shop-req-1": "judged", "shop-req-2": "judged"}, proven(*KILLED))
    assert set(held) == {"shop-req-1"}


PASSED = {"key": {}, "result": "passed"}
FAILED = {"key": {}, "result": "failed"}


def test_with_a_model_a_judged_requirement_with_a_passed_entry_is_evidenced():
    levels = {
        "shop-req-1": "judged",
        "shop-req-3": "judged",
        "shop-req-4": "traced",
        "shop-req-6": "untraced",
    }
    entries = {
        "shop-req-1": PASSED,
        "shop-req-3": FAILED,
        "shop-req-4": PASSED,
        "shop-req-6": PASSED,
    }
    assert evidence.evidenced(levels, entries, {req: {} for req in entries}, judged=True) == {
        "shop-req-1": "evidenced",
        "shop-req-3": "judged",
        "shop-req-4": "traced",
        "shop-req-6": "untraced",
    }


def test_with_no_model_a_traced_requirement_with_a_passed_entry_is_evidenced():
    levels = {"shop-req-1": "traced", "shop-req-3": "traced", "shop-req-6": "untraced"}
    entries = {"shop-req-1": PASSED, "shop-req-3": FAILED, "shop-req-6": PASSED}
    assert evidence.evidenced(levels, entries, {req: {} for req in entries}, judged=False) == {
        "shop-req-1": "evidenced",
        "shop-req-3": "traced",
        "shop-req-6": "untraced",
    }


def test_each_requirement_keeps_exactly_one_level():
    levels = {"shop-req-1": "judged", "shop-req-3": "traced", "shop-req-4": "untraced"}
    raised = evidence.evidenced(levels, dict.fromkeys(levels, PASSED), {req: {} for req in levels}, judged=True)
    assert list(raised) == list(levels)
    assert all(level in reporter.LEVELS for level in raised.values())


# [utest->earnest-req-4]
@pytest.mark.parametrize(("weak", "strong"), [("shop-req-1", "shop-req-2"), ("shop-req-2", "shop-req-1")])
def test_a_survivor_or_a_catch_counts_only_for_the_requirement_it_is_listed_under(files_repo, weak, strong):
    repo = files_repo(REGIONS)
    path = "src/pkg/lines.py"
    killed = mutant(path, 8, 1, subject=strong)
    missed = mutant(path, 8, 0, subject=weak)
    assert raised(repo, killed, missed) == [(path, 8, "earnest/evidence-failed", weak)]
    levels = dict.fromkeys((weak, strong), "judged")
    only_strong = proven(killed)
    assert set(entries(repo, levels, only_strong)) == {strong}
    both = proven(missed, killed)
    assert {req: data["result"] for req, data in entries(repo, levels, both).items()} == {
        strong: "passed",
        weak: "failed",
    }


# [utest->earnest-req-128]
def test_a_requirement_whose_own_tests_caught_nothing_fails_at_the_first_caught_line(files_repo):
    repo = files_repo(REGIONS)
    path = "src/pkg/lines.py"
    killed = [mutant(path, line, 1, f"x_both__mutmut_{line}", subject=req) for req in LEVELS for line in (8, 7)]
    levels = {"shop-req-1": "judged", "shop-req-2": "judged"}
    proof = replace(proven(*killed), own={"shop-req-1": True, "shop-req-2": False})
    (finding,) = evidence.evidence_failed(repo, scanned(repo), proof)
    assert (finding.path, finding.line, finding.rule) == (path, 7, "earnest/evidence-failed")
    assert finding.subject == "shop-req-2"
    assert "its own linked tests catch none of the 2 mutants" in finding.message
    assert {req: each["result"] for req, each in entries(repo, levels, proof).items()} == {
        "shop-req-1": "passed",
        "shop-req-2": "failed",
    }


# [utest->earnest-req-127]
def test_every_code_that_is_no_kill_and_no_survivor_makes_the_run_incomplete():
    for code in {None, evidence._NO_FAILURE, *range(-64, 256)} - {0, 1, 5, 33}:
        with pytest.raises(evidence.EvidenceError, match="incomplete"):
            evidence._surviving([mutant("src/pkg/core.py", 3, code)])


# [utest->earnest-req-128]
@pytest.mark.parametrize("caught", [(True, False), (False, True), (True,), (False, False), ()])
def test_an_own_catch_in_either_language_is_enough(files_repo, caught):
    repo = files_repo(EVIDENCE)
    runs = [evidence._Found([], {"shop-req-1": each}) for each in caught]
    own = evidence._own_catches(scanned(repo), [], runs)
    assert own == ({"shop-req-1": any(caught)} if caught else {})


# [utest->earnest-req-128]
def test_a_kill_without_a_proven_catch_of_its_own_never_passes(files_repo):
    repo = files_repo(EVIDENCE)
    assert entries(repo, {"shop-req-1": "judged"}, replace(proven(*KILLED), own={})) == {}


# [utest->earnest-req-5]
def test_legacy_pass_matches_the_files_but_cannot_prove_test_detection(files_repo):
    repo = files_repo(EVIDENCE)
    req = "shop-req-1"
    held = entries(repo, {req: "judged"}, proven(*KILLED))
    current = {req: held[req]["key"].copy()}
    assert evidence.evidenced({req: "traced"}, held, current, judged=False) == {req: "evidenced"}
    for legacy in ("test-failure-v1", *(f"linked-test-failure-v{number}" for number in range(1, 8))):
        held[req]["key"]["detection"] = legacy
        assert evidence.evidenced({req: "traced"}, held, current, judged=False) == {req: "traced"}
    held[req]["key"].pop("detection", None)
    assert evidence.evidenced({req: "traced"}, held, current, judged=False) == {req: "traced"}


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
    held = entries(repo, {"shop-req-1": "judged"}, proven(*KILLED))
    assert held["shop-req-1"]["result"] == "passed"

    def level():
        found = scanned(repo)
        return evidence.evidenced({"shop-req-1": floor}, held, evidence.keys(repo, found, held), judged=judged)[
            "shop-req-1"
        ]

    monkeypatch.setattr(evidence, "tool", lambda: "mutmut 3.8.0")
    assert level() == "evidenced"  # the key the run wrote matches the tree it ran on
    path, old, new, name = STALE[stale]
    text = (repo / path).read_text(encoding="utf-8")
    (repo / path).write_text(text.replace(old, new, 1) if old else text, encoding="utf-8")
    monkeypatch.setattr(evidence, "tool", lambda: name)
    assert level() == floor


def test_lint_rehashes_only_measured_ranges_and_current_tagged_tests(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    found = build_index(specs.read(repo), adapters.scan(repo))
    region = {"type": "impl", "path": "src/pkg/core.py", "first": 3, "last": 3, "text": "    return 1"}
    entry = {"prompt": judge.PROMPT_HASH, "regions": [region]}
    held = {"shop-req-1": {"result": "passed", "key": {"pool": {"files": []}}}}
    recorded = {"requirements": {"shop-req-1": entry}}
    monkeypatch.setattr(evidence, "tool", lambda: "mutmut 3.8.0")

    def keys():
        return evidence.keys(repo, found, held, recorded=recorded)

    before = keys()
    assert before["shop-req-1"]["regions"] == evidence.region_hash(
        repo, [Region(Id("shop", "req", 1), "src/pkg/core.py", 3, 3)]
    )
    path = repo / "src/pkg/core.py"
    path.write_text(path.read_text() + "uncovered = 1\n")
    assert keys() == before
    path.write_text(path.read_text().replace("return 1", "return 2"))
    assert keys() != before
    path.unlink()
    assert keys() == {}
    path.symlink_to(repo / "src/pkg/other.py")
    assert keys() == {}


OUTLINE = ("tests/test_a.py::test_a[left]", "tests/test_a.py::test_a[right]")
BINDING = ("tests/steps_a.py", "tests/test_a.py")
U_NODE = "tests/test_shop_scn_2.py::test_shop_scn_2"
JUDGED = dict.fromkeys(LEVELS, "judged")


@pytest.fixture
def bound_cases(files_repo):
    repo = files_repo(
        {
            **{path: text for path, text in EVIDENCE.items() if path != "web/a.ts"},
            "tests/test_other.py": "from pkg.other import other\n# [utest->shop-req-2]\ndef test_other():\n    assert other() == 3\n",
            "tests/a.feature": (
                "Feature: A\n\n  @shop-scn-1\n  Scenario Outline: A works\n    Then <side> is one\n\n"
                "    Examples:\n      | side |\n      | left |\n      | right |\n"
            ),
            "tests/test_a.py": (
                "from pytest_bdd import scenario\nfrom steps_a import check_one\n\n"
                "@scenario('a.feature', 'A works')\ndef test_a():\n    pass\n"
            ),
            "tests/steps_a.py": (
                "from pytest_bdd import then, parsers\nfrom pkg.core import one\n\n"
                "@then(parsers.parse('{side} is one'))\ndef check_one(side):\n    assert one() == 1\n"
            ),
        }
    )
    pair(repo, "shop-scn-2", "U works", imports="from pkg.other import other", assertion="assert other() == 3")
    nodes = (
        BddNode(Id("shop", "req", 1), Id("shop", "scn", 1), 10, OUTLINE[1], BINDING),
        BddNode(Id("shop", "req", 2), Id("shop", "scn", 2), 4, U_NODE, ("tests/test_shop_scn_2.py",)),
        BddNode(Id("shop", "req", 1), Id("shop", "scn", 1), 9, OUTLINE[0], BINDING),
    )
    return repo, replace(scanned(repo), bdd_nodes=nodes)


# [utest->earnest-req-127]
def test_the_mutation_run_links_each_requirement_to_its_own_tagged_tests_and_exact_examples(bound_cases, monkeypatch):
    repo, found = bound_cases
    campaigns = []

    def capture(copy, owners, selection):
        campaigns.append(({req: owner.tests for req, owner in owners.items()}, selection))
        return evidence._Found()

    monkeypatch.setattr(evidence, "_tool", lambda: "mutmut 3.8.0")
    monkeypatch.setattr(evidence, "_campaign", capture)
    evidence.gather(repo, found, JUDGED, failing=())
    one = tuple(sorted(["tests/test_core.py::test_one", "tests/test_core.py::test_size", *OUTLINE]))
    two = ("tests/test_other.py::test_other", U_NODE)
    ((tests, selection),) = campaigns
    assert tests == {
        "shop-req-1": evidence._Selection(one, frozenset(OUTLINE)),
        "shop-req-2": evidence._Selection(two, frozenset({U_NODE})),
    }
    assert selection == evidence._Selection(tuple(sorted([*one, *two])), frozenset([*OUTLINE, U_NODE]))


# [utest->earnest-req-127]
def test_a_function_that_one_requirement_tags_selects_the_examples_of_another_only_once():
    function = evidence.test_name(OUTLINE[0])
    owners = {
        "shop-req-1": evidence._Owner((), evidence._Selection(OUTLINE, frozenset(OUTLINE))),
        "shop-req-2": evidence._Owner((), evidence._Selection((function, U_NODE), frozenset({U_NODE}))),
    }
    selection = evidence._union(owners, (), evidence._Effort())
    assert selection == evidence._Selection((function, U_NODE), frozenset({U_NODE}))


def test_mutation_confirmation_requires_exact_outline_suffixes_but_accepts_ordinary_parameter_groups(tmp_path):
    ordinary = "tests/test_core.py::test_one"
    expected = [ordinary, *OUTLINE]

    def confirm(*nodes):
        observed = dict.fromkeys([ordinary + "[1]", ordinary + "[2]", *nodes], 0.1)
        write(tmp_path, "mutants/mutmut-stats.json", json.dumps({"duration_by_test": observed}))
        evidence._check_campaign(tmp_path, "shop-req-1", expected, exact=frozenset(OUTLINE))

    confirm(*OUTLINE)
    for wrong in [
        (OUTLINE[0],),
        (*OUTLINE, U_NODE),
        (*OUTLINE, "tests/test_a.py::test_a[extra]"),
        (OUTLINE[0], "tests/test_a.py::test_a[other]"),
    ]:
        with pytest.raises(evidence.EvidenceError, match=r"test scope.*incomplete"):
            confirm(*wrong)


@pytest.mark.parametrize("observed", [(U_NODE + "[other]",), (U_NODE, U_NODE + "[extra]")], ids=["substitute", "extra"])
def test_mutation_confirmation_requires_the_exact_plain_bdd_node(tmp_path, observed):
    ordinary = "tests/[shop]/test_other.py::test_other"
    expected = [ordinary, U_NODE]

    def confirm(nodes):
        durations = dict.fromkeys([ordinary + "[1]", ordinary + "[2]", *nodes], 0.1)
        write(tmp_path, "mutants/mutmut-stats.json", json.dumps({"duration_by_test": durations}))
        evidence._check_campaign(tmp_path, "shop-req-2", expected, exact=frozenset({U_NODE}))

    confirm((U_NODE,))
    with pytest.raises(evidence.EvidenceError, match=r"test scope.*incomplete"):
        confirm(observed)


@pytest.fixture
def binding_history(bound_cases, monkeypatch):
    repo, found = bound_cases
    proof = proven(*KILLED)
    held = evidence.entries(repo, found, JUDGED, proof, ())
    measured_code = {}
    for number, (path, value) in enumerate([("src/pkg/core.py", 1), ("src/pkg/other.py", 3)], start=1):
        region = {"type": "impl", "path": path, "first": 3, "last": 3, "text": f"    return {value}"}
        measured_code[f"shop-req-{number}"] = {
            "prompt": judge.PROMPT_HASH,
            "model": "stub:unit",
            "schema": judge.SCHEMA_HASH,
            "scope": "main",
            "scenario_ids": [f"shop-scn-{number}"],
            "regions": [region],
        }
    monkeypatch.setattr(evidence, "tool", lambda: "mutmut 3.8.0")

    static = build_index(specs.read(repo), adapters.scan(repo))

    def lint(entries, *, implementation=None, rescan=False):
        recorded = deepcopy(measured_code)
        if implementation is not None:
            recorded["shop-req-1"]["regions"][0]["path"] = implementation
        index = build_index(specs.read(repo), adapters.scan(repo)) if rescan else static
        return evidence.keys(repo, index, entries, recorded={"requirements": recorded}, version=reporter.VERSION)

    return held, lint


# [utest->earnest-req-5]
def test_detection_key_binds_each_example_to_its_own_node_and_executable_sources(bound_cases, binding_history):
    _, found = bound_cases
    held, lint = binding_history
    assert lint(held) == {req: entry["key"] for req, entry in held.items()}
    rows = held["shop-req-1"]["key"]["bdd"]
    assert len(rows) == 2
    for line, node, row in zip((9, 10), OUTLINE, rows, strict=True):
        assert row == {
            "scenario": "shop-scn-1",
            "example": line,
            "feature": "tests/a.feature",
            "node": node,
            "paths": list(BINDING),
            "digest": row["digest"],
        }
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"])
    assert rows[0]["digest"] != rows[1]["digest"]
    assert [row["node"] for row in held["shop-req-2"]["key"]["bdd"]] == [U_NODE]
    prior = {"shop-req-1": {**held["shop-req-1"], "annotation": "keep"}}
    assert evidence.merged(prior, held, found, JUDGED)["shop-req-1"] == prior["shop-req-1"]


@pytest.mark.parametrize("source", BINDING)
def test_file_only_rehash_invalidates_every_requirement_after_an_edit_of_a_binding_or_step(
    bound_cases, binding_history, source
):
    repo, found = bound_cases
    held, lint = binding_history
    traced = dict.fromkeys(held, "traced")
    assert evidence.evidenced(traced, held, lint(held), judged=False) == dict.fromkeys(held, "evidenced")
    path = repo / source
    path.write_text(path.read_text() + "\n# edit\n")
    fresh = evidence._KeyInputs(repo, found, "mutmut 3.8.0").key(requirement(found, "shop-req-1"))
    old = held["shop-req-1"]["key"]
    assert fresh["bdd"] != old["bdd"]
    assert fresh["pool"] != old["pool"]
    assert {**fresh, "bdd": old["bdd"], "pool": old["pool"]} == old
    now = lint(held)
    assert {**now["shop-req-2"], "pool": None} == {**held["shop-req-2"]["key"], "pool": None}
    assert evidence.evidenced(traced, held, now, judged=False) == traced


OTHER_TEST = "tests/test_other.py"
CHANGES = {
    "another requirement's test is edited": (OTHER_TEST, "assert other() == 3", "assert other() > 0"),
    "another requirement's test moves": (OTHER_TEST, "from pkg", "\nfrom pkg"),
    "a linked test is added": (
        OTHER_TEST,
        "\n# [utest",
        "\n# [itest->shop-req-2]\ndef test_new():\n    pass\n# [utest",
    ),
    "a linked test is removed": (OTHER_TEST, "# [utest->shop-req-2]\n", ""),
    "another requirement's step file is edited": ("tests/test_shop_scn_2.py", "== 3", "> 0"),
    "another requirement's feature is edited": ("tests/shop_scn_2.feature", "Feature:", "Feature: New"),
    "another requirement's scenario loses its tag": ("tests/shop_scn_2.feature", "@shop-scn-2", ""),
    "another scenario leaves the spec": ("openspec/specs/pkg/spec.md", "`shop-scn-2`", "`shop-scn-9`"),
}


# [utest->earnest-req-129]
@pytest.mark.parametrize("change", CHANGES)
def test_a_change_to_any_linked_test_takes_the_evidence_of_every_requirement(bound_cases, binding_history, change):
    repo, _ = bound_cases
    held, lint = binding_history
    own = "shop-req-1"
    assert lint(held, rescan=True)[own] == held[own]["key"]
    path, old, new = CHANGES[change]
    text = (repo / path).read_text()
    assert old in text
    (repo / path).write_text(text.replace(old, new, 1))
    levels = evidence.evidenced({own: "traced"}, held, lint(held, rescan=True), judged=False)
    assert levels == {own: "traced"}


# [utest->earnest-req-129]
def test_an_untagged_test_or_a_missing_step_file_keeps_or_drops_the_evidence(bound_cases, binding_history):
    repo, _ = bound_cases
    held, lint = binding_history
    write(repo, "tests/test_free.py", "def test_free():\n    pass\n")
    assert lint(held, rescan=True) == {req: entry["key"] for req, entry in held.items()}
    (repo / "tests/test_shop_scn_2.py").unlink()
    assert lint(held, rescan=True) == {}


# [utest->earnest-req-129]
def test_a_record_without_the_right_linked_tests_is_not_credited(bound_cases, binding_history):
    _, found = bound_cases
    held, lint = binding_history
    owner = "shop-req-1"
    key = held[owner]["key"]
    pool, rows = key["pool"], key["pool"]["files"]
    paths = sorted([*BINDING, "tests/a.feature", "tests/shop_scn_2.feature", "tests/test_shop_scn_2.py"])
    assert [row["path"] for row in rows] == paths
    zero = "sha256:" + "0" * 64
    without = {field: value for field, value in key.items() if field != "pool"}
    forged = [
        without,
        *[
            {**key, "pool": bad}
            for bad in (
                None,
                [],
                {},
                pool["tests"],
                {"tests": pool["tests"]},
                {**pool, "tests": zero},
                {**pool, "tests": None},
                {**pool, "extra": 1},
                {**pool, "files": None},
                {**pool, "files": []},
                {**pool, "files": rows[1:]},
                {**pool, "files": [*rows, rows[0]]},
                {**pool, "files": rows[::-1]},
                {**pool, "files": [{**rows[0], "digest": zero}, *rows[1:]]},
                {**pool, "files": [{**rows[0], "path": 3}, *rows[1:]]},
                {**pool, "files": [{**rows[0], "more": ""}, *rows[1:]]},
                {**pool, "files": [*rows, {"path": "../outside.py", "digest": zero}]},
            )
        ],
    ]
    for bad in forged:
        altered = {**held, owner: {"result": "passed", "key": bad}}
        levels = evidence.evidenced({owner: "traced"}, altered, lint(altered), judged=False)
        assert levels == {owner: "traced"}, bad
    fresh = {owner: held[owner]}
    malformed = {**held[owner], "key": {**key, "pool": []}}
    assert evidence.merged({owner: {**malformed, "note": 1}}, fresh, found, JUDGED)[owner] == held[owner]
    assert evidence.merged({owner: {**fresh[owner], "note": 1}}, fresh, found, JUDGED)[owner]["note"] == 1


def test_lint_rejects_legacy_incomplete_and_incompatible_binding_history(binding_history):
    held, lint = binding_history
    owner = "shop-req-1"
    key = held[owner]["key"]
    legacy = {field: value for field, value in key.items() if field != "bdd"}
    first, last = key["bdd"]
    invalid = [
        None,
        {},
        [],
        [first],
        [first, first],
        [last, first],
        *[
            [{**first, **change}, last]
            for change in (
                {"scenario": "shop-scn-2"},
                {"example": 9.0},
                {"example": 8},
                {"feature": "tests/shop_scn_2.feature"},
                {"node": last["node"]},
                {"node": "tests/test_a.py"},
                {"extra": True},
                {"digest": "broken"},
                {"paths": [BINDING[0]]},
                {"paths": list(reversed(BINDING))},
                {"paths": [*BINDING, BINDING[1]]},
            )
        ],
    ]
    for bad in [legacy, *[{**key, "bdd": rows} for rows in invalid]]:
        altered = {**held, owner: {"result": "passed", "key": bad}}
        assert lint(altered) == {"shop-req-2": held["shop-req-2"]["key"]}, bad


@pytest.mark.parametrize("source", ["implementation", "step", "binding"])
def test_lint_never_opens_saved_paths_outside_the_current_python_inputs(
    bound_cases, binding_history, monkeypatch, source
):
    repo, _ = bound_cases
    held, lint = binding_history
    write(repo.parent, "outside.py", "# outside\n")
    write(repo, "build/ignored.py", "# ignored\n")
    (repo / "nested/openspec").mkdir(parents=True)
    write(repo, "nested/helper.py", "# belongs to another project\n")
    write(repo, "tests/.scratch/helper.py", "# hidden\n")
    write(repo, "tests/data/benign.py", "# private to this control\n")
    write(repo, "tests/notes.txt", "notes\n")
    (repo / "tests/alias.py").symlink_to(repo / "tests/data/benign.py")
    (repo / "alias").symlink_to(repo / "tests/data", target_is_directory=True)
    unsafe = [
        str(repo.parent / "outside.py"),
        "../outside.py",
        "build/ignored.py",
        "nested/helper.py",
        "tests/.scratch/helper.py",
        "tests/notes.txt",
        "tests/alias.py",
        "alias/benign.py",
    ]
    forbidden = {(repo / path).resolve() for path in unsafe}
    original = Path.open

    def guard(path, *args, **kwargs):
        assert path.resolve() not in forbidden, path
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    assert lint(held) == {req: entry["key"] for req, entry in held.items()}
    for path in unsafe:
        altered = deepcopy(held)
        row = altered["shop-req-1"]["key"]["bdd"][0]
        if source == "step":
            row["paths"] = sorted([path, BINDING[1]])
        elif source == "binding":
            row["node"] = path + "::test_a[left]"
            row["paths"] = [path]
        keys = lint(altered, implementation=path if source == "implementation" else None)
        # A step file that any entry names must be readable, since each result can rest on it.
        others = {"shop-req-2": held["shop-req-2"]["key"]} if source == "implementation" else {}
        assert keys == others, path
        assert evidence.evidenced(dict.fromkeys(held, "traced"), altered, keys, judged=False) == {
            "shop-req-1": "traced",
            "shop-req-2": "evidenced" if others else "traced",
        }
