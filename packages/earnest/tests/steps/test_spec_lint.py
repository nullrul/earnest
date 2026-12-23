"""Steps for tests/features/spec_lint.feature: `earnest lint` over small projects that each scenario builds."""

from shutil import copytree
from unittest.mock import patch

from pytest_bdd import given, parsers, scenarios, then, when

from earnest import cli, coverage, judge
from tests.bdd_support import pair
from tests.conftest import lay_over
from tests.open_changes_support import (
    delta,
    invoke,
    item,
    main,
    offline,
    rename_section,
    section,
    snapshot_files,
    tasks,
)
from tests.sarif import located, read, results, rows, run_earnest, sarif_run, write
from tests.spec_text import block, code, spec


scenarios("spec_lint.feature")

SPEC = "openspec/specs/orders/spec.md"
RECORD = ".earnest/assessment.json"


# The steps that build a project.


@given(
    "the repo maintainer's project has main specs in two capability folders, one of them inside another folder",
    target_fixture="repo",
)
def specs_in_nested_folders(files_repo):
    return files_repo(
        {
            "openspec/specs/billing/spec.md": spec(block("Charge", "shop-req-1", "shop-scn-1")),
            "openspec/specs/billing/refunds/spec.md": spec(block("Refund", "shop-req-2", "shop-scn-2")),
        }
    )


@given("every requirement has an ID and a unit test that names it")
def both_requirements_have_tests(repo):
    write(repo, "src/billing.py", "def place():\n    return True\n")
    write(repo, "tests/test_billing.py", code("utest", "shop-req-1", "shop-req-2"))
    pair(repo, "shop-scn-1", "Charge works")
    pair(repo, "shop-scn-2", "Refund works")


@given(
    "the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID",
    target_fixture="repo",
)
def specs_with_each_kind_of_broken_id(files_repo):
    return files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1", "shop-scn-1"),
                block("Missing", None, None),
                block("Repeated", "shop-req-1", "shop-scn-1"),
                block("Foreign", "other-req-5", "other-scn-5"),
                block("No test", "shop-req-6", "shop-scn-6"),
            )
        }
    )


@given("a requirement that no unit test names")
def missing_unit_test(repo):
    write(repo, "src/orders.py", "def place():\n    return True\n")
    write(repo, "tests/test_orders.py", code("utest", "shop-req-1", "other-req-5"))
    pair(repo, "shop-scn-6", "No test works")


@given("the repo maintainer's main specs hold two requirements without an ID", target_fixture="repo")
def two_requirements_without_an_id(files_repo):
    repo = files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1", "shop-scn-1"),
                block("First", None, "shop-scn-2"),
                block("Second", None, "shop-scn-3"),
            ),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    pair(repo, "shop-scn-2", "First works")
    pair(repo, "shop-scn-3", "Second works")
    return repo


@given("the highest requirement number in the project is in an archived change")
def highest_number_is_archived(repo):
    archived = block("Archived", "shop-req-9", "shop-scn-9")
    write(repo, "openspec/changes/archive/2026-01-01-add-orders/specs/orders/spec.md", spec(archived))


@given(
    "the repo maintainer has written `Needs: itest` in a requirement that has code and a unit test",
    target_fixture="repo",
)
def needs_line_without_a_unit_test(files_repo):
    repo = files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1", "shop-scn-1", keys=("Needs: itest",))),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    return repo


@given(
    "the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no scenario",
    target_fixture="repo",
)
def no_statement_and_no_scenario(files_repo):
    repo = files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1", "shop-scn-1", statement="The system accepts an order."),
                block("Cancelled", "shop-req-2", None, scenario=False),
            ),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-2"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    return repo


@given("the CI pipeline starts in a folder that has code and no `openspec/` folder", target_fixture="repo")
def code_without_openspec(files_repo):
    return files_repo({"src/orders.py": "def place():\n    return True\n"})


@given(
    "the repo maintainer's project has no main spec yet, and one open change that holds only a proposal",
    target_fixture="repo",
)
def only_a_proposal(files_repo):
    return files_repo({"openspec/changes/add-orders/proposal.md": "# Add orders\n\nTake orders.\n"})


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with overrides'),
    target_fixture="repo",
)
def maintainer_repository(fixture_repo, name):
    return lay_over(fixture_repo(name), name, "override")


