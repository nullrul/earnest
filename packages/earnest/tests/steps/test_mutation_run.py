"""Run `earnest check` on a project whose weak tests let more mutants survive than a run waits for."""

from pytest_bdd import given, scenarios, then, when

from tests.counts_support import counts
from tests.mutation_run_support import (
    LINES,
    REQ,
    SOURCE,
    TOTAL,
    WEAK,
    failures,
    mark_last,
    survivors,
    untried,
    weak_project,
)
from tests.own_package_support import FOLDER, small_package
from tests.sarif import read, record, results, run_earnest, sarif_run, write


scenarios("mutation_run.feature")

WRONG = {
    "[mutation]\nworkers = 0\n": "`workers` must be a whole number of 1 or more",
    "[mutation]\nworkers = true\n": "`workers` must be a whole number of 1 or more",
    '[mutation]\ntime_limit = "1h"\n': "`time_limit` must be a whole number of 1 or more",
    "[mutation]\nlimit = 5\n": "not limit",
    "mutation = 4\n": "not a plain `mutation`",
}


@given("the maintainer has a requirement whose weak tests let more than 20 mutants survive", target_fixture="repo")
def weak(tmp_path):
    return weak_project(tmp_path / "project")


@given(
    "the maintainer has marked one of the last of the many survivors, and the judge confirms it", target_fixture="repo"
)
def marked(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    root = weak_project(tmp_path / "project")
    mark_last(root)
    return root


@given("the maintainer has the same weak tests, and one mutation ends the test process", target_fixture="repo")
def exiting(tmp_path):
    # Only the change of `+ 1` into `- 1` gives this value.
    return weak_project(tmp_path / "project", f"import os\n    if value() == {TOTAL - 2}:\n        os._exit(1)")


@given(
    "the maintainer has a weak requirement that also runs a function which another requirement tests exactly",
    target_fixture="repo",
)
def weak_and_exact(files_repo):
    weak = f"{WEAK} and count(1)"
    return counts(
        files_repo,
        f"{SOURCE}\n\ndef count(n):\n    return n + 1\n",
        [
            ("Large value", "The value SHALL be small.", weak, weak),
            ("Next count", "The next count SHALL be one more.", "assert count(1) == 2", "assert count(1) == 2"),
        ],
        names="count, value",
        lines=(2, LINES + 6),
    )


@given("each test needs a file that it creates and removes in its folder and in the temporary folder")
def exclusive_files(repo, tmp_path, monkeypatch):
    (tmp_path / "shared").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "shared"))  # not the machine's own, where another run may be busy
    body = (
        "import tempfile, time\n    from pathlib import Path\n"
        '    held = [folder / "earnest-held" for folder in (Path.cwd(), Path(tempfile.gettempdir()))]\n'
        "    for file in held:\n        file.touch(exist_ok=False)\n"
        f"    time.sleep(0.01)\n    for file in held:\n        file.unlink()\n    {WEAK}"
    )
    for name in ("tests/test_unit.py", "tests/steps/test_work.py"):
        write(repo, f"{FOLDER}/{name}", read(repo, f"{FOLDER}/{name}").replace(WEAK, body))


@given("the maintainer has a project whose tests leave a file behind", target_fixture="repo")
def marking(tmp_path):
    root = small_package(tmp_path / "project")
    write(root, f"{FOLDER}/tests/conftest.py", f"from pathlib import Path\nPath({str(tmp_path / 'ran')!r}).touch()\n")
    return root


@given("the maintainer allows one second for a mutation run whose tests need longer", target_fixture="repo")
def slow(tmp_path):
    body = f"import time\n    time.sleep(1)\n    {WEAK}"
    return weak_project(tmp_path / "project", body, "[mutation]\ntime_limit = 1\n")


@when("the agent runs earnest check on the weak tests", target_fixture="run")
def check(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@when("the agent runs earnest check with --all-mutants", target_fixture="run")
def check_all(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check", "--all-mutants")


@when("the agent runs earnest check with --all-mutants under one worker and under three", target_fixture="pair")
def both(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    settings = read(repo, "earnest.toml")
    found = []
    for workers in (1, 3):
        write(repo, "earnest.toml", f"{settings}[mutation]\nworkers = {workers}\n")
        (repo / ".earnest/assessment.json").unlink(missing_ok=True)
        found.append((run_earnest(repo, "check", "--all-mutants"), record(repo)))
    return found


@when("the agent runs earnest check with each wrong mutation setting", target_fixture="runs")
def wrong_settings(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    runs = []
    for text, fault in WRONG.items():
        write(repo, "earnest.toml", text)
        runs.append((run_earnest(repo, "check"), fault))
    return runs


@then("the report counts the mutants not tried and names the option for the full list")
def ended_early(run):
    (missing,) = untried(run)
    assert missing > 0
    assert "run `earnest check --all-mutants` for the full list" in run.stderr
    assert f"{missing} measured mutants not tried" in run.stderr


@then("the requirement stays judged with a failed result and the check exits 1")
def failed(run, repo):
    assert run.returncode == 1, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {REQ: "judged"}
    assert record(repo)["evidence"][REQ]["result"] == "failed"


@then("the report holds the note for the confirmed mark and no warning about it")
def judged_mark(run):
    rules = [each["ruleId"] for each in results(run)]
    assert rules.count("earnest/equivalent") == 1
    assert "earnest/equivalent-drift" not in rules


@then("the check calls the run incomplete, saves nothing and exits 2")
def incomplete(run, repo):
    assert run.returncode == 2, run.stderr
    assert "so its run is incomplete" in run.stderr
    assert not (repo / ".earnest").exists()


@then("only mutants of the first function were not tried and those of the second were all detected")
def other_tried(run):
    (missing,) = untried(run)
    assert missing > 0
    assert "x_count__mutmut" not in run.stdout  # the exact tests of the other requirement detected each of them
    assert {line for line, _ in failures(run)} <= set(range(2, LINES + 3))


@then("only the other requirement is evidenced and the check exits 1")
def other_evidenced(run, repo):
    assert run.returncode == 1, run.stderr
    levels = sarif_run(run.stdout)["properties"]["traceLevels"]
    assert levels == {"shop-req-1": "judged", "shop-req-2": "evidenced"}
    assert {req: entry["result"] for req, entry in record(repo)["evidence"].items()} == {
        "shop-req-1": "failed",
        "shop-req-2": "passed",
    }


@then("the report names every survivor and counts no mutant as not tried")
def full_list(run):
    assert untried(run) == []
    assert len(survivors(run)) == 1 + 2 * LINES  # the first value, then `-` and the next number on each line
    assert len(failures(run)) == 1 + LINES


@then("both reports and both saved assessments are the same and both checks exit 1")
def same(pair):
    (one, saved), (three, saved_again) = pair
    assert one.returncode == three.returncode == 1, three.stderr
    assert one.stdout == three.stdout
    assert one.stderr == three.stderr
    assert saved == saved_again


@then("each check names earnest.toml and the setting, runs no test and exits 2")
def refused(runs, tmp_path):
    for run, fault in runs:
        assert run.returncode == 2, run.stderr
        assert "earnest.toml" in run.stderr
        assert fault in run.stderr
    assert not (tmp_path / "ran").exists()


@then("the check says that the time limit was passed, saves nothing and exits 2")
def over_time(run, repo):
    assert run.returncode == 2, run.stderr
    assert "it took more than 1 s in total" in run.stderr
    assert "`time_limit` under `[mutation]` in earnest.toml" in run.stderr
    assert not (repo / ".earnest").exists()
