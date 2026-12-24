"""Tests for the command surface: how a run that cannot finish ends, the help, lint's saved credit and the plan."""

import errno
import io
import os
import signal
import stat
import sys
from pathlib import Path

import pytest

from earnest import cli, evidence
from tests.equivalent_support import LINE, MARK_LINE, REQ, confirmed
from tests.open_changes_support import MAIN, delta, item, main, offline, section, tasks
from tests.sarif import located, record, results, run_earnest, sarif_run, write
from tests.spec_text import HEAD, SPEC, block, requirement, spec


A_SPEC = {"openspec/specs/a/spec.md": spec(block("A", "shop-req-1", "shop-scn-1"))}
SIGNALS = ["SIGTERM", "SIGHUP"]
UNFENCED = "openspec/specs/b/spec.md"  # a second spec whose code fence never closes, which makes the index invalid


@pytest.fixture
def project(files_repo, monkeypatch):
    """One requirement with neither code nor a test, so that a finished lint exits 1."""
    root = files_repo(A_SPEC)
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def default_handlers():
    """Start from the handlers a fresh Python process has, and put the test runner's own back."""
    numbers = [getattr(signal, name) for name in SIGNALS]
    before = [signal.signal(number, signal.SIG_DFL) for number in numbers]
    yield numbers
    for number, handler in zip(numbers, before, strict=True):
        signal.signal(number, handler)


class Stream:
    """A stdout or stderr over a file of its own, whose writes or flushes fail on request."""

    def __init__(self, path, *, write_error=None, flushes=None):
        """Open the file at path, and set how the writes and flushes fail."""
        self.file = os.open(path, os.O_WRONLY | os.O_CREAT)
        self.write_error = write_error
        self.flushes = flushes  # how many flushes work before the reader goes away
        self.text = ""

    def write(self, text):
        if self.write_error:
            raise self.write_error
        self.text += text

    def flush(self):
        if self.flushes is None:
            return
        if not self.flushes:
            raise BrokenPipeError(errno.EPIPE, "Broken pipe")
        self.flushes -= 1

    def fileno(self):
        return self.file

    def quiet(self):
        """Say whether the file descriptor now leads to the null device, so that the shutdown flush cannot fail."""
        found = os.fstat(self.file)
        return stat.S_ISCHR(found.st_mode) and found.st_rdev == Path(os.devnull).stat().st_rdev


@pytest.fixture
def streams(tmp_path, monkeypatch):
    """Replace stdout and stderr with streams that fail as the test asks."""
    made = []

    def replace(stdout=None, stderr=None):
        out = Stream(tmp_path / "stdout", **(stdout or {}))
        err = Stream(tmp_path / "stderr", **(stderr or {}))
        made.extend((out, err))
        monkeypatch.setattr(sys, "stdout", out)
        monkeypatch.setattr(sys, "stderr", err)
        return out, err

    yield replace
    for stream in made:
        os.close(stream.file)


def during_the_run(monkeypatch, action):
    """Call action inside a run, when it reads the specs."""
    read = cli.specs.read

    def interrupted(*args):
        action()
        return read(*args)

    monkeypatch.setattr(cli.specs, "read", interrupted)


# [utest->earnest-req-157]
@pytest.mark.parametrize("closed", ["stdout", "stderr"])
def test_a_closed_stream_ends_the_command_with_exit_2_and_no_output(closed, project, monkeypatch):
    other = io.StringIO()
    monkeypatch.setattr(sys, "stdout", other)
    monkeypatch.setattr(sys, "stderr", other)
    monkeypatch.setattr(sys, closed, None)
    assert cli.main(["lint"]) == 2
    assert other.getvalue() == ""


# [utest->earnest-req-157]
@pytest.mark.parametrize("name", SIGNALS)
def test_a_termination_signal_unwinds_the_run_and_exits_2(name, project, default_handlers, monkeypatch, capsys):
    number = getattr(signal, name)

    def terminate():
        # without this look, a missing handler would end the test run itself
        if signal.getsignal(number) is not signal.default_int_handler:
            pytest.fail(f"{name} would end the process without unwinding")
        signal.raise_signal(number)

    during_the_run(monkeypatch, terminate)
    assert cli.main(["lint"]) == 2
    assert capsys.readouterr() == ("", "earnest: interrupted\n")
    assert [signal.getsignal(each) for each in default_handlers] == [signal.SIG_DFL, signal.SIG_DFL]