@given("the coding agent has run earnest check", target_fixture="record_before")
def agent_has_run_check(repo):
    """Run the check once, and return the bytes of the record it left, or None when it left none."""
    run = run_earnest(repo, "check")
    assert run.returncode != 2, run.stderr  # the run happened: a tool that cannot run exits 2
    path = repo / RECORD
    return path.read_bytes() if path.exists() else None


@given("no EARNEST_JUDGE is set")
def no_judge_is_set(monkeypatch):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)


@when("the CI pipeline runs earnest lint", target_fixture="run")
def pipeline_runs_lint(repo):
    return run_earnest(repo, "lint")


# What the log and the summary hold.


@then("the SARIF log holds no finding")
def no_finding(run):
    assert results(run) == []


@then("the SARIF log gives every requirement the level traced")
def every_requirement_traced(run):
    levels = sarif_run(run.stdout)["properties"]["traceLevels"]
    assert levels
    assert set(levels.values()) == {"traced"}


@then(parsers.parse('the finding at "{path}" line {line:d} says "{text}"'))
def finding_says(run, path, line, text):
    messages = [result["message"]["text"] for result in results(run) if located(result) == (path, line)]
    assert any(text in message for message in messages), messages


@then("the assessment record is the same as before the run")
def record_is_unchanged(repo, record_before):
    assert record_before is not None, "earnest check wrote no assessment record"
    assert (repo / RECORD).read_bytes() == record_before


@then("the check writes no SARIF log")
def writes_no_log(run):
    assert run.stdout == ""


@then("stderr says that the folder has no OpenSpec specs or changes")
def stderr_says_no_specs(run):
    assert "no OpenSpec specs or changes" in run.stderr


@then(parsers.parse("the summary counts {count:d} requirements"))
def summary_counts(run, count):
    assert run.stderr.splitlines()[0].endswith(f"requirements: {count}")


@given("the repo maintainer has a linked test that passes without running production code", target_fixture="repo")
def no_production_hits(files_repo, monkeypatch):
    repo = files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1", "shop-scn-1")),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": "# [utest->shop-req-1]\ndef test_example():\n    assert 2 + 2 == 4\n",
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "stub.json": "{}",
        }
    )
    pair(repo, "shop-scn-1", "Placed works", imports="from orders import place", assertion="assert place() is True")
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return repo


@when("the coding agent confirms the link with lint and runs earnest check", target_fixture="run")
def check_after_lint(repo):
    lint = run_earnest(repo, "lint")
    assert lint.returncode == 0, lint.stderr
    assert sarif_run(lint.stdout)["properties"]["traceLevels"] == {"shop-req-1": "traced"}
    return run_earnest(repo, "check")


# One direct BDD tag per spec scenario.


ORDER_CASE = "tests/shop_scn_1.feature"
REFUNDS = "openspec/specs/refunds/spec.md"


@given("the repo maintainer has a unit-tested requirement with no BDD match")
def unmatched_spec(tmp_path):
    offline(tmp_path, 1, matches={})
    write(tmp_path, SPEC, main(item(1)))


@given("one BDD scenario names an undefined ID and another is in a file with no tags")
def unmatched_features(tmp_path):
    pair(tmp_path, "shop-scn-9", "Unlisted count")
    write(tmp_path, "tests/untagged.feature", "Feature: Orders\n\n  Scenario: Count 1 works\n    Then the count is 1\n")


@when("the coding agent runs lint and check with a recording offline judge", target_fixture="link_runs")
def check_both_directions(tmp_path, capsys):
    before = snapshot_files(tmp_path, ".")
    lint = invoke(tmp_path, capsys, "lint")
    assert snapshot_files(tmp_path, ".") == before
    return lint, invoke(tmp_path, capsys, "check")


@then("both reports locate exactly these link errors:")
@then("both reports locate exactly these errors:")
def missing_pair_findings(link_runs, datatable):
    expected = sorted((row["rule"], "error", row["file"], int(row["line"])) for row in rows(datatable))
    for run in link_runs:
        assert sorted((r["ruleId"], r["level"], *located(r)) for r in run.results) == expected, run.err


