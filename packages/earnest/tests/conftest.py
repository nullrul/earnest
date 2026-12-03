"""Shared fixtures: every test's Git shut off from the user's, and fixture repositories committed in tmp_path."""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when

from tests.sarif import located, rows, run_earnest, sarif_run, write


collect_ignore = ["fixtures"]  # fixture repositories are data, and their tests are not this package's

FIXTURES = Path(__file__).parent / "fixtures"


def verdicts_file(name, file="judge-verdicts.json"):
    """Return the path of a fixture's canned-verdicts file."""
    return FIXTURES / name / file


@given(parsers.parse('the judge is the stub model with the canned verdicts of "{name}"'))
def stub_judge(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file(name)}")


# Pinned names and dates give a fixture commit the same sha on every run, and M4's overrides name that sha.
_IDENTITY = {
    "GIT_AUTHOR_NAME": "Earnest Fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.com",
    "GIT_AUTHOR_DATE": "2026-09-26T12:00:00+00:00",
    "GIT_COMMITTER_NAME": "Earnest Fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.com",
    "GIT_COMMITTER_DATE": "2026-09-26T12:00:00+00:00",
}


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shut every Git a test runs, earnest's own included, off from the user's configuration and GIT_ variables."""
    # a Git hook that runs the tests sets GIT_DIR and GIT_INDEX_FILE; GIT_EXEC_PATH only says where Git's helpers live
    for name in list(os.environ):
        if name.startswith("GIT_") and name != "GIT_EXEC_PATH":
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", os.devnull)  # keeps the default core.excludesFile and core.attributesFile out
    monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")


def _git(repo: Path, *args: str) -> None:
    """Run git in repo as the fixture's pinned author and committer."""
    subprocess.run(["git", *args], cwd=repo, env=os.environ | _IDENTITY, capture_output=True, check=True)


def _commit(repo: Path) -> Path:
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--no-verify", "-m", "fixture")
    return repo


# the fixture paths that no base commit holds; the verdict files stay in the package, outside the repository
_OVERLAYS = (
    "change",
    "override",
    "override-change",
    "evidence",
    "judge-verdicts.json",
    "evidence-verdicts.json",
)


# stray bytecode in a fixture would change a commit sha, so no copy or file list takes it in
def _is_bytecode(path: Path) -> bool:
    return "__pycache__" in path.parts or path.suffix == ".pyc"


def _bytecode(directory: str, names: list[str]) -> list[str]:
    return [name for name in names if _is_bytecode(Path(name))]


def _leave_out(root: Path, *paths: str) -> Callable[[str, list[str]], list[str]]:
    """Return a copytree ignore for the given paths, relative to root, and any bytecode."""

    def ignore(directory: str, names: list[str]) -> list[str]:
        here = Path(directory).relative_to(root)
        left = {name for name in names if (here / name).as_posix() in paths}
        return list(left | set(_bytecode(directory, names)))

    return ignore


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Callable[[str], Path]:
    """Return a builder that copies tests/fixtures/<name>, less its overlays and canned verdicts, and commits it."""

    def build(name: str) -> Path:
        repo = tmp_path / name
        shutil.copytree(FIXTURES / name, repo, ignore=_leave_out(FIXTURES / name, *_OVERLAYS))
        return _commit(repo)

    return build


@pytest.fixture
def files_repo(tmp_path: Path) -> Callable[[dict[str, str]], Path]:
    """Return a builder that writes the given files into tmp_path / "repo" and commits them on main."""

    def build(files: dict[str, str]) -> Path:
        repo = tmp_path / "repo"
        for path, text in files.items():
            write(repo, path, text)
        return _commit(repo)

    return build


@pytest.fixture
def commit_overlay() -> Callable[[Path, str, str], Path]:
    """Return a builder that commits a fixture's `change/` overlay, and only its files, on a new branch of repo."""

    def commit(repo: Path, name: str, branch: str) -> Path:
        overlay = FIXTURES / name / "change"
        files = _overlay_files(name, "change")
        _git(repo, "checkout", "-q", "-b", branch)
        shutil.copytree(overlay, repo, ignore=_bytecode, dirs_exist_ok=True)
        _git(repo, "add", "--", *files)
        _git(repo, "commit", "-q", "--no-verify", "-m", "change")
        return repo

    return commit


def _overlay_files(name: str, overlay: str) -> list[str]:
    root = FIXTURES / name / overlay
    paths = (path.relative_to(root) for path in root.rglob("*") if path.is_file())
    return sorted(path.as_posix() for path in paths if not _is_bytecode(path))


def write_overlays(repo: Path, name: str, *overlays: str) -> list[str]:
    """Copy a fixture's overlays into repo's work tree, in order, and return the paths they write."""
    written: list[str] = []
    for overlay in overlays:
        shutil.copytree(FIXTURES / name / overlay, repo, ignore=_bytecode, dirs_exist_ok=True)
        written.extend(_overlay_files(name, overlay))
    return written


def commit_on_main(repo: Path, name: str, overlay: str) -> Path:
    """Commit a fixture's overlay, and only its files, on main, on top of HEAD; no branch is made."""
    files = write_overlays(repo, name, overlay)
    _git(repo, "add", "--", *files)
    _git(repo, "commit", "-q", "--no-verify", "-m", overlay)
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
