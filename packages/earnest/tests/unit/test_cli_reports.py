"""Whole `earnest lint` reports: the SARIF log, the summary and the exit code of small projects.

A file or folder name with a byte that is not UTF-8 is given as it is in the summary and percent-encoded in the log.
"""

import pytest

from tests.bdd_support import pair
from tests.cli_report_support import ODD, ODD_URI, assert_log, finding
from tests.sarif import run_earnest, write
from tests.spec_text import block, code, spec


ORDERS = "openspec/specs/orders/spec.md"
PLACED = block("Placed", "shop-req-1", "shop-scn-1")  # takes lines 9 to 21 when it comes first
ARCHIVED = "openspec/changes/archive/2026-01-01-old/specs/orders/spec.md"
CLEAN_SUMMARY = "traced 100%, judged 0%, evidenced 0%; requirements: 1\n  shop-req-1: traced\nfindings: 0, errors: 0\n"
EMPTY_SUMMARY = "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n"


@pytest.fixture(autouse=True)
def no_judge(monkeypatch):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_a_report_of_broken_links_gives_each_its_place_and_fix(files_repo):
    repo = files_repo(
        {
            ORDERS: spec(
                PLACED, block("Paid", "shop-req-2", "shop-scn-2"), block("Shipped", "shop-req-3", "shop-scn-3")
            ),
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-3"),
            f"tests/test_{ODD}.py": code("utest", "shop-req-9"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    pair(repo, "shop-scn-2", "Paid works")
    pair(repo, "shop-scn-3", "Shipped works")
    run = run_earnest(repo, "lint")
    gap = "`shop-req-2` (Paid) needs a `utest` cover and has none: tag a unit test that verifies it with "
    gap += "`[utest->shop-req-2]`"
    orphan = "`shop-req-9` names no item: name a requirement that a spec defines, or add it to a spec"
    assert run.returncode == 1
    assert_log(
        run.stdout,
        {"shop-req-1": "traced", "shop-req-2": "untraced", "shop-req-3": "traced"},
        66,
        [
            finding("gap", ORDERS, 22, "shop-req-2", gap),
            finding("orphaned", f"tests/test_{ODD_URI}.py", 1, "shop-req-9", orphan),
        ],
    )
    assert run.stderr == (
        "traced 66%, judged 0%, evidenced 0%; requirements: 3\n"
        "  shop-req-1: traced\n"
        "  shop-req-2: untraced\n"
        "  shop-req-3: traced\n"
        f"{ORDERS}:22: error earnest/gap: {gap}\n"
        f"tests/test_{ODD}.py:1: error earnest/orphaned: {orphan}\n"
        "findings: 2, errors: 2\n"
    )


# [utest->earnest-req-1]
# [utest->earnest-req-10]
# [utest->earnest-req-13]
def test_a_project_with_nothing_broken_has_an_empty_report(files_repo):
    repo = files_repo({ORDERS: spec(PLACED), "tests/test_orders.py": code("utest", "shop-req-1")})
    pair(repo, "shop-scn-1", "Placed works")
    run = run_earnest(repo, "lint")
    assert (run.returncode, run.stderr) == (0, CLEAN_SUMMARY)
    assert_log(run.stdout, {"shop-req-1": "traced"}, 100, [])


# [utest->earnest-req-1]
# [utest->earnest-req-15]
def test_a_tag_in_a_project_with_no_requirement_is_a_broken_link(files_repo):
    repo = files_repo(
        {
            ORDERS: spec(),
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )
    run = run_earnest(repo, "lint")
    orphan = "`shop-req-1` names no item: name a requirement that a spec defines, or add it to a spec"
    assert run.returncode == 1
    assert_log(run.stdout, {}, 0, [finding("orphaned", "tests/test_orders.py", 1, "shop-req-1", orphan)])
    assert run.stderr == (
        "traced 0%, judged 0%, evidenced 0%; requirements: 0\n"
        f"tests/test_orders.py:1: error earnest/orphaned: {orphan}\n"
        "findings: 1, errors: 1\n"
    )


# The folders that hold no file of the project: hidden, generated, a virtual environment, mutmut's and a nested project.
LEFT_OUT = [".agent", "node_modules", "build", "packages/app/dist", "env", "mutants", "packages/shop"]


def plant_left_out(repo):
    """Put in each left-out folder a test with a broken tag and a second claim on the scenario `shop-scn-1`."""
    write(repo, "env/pyvenv.cfg", "home = /usr/bin\n")
    write(repo, "packages/shop/openspec/config.yaml", "schema: spec-driven\n")
    for folder in LEFT_OUT:
        write(repo, f"{folder}/test_copy.py", code("utest", "shop-req-9"))
        write(repo, f"{folder}/copy.feature", "Feature: Copy\n\n  @shop-scn-1\n  Scenario: Placed works\n")


# [utest->earnest-req-8]
def test_only_the_files_of_the_project_and_its_subfolders_are_reported(files_repo):
    nested = f"packages/app/tests/test_{ODD}.py"
    repo = files_repo({ORDERS: spec(PLACED), nested: code("utest", "shop-req-1", "shop-req-9")})
    pair(repo, "shop-scn-1", "Placed works")
    plant_left_out(repo)
    run = run_earnest(repo, "lint")
    orphan = "`shop-req-9` names no item: name a requirement that a spec defines, or add it to a spec"
    assert run.returncode == 1
    assert_log(
        run.stdout,
        {"shop-req-1": "traced"},
        100,
        [finding("orphaned", f"packages/app/tests/test_{ODD_URI}.py", 6, "shop-req-9", orphan)],
    )
    assert run.stderr == (
        "traced 100%, judged 0%, evidenced 0%; requirements: 1\n"
        "  shop-req-1: traced\n"
        f"{nested}:6: error earnest/orphaned: {orphan}\n"
        "findings: 1, errors: 1\n"
    )


# [utest->earnest-req-8]
def test_left_out_folders_change_nothing_in_a_clean_report(files_repo):
    repo = files_repo({ORDERS: spec(PLACED), "packages/app/tests/test_orders.py": code("utest", "shop-req-1")})
    pair(repo, "shop-scn-1", "Placed works")
    plant_left_out(repo)
    run = run_earnest(repo, "lint")
    assert (run.returncode, run.stderr) == (0, CLEAN_SUMMARY)
    assert_log(run.stdout, {"shop-req-1": "traced"}, 100, [])


# [utest->earnest-req-8]
def test_left_out_folders_add_nothing_to_a_project_with_no_requirement(files_repo):
    repo = files_repo({ORDERS: spec()})
    plant_left_out(repo)
    run = run_earnest(repo, "lint")
    assert (run.returncode, run.stderr) == (0, EMPTY_SUMMARY)
    assert_log(run.stdout, {}, 0, [])


# [utest->earnest-req-10]
def test_the_report_of_broken_ids_gives_the_place_and_the_id_to_write(files_repo):
    source = f"openspec/specs/{ODD}/spec.md"
    repo = files_repo(
        {
            source: spec(PLACED, block("Missing", None, None), block("Foreign", "other-req-3", "shop-scn-3")),
            ARCHIVED: spec(block("Archived", "shop-req-9", "shop-scn-9")),
            "tests/test_orders.py": code("utest", "shop-req-1", "other-req-3"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    pair(repo, "shop-scn-3", "Foreign works")
    run = run_earnest(repo, "lint")
    req = "`Missing` has no ID: write `shop-req-10` on the first line under the heading"
    scn = "`Missing works` has no ID: write `shop-scn-10` on the first line under the heading"
    other = "`other-req-3` (Foreign) is not of the project `shop`: write `shop-req-3`"
    uri = f"openspec/specs/{ODD_URI}/spec.md"
    assert run.returncode == 1
    assert_log(
        run.stdout,
        {"shop-req-1": "traced", "other-req-3": "traced"},
        100,
        [
            finding("no-id", uri, 22, "Missing", req),
            finding("no-id", uri, 26, "Missing works", scn),
            finding("other-project", uri, 31, "other-req-3", other),
        ],
    )
    assert run.stderr == (
        "traced 100%, judged 0%, evidenced 0%; requirements: 2\n"
        "  other-req-3: traced\n"
        "  shop-req-1: traced\n"
        f"{source}:22: error earnest/no-id: {req}\n"
        f"{source}:26: error earnest/no-id: {scn}\n"
        f"{source}:31: error earnest/other-project: {other}\n"
        "findings: 3, errors: 3\n"
    )


# [utest->earnest-req-10]
def test_a_project_whose_only_requirement_lacks_its_id_still_gets_the_id_to_write(files_repo):
    repo = files_repo(
        {ORDERS: spec(block("Missing", None, None)), ARCHIVED: spec(block("Archived", "shop-req-9", "shop-scn-9"))}
    )
    run = run_earnest(repo, "lint")
    req = "`Missing` has no ID: write `shop-req-10` on the first line under the heading"
    scn = "`Missing works` has no ID: write `shop-scn-10` on the first line under the heading"
    assert run.returncode == 1
    assert_log(
        run.stdout,
        {},
        0,
        [finding("no-id", ORDERS, 9, "Missing", req), finding("no-id", ORDERS, 13, "Missing works", scn)],
    )
    assert run.stderr == (
        "traced 0%, judged 0%, evidenced 0%; requirements: 0\n"
        f"{ORDERS}:9: error earnest/no-id: {req}\n"
        f"{ORDERS}:13: error earnest/no-id: {scn}\n"
        "findings: 2, errors: 2\n"
    )


# [utest->earnest-req-13]
def test_the_report_names_each_requirement_without_a_statement_or_a_scenario(files_repo):
    source = f"openspec/specs/{ODD}/spec.md"
    paid = block("Paid", "shop-req-2", "shop-scn-2", statement="The system accepts a payment.")
    shipped = block("Shipped", "shop-req-3", None, scenario=False)
    repo = files_repo(
        {
            source: spec(PLACED, paid, shipped),
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-2", "shop-req-3"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    pair(repo, "shop-scn-2", "Paid works")
    run = run_earnest(repo, "lint")
    statement = "`shop-req-2` (Paid) has no statement with SHALL or MUST: "
    statement += "write what the system does with the word SHALL or MUST"
    scenario = "`shop-req-3` (Shipped) has no scenario: add a `#### Scenario:` with an ID line"
    uri = f"openspec/specs/{ODD_URI}/spec.md"
    assert run.returncode == 1
    assert_log(
        run.stdout,
        {"shop-req-1": "traced", "shop-req-2": "traced", "shop-req-3": "traced"},
        100,
        [
            finding("no-statement", uri, 22, "shop-req-2", statement),
            finding("no-scenario", uri, 35, "shop-req-3", scenario),
        ],
    )
    assert run.stderr == (
        "traced 100%, judged 0%, evidenced 0%; requirements: 3\n"
        "  shop-req-1: traced\n"
        "  shop-req-2: traced\n"
        "  shop-req-3: traced\n"
        f"{source}:22: error earnest/no-statement: {statement}\n"
        f"{source}:35: error earnest/no-scenario: {scenario}\n"
        "findings: 2, errors: 2\n"
    )
