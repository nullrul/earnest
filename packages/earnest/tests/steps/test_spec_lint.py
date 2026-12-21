"""Steps for tests/features/spec_lint.feature: `earnest lint` over small projects that each scenario builds."""

from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import lay_over
from tests.sarif import located, results, run_earnest, sarif_run, write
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


@given("the repo maintainer's main specs hold two requirements without an ID", target_fixture="repo")
def two_requirements_without_an_id(files_repo):
    return files_repo(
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


@given("the highest requirement number in the project is in an archived change")
def highest_number_is_archived(repo):
    archived = block("Archived", "shop-req-9", "shop-scn-9")
    write(repo, "openspec/changes/archive/2026-01-01-add-orders/specs/orders/spec.md", spec(archived))


@given(
    "the repo maintainer has written `Needs: itest` in a requirement that has code and a unit test",
    target_fixture="repo",
)
def needs_line_without_a_unit_test(files_repo):
    return files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1", "shop-scn-1", keys=("Needs: itest",))),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": code("utest", "shop-req-1"),
        }
    )


@given(
    "the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no scenario",
    target_fixture="repo",
)
def no_statement_and_no_scenario(files_repo):
    return files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1", "shop-scn-1", statement="The system accepts an order."),
                block("Cancelled", "shop-req-2", None, scenario=False),
            ),
            "src/orders.py": "def place():\n    return True\n",
            "tests/test_orders.py": code("utest", "shop-req-1", "shop-req-2"),
        }
    )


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
            "stub.json": "{}",
        }
    )
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return repo


@when("the coding agent confirms the link with lint and runs earnest check", target_fixture="run")
def check_after_lint(repo):
    lint = run_earnest(repo, "lint")
    assert lint.returncode == 0, lint.stderr
    assert sarif_run(lint.stdout)["properties"]["traceLevels"] == {"shop-req-1": "traced"}
    return run_earnest(repo, "check")
