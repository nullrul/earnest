"""Run `earnest check` on projects whose conftest.py defines pytest hooks."""

from pytest_bdd import given, parsers, scenarios, then, when

from tests.project_hooks_support import ASSERTION, CONFTEST, unchecked_project
from tests.sarif import run_earnest, sarif_run, write


scenarios("project_hooks.feature")

RESULT = "import builtins\n\n\n"
KEEP = "import builtins; builtins.result = value()"


@given(
    "the maintainer has linked cases that run nothing and a conftest.py hook that runs and checks the code",
    target_fixture="repo",
)
def hook_runs_code(tmp_path):
    root = unchecked_project(tmp_path / "project", "pass")
    write(root, CONFTEST, f"def pytest_runtest_call(item):\n    {ASSERTION}")
    return root


@given(
    "the maintainer has linked cases that run the code unchecked and a teardown hook that checks their result",
    target_fixture="repo",
)
def hook_checks_result(tmp_path):
    root = unchecked_project(tmp_path / "project", KEEP)
    write(root, CONFTEST, f"{RESULT}def pytest_runtest_teardown(item):\n    assert builtins.result == 1\n")
    return root


@given(
    "the maintainer has linked cases that a fixture checks and a conftest.py hook that orders the tests",
    target_fixture="repo",
)
def fixture_checks_result(tmp_path):
    root = unchecked_project(tmp_path / "project", KEEP)
    fixture = "@pytest.fixture(autouse=True)\ndef checked():\n    yield\n    assert builtins.result == 1\n"
    order = "\n\ndef pytest_collection_modifyitems(items):\n    items.sort(key=lambda item: item.nodeid)\n"
    write(root, CONFTEST, f"import builtins\n\nimport pytest\n\n\n{fixture}{order}")
    return root


@when("the agent runs earnest check on the project with hooks", target_fixture="run")
def check(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@then(parsers.parse('the check names the hook "{hook}" and its file, saves nothing and exits 2'))
def refused(run, repo, hook):
    assert run.returncode == 2, run.stderr
    assert f"{hook} in {CONFTEST}" in run.stderr
    assert "Move their work into fixtures or the tests" in run.stderr
    assert not (repo / ".earnest").exists()


@then("the requirement with hooks is evidenced and the check exits 0")
def evidenced(run):
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}
