"""Run `earnest check` with a short limit on projects whose first test run is slow or stuck."""

from pytest_bdd import given, scenarios, then, when

from earnest import evidence, pytest_runner
from tests.own_package_support import FOLDER, small_package
from tests.sarif import run_earnest, write


scenarios("original_run.feature")

LIMIT = 6  # seconds: a slow runner has them to start pytest, and each slow test ends well inside them


@given(
    "the maintainer has tests that each finish within the limit without progress and together take longer",
    target_fixture="repo",
)
def slow(tmp_path):
    root = small_package(tmp_path / "project")
    # No link names these tests, so no mutation run repeats their waits.
    tests = "".join(f"def test_slow_{n}():\n    time.sleep({LIMIT / 3})\n\n\n" for n in range(4))
    write(root, f"{FOLDER}/tests/test_slow.py", f"import time\n\n\n{tests}")
    return root


@given("the maintainer has a linked test that never finishes", target_fixture="repo")
def stuck(tmp_path):
    root = small_package(tmp_path / "project")
    # A minute is never for this run, and ends the test of a check that has no limit.
    write(
        root,
        f"{FOLDER}/tests/test_unit.py",
        "import time\n\n\n# [utest->shop-req-1]\ndef test_unit():\n    time.sleep(60)\n",
    )
    return root


@when("the agent runs earnest check under that limit", target_fixture="run")
def check(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    original = pytest_runner.run

    def limited(*args):
        with monkeypatch.context() as patch:  # the later runs keep their own limit
            patch.setattr(evidence, "RUN_TIMEOUT", LIMIT)
            return original(*args)

    monkeypatch.setattr(pytest_runner, "run", limited)
    return run_earnest(repo, "check")


@then("the check completes and exits 0")
def completed(run, repo):
    assert run.returncode == 0, run.stderr
    assert (repo / ".earnest/assessment.json").exists()


@then("the check names the limit that was passed, saves nothing and exits 2")
def stopped(run, repo):
    assert run.returncode == 2, run.stderr
    assert f"coverage: pytest timed out: it finished no test phase for {LIMIT} s\n" in run.stderr
    assert not (repo / ".earnest").exists()