# [utest->earnest-req-157]
def test_ctrl_c_unwinds_the_run_and_exits_2(project, monkeypatch, capsys):
    def ctrl_c():
        raise KeyboardInterrupt  # what Python raises for Ctrl-C

    during_the_run(monkeypatch, ctrl_c)
    assert cli.main(["lint"]) == 2
    assert capsys.readouterr() == ("", "earnest: interrupted\n")


# [utest->earnest-req-157]
def test_an_ignored_signal_stays_ignored_during_the_run(project, default_handlers, monkeypatch, capsys):
    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # as nohup does
    seen = []

    def hang_up():
        seen.append(signal.getsignal(signal.SIGHUP))
        if seen[-1] is signal.SIG_IGN:
            signal.raise_signal(signal.SIGHUP)

    during_the_run(monkeypatch, hang_up)
    assert cli.main(["lint"]) == 1
    assert seen == [signal.SIG_IGN]
    assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    assert "interrupted" not in capsys.readouterr().err


# [utest->earnest-req-157]
def test_a_reader_that_goes_away_gets_exit_2_without_a_message(project, streams):
    out, err = streams(stdout={"write_error": BrokenPipeError(errno.EPIPE, "Broken pipe")})
    assert cli.main(["lint"]) == 2
    assert err.text == ""
    assert out.quiet()
    assert err.quiet()


# [utest->earnest-req-157]
def test_a_result_that_cannot_be_written_exits_2_with_the_reason(project, streams):
    _, err = streams(stdout={"write_error": OSError(errno.ENOSPC, "No space left on device")})
    assert cli.main(["lint"]) == 2
    assert err.text == "earnest: cannot write the result: [Errno 28] No space left on device\n"


# [utest->earnest-req-157]
def test_a_dead_stderr_keeps_exit_2_and_goes_quiet(project, streams):
    broken = OSError(errno.EIO, "Input/output error")
    out, err = streams(stdout={"write_error": broken}, stderr={"write_error": broken})
    assert cli.main(["lint"]) == 2
    assert out.quiet()
    assert err.quiet()


# [utest->earnest-req-157]
def test_a_reader_that_goes_away_after_the_result_keeps_the_exit_code(project, streams):
    out, err = streams(stdout={"flushes": 1})
    assert cli.main(["lint"]) == 1
    assert sarif_run(out.text)["properties"]["traceLevels"] == {"shop-req-1": "untraced"}
    assert out.quiet()
    assert err.quiet()


def help_lines(monkeypatch, capsys, *args):
    """Return the help that args give, one line for each entry, with its columns closed up."""
    monkeypatch.setenv("COLUMNS", "1000")  # wide enough that no help text is wrapped
    with pytest.raises(SystemExit) as stopped:
        cli.main([*args, "--help"])
    assert stopped.value.code == 0
    out, err = capsys.readouterr()
    assert err == ""
    return [" ".join(line.split()) for line in out.splitlines()]


CHANGE_HELP = "--change NAME apply one open change to the main specs"


# [utest->earnest-req-158]
def test_help_says_what_earnest_and_each_command_do(monkeypatch, capsys):
    lines = help_lines(monkeypatch, capsys)
    assert "usage: earnest [-h] {lint,check} ..." in lines
    assert "Requirements traceability for LLM-written code." in lines
    assert (
        "lint check the files of the project in this folder, with no model; SARIF 2.1.0 on stdout, a summary on stderr"
    ) in lines
    assert (
        "check lint, measure the code each tagged test runs, ask the model named by EARNEST_JUDGE, and change that"
        " code: pytest and mutmut run Python tests, and the project's own Jest 30 runs TypeScript tests; also report"
        " the code that no test runs, and warn where it lost its last test since the main assessment"
    ) in lines


# [utest->earnest-req-158]
def test_help_of_lint_says_what_its_option_does(monkeypatch, capsys):
    lines = help_lines(monkeypatch, capsys, "lint")
    assert "usage: earnest lint [-h] [--change NAME]" in lines
    assert CHANGE_HELP in lines


