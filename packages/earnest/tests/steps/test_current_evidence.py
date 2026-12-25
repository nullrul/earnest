"""Observe the real check from the original pytest run through judgement, mutation and record replacement."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import cli, evidence, judge, reporter
from tests.bdd_support import pair
from tests.conftest import commit_all, git
from tests.judge_support import answer
from tests.sarif import located, read, record, sarif_run, write
from tests.spec_text import SPEC, block, spec


scenarios("current_evidence.feature")

FIRST, SECOND = "shop-req-1", "shop-req-2"
CODE = "src/pkg/value.py"
UNIT, OTHER = "tests/test_first.py", "tests/test_other.py"
IMPORT = "from pkg.value import value"
CONFIG = "[pytest]\npythonpath = src\n"
DESELECT = f"addopts = --deselect={OTHER}::test_other\n"
ONE = block("Initial value", FIRST, "shop-scn-1", statement="The initial value SHALL be 1.")
TWO = block("Default value", SECOND, "shop-scn-2", statement="The default value SHALL be 1.")


def case(name, body, req=FIRST, kind="utest"):
    return f"import pytest\nfrom pkg.value import value\n\n# [{kind}->{req}]\ndef test_{name}():\n    {body}\n"


@pytest.fixture
def repo(files_repo, tmp_path, monkeypatch):
    for name in ("first", "second"):
        answers = {
            req: {
                "implemented": answer(file=CODE, line=2, reasoning=name),
                "tested": answer(file=path, line=6, reasoning=name),
            }
            for req, path in [(FIRST, UNIT), (SECOND, OTHER)]
        }
        write(tmp_path, f"{name}.json", json.dumps(answers))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{tmp_path / 'first.json'}")
    project = files_repo(
        {
            SPEC: spec(ONE),
            "pytest.ini": CONFIG,
            "src/pkg/__init__.py": "",
            CODE: "def value():\n    return 1\n",
            UNIT: case("first", "assert value() == 1"),
            OTHER: case("other", "assert value() == 1"),
        }
    )
    pair(project, "shop-scn-1", "Initial value works", imports=IMPORT, assertion="assert value() == 1")
    return project


@pytest.fixture
def invoke(repo, monkeypatch, capsys):
    """Count launches separately from questions and from observations returned in SARIF."""
    monkeypatch.chdir(repo)
    assessment = repo / reporter.RECORD
    launch, mutate, ask = evidence._process, evidence._mutate, judge.Stub.ask

    def snapshot():
        return assessment.read_bytes() if assessment.exists() else None

    def run(command="check", *, during_pytest=None, during_ask=None, report=None):
        stages, questions = [], []

        def observe_process(args, root, env, *over):
            if args[1:3] == ["-m", "pytest"]:
                stages.append("pytest")
                if during_pytest:
                    during_pytest()
            done = launch(args, root, env, *over)
            if report and args[3:4] == ["json"]:
                assert done.returncode == 0
                report(Path(args[args.index("-o") + 1]))
            return done

        def observe_mutations(*args):
            stages.append("mutmut")
            mutate(*args)

        def observe_question(stub, question):
            stages.append(question.kind)
            questions.append(question)
            if during_ask and len(questions) == 1:
                during_ask()
            return ask(stub, question)

        before = snapshot()
        with (
            patch.object(evidence, "_process", observe_process),
            patch.object(evidence, "_mutate", observe_mutations),
            patch.object(judge.Stub, "ask", observe_question),
            patch.object(judge, "judge", wraps=judge.judge) as judged,
            patch.object(evidence, "gather", wraps=evidence.gather) as gathered,
        ):
            code = cli.main([command])
        out, err = capsys.readouterr()
        log = sarif_run(out) if out else {}
        props = log.get("properties", {})
        return SimpleNamespace(
            code=code,
            err=err,
            before=before,
            after=snapshot(),
            stages=stages,
            questions=questions,
            judged=judged.called,
            gathered=gathered.called,
            log=log,
            observations=props.get("observations", []),
            levels=props.get("traceLevels", {}),
        )

    return run


def stopped(run):
    assert run.code in {1, 2}, run.err
    assert run.stages == ["pytest"], run.err
    assert not run.judged
    assert not run.gathered
    assert run.after == run.before
    assert not run.observations
    if run.log:
        assert run.log["invocations"][0]["properties"]["layers"] == ["trace"]
        assert set(run.levels.values()) <= {"untraced", "traced"}
        shares = run.log["properties"]["percentages"]
        assert shares["judged"] == shares["evidenced"] == 0


def passed(run, *, reused=False):
    assert run.code == 0, run.err
    assert run.stages == ["pytest", *([] if reused else ["implemented", "tested"]), "mutmut"]
    assert run.levels == {FIRST: "evidenced"}
    assert [(row["subject"], row["question"]) for row in run.observations] == [
        (FIRST, "implemented"),
        (FIRST, "tested"),
    ]
    assert run.after is not None


@given("the coding agent has two required unit tests, a matching BDD case and a recording offline judge")
def both_required(repo):
    assert all(f"[utest->{FIRST}]" in read(repo, path) for path in (UNIT, OTHER))


@when("the agent runs earnest check with one result missing before and after a passing run", target_fixture="checks")
def missing_before_and_after(repo, invoke):
    runs = []
    for options in (DESELECT, "", DESELECT, ""):
        write(repo, "pytest.ini", CONFIG + options)
        runs.append(invoke())
    return runs


@then("each incomplete run measures the tests and names the missing case without credit or a write")
def missing_stops(checks):
    cold, good, cached, repeat = checks
    assert cold.before is None
    for run in (cold, cached):
        stopped(run)
        assert run.code == 1
        assert "test_other" in run.err
    assert cached.before == good.after == repeat.before


@then("a passing repeat measures and mutates again but reuses both verdicts without asking")
def passing_repeat(checks):
    first, repeat = checks[1], checks[-1]
    passed(first)
    passed(repeat, reused=True)
    assert repeat.before == first.after
    assert repeat.observations == first.observations


@given("the maintainer requires unit, integration and BDD cases and an optional test skips")
def both_kinds(repo):
    pair(repo, "shop-scn-1", "Value works", imports=IMPORT, assertion="assert value() == 1")
    write(repo, SPEC, spec(block("Value", FIRST, "shop-scn-1", keys=("Needs: utest, itest",))))
    write(repo, "tests/test_optional.py", "import pytest\n\ndef test_optional():\n    pytest.skip('optional')\n")


@when("the agent checks a skipped, deselected, failing and finally passing integration test", target_fixture="checks")
def integration_results(repo, invoke):
    runs = []
    for body, options in [
        ("pytest.skip('unavailable')", ""),
        ("assert value() == 1", DESELECT),
        ("assert value() == 0", ""),
        ("assert value() == 1", ""),
    ]:
        write(repo, OTHER, case("other", body, kind="itest"))
        write(repo, "pytest.ini", CONFIG + options)
        runs.append(invoke())
    return runs


@then("only the passing integration case allows judgement and mutation")
def integration_required(checks):
    for run in checks[:-1]:
        stopped(run)
        assert run.code == 1
        assert "test_other" in run.err
    passed(checks[-1])


@given("the CI pipeline has a passing run with measured coverage", target_fixture="prior_report")
def capture_report(invoke):
    reports = []
    passed(invoke(report=lambda path: reports.append(path.read_bytes())))
    (report,) = reports
    assert b"test_other" in report
    return report


@when("the pipeline checks with stale or missing measurements for a passing test", target_fixture="checks")
def mismatched_reports(invoke, prior_report):
    def missing(path):
        data = json.loads(path.read_bytes())
        for file in data["files"].values():
            for names in file["contexts"].values():
                names[:] = [name for name in names if "test_other" not in name]
        path.write_text(json.dumps(data))

    return [invoke(report=lambda path: path.write_bytes(prior_report)), invoke(report=missing)]


@then("each mismatch stops the check without judgement, reuse, mutation or a write")
def rejects_mismatches(checks):
    for run in checks:
        stopped(run)


@given("the agent has a saved assessment for passing tests", target_fixture="previous")
def passing_run(invoke):
    run = invoke()
    passed(run)
    return run


@when("the maintainer edits the spec, test or source while measuring the tests", target_fixture="checks")
def edit_during_measurement(repo, invoke, previous):
    runs = []
    for path in (SPEC, UNIT, CODE):
        original = read(repo, path)
        runs.append(invoke(during_pytest=lambda path=path, original=original: write(repo, path, original + "\n")))
        write(repo, path, original)
    return runs


@then("each edit stops the check before judgement, reuse, mutation or a write")
def changed_early(checks, previous):
    for run in checks:
        stopped(run)
        assert run.before == previous.after
        assert "changed" in run.err.lower()


@given("the maintainer links separate requirements to two tests of different branches")
def two_branches(repo):
    pair(repo, "shop-scn-1", "Initial value works", imports=IMPORT, assertion="assert value(True) > 0")
    pair(repo, "shop-scn-2", "Default value works", imports=IMPORT, assertion="assert value(False) == 2")
    write(repo, SPEC, spec(ONE, TWO.replace("be 1.", "be 2.")))
    write(repo, CODE, "def value(initial):\n    if initial:\n        return 1\n    return 2\n")
    write(repo, UNIT, case("first", "assert value(True) > 0"))
    write(repo, OTHER, case("other", "assert value(False) == 2", SECOND))


@when("the agent runs earnest check with the recording judge", target_fixture="checked")
def run_check(invoke):
    return invoke()


@then("both requirements cover the shared line and each covers only its own branch")
def measured_branches(checked):
    assert checked.code != 2, checked.err
    assert len(checked.questions) == 4
    expected = {FIRST: {2, 3}, SECOND: {2, 4}}
    for question in checked.questions:
        regions = question.tagged["implemented"]
        assert {part.path for part in regions} == {CODE}
        hits = {n for part in regions for n in range(part.first, part.last + 1)}
        assert hits & {2, 3, 4} == expected[question.subject]


@then("the completed check reports and saves the mutation missed by the weaker test")
def surviving_mutation(checked):
    assert checked.code == 1, checked.err
    assert checked.stages.count("mutmut") == 1  # one run covers both requirements
    assert (CODE, 3) in [located(row) for row in checked.log["results"] if row["ruleId"] == "earnest/evidence-failed"]
    saved = json.loads(checked.after)["evidence"]
    assert {req: entry["result"] for req, entry in saved.items()} == {FIRST: "failed", SECOND: "passed"}


SHARED_TAGS = """\
from pkg.value import value


