"""Run the CLI in the top folder of disposable projects whose package lies below it."""

import ast
import re
from collections import Counter

from pytest_bdd import given, scenarios, then, when

from earnest import cli, coverage
from tests.own_package_support import CALL, CASE, EMPTY, FOLDER, OBSERVER, UNIT, own_package, small_package
from tests.sarif import located, record, results, run_earnest, sarif_run, write
from tests.spec_text import SPEC


scenarios("own_package.feature")

INVALID = {
    "[pytest\n": "Expected ']'",
    '[pytest]\nfolder = "."\nevidence = false\n': "evidence",
    '[judge]\nmodel = "x"\n': "judge",
    "[pytest]\nfolder = 3\n": "folder",
    '[pytest]\nfolder = "missing"\n': "missing",
    '[pytest]\nfolder = "../elsewhere"\n': "../elsewhere",
    '[pytest]\nfolder = "/tmp"\n': "/tmp",
}


@given(
    "the maintainer has Earnest's package below the top folder, whose two linked cases run nothing",
    target_fixture="repo",
)
def empty_cases(tmp_path):
    return own_package(tmp_path / "project", EMPTY)


@given(
    "the maintainer has the same project, whose two linked cases call one function of the observer",
    target_fixture="repo",
)
def observer_cases(tmp_path):
    return own_package(tmp_path / "project", CALL)


@given(
    "the maintainer has a package below the top folder with its own pytest settings and a satisfying offline judge",
    target_fixture="repo",
)
def nested_package(tmp_path):
    return small_package(tmp_path / "project")


@given("the maintainer has a project whose tests leave a marker file", target_fixture="repo")
def marking(tmp_path):
    root = small_package(tmp_path / "project")
    (tmp_path / "elsewhere").mkdir()
    write(root, f"{FOLDER}/tests/conftest.py", f"from pathlib import Path\nPath({str(tmp_path / 'ran')!r}).touch()\n")
    return root


@when("the agent runs earnest check in the top folder", target_fixture="run")
def check(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@when("the agent runs earnest check with each invalid earnest.toml", target_fixture="runs")
def invalid_checks(repo, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    runs = []
    for text, fault in INVALID.items():
        write(repo, "earnest.toml", text)
        runs.append((run_earnest(repo, "check"), fault))
    return runs


@then("the report holds a gap at the requirement that names both cases")
def one_gap(run):
    (gap,) = [row for row in results(run) if row["ruleId"] == "earnest/gap"]
    assert located(gap) == (SPEC, 9)
    text = gap["message"]["text"]
    assert "ran no implementation code" in text
    assert f"{FOLDER}/{UNIT}" in text
    assert f"{FOLDER}/{CASE}" in text


@then("the check exits 1 before judgement, reuse or mutation")
def stopped(run, repo):
    assert run.returncode == 1, run.stderr
    assert sarif_run(run.stdout)["invocations"][0]["properties"]["layers"] == ["trace"]
    assert not (repo / ".earnest").exists()


def _written(name):
    """Return a function's name in the source. mutmut's tree holds it as `x_<name>__mutmut_orig` and numbered mutants."""
    return re.sub(r"^x_(.+)__mutmut_(?:orig|\d+)$", r"\1", name)


@then("each case is credited with the lines it runs in that function and in no other")
def exact_credit(repo):
    index, levels, _, _ = cli._read(repo)
    hits = coverage.discover(repo, index, cli._expected(repo, index, levels)).hits
    module = ast.parse((repo / FOLDER / OBSERVER).read_text())
    # Under a mutation run any copy of the function may run, so only a changed behaviour fails here and never a new name.
    owners = {
        line: _written(f.name)
        for f in module.body
        if isinstance(f, ast.FunctionDef)
        for line in range(f.body[0].lineno, f.end_lineno + 1)
    }
    for node in (UNIT, CASE):
        # The first case also loads the module, so only the lines inside a function tell what ran.
        lines = {line for path, line in hits[f"{FOLDER}/{node}"] if path == f"{FOLDER}/{OBSERVER}"}
        assert Counter(owners[line] for line in lines if line in owners) == {"_relative": 2}


@then("the check goes on to ask the judge")
def asked(run):
    assert run.returncode == 2
    assert "holds no answer to `shop-req-1` implemented" in run.stderr


@then("the requirement is evidenced and the check exits 0")
def evidenced(run):
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}


@then("the assessment names the code and the BDD case from the top folder")
def top_paths(repo):
    saved = record(repo)
    regions = saved["judge"]["requirements"]["shop-req-1"]["regions"]
    assert {part["path"] for part in regions if part["type"] == "impl"} == {f"{FOLDER}/src/pkg/value.py"}
    (binding,) = saved["evidence"]["shop-req-1"]["key"]["bdd"]
    assert binding["node"] == f"{FOLDER}/{CASE}"


@then("each check names the file and the fault, runs no test and exits 2")
def rejected(runs, tmp_path):
    for run, fault in runs:
        assert run.returncode == 2, run.stderr
        assert "earnest.toml" in run.stderr
        assert fault in run.stderr
    assert not (tmp_path / "ran").exists()