@then("both explain how to repair each scenario link")
def missing_pair_repairs(link_runs):
    for run in link_runs:
        findings = {result["ruleId"]: result for result in run.results}
        gap = findings["earnest/gap"]["message"]["text"]
        assert "Count 1 works" in gap
        assert "@shop-scn-1" in gap
        orphan = findings["earnest/orphaned"]
        assert orphan["properties"]["observations"][0]["subject"] == "shop-scn-9"
        advice = orphan["message"]["text"]
        assert "shop-scn-9" in advice
        assert "use the ID of an existing spec scenario" in advice
        missing = findings["earnest/no-id"]["message"]["text"]
        assert "Count 1 works" in missing
        assert "@shop-scn-1" in missing


@then("both exit 1 with the requirement untraced and no judgement")
def blocked_by_link(link_runs):
    for run, measurements in zip(link_runs, (0, 1), strict=True):
        assert run.code == 1, run.err
        assert run.levels == {"shop-req-1": "untraced"}
        assert run.measurements == measurements
        assert run.judgements == run.mutations == 0
        assert run.questions == run.observations == []
        assert run.before is run.after is None


@given("the coding agent has separate projects with a repeated BDD claim, two IDs on one case and a repeated spec ID")
def conflicting_claims(tmp_path):
    for kind in ("features", "tags", "specs"):
        root = tmp_path / kind
        numbers = (1,) if kind == "features" else (1, 2)
        offline(root, *numbers, matches={1: "Count works"})
        write(root, SPEC, main(item(1, title="Count works")))
        write(root, delta("preview"), rename_section("Count 1", "Order count"))
    first = read(tmp_path / "features", ORDER_CASE)
    write(tmp_path / "features", "tests/another.feature", first)
    write(tmp_path / "tags", REFUNDS, main(item(2, title="Count works")))
    write(tmp_path / "tags", ORDER_CASE, first.replace("@shop-scn-1", "@shop-scn-1\n  @shop-scn-2"))
    write(tmp_path / "specs", REFUNDS, main(item(2, title="Count works").replace("shop-scn-2", "shop-scn-1")))


@when("the agent runs earnest lint in each project", target_fixture="conflicts")
def lint_each_conflict(tmp_path, capsys):
    return {
        kind: invoke(tmp_path / kind, capsys, "lint", "--change", "preview") for kind in ("features", "tags", "specs")
    }


@then("lint exits 1 and locates both sides of each conflict")
def duplicate_locations(conflicts):
    locations = {
        "features": [(ORDER_CASE, 3), ("tests/another.feature", 3)],
        "tags": [(ORDER_CASE, 3), (ORDER_CASE, 4)],
        "specs": [(SPEC, 15), (REFUNDS, 15)],
    }
    for kind, expected in locations.items():
        run = conflicts[kind]
        assert run.code == 1, run.err
        duplicates = [r for r in run.results if r["ruleId"] == "earnest/duplicate" and r["level"] == "error"]
        assert duplicates, run.err
        for path, line in expected:
            assert any(located(r) == (path, line) or f"{path}:{line}" in r["message"]["text"] for r in duplicates), (
                run.err
            )


@then("none of the conflicting claims traces a parent requirement")
def no_ambiguous_match(conflicts):
    for run in conflicts.values():
        assert run.props["requirements"]
        assert all(t["kind"] != "bdd" for req in run.props["requirements"] for t in req["tests"])
    assert conflicts["features"].levels == {"shop-req-1": "untraced"}
    for kind in ("tags", "specs"):
        assert conflicts[kind].levels == {"shop-req-1": "untraced", "shop-req-2": "untraced"}


@given("the coding agent has an unfinished selected addition with a matching BDD scenario")
def linked_addition(tmp_path):
    root = tmp_path / "original"
    offline(root, 1, matches={1: "Count 1 works"})
    write(root, delta("add"), section("ADDED", item(1)))
    write(root, tasks("add"), "- [ ] Finish the counter\n")


@when("the agent lints separate copies with these changes to the BDD scenario:", target_fixture="incorrect")
def lint_bad_claims(tmp_path, capsys, datatable):
    original = tmp_path / "original"
    args = ("lint", "--change", "add")
    control = invoke(original, capsys, *args)
    assert control.code == 0, control.err
    assert not control.results, control.err
    assert control.levels == {"shop-req-1": "traced"}
    feature = read(original, ORDER_CASE)
    runs = []
    for index, row in enumerate(rows(datatable)):
        root = copytree(original, tmp_path / str(index))
        assert feature.count(row["original"]) == 1
        write(root, ORDER_CASE, feature.replace(row["original"], row["replacement"]))
        runs.append((row, invoke(root, capsys, *args)))
    return runs


