"""Shared fixtures: fixture projects copied into tmp_path, and the steps that several features use."""

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when

from tests.sarif import located, rows, run_earnest, sarif_run, write


collect_ignore = ["fixtures"]  # fixture projects are data, and their tests are not this package's

FIXTURES = Path(__file__).parent / "fixtures"


def verdicts_file(name, file="judge-verdicts.json"):
    """Return the path of a fixture's canned-verdicts file."""
    return FIXTURES / name / file


@given(parsers.parse('the judge is the stub model with the canned verdicts of "{name}"'))
def stub_judge(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file(name)}")


# The paths a fixture keeps beside its project: the overlays laid over a copy, and the canned verdicts.
_BESIDE = (
    "override",
    "override-change",
    "evidence",
    "judge-verdicts.json",
    "evidence-verdicts.json",
)
_BYTECODE = ("__pycache__", "*.pyc")


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Callable[[str], Path]:
    """Return a builder that copies tests/fixtures/<name>, less its overlays and canned verdicts, into tmp_path."""

    def build(name: str) -> Path:
        ignore = shutil.ignore_patterns(*_BESIDE, *_BYTECODE)
        return Path(shutil.copytree(FIXTURES / name, tmp_path / name, ignore=ignore))

    return build


@pytest.fixture
def files_repo(tmp_path: Path) -> Callable[[dict[str, str]], Path]:
    """Return a builder that writes the given files into tmp_path / "repo"."""

    def build(files: dict[str, str]) -> Path:
        repo = tmp_path / "repo"
        for path, text in files.items():
            write(repo, path, text)
        return repo

    return build


def lay_over(repo: Path, name: str, overlay: str) -> Path:
    """Copy a fixture's overlay over repo's files, and return repo."""
    shutil.copytree(FIXTURES / name / overlay, repo, ignore=shutil.ignore_patterns(*_BYTECODE), dirs_exist_ok=True)
    return repo


# An ID tag such as `@earnest-scn-3~1` names a scenario in its spec; it is no pytest marker.
_ID_TAG = re.compile(r"[a-z][a-z0-9-]*-(?:req|scn)-\d+~\d+")


def pytest_bdd_apply_tag(tag, function):
    """Take the ID tags as names only, so that pytest-bdd makes no unknown marker for them; the other tags are its own."""
    return True if _ID_TAG.fullmatch(tag) else None


# What each column of a findings table reads from a SARIF result.
_COLUMNS = {
    "rule": lambda result: result["ruleId"],
    "file": lambda result: located(result)[0],
    "line": lambda result: located(result)[1],
    "level": lambda result: result["level"],
}


def location_cell(location):
    """Return a SARIF physical location as a `location` cell reads it: `<file>:<line>`."""
    return f"{location['artifactLocation']['uri']}:{location['region']['startLine']}"


def _cell(column, text):
    """Return a table cell as the column reads it: a line as a number."""
    return int(text) if column == "line" else text


@when("the coding agent runs earnest check", target_fixture="run")
def agent_runs_check(repo):
    return run_earnest(repo, "check")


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
