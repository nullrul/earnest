"""What `earnest lint` and `earnest check` read with and without `--change`, and what they refuse to run."""

import pytest

from earnest import cli
from tests.bdd_support import pair
from tests.cli_report_support import ODD, ODD_URI, assert_log, finding
from tests.sarif import run_earnest, write
from tests.spec_text import block, code, spec


MAIN = f"openspec/specs/{ODD}/spec.md"
CHANGE = "openspec/changes/add-refunds"
DELTA = f"{CHANGE}/specs/{ODD}/spec.md"
PROPOSAL_ONLY = {"openspec/changes/add-refunds/proposal.md": "# Add refunds\n"}


def gap(req, name):
    return (
        f"`{req}` ({name}) needs a `utest` cover and has none: tag a unit test that verifies it with `[utest->{req}]`"
    )


def unmatched(scn, name):
    return (
        f"`{scn}` ({name} works) has no matching BDD scenario: "
        f"put `@{scn}` directly above one feature scenario with the same title"
    )


# [utest->earnest-req-9]
def test_a_named_change_is_applied_to_main_only_when_it_is_named(files_repo):
    delta = "## ADDED Requirements\n\n" + block("Refunded", "shop-req-4", "shop-scn-4")
    delta += "## REMOVED Requirements\n\n### Requirement: Paid\n"
    repo = files_repo(
        {
            MAIN: spec(
                block("Placed", "shop-req-1", "shop-scn-1"),
                block("Paid", "shop-req-2", "shop-scn-2"),
                block("Shipped", "shop-req-3", "shop-scn-3"),
            ),
            DELTA: delta,
            f"{CHANGE}/tasks.md": "- [x] 1.1 Refund orders\n",
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-3"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    pair(repo, "shop-scn-3", "Shipped works")
    main_uri, delta_uri = f"openspec/specs/{ODD_URI}/spec.md", f"{CHANGE}/specs/{ODD_URI}/spec.md"

    default = run_earnest(repo, "lint")
    assert default.returncode == 1
    assert_log(
        default.stdout,
        {"shop-req-1": "traced", "shop-req-2": "untraced", "shop-req-3": "traced"},
        66,
        [
            finding("gap", main_uri, 22, "shop-req-2", gap("shop-req-2", "Paid")),
            finding("gap", main_uri, 28, "shop-scn-2", unmatched("shop-scn-2", "Paid")),
        ],
    )

    selected = run_earnest(repo, "lint", "--change", "add-refunds")
    assert selected.returncode == 1
    placed = [
        {"kind": "utest", "path": "tests/test_orders.py", "line": 1},
        {"kind": "bdd", "scenarioId": "shop-scn-1", "path": "tests/shop_scn_1.feature", "line": 3},
    ]
    shipped = [
        {"kind": "utest", "path": "tests/test_orders.py", "line": 6},
        {"kind": "bdd", "scenarioId": "shop-scn-3", "path": "tests/shop_scn_3.feature", "line": 3},
    ]
    assert_log(
        selected.stdout,
        {"shop-req-1": "traced", "shop-req-3": "traced", "shop-req-4": "untraced"},
        66,
        [
            finding("gap", delta_uri, 3, "shop-req-4", gap("shop-req-4", "Refunded")),
            finding("gap", delta_uri, 9, "shop-scn-4", unmatched("shop-scn-4", "Refunded")),
        ],
        scope="change:add-refunds",
        requirements=[
            {"id": "shop-req-1", "heading": "Placed", "scenarioIds": ["shop-scn-1"], "tests": placed},
            {"id": "shop-req-3", "heading": "Shipped", "scenarioIds": ["shop-scn-3"], "tests": shipped},
            {"id": "shop-req-4", "heading": "Refunded", "scenarioIds": ["shop-scn-4"], "tests": []},
        ],
    )
    assert selected.stderr == (
        "traced 66%, judged 0%, evidenced 0%; requirements: 3\n"
        "  shop-req-1: traced\n"
        "  shop-req-3: traced\n"
        "  shop-req-4: untraced\n"
        f"{DELTA}:3: error earnest/gap: {gap('shop-req-4', 'Refunded')}\n"
        f"{DELTA}:9: error earnest/gap: {unmatched('shop-scn-4', 'Refunded')}\n"
        "findings: 2, errors: 2\n"
    )


# [utest->earnest-req-9]
def test_a_change_can_add_the_first_requirement(files_repo):
    repo = files_repo({DELTA: "## ADDED Requirements\n\n" + block("Refunded", "shop-req-1", "shop-scn-1")})

    default = run_earnest(repo, "lint")
    assert (default.returncode, default.stderr) == (
        0,
        "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n",
    )
    assert_log(default.stdout, {}, 0, [])

    pair(repo, "shop-scn-1", "Refunded works")
    selected = run_earnest(repo, "lint", "--change=add-refunds")
    assert selected.returncode == 1
    tests = [{"kind": "bdd", "scenarioId": "shop-scn-1", "path": "tests/shop_scn_1.feature", "line": 3}]
    missing = gap("shop-req-1", "Refunded")
    assert_log(
        selected.stdout,
        {"shop-req-1": "untraced"},
        0,
        [finding("gap", f"{CHANGE}/specs/{ODD_URI}/spec.md", 3, "shop-req-1", missing)],
        scope="change:add-refunds",
        requirements=[{"id": "shop-req-1", "heading": "Refunded", "scenarioIds": ["shop-scn-1"], "tests": tests}],
    )
    assert selected.stderr == (
        "traced 0%, judged 0%, evidenced 0%; requirements: 1\n"
        "  shop-req-1: untraced\n"
        f"{DELTA}:3: error earnest/gap: {missing}\n"
        "findings: 1, errors: 1\n"
    )


# [utest->earnest-req-14]
def test_an_empty_scope_passes_lint_and_never_passes_check(files_repo, monkeypatch, tmp_path):
    write(tmp_path, "verdicts.json", "{}")
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{tmp_path / 'verdicts.json'}")
    repo = files_repo(PROPOSAL_ONLY)
    summary = "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n"

    lint = run_earnest(repo, "lint")
    assert (lint.returncode, lint.stderr) == (0, summary)
    assert_log(lint.stdout, {}, 0, [])

    check = run_earnest(repo, "check")
    assert (check.returncode, check.stderr) == (2, summary + "earnest: no requirements to check in this scope\n")
    assert_log(check.stdout, {}, 0, [])
    assert not (repo / ".earnest/assessment.json").exists()


NO_DELTA = "cannot select change 'add-refunds': expected a visible directory at openspec/changes/add-refunds/specs"
NO_FOLDER = "cannot select change 'missing': expected a visible directory at openspec/changes/missing/specs"
# No open change can have these names: empty, padded, unprintable, the archive, hidden, or a path.
NOT_NAMES = ["", " add-refunds", "add\trefunds", "archive", ".hidden", "specs/add-refunds", "add\\refunds"]


# [utest->earnest-req-14]
@pytest.mark.parametrize("command", ["lint", "check"])
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("add-refunds", NO_DELTA),
        ("missing", NO_FOLDER),
        *((name, f"invalid change name {name!r}: select one open change by name") for name in NOT_NAMES),
    ],
)
def test_a_selection_of_no_open_change_exits_two_and_says_why(
    files_repo, monkeypatch, tmp_path, *, command, change, reason
):
    write(tmp_path, "verdicts.json", "{}")
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{tmp_path / 'verdicts.json'}")
    run = run_earnest(files_repo(PROPOSAL_ONLY), command, "--change", change)
    assert (run.returncode, run.stdout, run.stderr) == (2, "", f"earnest: {reason}\n")


# [utest->earnest-req-14]
@pytest.mark.parametrize("command", ["lint", "check"])
@pytest.mark.parametrize(
    ("options", "reason"),
    [
        (["--change", "a", "--change", "b"], "--change selects one open change and can only be given once"),
        (["--chang", "a"], "--chang"),  # argparse words this refusal
    ],
    ids=["two changes", "a shortened option"],
)
def test_an_invalid_command_line_is_refused_before_any_run(
    files_repo, monkeypatch, capsys, *, command, options, reason
):
    monkeypatch.chdir(files_repo(PROPOSAL_ONLY))
    with pytest.raises(SystemExit) as refused:
        cli.main([command, *options])
    out, err = capsys.readouterr()
    assert (refused.value.code, out) == (2, "")
    last = err.splitlines()[-1]
    assert last.startswith("earnest: error: ")
    assert reason in last
