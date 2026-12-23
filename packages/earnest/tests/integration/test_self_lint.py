"""Integration: `make lint-specs` gives what `earnest lint` gives, and picks the scope from the open changes."""

import re

import pytest

from earnest import cli
from tests.open_changes_support import MAIN, delta, finished, item, main, offline, section, tasks
from tests.sarif import write
from tests.self_lint_support import REPO, borrow_lint, make_lint, run, same_summary, swap


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Return a small project with this repository's lint, one linked requirement and no open change."""
    offline(tmp_path, 1, matches={1: "Count 1 works"})
    write(tmp_path, MAIN, main(item(1)))
    monkeypatch.chdir(tmp_path)
    return borrow_lint(tmp_path)


def _plan(root, name, n):
    """Open a change that adds requirement n and still has to be built."""
    write(root, delta(name), section("ADDED", item(n)))
    write(root, tasks(name), "- [ ] Build it.\n")


# [itest->earnest-req-53]
@pytest.mark.parametrize("fault", [False, True])
def test_make_prints_the_summary_of_the_lint_and_fails_when_it_does(project, capsys, fault):
    if fault:
        swap(project, MAIN, "`shop-req-1`", "`shop-req-01`")
    code = cli.main(["lint"])
    done = make_lint(project)
    assert code == int(fault)
    assert (done.returncode != 0) is fault
    same_summary(capsys.readouterr().err, done)
    assert '"$schema"' not in done.stdout


# [itest->earnest-req-53]
def test_a_lint_that_cannot_run_fails(project, capsys):
    (project / MAIN).rename(project / "spec.md")
    assert cli.main(["lint"]) == 2
    done = make_lint(project)
    assert done.returncode != 0
    same_summary(capsys.readouterr().err, done)


# [itest->earnest-req-53]
def test_make_lint_includes_the_lint_of_the_specs(project):
    assert cli.main(["lint"]) == 0
    assert "scripts/lint-specs.sh" in run(REPO, "make", "--dry-run", "lint").stdout


# [itest->earnest-req-54]
@pytest.mark.parametrize("broken", ["", "first", "second"])
def test_each_open_change_is_linted_in_turn_and_one_failure_fails_the_run(project, capsys, broken):
    for name, n in (("first", 2), ("second", 3)):
        _plan(project, name, n)
        if name == broken:
            swap(project, delta(name), f"`shop-req-{n}`", f"`shop-req-0{n}`")
    done = make_lint(project)
    for name in ("first", "second"):
        assert cli.main(["lint", f"--change={name}"]) == int(name == broken)
        same_summary(capsys.readouterr().err, done)
        assert f"--change={name}" in done.stdout
    assert (done.returncode != 0) is bool(broken)


# [itest->earnest-req-54]
def test_only_main_is_linted_when_no_open_change_has_spec_deltas(project, capsys):
    write(project, "openspec/changes/design/proposal.md", "# Design\n")
    write(project, "openspec/changes/archive/2026-01-01-old/specs/orders/spec.md", section("ADDED", item(1)))
    assert cli.main(["lint"]) == 0
    done = make_lint(project)
    assert done.returncode == 0, done.stderr
    same_summary(capsys.readouterr().err, done)
    assert "--change" not in done.stdout


# [itest->earnest-req-54]
def test_a_finished_change_passes_where_main_alone_would_fail(tmp_path, monkeypatch, capsys):
    finished(tmp_path, missing=False)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["lint"]) == 1
    done = make_lint(borrow_lint(tmp_path))
    assert done.returncode == 0, done.stderr
    capsys.readouterr()
    assert cli.main(["lint", "--change=revise-orders"]) == 0
    same_summary(capsys.readouterr().err, done)


# [itest->earnest-req-53]
@pytest.mark.parametrize(
    ("old", "new", "rule"),
    [
        ("`shop-req-1`", "`shop-req-01`", "near-miss"),
        ("`shop-req-1`", "", "no-id"),
        ("The counter SHALL return 1.", "The counter returns 1.", "no-statement"),
    ],
)
def test_a_broken_block_on_main_fails_though_an_open_change_replaces_it(project, capsys, old, new, rule):
    write(project, delta("revise"), section("MODIFIED", item(1)))
    write(project, tasks("revise"), "- [x] Revise it.\n")
    assert make_lint(project).returncode == 0
    line = swap(project, MAIN, old, new)
    done = make_lint(project)
    assert done.returncode != 0, done.stderr
    assert cli.main(["lint", "--change=revise"]) == 0  # the applied change hides the fault
    same_summary(capsys.readouterr().err, done)
    assert cli.main(["lint"]) == 1
    (finding,) = re.findall(rf"^{MAIN}:\d+: error earnest/{rule}:.*$", capsys.readouterr().err, re.MULTILINE)
    assert finding in done.stderr.splitlines(), (line, done.stderr)


# [itest->earnest-req-54]
def test_a_change_specs_folder_without_a_spec_is_skipped(project, capsys):
    (project / "openspec/changes/empty/specs/orders").mkdir(parents=True)
    done = make_lint(project)
    assert done.returncode == 0, done.stderr
    assert "--change" not in done.stdout
    assert cli.main(["lint"]) == 0
    same_summary(capsys.readouterr().err, done)


# [itest->earnest-req-54]
def test_a_misplaced_spec_in_a_change_still_fails(project, capsys):
    write(project, "openspec/changes/misplaced/specs/spec.md", section("ADDED", item(2)))
    done = make_lint(project)
    assert done.returncode != 0
    assert "--change=misplaced" in done.stdout
    assert cli.main(["lint", "--change=misplaced"]) == 2
    summary = capsys.readouterr().err
    assert "has no capability" in summary
    same_summary(summary, done)


# [itest->earnest-req-53]
def test_cdpath_does_not_move_the_lint_elsewhere(project, capsys, tmp_path_factory, monkeypatch):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    (elsewhere / "scripts").mkdir()
    monkeypatch.setenv("CDPATH", str(elsewhere))
    done = make_lint(project)
    assert done.returncode == 0, done.stderr
    assert cli.main(["lint"]) == 0
    same_summary(capsys.readouterr().err, done)
