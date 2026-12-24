"""Steps for tests/features/self_lint.feature: this repository's own lint through Make, pre-commit and CI."""

import subprocess
import sys

import pytest
import yaml
from pytest_bdd import given, scenarios, then, when

from earnest import cli
from tests.conftest import commit_all, git
from tests.open_changes_support import delta, finished
from tests.sarif import rows, write
from tests.self_lint_support import (
    REPO,
    borrow_lint,
    break_id,
    copy_repo,
    feature_of,
    lint_env,
    make_lint,
    run,
    same_summary,
    settled,
    swap,
)


scenarios("self_lint.feature")

STEP = "make lint-specs"


@given("the repo maintainer has this repository")
def this_repository():
    assert (REPO / "openspec/specs").is_dir()


@given("the coding agent has a copy of this repository", target_fixture="copy")
def whole_copy(tmp_path):
    return copy_repo(tmp_path / "copy")


@given("a copy of it in which one requirement ID is malformed", target_fixture="broken")
def broken_copy(tmp_path):
    copy = copy_repo(tmp_path / "copy")
    return copy, break_id(copy)


@when("the maintainer runs make lint-specs in each", target_fixture="pair")
def lint_each(broken):
    return make_lint(REPO), make_lint(broken[0])


@then("it exits 0 in this repository and reports no error")
def repository_passes(pair):
    assert pair[0].returncode == 0, pair[0].stderr
    assert "errors: 0" in pair[0].stderr


@then("it fails in the copy and prints the file and line of the malformed ID")
def copy_fails(pair, broken):
    assert pair[1].returncode != 0
    assert f"{broken[1]} error earnest/near-miss" in pair[1].stderr


# One fault in a copy: each returns the file and line where the lint has to report it.


def _new_id(new):
    def fault(root):
        block = settled(root)[0]
        text = new(block)
        line = swap(root, block.path, f"`{block.id}`", text)
        return block.path, line if "~" in text else block.line

    return fault


def _test_tag(root):
    path = "packages/earnest/tests/unit/test_fault.py"
    write(root, path, f"# [{'utest'}->earnest-req-99999]\ndef test_fault():\n    pass\n")
    return path, 1


def _scenario_tag(root):
    path = "packages/earnest/tests/features/fault.feature"
    write(root, path, "Feature: Fault\n\n  @earnest-scn-99999\n  Scenario: Fault\n    Given a fault\n")
    return path, 3


def _repeated(root):
    first, *_, last = settled(root)
    swap(root, last.path, f"`{last.id}`", f"`{first.id}`")
    return last.path, last.line


FAULTS = {
    "a requirement without an ID": _new_id(lambda _: ""),
    "a malformed ID": _new_id(lambda block: f"`{block.id}`".replace("-req-", "-requirement-")),
    "an ID with a revision": _new_id(lambda block: f"`{block.id}~1`"),
    "an ID that is already in use": _repeated,
    "an ID of another project": _new_id(lambda block: f"`{block.id}`".replace("earnest-", "other-")),
    "a test tag that names no spec ID": _test_tag,
    "a scenario tag that names no spec ID": _scenario_tag,
}


@when("the agent runs make lint-specs in the copy with each of these faults alone:", target_fixture="faults")
def lint_each_fault(copy, datatable):
    table = rows(datatable)
    assert {row["fault"] for row in table} == FAULTS.keys()
    commit_all(copy)
    found = []
    for row in table:
        path, line = FAULTS[row["fault"]](copy)
        found.append((f"{path}:{line}: error {row['rule']}:", make_lint(copy)))
        git(copy, "reset", "--hard", "--quiet")
        git(copy, "clean", "-d", "--force", "--quiet")
    return found


@then("each run fails and prints the rule, file and line of the fault")
def each_fault_fails(faults):
    for expected, done in faults:
        assert done.returncode != 0, expected
        assert expected in done.stderr


