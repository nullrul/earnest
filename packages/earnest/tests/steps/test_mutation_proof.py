"""Run `earnest check` on projects in which only something beside the test bodies can notice a mutation."""

from pytest_bdd import given, scenarios, then, when

from tests.mutation_proof_support import (
    LEFTOVER,
    NO_FAILURE,
    ORDER,
    TEARDOWN,
    ended_without_failure,
    failing_fixture,
    order_dependent,
    remove_leftover,
    unremovable_leftover,
)
from tests.sarif import results, run_earnest, sarif_run


scenarios("mutation_proof.feature")


@given(
    "the maintainer has linked cases that check nothing and a pytest_configure hook that exits under a mutation",
    target_fixture="repo",
)
def exiting_hook(tmp_path):
    return ended_without_failure(tmp_path / "project", NO_FAILURE["pytest.exit in configure"])


@given(
    "the maintainer has linked cases that check nothing and a conftest.py that refuses to load under a mutation",
    target_fixture="repo",
)
def broken_collection(tmp_path):
    return ended_without_failure(tmp_path / "project", NO_FAILURE["import of conftest.py"])


@given(
    "the maintainer has linked cases that check nothing and a fixture that checks the code after each test",
    target_fixture="repo",
)
def checking_fixture(tmp_path):
    return failing_fixture(tmp_path / "project", TEARDOWN)


@given(
    "the maintainer has linked cases that check nothing and a leftover that pytest cannot delete under a mutation",
    target_fixture="repo",
)
def leftover(tmp_path, monkeypatch):
    shared = tmp_path / "shared"
    monkeypatch.setenv("TMPDIR", str(shared))
    yield unremovable_leftover(tmp_path / "project", shared, LEFTOVER["only under a mutation"])
    remove_leftover(shared)


@given(
    "the maintainer has linked cases that check nothing and a unit test that passes only after the BDD case",
    target_fixture="repo",
)
def needing_another(tmp_path):
    return order_dependent(tmp_path / "project", *ORDER["needs a test that then runs later"])


@when("the agent runs earnest check on the project without checks", target_fixture="run")
def check(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@then("the check says that no test reported a failure, saves nothing and exits 2")
def unproven(run, repo):
    assert "stopped with exit 1 although no test reported a failure" in run.stderr
    incomplete(run, repo)


@then("the check calls the mutation run incomplete, saves nothing and exits 2")
def incomplete(run, repo):
    assert run.returncode == 2, run.stderr
    assert "at src/pkg/value.py:2" in run.stderr
    assert "so its run is incomplete" in run.stderr
    assert not (repo / ".earnest").exists()


@then("the requirement with the fixture is evidenced and the check exits 0")
def evidenced(run):
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}


@then("the check reports the surviving mutation and exits 1")
def survived(run):
    assert run.returncode == 1, run.stderr
    assert {each["ruleId"] for each in results(run)} == {"earnest/evidence-failed"}


@then("the check names the unit test that fails on the unchanged code, saves nothing and exits 2")
def dependent(run, repo):
    assert run.returncode == 2, run.stderr
    assert "tests/test_unit.py::test_unit does not pass on the unchanged code" in run.stderr
    assert "so its run is incomplete" in run.stderr
    assert not (repo / ".earnest").exists()
