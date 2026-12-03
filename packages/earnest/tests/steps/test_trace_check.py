"""Steps for tests/features/trace_check.feature: `earnest check` over the broken-links fixture."""

import shutil

from pytest_bdd import given, parsers, scenarios, then, when

from tests.sarif import located, rows, run_earnest, sarif_run, write


scenarios("trace_check.feature")


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with a broken link of every kind'),
    target_fixture="repo",
)
def maintainer_repository(fixture_repo, name):
    return fixture_repo(name)


@given("the project's code is also in each of these folders:")
def code_copied_into(repo, datatable):
    for row in rows(datatable):
        shutil.copytree(repo / "src", repo / row["folder"] / "src")
        if row["kind"] == "virtual environment":
            write(repo, f"{row['folder']}/pyvenv.cfg", "home = /usr/bin\n")
        elif row["kind"] == "nested project":
            write(repo, f"{row['folder']}/openspec/config.yaml", "schema: spec-driven\n")


@when("the coding agent runs earnest check twice", target_fixture="runs")
def agent_runs_check_twice(repo):
    return [run_earnest(repo, "check"), run_earnest(repo, "check")]


@then("every finding carries the trace observation behind it")
def observations(run):
    for result in sarif_run(run.stdout)["results"]:
        (observation,) = result["properties"]["observations"]
        assert observation["method"] == "trace"
        assert observation["result"] == result["ruleId"].removeprefix("earnest/")
        assert observation["location"] == result["locations"][0]["physicalLocation"]
        assert f"`{observation['subject']}`" in result["message"]["text"]


@then("each finding at these places names its fix:")
def findings_name_fix(run, datatable):
    results = sarif_run(run.stdout)["results"]
    for row in rows(datatable):
        texts = [r["message"]["text"] for r in results if located(r) == (row["file"], int(row["line"]))]
        assert any(row["fix"] in text for text in texts), (row, texts)


@then("each untraced requirement has a located finding that names it")
def untraced_have_reasons(run):
    run_log = sarif_run(run.stdout)
    for requirement, level in run_log["properties"]["traceLevels"].items():
        if level == "untraced":
            assert any(f"`{requirement}`" in result["message"]["text"] for result in run_log["results"]), requirement


@then(parsers.parse("the SARIF log gives the traced percentage as {percent:d}"))
def traced_percentage(run, percent):
    assert sarif_run(run.stdout)["properties"]["percentages"]["traced"] == percent


@then("the check exits with code 1, with the SARIF log on stdout")
def exits_with_code_1(run):
    assert run.returncode == 1, run.stderr
    assert sarif_run(run.stdout)["results"]
