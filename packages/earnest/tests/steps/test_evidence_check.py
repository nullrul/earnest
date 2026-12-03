"""Steps for tests/features/evidence_check.feature: `earnest check --evidence` over seeded-change's evidence overlay."""

from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import FIXTURES, commit_on_main
from tests.sarif import located, read, record, results, run_earnest, sarif_run, write


scenarios("evidence_check.feature")

TESTS = "tests/test_auth.py"


# The steps that change the repository or set the model.


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with a test too weak for its code'),
    target_fixture="repo",
)
def weak_test_repository(fixture_repo, name):
    return commit_on_main(fixture_repo(name), name, "evidence")


@given(parsers.parse('the judge is the stub model with the canned evidence verdicts of "{name}"'))
def stub_judge_evidence(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{FIXTURES / name / 'evidence-verdicts.json'}")


@given(
    parsers.parse('the coding agent has run earnest check --evidence, and "{req}" reached the level evidenced'),
)
def agent_has_run_evidence_check(repo, req):
    run = run_earnest(repo, "check", "--evidence")
    assert run.returncode != 2, run.stderr  # the run happened: a tool that cannot run exits 2
    assert sarif_run(run.stdout)["properties"]["traceLevels"][req] == "evidenced"
    assert record(repo).get("evidence"), "the run wrote no evidence slot"


@when("the coding agent runs earnest check --evidence", target_fixture="run")
def agent_runs_evidence_check(repo):
    return run_earnest(repo, "check", "--evidence")


@when(parsers.parse('the coding agent edits the test of "{req}"'))
def edit_test(repo, req):
    lines = read(repo, TESTS).split("\n")
    tag = lines.index(f"# [utest->{req}]")
    assert lines[tag + 2].startswith("    assert "), lines[tag + 2]  # the tag, the def, then the first assert
    lines[tag + 2] += "  # edited"
    write(repo, TESTS, "\n".join(lines))


# What the log holds.


@then(parsers.parse('the SARIF log holds no finding at "{path}" line {line:d}'))
def no_finding_at(run, path, line):
    assert (path, line) not in [located(result) for result in results(run)]


@then(parsers.re(r'the SARIF log holds an (?P<rule>earnest/\S+) finding at "(?P<path>[^"]+)" line (?P<line>\d+)'))
def finding_at(run, rule, path, line):
    assert (rule, path, int(line)) in [(result["ruleId"], *located(result)) for result in results(run)]


@then(parsers.re(r"the SARIF log holds no (?P<rule>earnest/\S+) finding"))
def no_rule_finding(run, rule):
    assert rule not in [result["ruleId"] for result in results(run)]


@then(parsers.parse('the level of "{req}" is traced'))
def level_is_traced(run, req):
    assert sarif_run(run.stdout)["properties"]["traceLevels"][req] == "traced"
