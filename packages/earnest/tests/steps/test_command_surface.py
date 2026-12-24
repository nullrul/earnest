import errno
import io
import os
import signal
from contextlib import chdir, redirect_stderr, redirect_stdout

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import cli
from tests.spec_text import block, spec


scenarios("command_surface.feature")

_UNTESTED = spec(block("A", "shop-req-1", "shop-scn-1"))  # no code and no test, so lint exits 1


@pytest.fixture
def repo(files_repo):
    return files_repo({"openspec/specs/a/spec.md": _UNTESTED})


class _Stream(io.StringIO):
    """A stdout or stderr over a file of its own, which a command can point elsewhere. Writes fail with any error."""

    def __init__(self, path, error=None):
        super().__init__()
        self.error = error
        self.file = os.open(path, os.O_WRONLY | os.O_CREAT)

    def write(self, text):
        if self.error:
            raise self.error
        return super().write(text)

    def fileno(self):
        return self.file


def _lint(repo, out, err):
    with chdir(repo), redirect_stdout(out), redirect_stderr(err):
        return cli.main(["lint"])


def _refused(repo, args):
    """Run earnest with args, which argparse ends by itself, and return the exit code, stdout and stderr."""
    out, err = io.StringIO(), io.StringIO()
    with chdir(repo), redirect_stdout(out), redirect_stderr(err), pytest.raises(SystemExit) as stopped:
        cli.main(args)
    return stopped.value.code, out.getvalue(), err.getvalue()


@given("the coding agent has a project with the signal handlers of a fresh process", target_fixture="numbers")
def fresh_handlers():
    numbers = [signal.SIGTERM, signal.SIGHUP]
    before = [signal.signal(number, signal.SIG_DFL) for number in numbers]
    yield numbers
    for number, handler in zip(numbers, before, strict=True):
        signal.signal(number, handler)


@when("earnest lint receives SIGTERM in one run and SIGHUP in another", target_fixture="runs")
def interrupted_runs(repo, numbers, monkeypatch):
    read = cli.specs.read
    runs = []
    for number in numbers:

        def receive(*args, number=number):
            # without this look, a missing handler would end the test run itself
            if signal.getsignal(number) is not signal.default_int_handler:
                pytest.fail(f"signal {number} would end the process without unwinding")
            signal.raise_signal(number)
            return read(*args)

        monkeypatch.setattr(cli.specs, "read", receive)
        out, err = io.StringIO(), io.StringIO()
        runs.append((_lint(repo, out, err), out.getvalue(), err.getvalue()))
    return runs


@then("each run exits 2, says that it was interrupted and writes no log")
def each_interrupted(runs):
    assert runs == [(2, "", "earnest: interrupted\n")] * 2


@then("the signal handlers are as they were before the run")
def handlers_restored(numbers):
    assert [signal.getsignal(number) for number in numbers] == [signal.SIG_DFL, signal.SIG_DFL]


@given("the CI pipeline has a project whose lint would exit 1")
def failing_project(repo):
    assert _lint(repo, io.StringIO(), io.StringIO()) == 1


def _unwritable(repo, tmp_path, error):
    """Run lint with a stdout that fails with error, and return the exit code and stderr."""
    out, err = _Stream(tmp_path / "stdout", error), _Stream(tmp_path / "stderr")
    try:
        return _lint(repo, out, err), err.getvalue()
    finally:
        os.close(out.file)
        os.close(err.file)


@when("it runs earnest lint and the disk under its output is full", target_fixture="run")
def full_disk(repo, tmp_path):
    return _unwritable(repo, tmp_path, OSError(errno.ENOSPC, "No space left on device"))


@then("lint exits 2 and stderr names the reason")
def reason_given(run):
    assert run == (2, "earnest: cannot write the result: [Errno 28] No space left on device\n")


@when("it runs earnest lint and the reader of the log has gone away", target_fixture="run")
def reader_gone(repo, tmp_path):
    return _unwritable(repo, tmp_path, BrokenPipeError(errno.EPIPE, "Broken pipe"))


@then("lint exits 2 without a message")
def silent(run):
    assert run == (2, "")


@given("the repo maintainer has a terminal")
def terminal(monkeypatch):
    monkeypatch.setenv("COLUMNS", "1000")  # wide enough that no help text is wrapped


@when("they ask earnest, earnest lint and earnest check for help", target_fixture="helps")
def ask_for_help(repo):
    return [_refused(repo, [*args, "--help"]) for args in ([], ["lint"], ["check"])]


@then("the help names each command and each option and says what it does")
def help_says(helps):
    top, lint, check = (" ".join(out.split()) for _, out, _ in helps)
    assert "lint check the files of the project in this folder, with no model;" in top
    assert "check lint, measure the code each tagged test runs, ask the model named by EARNEST_JUDGE" in top
    change = "--change NAME apply one open change to the main specs"
    assert change in lint
    assert change in check
    assert "--all-mutants try every mutant of the measured Python code" in check


@then("each exits with code 0")
def all_succeed(helps):
    assert [(code, err) for code, _, err in helps] == [(0, "")] * 3


@given("the coding agent has a project with specs")
def has_specs(repo, monkeypatch):
    monkeypatch.setenv("COLUMNS", "1000")  # wide enough that the usage line is not wrapped
    assert (repo / "openspec/specs/a/spec.md").is_file()


@when("it runs earnest without a command", target_fixture="run")
def bare(repo):
    return _refused(repo, [])


@then("stderr gives the usage and says that a command is required")
def usage(run):
    assert run[2].startswith("usage: earnest [-h] {lint,check} ...\n")
    assert run[2].endswith("earnest: error: the following arguments are required: command\n")


@then("it exits 2 and writes nothing on stdout")
def refused_without_output(run):
    assert run[:2] == (2, "")
