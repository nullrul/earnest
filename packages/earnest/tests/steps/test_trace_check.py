"""Steps for tests/features/trace_check.feature: `earnest lint` over the broken-links fixture."""

import shutil

from pytest_bdd import given, parsers, scenarios, then, when

from tests.sarif import located, rows, run_earnest, run_earnest_apart, sarif_run, write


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
        shutil.copytree(repo / "tests", repo / row["folder"] / "tests")
        if row["kind"] == "virtual environment":
            write(repo, f"{row['folder']}/pyvenv.cfg", "home = /usr/bin\n")
        elif row["kind"] == "nested project":
            write(repo, f"{row['folder']}/openspec/config.yaml", "schema: spec-driven\n")


@given("a copy of a test file and of a feature file, each with a NUL byte", target_fixture="without_copies")
def binary_copies(repo):
    before = run_earnest(repo, "lint").stdout
    for name, copy in (("test_auth.py", "test_copy.py"), ("sign_in.feature", "copy.feature")):
        (repo / "tests" / copy).write_bytes((repo / "tests" / name).read_bytes() + b"\0")
    return before


@when("the coding agent runs earnest lint twice", target_fixture="runs")
def agent_runs_lint_twice(repo):
    return [run_earnest(repo, "lint"), run_earnest_apart(repo, "lint")]


@then("the SARIF log is the same as without the copies")
def same_log(run, without_copies):
    assert run.stdout == without_copies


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


@then("each untraced requirement has a located finding for itself or its unpaired scenario")
def untraced_have_reasons(run):
    log = sarif_run(run.stdout)
    expected = {
        "shop-req-1": ("shop-scn-1", "tests/sign_in.feature", 3),
        "shop-req-2": ("shop-req-2", "openspec/specs/sign-in/spec.md", 26),
        "shop-req-5": ("shop-req-5", "openspec/specs/sign-in/spec.md", 41),
    }
    assert {req for req, level in log["properties"]["traceLevels"].items() if level == "untraced"} == expected.keys()
    for subject, file, line in expected.values():
        assert any(
            located(result) == (file, line) and f"`{subject}`" in result["message"]["text"] for result in log["results"]
        ), subject


@then(parsers.parse("the SARIF log gives the traced percentage as {percent:d}"))
def traced_percentage(run, percent):
    assert sarif_run(run.stdout)["properties"]["percentages"]["traced"] == percent


@then("the check exits with code 1, with the SARIF log on stdout")
def exits_with_code_1(run):
    assert run.returncode == 1, run.stderr
    assert sarif_run(run.stdout)["results"]