# [utest->shop-req-1]
# The same test shows the second requirement.

# [utest->shop-req-2]
def test_shared():
    assert value() == {shared}


# [utest->shop-req-3]
def test_third():
    assert value() == {third}
"""


@given("the maintainer has a test below two tags with a comment between them and another test below a third tag")
def tags_in_groups(repo):
    third = block("Third value", "shop-req-3", "shop-scn-3", statement="The third value SHALL be 1.")
    write(repo, SPEC, spec(ONE, TWO, third))
    pair(repo, "shop-scn-2", "Default value works", imports=IMPORT, assertion="assert value() == 1")
    pair(repo, "shop-scn-3", "Third value works", imports=IMPORT, assertion="assert value() == 1")
    write(repo, OTHER, "")


@when(
    "the agent runs earnest check with the first test failing and then with only the second one failing",
    target_fixture="checks",
)
def one_test_fails(repo, invoke):
    runs = []
    for shared, third in ((2, 1), (1, 2)):
        write(repo, UNIT, SHARED_TAGS.format(shared=shared, third=third))
        runs.append(invoke())
    return runs


def failures(run):
    """Return the requirement and place of each finding of a check that stopped at a failed test."""
    stopped(run)
    assert run.code == 1
    rows = run.log["results"]
    return [(obs["subject"], located(row)) for row in rows for obs in row["properties"]["observations"]]


@then("the first run reports the failure at the first two tags only")
def shared_failure(checks):
    assert failures(checks[0]) == [(FIRST, (UNIT, 4)), (SECOND, (UNIT, 7))]


@then("the second run reports the failure at the third tag only")
def third_failure(checks):
    assert failures(checks[1]) == [("shop-req-3", (UNIT, 12))]


TEST_CASE = """\
class CartCase(unittest.TestCase):
    @unittest.skip("broken")
    def test_cart(self):
        assert value() == 2