@then("lint locates each broken claim and the missing match as errors")
def invalid_claims_are_errors(incorrect):
    for row, run in incorrect:
        assert sorted((r["ruleId"], r["level"], *located(r)) for r in run.results) == sorted(
            [(row["rule"], "error", ORDER_CASE, int(row["line"])), ("earnest/gap", "error", delta("add"), 9)]
        ), run.err
        gap = next(r for r in run.results if r["ruleId"] == "earnest/gap")
        assert "@shop-scn-1" in gap["message"]["text"]
        assert not run.props.get("pending")
        assert run.props["requirements"][0]["tests"] == [{"kind": "utest", "path": "tests/test_1.py", "line": 3}]


@then("each copy exits 1 with the added requirement untraced")
def bad_links_block_tracing(incorrect):
    for _, run in incorrect:
        assert run.code == 1, run.err
        assert run.levels == {"shop-req-1": "untraced"}


@given("the repo maintainer has two unit-tested capabilities with identical scenario titles and distinct IDs")
def same_title(tmp_path):
    offline(tmp_path, 1, 2, matches={1: "Count works", 2: "Count works"})
    write(tmp_path, SPEC, main(item(1, title="Count works")))
    write(tmp_path, REFUNDS, main(item(2, title="Count works")))
    write(tmp_path, delta("preview"), rename_section("Count 1", "Order count"))


@given("each BDD scenario has its own matching ID and title alongside an unrelated tag")
def same_title_pairs(tmp_path):
    for scenario_id in ("shop-scn-1", "shop-scn-2"):
        path = f"tests/{scenario_id.replace('-', '_')}.feature"
        write(tmp_path, path, read(tmp_path, path).replace(f"@{scenario_id}", f"@smoke @{scenario_id}"))


@given("excluded generated folders and a nested project contain copies of the BDD scenarios")
def excluded_features(tmp_path):
    write(tmp_path, f"nested/{SPEC}", main(item(1, title="Count works")))
    for folder in ("build", "dist", "node_modules", "mutants", "nested"):
        for feature in (ORDER_CASE, "tests/shop_scn_2.feature"):
            write(tmp_path, f"{folder}/{feature}", read(tmp_path, feature))


@when("the CI pipeline runs earnest lint without a judge", target_fixture="read_only_lint")
def lint_without_a_judge(tmp_path, capsys, monkeypatch):
    before = snapshot_files(tmp_path, ".")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    with (
        patch.object(coverage, "discover", wraps=coverage.discover) as measured,
        patch.object(judge, "load_model") as loaded,
    ):
        status = cli.main(["lint"])
        original = capsys.readouterr()
        preview = cli.main(["lint", "--change", "preview"])
    loaded.assert_not_called()
    output = capsys.readouterr()
    assert preview == 0, output.err
    owners = sarif_run(output.out)["properties"]["requirements"]
    assert {req["id"]: [t for t in req["tests"] if t["kind"] == "bdd"] for req in owners} == {
        f"shop-req-{n}": [
            {"kind": "bdd", "scenarioId": f"shop-scn-{n}", "path": f"tests/shop_scn_{n}.feature", "line": 3}
        ]
        for n in (1, 2)
    }
    return status, original, measured.call_count, before


@then("lint traces both requirements without findings and exits 0")
def both_cases_traced(read_only_lint):
    status, output, _, _ = read_only_lint
    assert status == 0, output.err
    run = sarif_run(output.out)
    assert run["results"] == []
    assert run["properties"]["traceLevels"] == {"shop-req-1": "traced", "shop-req-2": "traced"}


@then("lint runs no tests and leaves the project unchanged")
def project_unchanged(tmp_path, read_only_lint):
    _, _, measurements, before = read_only_lint
    assert measurements == 0
    assert snapshot_files(tmp_path, ".") == before


# What a code fence or an HTML comment hides from a reader.


