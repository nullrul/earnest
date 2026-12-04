"""Steps for tests/features/spec_lint.feature: `earnest check` over small projects that each scenario builds."""

from pytest_bdd import given, parsers, scenarios, then, when

from tests.sarif import located, results, run_earnest, sarif_run, write
from tests.spec_text import block, code, spec


scenarios("spec_lint.feature")

SPEC = "openspec/specs/orders/spec.md"


# The steps that build a project.


@given(
    "the repo maintainer's project has main specs in two capability folders, one of them inside another folder",
    target_fixture="repo",
)
def specs_in_nested_folders(files_repo):
    return files_repo(
        {
            "openspec/specs/billing/spec.md": spec(block("Charge", "shop-req-1~1", "shop-scn-1~1")),
            "openspec/specs/billing/refunds/spec.md": spec(block("Refund", "shop-req-2~1", "shop-scn-2~1")),
        }
    )


@given("every requirement has an ID, and code and a unit test that name it")
def code_and_tests_name_both(repo):
    write(repo, "src/billing.py", code("impl", "shop-req-1~1", "shop-req-2~1"))
    write(repo, "tests/test_billing.py", code("utest", "shop-req-1~1", "shop-req-2~1"))


@given(
    "the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID",
    target_fixture="repo",
)
def specs_with_each_kind_of_broken_id(files_repo):
    return files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1~1", "shop-scn-1~1"),
                block("Missing", None, None),
                block("Malformed", "shop-req-3", "shop-scn-3"),
                block("Repeated", "shop-req-1~2", "shop-scn-1~2"),
                block("Foreign", "other-req-5~1", "other-scn-5~1"),
                block("No test", "shop-req-6~1", "shop-scn-6~1"),
                block("No code", "shop-req-7~1", "shop-scn-7~1"),
            )
        }
    )


@given("one requirement that no code names, and one that no unit test names")
def one_without_code_and_one_without_a_test(repo):
    write(repo, "src/orders.py", code("impl", "shop-req-1~1", "other-req-5~1", "shop-req-6~1"))
    write(repo, "tests/test_orders.py", code("utest", "shop-req-1~1", "other-req-5~1", "shop-req-7~1"))


@given("the repo maintainer's main specs hold two requirements without an ID", target_fixture="repo")
def two_requirements_without_an_id(files_repo):
    return files_repo(
        {
            SPEC: spec(
                block("Placed", "shop-req-1~1", "shop-scn-1~1"),
                block("First", None, "shop-scn-2~1"),
                block("Second", None, "shop-scn-3~1"),
            ),
            "src/orders.py": code("impl", "shop-req-1~1"),
            "tests/test_orders.py": code("utest", "shop-req-1~1"),
        }
    )


@given("the highest requirement number in the project is in an archived change")
def highest_number_is_archived(repo):
    archived = block("Archived", "shop-req-9~1", "shop-scn-9~1")
    write(repo, "openspec/changes/archive/2026-01-01-add-orders/specs/orders/spec.md", spec(archived))


@given(
    "the repo maintainer has written `Needs: impl, itest` in a requirement that has code and a unit test",
    target_fixture="repo",
)
def needs_line_without_a_unit_test(files_repo):
    return files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1~1", "shop-scn-1~1", keys=("Needs: impl, itest",))),
            "src/orders.py": code("impl", "shop-req-1~1"),
            "tests/test_orders.py": code("utest", "shop-req-1~1"),
        }
    )


@given(
    "the repo maintainer has raised a requirement's revision, and its code and its test still name the old one",
    target_fixture="repo",
)
def revision_raised(files_repo):
    return files_repo(
        {
            SPEC: spec(block("Placed", "shop-req-1~2", "shop-scn-1~1")),
            "src/orders.py": code("impl", "shop-req-1~1"),
            "tests/test_orders.py": code("utest", "shop-req-1~1"),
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
                block("Placed", "shop-req-1~1", "shop-scn-1~1", statement="The system accepts an order."),
                block("Cancelled", "shop-req-2~1", None, scenario=False),
            ),
            "src/orders.py": code("impl", "shop-req-1~1", "shop-req-2~1"),
            "tests/test_orders.py": code("utest", "shop-req-1~1", "shop-req-2~1"),
        }
    )


@given("the CI pipeline starts in a folder that has code and no `openspec/` folder", target_fixture="repo")
def code_without_openspec(files_repo):
    return files_repo({"src/orders.py": code("impl", "shop-req-1~1")})


@given(
    "the repo maintainer's project has no main spec yet, and one open change that holds only a proposal",
    target_fixture="repo",
)
def only_a_proposal(files_repo):
    return files_repo({"openspec/changes/add-orders/proposal.md": "# Add orders\n\nTake orders.\n"})


@when("the CI pipeline runs earnest check", target_fixture="run")
def pipeline_runs_check(repo):
    return run_earnest(repo, "check")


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


@then("the check writes no SARIF log")
def writes_no_log(run):
    assert run.stdout == ""


@then("stderr says that the folder has no OpenSpec specs or changes")
def stderr_says_no_specs(run):
    assert "no OpenSpec specs or changes" in run.stderr


@then(parsers.parse("the summary counts {count:d} requirements"))
def summary_counts(run, count):
    assert run.stderr.splitlines()[0].endswith(f"requirements: {count}")