# [utest->earnest-req-158]
def test_help_of_check_says_what_each_option_does(monkeypatch, capsys):
    lines = help_lines(monkeypatch, capsys, "check")
    assert "usage: earnest check [-h] [--change NAME] [--all-mutants]" in lines
    assert CHANGE_HELP in lines
    assert (
        "--all-mutants try every mutant of the measured Python code, also one that only requirements with 20"
        " survivors measure; the exit code follows the same rules"
    ) in lines


# [utest->earnest-req-158]
def test_a_bare_earnest_prints_its_usage_and_runs_nothing(project, monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "1000")
    with pytest.raises(SystemExit) as stopped:
        cli.main([])
    assert stopped.value.code == 2
    assert capsys.readouterr() == (
        "",
        "usage: earnest [-h] {lint,check} ...\nearnest: error: the following arguments are required: command\n",
    )


@pytest.fixture
def evidenced(tmp_path):
    """A project after one completed check with a confirmed equivalence mark."""
    root = tmp_path / "project"
    confirmed(root)
    return root


def levels(found):
    return sarif_run(found.stdout)["properties"]["traceLevels"]


# [utest->earnest-req-62]
def test_lint_shows_the_confirmed_mark_behind_a_saved_result(evidenced):
    found = run_earnest(evidenced, "lint")
    assert found.returncode == 0
    assert levels(found) == {REQ: "evidenced"}
    (note,) = results(found)
    assert (note["ruleId"], note["level"], located(note)) == ("earnest/equivalent", "note", (SPEC, MARK_LINE))
    assert f":{LINE}" in note["message"]["text"]


# [utest->earnest-req-5]
def test_lint_credits_no_saved_result_while_the_specs_are_invalid(evidenced):
    write(evidenced, UNFENCED, HEAD + "```\n" + requirement("shop-req-2", "shop-scn-2"))
    found = run_earnest(evidenced, "lint")
    assert found.returncode == 1
    assert levels(found)[REQ] == "traced"
    assert "earnest/equivalent" not in [each["ruleId"] for each in results(found)]


# [utest->earnest-req-42]
def test_lint_of_a_change_credits_nothing_that_only_main_saved(evidenced):
    added = requirement("shop-req-2", "shop-scn-2")
    write(evidenced, "openspec/changes/first/specs/b/spec.md", f"## ADDED Requirements\n\n{added}")
    assert levels(run_earnest(evidenced, "lint"))[REQ] == "evidenced"
    assert levels(run_earnest(evidenced, "lint", "--change", "first"))[REQ] == "traced"


# [utest->earnest-req-34]
def test_lint_of_a_change_reads_what_the_check_of_that_change_saved(files_repo, monkeypatch):
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1, 2)
    write(root, delta("add"), section("ADDED", item(2)))
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    both = {"shop-req-1": "evidenced", "shop-req-2": "evidenced"}
    done = run_earnest(root, "check", "--change", "add")
    assert (done.returncode, levels(done)) == (0, both)
    saved = record(root)
    assert saved["evidence"] == {}
    assert sorted(saved["changeScopes"]["change:add"]["evidence"]) == sorted(both)
    assert levels(run_earnest(root, "lint", "--change", "add")) == both


@pytest.fixture
def pending(files_repo, monkeypatch):
    """A change whose addition still lacks its unit test, beside a function that no test runs."""
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1, matches={1: "Count 1 works", 2: "Count 2 works"})
    write(root, "src/pkg/value.py", "def value():\n    return 1\n\n\ndef unused():\n    return 2\n")
    write(root, delta("add"), section("ADDED", item(2)))
    write(root, tasks("add"), "- [ ] Add the second count.\n")
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return root


# [utest->earnest-req-42]
def test_a_pending_link_stops_the_check_and_says_so_after_the_whole_summary(pending):
    found = run_earnest(pending, "check", "--change", "add")
    assert found.returncode == 1
    lines = found.stderr.splitlines()
    assert lines[0] == "traced 50%, judged 0%, evidenced 0%; requirements: 2"
    assert lines[-3:] == [
        (
            "coverage comparison: unavailable: mandatory evidence is unmet, so a line can lack a test only until that"
            " is fixed"
        ),
        "findings: 2, errors: 0, pending: 1",
        "earnest: pending required test links prevent judgement",
    ]