@given(
    "the repo maintainer has a unit-tested requirement with `Needs: utest, itest` inside an HTML comment",
    target_fixture="repo",
)
def needs_line_in_a_comment(files_repo):
    keys = ("<!--", "Needs: utest, itest", "-->")
    repo = files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1", "shop-scn-1", keys=keys)),
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    return repo


@given(
    "the repo maintainer's main specs hold a requirement whose only SHALL is inside an HTML comment",
    target_fixture="repo",
)
def shall_in_a_comment(files_repo):
    commented = "The system accepts an order. <!-- It SHALL accept two. -->"
    repo = files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1", "shop-scn-1", statement=commented)),
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-2"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    return repo


@given("another requirement has a SHALL in its text and a MUST in a comment")
def shall_beside_a_comment(repo):
    stated = "The system SHALL refund an order. <!-- It MUST refund two. -->"
    write(repo, REFUNDS, spec(block("Refunded", "shop-req-2", "shop-scn-2", statement=stated)))
    pair(repo, "shop-scn-2", "Refunded works")


@given("the repo maintainer has two main specs that each open a code fence above their requirements and never close it")
def fences_above_requirements(tmp_path):
    offline(tmp_path, matches={})
    write(tmp_path, SPEC, "# orders\n\n```\n\n## Requirements\n\n" + item(1))
    write(tmp_path, REFUNDS, "# refunds\n\n```\n\n## Requirements\n\n" + item(2))


@given("one of the two fences is inside a leading `---` block")
def fence_in_front_matter(tmp_path):
    write(tmp_path, REFUNDS, "---\nnote: |\n  ```\n---\n\n## Requirements\n\n" + item(2))


@given("the coding agent has a selected change whose code fence opens above a removal and never closes")
def fence_above_a_removal(tmp_path):
    offline(tmp_path, 1)
    write(tmp_path, SPEC, main(item(1)))
    write(tmp_path, delta("preview"), "```\n" + section("REMOVED", "### Requirement: Count 1"))


@when(
    "the coding agent runs both commands with the change selected and a recording offline judge",
    target_fixture="link_runs",
)
def check_the_change(tmp_path, capsys):
    return tuple(invoke(tmp_path, capsys, command, "--change", "preview") for command in ("lint", "check"))


@then("both exit 1 with no test run and no judgement")
def blocked_by_fence(link_runs):
    for run in link_runs:
        assert run.code == 1, run.err
        assert run.measurements == run.judgements == run.mutations == 0
        assert run.questions == run.observations == []
        assert run.before is run.after is None


@given(
    "the repo maintainer has a requirement with one scenario whose steps are all inside an HTML comment",
    target_fixture="repo",
)
def steps_in_a_comment(files_repo):
    written = block("Placed", "shop-req-1", "shop-scn-1")
    steps = "- **WHEN** a member acts\n- **THEN** the system answers"
    repo = files_repo(
        {
            SPEC: spec(written.replace(steps, f"<!--\n{steps}\n-->")),
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )
    pair(repo, "shop-scn-1", "Placed works")
    return repo


@given("the repo maintainer has a main spec with a requirement between two list items that open a code fence")
def fences_on_list_markers(tmp_path):
    offline(tmp_path, 1)
    fence = "- ```\n  an example\n  ```\n\n"
    write(tmp_path, SPEC, main(item(1) + fence + item(2) + fence))


@given("the repo maintainer has a main spec with a requirement between two list items that hold an unpaired marker")
def unpaired_markers_in_list_items(tmp_path):
    offline(tmp_path, 1)
    example = "- an example\n\n  ```\n\n"
    write(tmp_path, SPEC, main(item(1) + example + item(2) + example))


@given("the coding agent has a selected change with a fence in a list item whose closing marker is not indented")
def closing_marker_outside_its_list_item(tmp_path):
    offline(tmp_path, 1, 2)
    write(tmp_path, SPEC, main(item(1)))
    write(tmp_path, delta("preview"), section("ADDED", item(2)) + "- an example\n\n  ```\n  a\n```\n")


@given("a later code fence without indentation holds a removal")
def removal_in_a_later_fence(tmp_path):
    path = tmp_path / delta("preview")
    removal = section("REMOVED", "### Requirement: Count 1")
    path.write_text(f"{path.read_text()}```\n{removal}```\n```\nb\n```\n")
