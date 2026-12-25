import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from types import CodeType, FunctionType

import pytest
from pytest_bdd import given, parsers, then, when

from earnest import evidence, specs
from earnest.adapters import typescript
from tests.sarif import located, rows, run_earnest, sarif_run, write_all


collect_ignore = ["fixtures"]

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def no_signal_beyond_a_child() -> Iterator[None]:
    """Refuse a signal to anything but one process or group above 1, whatever a mutant or a mock makes of the number.

    A mock's `pid` converts to 1, the group of init, so a signal there can restart the machine. A test can undo its own
    `monkeypatch`, not this patch.
    """

    def guard(send: Callable[[int, int], None]) -> Callable[[int, int], None]:
        def guarded(pid: int, sig: int) -> None:
            if type(pid) is not int or pid <= 1:
                msg = f"a test must not signal {pid!r}"
                raise AssertionError(msg)
            send(pid, sig)

        return guarded

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "kill", guard(os.kill))
        patch.setattr(os, "killpg", guard(os.killpg))
        yield


@pytest.fixture(scope="session", autouse=True)
def no_mutmut_statistics_in_a_child() -> Iterator[None]:
    """In mutmut's statistics mode a changed function reads mutmut's settings, so a child without them fails.

    mutmut runs several pytest sessions in one process.
    """
    with pytest.MonkeyPatch.context() as patch:
        if os.environ.get("MUTANT_UNDER_TEST") == "stats":
            prefixes = (*evidence._OUTER_TEST_RUN_PREFIXES, "MUTANT_UNDER_TEST")
            patch.setattr(evidence, "_OUTER_TEST_RUN_PREFIXES", prefixes)
        yield


_MAX_TURNS_PER_CALL = 100_000
_TURN_TOOL = 4  # `sys.monitoring` reserves other numbers for debuggers, coverage, profilers and optimizers
_turns_by_code_id: Counter[int] = Counter()  # a code object's own hash reads all of it


def _count_turn(code: CodeType, at: int, to: int) -> object:
    if to > at:
        return sys.monitoring.DISABLE
    _turns_by_code_id[id(code)] += 1
    if _turns_by_code_id[id(code)] > _MAX_TURNS_PER_CALL:
        pytest.fail(f"a loop in `{code.co_name}` does not end: it took more than {_MAX_TURNS_PER_CALL} turns")
    return None


@pytest.fixture(scope="session", autouse=True)
def no_endless_loop_in_a_reader() -> Iterator[None]:
    monitoring, events = sys.monitoring, sys.monitoring.events
    calls = {events.JUMP: _count_turn, events.PY_START: lambda code, _: _turns_by_code_id.pop(id(code), None)}
    monitoring.use_tool_id(_TURN_TOOL, "earnest-tests")
    for event, call in calls.items():
        monitoring.register_callback(_TURN_TOOL, event, call)
    for owner in (typescript, typescript._Lexer, specs):
        for function in vars(owner).values():
            if isinstance(function, FunctionType):
                monitoring.set_local_events(_TURN_TOOL, function.__code__, events.JUMP | events.PY_START)
    yield
    for event in calls:
        monitoring.register_callback(_TURN_TOOL, event, None)
    monitoring.free_tool_id(_TURN_TOOL)


def verdicts_file(name, file="judge-verdicts.json"):
    return FIXTURES / name / file


@given(parsers.parse('the judge is the stub model with the canned verdicts of "{name}"'))
def stub_judge(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file(name)}")


_BESIDE = (
    "override",
    "evidence",
    "judge-verdicts.json",
    "evidence-verdicts.json",
)
_BYTECODE = ("__pycache__", "*.pyc")


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Callable[[str], Path]:
    def build(name: str) -> Path:
        ignore = shutil.ignore_patterns(*_BESIDE, *_BYTECODE)
        return Path(shutil.copytree(FIXTURES / name, tmp_path / name, ignore=ignore))

    return build


@pytest.fixture
def files_repo(tmp_path: Path) -> Callable[[dict[str, str]], Path]:
    def build(files: dict[str, str]) -> Path:
        return write_all(tmp_path / "repo", files)

    return build


def lay_over(repo: Path, name: str, overlay: str) -> Path:
    shutil.copytree(FIXTURES / name / overlay, repo, ignore=shutil.ignore_patterns(*_BYTECODE), dirs_exist_ok=True)
    return repo


