"""Steps for tests/features/typescript_evidence.feature: `earnest check --evidence` over the ts-evidence fixture."""

import shutil

from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import FIXTURES
from tests.steps.test_evidence_check import agent_runs_evidence_check, no_finding_at
from tests.steps.test_judge_check import summary_leads, trace_levels


scenarios("typescript_evidence.feature")

# Steps of other step modules, bound here too, since only conftest.py's steps are shared.
when("the coding agent runs earnest check --evidence", target_fixture="run")(agent_runs_evidence_check)
then(parsers.parse('the SARIF log holds no finding at "{path}" line {line:d}'))(no_finding_at)
then("the SARIF log gives each requirement one trace level:")(trace_levels)
then(parsers.parse('the summary leads with "{text}"'))(summary_leads)


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with its npm packages installed'),
    target_fixture="repo",
)
def ts_repository(fixture_repo, name):
    installed = FIXTURES / name / "node_modules"
    assert shutil.which("node"), "node is not on the PATH: install Node 22 or later"
    assert (installed / "@stryker-mutator" / "core" / "package.json").is_file(), (
        f"the fixture's npm packages are missing: run npm ci in {FIXTURES / name} (make test does)"
    )
    repo = fixture_repo(name)
    # the copy leaves node_modules out (conftest _OVERLAYS); a symlink brings the installed packages back
    (repo / "node_modules").symlink_to(installed, target_is_directory=True)
    return repo


@given("Node is not on the PATH")
def node_not_on_path(monkeypatch, tmp_path):
    # a directory of its own, since Homebrew puts git and node in one directory
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git = shutil.which("git")
    assert git
    (bin_dir / "git").symlink_to(git)
    monkeypatch.setenv("PATH", str(bin_dir))
    assert shutil.which("node", path=str(bin_dir)) is None


@then(parsers.parse('the check says "{text}"'))
def check_says(run, text):
    assert text in run.stderr, run.stderr