@given("its pre-commit hooks are installed")
def hooks_installed(copy, tmp_path, monkeypatch):
    """Install the real hooks. Skip the others, which check formats and need tools from the network."""
    config = yaml.safe_load((copy / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    others = [hook["id"] for repo in config["repos"] for hook in repo["hooks"] if hook["id"] != "earnest-lint"]
    commit_all(copy)
    env = lint_env()
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    if "MUTANT_UNDER_TEST" not in env:  # dropped by `child_env`: the hook would inherit it from this process
        monkeypatch.delenv("MUTANT_UNDER_TEST", raising=False)
    monkeypatch.setenv("SKIP", ",".join(others))
    monkeypatch.setenv("PRE_COMMIT_HOME", str(tmp_path / "pre-commit"))
    subprocess.run([sys.executable, "-m", "pre_commit", "install"], cwd=copy, capture_output=True, check=True)


def _stopped(copy):
    head = git(copy, "rev-parse", "HEAD")
    with pytest.raises(subprocess.CalledProcessError) as stop:
        git(copy, "commit", "--message", "break a link")
    assert git(copy, "rev-parse", "HEAD") == head
    git(copy, "reset", "--hard", "--quiet")
    return stop.value.stdout + stop.value.stderr


@when(
    "the agent commits a malformed ID, and then only the deletion of a linked feature file",
    target_fixture="stopped",
)
def commit_faults(copy):
    malformed = break_id(copy)
    git(copy, "add", "--all")
    first = _stopped(copy)
    scenario = settled(copy)[0].scenarios[0]
    git(copy, "rm", "--quiet", feature_of(copy, scenario))
    return [
        (f"{malformed} error earnest/near-miss", first),
        (f"{scenario.path}:{scenario.line}: error earnest/gap", _stopped(copy)),
    ]


@then("each commit is stopped with the file and line of the broken link")
def commits_stopped(stopped):
    for expected, output in stopped:
        assert expected in output


@then("a commit that leaves the links whole goes through")
def whole_commit(copy):
    write(copy, "notes.txt", "The links are whole.\n")
    git(copy, "add", "--all")
    git(copy, "commit", "--message", "add a note")
    assert git(copy, "show", "--name-only", "--format=").split() == ["notes.txt"]


@given(
    "the CI pipeline has a job that runs on every push and pull request with this repository's lint as a step",
    target_fixture="step",
)
def ci_step():
    workflow = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    triggers = workflow[True]  # YAML 1.1 reads the key `on` as true
    assert "**" in triggers["push"]["branches"]
    assert triggers["pull_request"] is None  # no filter, so every pull request
    (found,) = [
        (job, step) for job in workflow["jobs"].values() for step in job["steps"] if STEP in step.get("run", "")
    ]
    for part in found:
        assert not {"if", "continue-on-error"} & part.keys()
    return found[1]["run"]


@when("the pipeline runs that step in each", target_fixture="pair")
def run_step(step, broken):
    return run(REPO, "bash", "-e", "-c", step), run(broken[0], "bash", "-e", "-c", step)


@given(
    "the coding agent has a project with this repository's lint and one open change whose new requirement has its tests",
    target_fixture="project",
)
def project_with_change(tmp_path):
    root = tmp_path / "project"
    finished(root, missing=False)
    return borrow_lint(root)


@when("the agent runs make lint-specs before and after breaking the new requirement's ID", target_fixture="runs")
def lint_change(project, monkeypatch, capsys):
    monkeypatch.chdir(project)

    def both():
        """Return the make run and what the same lint gives in this process, which the check can measure."""
        done = make_lint(project)
        return done, cli.main(["lint", "--change=revise-orders"]), capsys.readouterr().err

    first = both()
    path = delta("revise-orders")
    line = swap(project, path, "`shop-req-4`", "`shop-req-04`")
    return first, both(), f"{path}:{line}: error earnest/near-miss"


@then("the first run passes and names the change")
def change_passes(runs):
    done, code, summary = runs[0]
    assert done.returncode == 0, done.stderr
    assert "--change=revise-orders" in done.stdout
    assert code == 0
    same_summary(summary, done)


@then("the second run fails and prints the file and line in the change's spec")
def change_fails(runs):
    done, code, summary = runs[1]
    assert done.returncode != 0
    assert code == 1
    assert runs[2] in summary
    same_summary(summary, done)