_GIT_FIXED = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "earnest-tests",
    "GIT_AUTHOR_EMAIL": "tests@earnest.invalid",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+00:00",
    "GIT_COMMITTER_NAME": "earnest-tests",
    "GIT_COMMITTER_EMAIL": "tests@earnest.invalid",
    "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+00:00",
}


def git(repo: Path, *args: str) -> str:
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")} | _GIT_FIXED
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True).stdout


def commit_all(repo: Path) -> Path:
    git(repo, "init")
    git(repo, "add", "--all")
    git(repo, "commit", "--message", "fixture")
    return repo


_ID_TAG = re.compile(r"[a-z][a-z0-9-]*-(?:req|scn)-\d+")


def pytest_bdd_apply_tag(tag, function):
    """pytest-bdd makes a marker of each tag, and an unknown one warns. `None` leaves a tag to pytest-bdd."""
    return True if _ID_TAG.fullmatch(tag) else None


_COLUMNS = {
    "rule": lambda result: result["ruleId"],
    "file": lambda result: located(result)[0],
    "line": lambda result: located(result)[1],
    "level": lambda result: result["level"],
}


def location_cell(location):
    return f"{location['artifactLocation']['uri']}:{location['region']['startLine']}"


def _cell(column, text):
    return int(text) if column == "line" else text


@given(parsers.parse('the repo maintainer\'s "{name}" repository, with overrides'), target_fixture="repo")
def overridden_repository(fixture_repo, name):
    return lay_over(fixture_repo(name), name, "override")


@given("no EARNEST_JUDGE is set")
def no_judge_is_set(monkeypatch):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)


@when("the coding agent runs earnest check", target_fixture="run")
@when("the CI pipeline runs earnest check", target_fixture="run")
def agent_runs_check(repo):
    return run_earnest(repo, "check")


@when("the coding agent runs earnest lint", target_fixture="run")
@when("the CI pipeline runs earnest lint", target_fixture="run")
def agent_runs_lint(repo):
    return run_earnest(repo, "lint")


@when("the agent runs earnest check on the project without checks", target_fixture="run")
@when("the agent runs earnest check on the weak tests", target_fixture="run")
@when("the agent runs earnest check in the top folder", target_fixture="run")
@when("the agent runs earnest check on the project with hooks", target_fixture="run")
def agent_runs_check_offline(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@then("the check writes no SARIF log")
def writes_no_log(run):
    assert run.stdout == ""


@then("the requirement is evidenced and the check exits 0")
@then("the requirement with the fixture is evidenced and the check exits 0")
@then("the requirement with hooks is evidenced and the check exits 0")
def requirement_evidenced(run):
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}


@then("each check names earnest.toml and the setting, runs no test and exits 2")
@then("each check names the file and the fault, runs no test and exits 2")
def settings_refused(runs, tmp_path):
    for run, fault in runs:
        assert run.returncode == 2, run.stderr
        assert "earnest.toml" in run.stderr
        assert fault in run.stderr
    assert not (tmp_path / "ran").exists()


@then("the SARIF log holds exactly these findings:")
def exact_findings(run, datatable):
    table = rows(datatable)
    columns = list(table[0])
    expected = [tuple(_cell(c, row[c]) for c in columns) for row in table]
    actual = [tuple(_COLUMNS[c](result) for c in columns) for result in sarif_run(run.stdout)["results"]]
    assert sorted(actual, key=repr) == sorted(expected, key=repr)


@then("both runs write the same SARIF log")
def same_log(runs):
    first, second = runs
    assert json.loads(first.stdout)["version"] == "2.1.0"
    assert first.stdout == second.stdout


@then(parsers.parse("the check exits with code {code:d}"))
def exits_with_code(run, code):
    assert run.returncode == code, run.stderr


@then("the SARIF log gives each requirement one trace level:")
def trace_levels(run, datatable):
    expected = {row["requirement"]: row["level"] for row in rows(datatable)}
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == expected


@then(parsers.parse('the summary leads with "{text}"'))
def summary_leads(run, text):
    assert run.stderr.splitlines()[0] == text


@then(parsers.parse("the summary gives the {name} percentage as {percent:d}"))
def summary_gives_percentage(run, name, percent):
    shares = dict(re.findall(r"(\w+) (\d+)%", run.stderr.splitlines()[0]))
    assert shares[name] == str(percent)
