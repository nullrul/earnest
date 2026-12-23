"""Steps for tests/features/evidence_check.feature: `earnest check` over seeded-change's evidence overlay."""

import json
import os
from types import SimpleNamespace

from pytest_bdd import given, parsers, scenarios, then, when

from earnest import cli, evidence, reporter
from tests.bdd_support import pair
from tests.conftest import FIXTURES, lay_over
from tests.judge_support import answer
from tests.sarif import located, read, record, results, run_earnest, sarif_run, write
from tests.spec_text import SPEC, block, spec
from tests.unit.test_pythonpath import STRONG, WEAK
from tests.unit.test_pythonpath import project as pythonpath_project
from tests.unit.test_unchecked_mutations import ADD, CODE, DECORATOR, REQ, held
from tests.unit.test_unchecked_mutations import STRONG as EXACT_LIMIT
from tests.unit.test_unchecked_mutations import project as unchecked_project
from tests.unit.test_unmutable import LINE, MARK_LINE, answers, mark, passthrough


scenarios("evidence_check.feature")

TESTS = "tests/test_auth.py"


# The steps that change the repository or set the model.


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with a test too weak for its code'),
    target_fixture="repo",
)
def weak_test_repository(fixture_repo, name):
    return lay_over(fixture_repo(name), name, "evidence")


