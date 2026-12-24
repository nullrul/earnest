"""Steps for tests/features/trace_check.feature: `earnest lint` over the broken-links fixture."""

import shutil

from pytest_bdd import given, parsers, scenarios, then, when

from tests.sarif import located, results, rows, run_earnest, run_earnest_apart, sarif_run, write


scenarios("trace_check.feature")

_TAG_RULES = {"earnest/orphaned", "earnest/unread-feature", "earnest/unread-tag"}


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


@given("a copy of a test file and of a feature file, each with a NUL byte", target_fixture="project_findings")
def binary_copies(repo):
    before = results(run_earnest(repo, "lint"))
    for name, copy in (("test_auth.py", "test_copy.py"), ("sign_in.feature", "copy.feature")):
        first, second, rest = (repo / "tests" / name).read_bytes().split(b"\n", 2)
        (repo / "tests" / copy).write_bytes(b"\n".join([first, second, b"\0" + rest]))
    return before


@given(
    "a file of each TypeScript suffix with a tag in a string on line 1 and a tag in a comment on line 2",
    target_fixture="project_findings",
)
def typescript_files(repo):
    before = results(run_earnest(repo, "lint"))
    for suffix in ("ts", "tsx", "mts", "cts"):
        text = 'const s = "// [utest->shop-req-90]";\nconst r = /["`]/; // [utest->shop-req-91]\n'
        write(repo, f"web/read.{suffix}", text)
    return before


@given("a TypeScript file with a tag on line 2 in a comment that Earnest misreads as template text")
def misread_file(repo):
    # A known limit of the reader: the `/` after a type without `;` reads as a division, and the backtick as a template.
    write(repo, "web/misread.ts", "type Names = {}\n/`/.test(name); // [utest->shop-req-92]\n")


@given("these feature files:", target_fixture="project_findings")
@given("these Python files:", target_fixture="project_findings")
@given("these files, which do not parse, each with a tag:", target_fixture="project_findings")
def half_written_files(repo, datatable):
    before = results(run_earnest(repo, "lint"))
    for row in rows(datatable):
        write(repo, row["file"], row["text"].replace("\\n", "\n"))
    return before


@when("the coding agent runs earnest check with an offline judge", target_fixture="check_run")
def agent_runs_check(repo, monkeypatch):
    write(repo, "stub.json", "{}")
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return run_earnest(repo, "check")


@when("the coding agent runs earnest lint twice", target_fixture="runs")
def agent_runs_lint_twice(repo):
    return [run_earnest(repo, "lint"), run_earnest_apart(repo, "lint")]


@then("both runs exit with code 1")
def both_fail(run, check_run):
    assert (run.returncode, check_run.returncode) == (1, 1)


@then("both SARIF logs add only these errors to those of the project:")
@then("both SARIF logs add only these broken and unread tags to those of the project:")
def added_tags(run, check_run, project_findings, datatable):
    expected = [(row["rule"], row["level"], row["file"], int(row["line"]), row["subject"]) for row in rows(datatable)]
    assert [each for each in results(run) if each not in project_findings] == [
        each for each in results(run) if each["ruleId"] in _TAG_RULES and each not in project_findings
    ]
    for done in (run, check_run):
        added = [each for each in results(done) if each["ruleId"] in _TAG_RULES and each not in project_findings]
        assert sorted(
            (each["ruleId"], each["level"], *located(each), each["properties"]["observations"][0]["subject"])
            for each in added
        ) == sorted(expected)


@then("the report adds only these findings to those of the project:")
def added_findings(run, project_findings, datatable):
    added = [each for each in results(run) if each not in project_findings]
    assert sorted(
        (each["ruleId"], each["level"], *located(each), each["properties"]["observations"][0]["subject"])
        for each in added
    ) == [(row["rule"], row["level"], row["file"], int(row["line"]), row["subject"]) for row in rows(datatable)]


@then("the report adds a link to each of these tags to the findings of the project:")
def broken_files_are_read(run, project_findings, datatable):
    # No spec defines the ID, so a tag that is read as a link is an orphaned one.
    found = results(run)
    added = [each for each in found if each not in project_findings]
    assert [each for each in found if each in project_findings] == project_findings
    assert [(each["ruleId"], *located(each)) for each in added] == [
        ("earnest/orphaned", row["file"], int(row["line"])) for row in rows(datatable)
    ]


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