"""


@given("the maintainer has a passing test and a skipped method of a TestCase named CartCase", target_fixture="tagged")
def skipped_test_case(repo):
    write(repo, OTHER, "")
    return f"# [utest->{FIRST}]\ndef test_first():\n    assert value() == 1\n\n\n"


@when("the agent runs earnest check with that class below the tag and then above it", target_fixture="checks")
def class_below_and_above(repo, invoke, tagged):
    runs = []
    for tests in (tagged + TEST_CASE, TEST_CASE + tagged):
        write(repo, UNIT, f"import unittest\n\n{IMPORT}\n\n\n{tests}")
        runs.append(invoke())
    return runs


@then("the first run names the method and its line in an error at the tag, asks no judge and exits 1")
def left_out_test(checks):
    assert failures(checks[0]) == [(FIRST, (UNIT, 6))]
    (row,) = checks[0].log["results"]
    assert f"pytest collects {UNIT}::CartCase::test_cart, which starts at {UNIT}:13, below" in row["message"]["text"]


@then("the second run judges the requirement and exits 0")
def judged_again(checks):
    assert checks[1].code == 0, checks[1].err
    assert checks[1].log["properties"]["traceLevels"] == {FIRST: "evidenced"}


@given("the maintainer has a version 3 assessment with two compatible entries and an extension")
def legacy(repo, invoke):
    pair(repo, "shop-scn-2", "Default value works", imports=IMPORT, assertion="assert value() == 1")
    write(repo, SPEC, spec(ONE, TWO))
    write(repo, OTHER, case("other", "assert value() == 1", SECOND))
    commit_all(repo)
    run = invoke()
    assert run.code == 0, run.err
    data = record(repo)
    head = git(repo, "rev-parse", "HEAD").strip()
    for entry in data["judge"]["requirements"].values():
        assert entry["commit"] == head
        for key in ("scope", "schema", "scenario_ids"):
            entry.pop(key, None)
    data.update(version=3, extension={"retained": True})
    data["judge"]["judge_extension"] = {"reviewer": "offline"}
    data["judge"]["requirements"][FIRST]["requirement_extension"] = {"scenarios": ["shop-scn-1"]}
    data["evidence"][FIRST]["evidence_extension"] = {"campaign": 7}
    write(repo, reporter.RECORD, json.dumps(data))


@given("the second entry loses its prompt key")
def missing_prompt(repo):
    data = record(repo)
    del data["judge"]["requirements"][SECOND]["prompt"]
    write(repo, reporter.RECORD, json.dumps(data))


@when("the agent runs earnest lint then earnest check", target_fixture="checks")
def lint_and_check(invoke):
    return invoke("lint"), invoke()


@then("lint preserves the original and only the second pair needs new questions")
def refresh_missing_key(checks):
    lint, check = checks
    assert lint.code == 0, lint.err
    assert not lint.stages
    assert lint.levels[FIRST] == "evidenced"
    assert lint.before == lint.after == check.before
    assert check.code == 0, check.err
    assert [(q.subject, q.kind) for q in check.questions] == [(SECOND, "implemented"), (SECOND, "tested")]
    assert len(check.observations) == 4


@then("the migrated assessment keeps the compatible verdicts, regions, evidence and extension")
def migrated(checks):
    _, check = checks
    old, new = json.loads(check.before), json.loads(check.after)
    assert (old["version"], new["version"]) == (3, 4)
    prior = old["judge"]["requirements"]
    assert "prompt" not in prior[SECOND]
    # Only the new protocol fields and the missing prompt may differ. The stub answers are unchanged.
    expected = {
        req: {**prior[req], "scope": "main", "schema": judge.SCHEMA_HASH, "scenario_ids": [scenario]}
        for req, scenario in [(FIRST, "shop-scn-1"), (SECOND, "shop-scn-2")]
    }
    expected[SECOND]["prompt"] = judge.PROMPT_HASH
    assert new == {**old, "version": 4, "judge": {**old["judge"], "requirements": expected}}


@when("the migrated assessment cannot replace the original during earnest check", target_fixture="checked")
def failed_replace(repo, invoke, monkeypatch):
    replace = Path.replace

    def interrupt(path, target):
        if target == repo / reporter.RECORD:
            message = "assessment replacement interrupted"
            raise OSError(message)
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", interrupt)
    return invoke()


@then("the check exits 2 and preserves every byte of the original")
def interrupted(checked):
    assert checked.code == 2
    assert "assessment replacement interrupted" in checked.err
    assert checked.before == checked.after
    assert not checked.questions


@given("the CI pipeline has an unsupported newer assessment")
def newer(repo):
    write(repo, reporter.RECORD, '{"version": 999, "judge": {}, "evidence": {}}\n')


@then("both commands report the unsupported version, exit 2 and preserve the original")
def unsupported(checks):
    for run in checks:
        assert run.code == 2
        assert "version" in run.err
        assert "999" in run.err
        assert run.before == run.after
        assert not run.stages


@given("the maintainer has two passing required tests but only one runs production code")
def empty_case(repo):
    write(repo, OTHER, case("other", "assert 1 == 1"))


@given("the maintainer has passing BDD cases but a unit test for only the first of two requirements")
def missing_link(repo):
    pair(repo, "shop-scn-2", "Default value works", imports=IMPORT, assertion="assert value() == 1")
    write(repo, SPEC, spec(ONE, TWO))


def gap(run, line, text):
    assert run.code == 1, run.err
    assert any(
        item["ruleId"] == "earnest/gap" and located(item) == (SPEC, line) and text in item["message"]["text"]
        for item in run.log["results"]
    ), run.err


@then("a gap at the untraced requirement names the empty test")
def empty_gap(checked):
    gap(checked, 9, "test_other")
    assert checked.levels[FIRST] == "untraced"


@then("a gap at the second requirement identifies the missing unit test link")
def link_gap(checked):
    gap(checked, 22, "utest")
    assert checked.levels[SECOND] == "untraced"


@then("the check exits 1 without judgement, reuse, mutation or a write")
def global_stop(checked):
    stopped(checked)
    assert checked.code == 1


def switch_judge(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{tmp_path / 'second.json'}")


@when("the source changes while a different offline judge answers", target_fixture="checked")
def late_edit(repo, invoke, tmp_path, monkeypatch, previous):
    switch_judge(tmp_path, monkeypatch)
    return invoke(during_ask=lambda: write(repo, CODE, read(repo, CODE) + "\n"))


@then("the check reports changed inputs and preserves the previous assessment")
def changed_late(checked, previous):
    assert checked.stages[:2] == ["pytest", "implemented"]
    assert checked.code == 2, checked.err
    assert "changed" in checked.err.lower()
    assert not checked.gathered
    assert checked.before == previous.after == checked.after


@when("the pipeline changes the offline judge and checks twice without editing the project", target_fixture="checks")
def new_judge(invoke, tmp_path, monkeypatch, previous):
    switch_judge(tmp_path, monkeypatch)
    return previous, invoke(), invoke()


@then("the second judge receives both questions in full")
def different_judge(checks):
    first, second, _ = checks
    passed(second)
    assert first.observations != second.observations
    assert all(row["reasoning"] == "second" for row in second.observations)
    assert all(not q.diffs and not q.gone and all(q.tagged.values()) for q in second.questions)


def refused(run, message):
    assert (run.returncode, run.stdout, run.stderr) == (2, "", f"earnest: {message}\n")


# `repo` also selects an offline stub judge, so check gets as far as the record.
@given("the repo maintainer has a project whose record folder links to a folder outside it", target_fixture="outside")
def linked_record_folder(repo, tmp_path):
    outside = tmp_path / "outside"
    write(outside, "assessment.json", "not a record\n")
    (repo / ".earnest").symlink_to(outside)
    return outside


@then("lint exits 2, names the symlink and leaves the outside folder unchanged")
@then("check exits 2 with the same message and leaves the outside folder unchanged")
def linked_folder_is_refused(run, outside):
    refused(run, ".earnest is a symlink; the record must lie in the repository")
    assert [(path.name, path.read_bytes()) for path in outside.iterdir()] == [("assessment.json", b"not a record\n")]


@given("the repo maintainer has a record that writes one key twice", target_fixture="written")
def repeated_key(repo):
    write(repo, reporter.RECORD, '{"version": 4, "judge": {}, "evidence": {}, "evidence": {}}\n')
    return (repo / reporter.RECORD).read_bytes()


@then("lint exits 2, names the reason and leaves the record unchanged")
def unreadable_record_is_refused(run, repo, written):
    reason = "ValueError: an object names a key more than once"
    refused(run, f"{reporter.RECORD} is not an assessment record: {reason}")
    assert (repo / reporter.RECORD).read_bytes() == written