@given(parsers.parse('the judge is the stub model with the canned evidence verdicts of "{name}"'))
def stub_judge_evidence(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{FIXTURES / name / 'evidence-verdicts.json'}")


@given(
    parsers.parse('the coding agent has run earnest check, and "{req}" reached the level evidenced'),
)
def agent_has_run_evidence_check(repo, req):
    run = run_earnest(repo, "check")
    assert run.returncode != 2, run.stderr  # the run happened: a tool that cannot run exits 2
    assert sarif_run(run.stdout)["properties"]["traceLevels"][req] == "evidenced"
    assert record(repo).get("evidence"), "the run wrote no evidence slot"


@when(parsers.parse('the coding agent edits the test of "{req}"'))
def edit_test(repo, req):
    lines = read(repo, TESTS).split("\n")
    tag = lines.index(f"# [utest->{req}]")
    assert lines[tag + 2].startswith("    assert "), lines[tag + 2]  # the tag, the def, then the first assert
    lines[tag + 2] += "  # edited"
    write(repo, TESTS, "\n".join(lines))


# What the log holds.


@then(parsers.parse('the only finding at "{path}" line {line:d} is an earnest/uncovered note'))
def only_uncovered_at(run, path, line):
    found = [(result["ruleId"], result["level"]) for result in results(run) if located(result) == (path, line)]
    assert found == [("earnest/uncovered", "note")]


@then(parsers.re(r'the SARIF log holds an (?P<rule>earnest/\S+) finding at "(?P<path>[^"]+)" line (?P<line>\d+)'))
def finding_at(run, rule, path, line):
    assert (rule, path, int(line)) in [(result["ruleId"], *located(result)) for result in results(run)]


@then(parsers.parse('the level of "{req}" is traced'))
def level_is_traced(run, req):
    assert sarif_run(run.stdout)["properties"]["traceLevels"][req] == "traced"


@then("both notice verdicts are based on the notice and duration bodies only")
def judged_notice(repo, run):
    subject = "checkout-req-2"
    props = sarif_run(run.stdout)["properties"]
    observed = [
        (obs["question"], obs["author"], obs["result"]) for obs in props["observations"] if obs["subject"] == subject
    ]
    assert sorted(observed) == [("implemented", "judge", "satisfied"), ("tested", "judge", "satisfied")]
    parts = record(repo)["judge"]["requirements"][subject]["regions"]
    measured = [part for part in parts if part["type"] == "impl"]
    assert {part["path"] for part in measured} == {"src/checkout/auth.py"}
    lines = {line for part in measured for line in range(part["first"], part["last"] + 1)}
    # Import-time declarations can appear too. Compare the executable bodies of all six functions.
    assert lines & {5, 10, 15, 19, 24, 28} == {15, 19}


@then("the only surviving mutations attributed to the notice are on lines 15 and 19")
def notice_survivors(run):
    survivors = [
        located(item)
        for item in results(run)
        if item["ruleId"] == "earnest/evidence-failed"
        and item["properties"]["observations"][0]["subject"] == "checkout-req-2"
    ]
    assert sorted(survivors) == [("src/checkout/auth.py", 15), ("src/checkout/auth.py", 19)]


@given("the repo maintainer has a previous assessment", target_fixture="previous")
def previous_assessment(repo):
    write(repo, reporter.RECORD, '{"version": 3, "judge": {}, "evidence": {}, "marker": "previous"}\n')
    return (repo / reporter.RECORD).read_bytes()


@when("the coding agent runs earnest check and the mutation runner reports a timeout", target_fixture="run")
def timed_out_mutation(repo, monkeypatch, capsys):
    def timed_out(root, index, levels, *, failing, jest, every):
        assert jest is None
        assert not every
        assert not failing
        assert levels["checkout-req-1"] == "judged"
        mutant = evidence.Mutant("src/checkout/auth.py", 10, "x_count_failed_logins__mutmut_1", 36, "checkout-req-1")
        return evidence.Evidence("mutmut 3.8.0", (), (mutant,))

    monkeypatch.chdir(repo)
    monkeypatch.setattr(evidence, "gather", timed_out)
    code = cli.main(["check"])
    output = capsys.readouterr()
    return SimpleNamespace(returncode=code, stdout=output.out, stderr=output.err)


@then("the diagnostic identifies the incomplete mutation run")
def incomplete_mutation(run):
    assert "timeout" in run.stderr
    assert "src/checkout/auth.py:10" in run.stderr
    assert "incomplete" in run.stderr
    assert not run.stdout


@given("the repo maintainer holds only the legacy evidence key for the rate limit", target_fixture="previous")
def legacy_key(repo):
    pristine = run_earnest(repo, "lint")
    assert pristine.returncode == 0, pristine.stderr
    assert sarif_run(pristine.stdout)["properties"]["traceLevels"]["checkout-req-1"] == "evidenced"
    held = record(repo)
    entry = held["evidence"]["checkout-req-1"]
    entry["key"] = {name: entry["key"][name] for name in ("regions", "tests", "tool")}
    write(repo, reporter.RECORD, json.dumps(held))
    return (repo / reporter.RECORD).read_bytes()


@then("the previous assessment has not changed")
def assessment_unchanged(repo, previous):
    assert (repo / reporter.RECORD).read_bytes() == previous


@given("the repo maintainer has weak and exact tests of the same result with matching BDD cases", target_fixture="repo")
def shared_line(files_repo, monkeypatch):
    source = "src/pkg/value.py"
    tests = "tests/test_value.py"
    verdicts = {
        req: {"implemented": answer(file=source, line=2), "tested": answer(file=tests, line=line)}
        for req, line in [("shop-req-1", 5), ("shop-req-2", 9)]
    }
    repo = files_repo(
        {
            SPEC: spec(
                block("Initial count", "shop-req-1", "shop-scn-1", statement="The initial count SHALL be 1."),
                block("Default count", "shop-req-2", "shop-scn-2", statement="The default count SHALL be 1."),
            ),
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "src/pkg/__init__.py": "",
            source: "def value():\n    return 1\n",
            tests: (
                "from pkg.value import value\n\n"
                "# [utest->shop-req-1]\ndef test_positive():\n    assert value() > 0\n\n"
                "# [utest->shop-req-2]\ndef test_exact():\n    assert value() == 1\n"
            ),
            "stub.json": json.dumps(verdicts),
        }
    )
    imports = "from pkg.value import value"
    # Only the second unit test catches 2 here. In test_bdd_mutations only the second BDD case catches a change.
    pair(repo, "shop-scn-1", "Initial count works", imports=imports, assertion="assert value() > 0")
    pair(repo, "shop-scn-2", "Default count works", imports=imports, assertion="assert value() > 0")
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return repo


@then("only the weak requirement fails, because its own tests detect nothing on the shared line")
def no_own_detection(repo, run):
    assert run.returncode != 2, run.stderr
    levels = sarif_run(run.stdout)["properties"]["traceLevels"]
    assert levels == {"shop-req-1": "judged", "shop-req-2": "evidenced"}
    (finding,) = results(run)
    assert finding["ruleId"] == "earnest/evidence-failed"
    assert located(finding) == ("src/pkg/value.py", 2)
    assert finding["properties"]["observations"][0]["subject"] == "shop-req-1"
    assert "its own linked tests catch none of the 1 mutants" in finding["message"]["text"]
    assert {req: row["result"] for req, row in record(repo)["evidence"].items()} == {
        "shop-req-1": "failed",
        "shop-req-2": "passed",
    }


@given(
    "the coding agent has a project whose exact test runs a comparison under a no mutate pragma", target_fixture="repo"
)
def pragma_project(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = "def limit(n):\n    if n > 10:  # pragma: no mutate\n        return 10\n    return n\n"
    return unchecked_project(tmp_path / "repo", source, EXACT_LIMIT, names="limit")


@given("the coding agent has a project whose exact test runs a line under a no cover pragma", target_fixture="repo")
def no_cover_project(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = "def limit(n):\n    return min(n, 10)  # pragma: no cover\n"
    return unchecked_project(tmp_path / "repo", source, EXACT_LIMIT, names="limit")


@given("the coding agent has a project whose test runs a plain function and a decorated one", target_fixture="repo")
def decorated_project(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = DECORATOR + ADD + "@deco\ndef double(a):\n    return a * 2\n"
    return unchecked_project(tmp_path / "repo", source, "assert add(1) == 2\ndouble(1)", names="add, double")


@given(
    "the coding agent has a project whose test calls a function that only returns its argument", target_fixture="repo"
)
def passthrough_project(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return unchecked_project(tmp_path / "repo", "def same(value):\n    return value\n", "same(1)", names="same")


@then(
    parsers.re(
        r'the log holds an (?P<rule>earnest/\S+) (?P<severity>\w+) at line (?P<line>\d+) of the code that says "(?P<text>.+)"'
    )
)
def finding_says(run, rule, severity, line, text):
    (found,) = [result for result in results(run) if result["ruleId"] == rule]
    assert (found["level"], located(found)) == (severity, (CODE, int(line)))
    assert text in found["message"]["text"]
    assert REQ in found["message"]["text"]


@then("the requirement stays judged")
def stays_judged(repo, run):
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {REQ: "judged"}
    assert held(repo) != "passed"


@given(
    "the coding agent has a project whose package only PYTHONPATH puts on the import path", target_fixture="projects"
)
def pythonpath_projects(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    roots = []
    for name, assertion in (("exact", STRONG), ("none", WEAK)):
        root, outside = tmp_path / name / "repo", tmp_path / name / "outside"
        code = pythonpath_project(root, outside, "src/", "", assertion)
        roots.append((root, os.pathsep.join(["src", str(outside)]), code))
    return roots


@when(
    "the coding agent runs earnest check with an exact test and then with a test that asserts nothing",
    target_fixture="runs",
)
def check_both(projects, monkeypatch):
    found = []
    for root, path, code in projects:
        monkeypatch.setenv("PYTHONPATH", path)
        found.append((run_earnest(root, "check"), code))
    return found


@then("the exact test detects the mutations and the requirement is evidenced with exit 0")
def exact_detects(runs):
    run, _ = runs[0]
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {REQ: "evidenced"}


@then("the other test lets them survive at their line and the check exits 1")
def survivors_remain(runs):
    run, code = runs[1]
    assert run.returncode == 1, run.stderr
    assert [(found["ruleId"], located(found)) for found in results(run)] == [("earnest/evidence-failed", (code, 5))]


@given(
    "the repo maintainer has marked a function that only returns its argument with the printed line and a reason",
    target_fixture="repo",
)
def unmutable_marked(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    repo = passthrough(tmp_path / "repo")
    mark(repo)
    return repo


@when("the coding agent runs earnest check with a judge that confirms the mark", target_fixture="run")
def check_confirmed_mark(repo):
    answers(repo)
    return run_earnest(repo, "check")


@when("the coding agent runs earnest check with a judge that rejects the mark", target_fixture="run")
def check_rejected_mark(repo):
    answers(repo, answer("not-satisfied", file="tests/test_code.py", line=6, reasoning="It asserts nothing."))
    return run_earnest(repo, "check")


@then("a note at the mark says that it cleared the error")
def note_at_mark(run):
    (note,) = results(run)
    assert (note["ruleId"], note["level"], located(note)) == ("earnest/unmutable", "note", (SPEC, MARK_LINE))
    assert "this mark clears the error" in note["message"]["text"]


@when("the coding agent changes the measured code and runs earnest check", target_fixture="run")
def change_marked_code(repo):
    write(repo, CODE, "def same(item):\n    return item\n")
    return run_earnest(repo, "check")


@then("the error prints a new line and a warning at the mark says that it counts for nothing")
def stale_mark(repo, run):
    found = {row["ruleId"]: row for row in results(run)}
    assert set(found) == {"earnest/evidence-failed", "earnest/unmutable-drift"}
    ((_, fresh),) = LINE.findall(found["earnest/evidence-failed"]["message"]["text"])
    assert fresh not in read(repo, SPEC)
    assert located(found["earnest/unmutable-drift"]) == (SPEC, MARK_LINE)
    assert "counts for nothing" in found["earnest/unmutable-drift"]["message"]["text"]