# [utest->earnest-req-38]
def test_a_selected_check_lists_only_the_tagged_and_matched_tests(pending):
    found = run_earnest(pending, "check", "--change", "add")
    listed = {each["id"]: each["tests"] for each in sarif_run(found.stdout)["properties"]["requirements"]}
    matched = {"kind": "bdd", "line": 3}
    assert listed == {
        "shop-req-1": [
            {"kind": "utest", "path": "tests/test_1.py", "line": 3},
            {**matched, "scenarioId": "shop-scn-1", "path": "tests/shop_scn_1.feature"},
        ],
        "shop-req-2": [{**matched, "scenarioId": "shop-scn-2", "path": "tests/shop_scn_2.feature"}],
    }


# [utest->earnest-req-38]
def test_a_default_run_reports_main_without_a_scope_or_a_list(project, capsys):
    assert cli.main(["lint"]) == 1
    assert set(sarif_run(capsys.readouterr().out)["properties"]) == {"traceLevels", "percentages"}


# [utest->earnest-req-14]
def test_a_check_of_an_empty_scope_exits_2_and_says_why_last(files_repo, monkeypatch):
    root = files_repo({"openspec/changes/first/proposal.md": "# Proposal\n", "stub.json": "{}"})
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    found = run_earnest(root, "check")
    assert found.returncode == 2
    assert found.stderr == (
        "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n"
        "earnest: no requirements to check in this scope\n"
    )


def planned(owner, kind, *, path="", line=0, node="", scenario="", example=0):
    return cli.CasePlan(owner=owner, kind=kind, path=path, line=line, node=node, scenario=scenario, example=example)


# [utest->earnest-req-44]
def test_a_plan_identifies_every_obligation_in_one_order(files_repo):
    root = files_repo({MAIN: main(item(1), item(2), item(3))})
    offline(root, 1, 3, matches={1: "Count 1 works", 3: "Count 3 works"})
    # the tag of the first requirement sits on line 10, below the other's on line 3
    write(root, "tests/test_1.py", "\n" * 7 + "\n\n# [utest->shop-req-1]\ndef test_count_1():\n    assert True\n")
    unit = "tests/test_1.py::test_count_1"
    other = "tests/test_3.py::test_count_3"
    assert cli.plan_check(root)["cases"] == [
        planned("shop-req-2", "bdd", scenario="shop-scn-2"),
        planned("shop-req-2", "utest"),
        planned("shop-req-1", "utest", path="tests/test_1.py", line=10, node=unit),
        planned("shop-req-3", "utest", path="tests/test_3.py", line=3, node=other),
        planned("shop-req-1", "bdd", path="tests/shop_scn_1.feature", line=3, scenario="shop-scn-1", example=4),
        planned("shop-req-3", "bdd", path="tests/shop_scn_3.feature", line=3, scenario="shop-scn-3", example=4),
    ]


# [utest->earnest-req-44]
def test_a_plan_binds_the_inputs_of_the_selected_change(files_repo):
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1)
    # a `build` folder counts as an input only where the selection names it
    write(root, delta("add", "build"), section("ADDED", item(2)))
    selected = evidence.input_version(root, "change:add")
    assert selected != evidence.input_version(root, "main")
    plan = cli.plan_check(root, "add")
    assert (plan["scope"], plan["version"]) == ("change:add", selected)
    assert plan["requirements"] == ["shop-req-1", "shop-req-2"]


# [utest->earnest-req-44]
def test_invalid_specs_plan_no_case(files_repo):
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1)
    assert cli.plan_check(root)["cases"]
    write(root, UNFENCED, HEAD + "```\n" + requirement("shop-req-2", "shop-scn-2"))
    assert cli.plan_check(root)["cases"] == []


# [utest->earnest-req-46]
def test_a_bdd_example_on_the_first_line_is_bound():
    case = planned("shop-req-1", "bdd", scenario="shop-scn-1", example=1)
    assert cli.matches_case_node(case, "tests/test_count.py::test_count")
