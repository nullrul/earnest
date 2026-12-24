"""What `earnest check` hands from one layer to the next, and what it observes for the supervisor.

pytest really runs the tagged tests. Only `evidence._campaign`, which starts mutmut, is replaced by named mutants.
"""

import json
from contextlib import contextmanager
from itertools import count
from unittest.mock import patch
from uuid import UUID

import pytest

from earnest import cli, coverage, evidence, judge, pytest_runner, reporter
from earnest.index import digest
from earnest.judge import claude_code, equivalent
from tests.bdd_support import pair
from tests.judge_support import answer
from tests.open_changes_support import MAIN, delta, item, main, offline, section, tasks
from tests.sarif import read, record, sarif_run, write


REQ = "shop-req-1"
SECOND = "shop-req-2"
VALUE = "src/pkg/value.py"
STATEMENT = "The counter SHALL return 1."
WHY = "Both versions return 1."
SURVIVOR = evidence.Mutant(
    VALUE,
    2,
    "pkg.value.x_value__mutmut_2",
    0,
    REQ,
    evidence.Change("value", 1, "def value():\n    return 1", "def value():\n    return 1 + 0"),
)


def caught(req, path=VALUE, line=2):
    return evidence.Mutant(path, line, f"pkg.x_{req}__mutmut_1", 1, req)


@contextmanager
def mutmut(*mutants):
    """Stand in for the mutmut run: each requirement with a killed mutant caught it with its own tests."""
    own = {mutant.subject: True for mutant in mutants if mutant.code == 1}
    with patch.object(evidence, "_campaign", return_value=evidence._Found(list(mutants), own)) as campaign:
        yield campaign


@pytest.fixture
def project(files_repo, monkeypatch):
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1)
    monkeypatch.chdir(root)
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return root


def checked(capsys, *args):
    """Run `earnest check` and return its exit code, its SARIF run and its summary."""
    capsys.readouterr()
    code = cli.main(["check", *args])
    out, err = capsys.readouterr()
    return code, sarif_run(out) if out else {}, err


def observed(capsys, change=None):
    capsys.readouterr()
    code = cli.observe_check("attempt-1", change)
    out, err = capsys.readouterr()
    assert err == ""
    facts = json.loads(out)
    assert facts["exit"] == code
    return facts


def messages(run, rule):
    return [result["message"]["text"] for result in run["results"] if result["ruleId"] == rule]


def stub(root, req, **answers):
    found = json.loads(read(root, "stub.json"))
    found[req].update(answers)
    write(root, "stub.json", json.dumps(found))


def marked(root, line):
    write(root, MAIN, read(root, MAIN).replace(STATEMENT, f"{STATEMENT}\n\n{line}", 1))


def equivalent_mark(root):
    """Mark the survivor of the first requirement, and give the judge's confirmation."""
    marked(root, f"**Equivalent**: {REQ} at {SURVIVOR.fingerprint}, adding zero changes nothing")
    stub(root, REQ, equivalent={SURVIVOR.fingerprint: {"result": "equivalent", "reasoning": WHY}})


def pending_change(root):
    """Add a second requirement, still being written, whose unit test is missing."""
    offline(root, 1, 2)
    (root / "tests/test_2.py").unlink()
    write(root, delta("add"), section("ADDED", item(2)))
    write(root, tasks("add"), "- [ ] Count twice.\n")


# [utest->earnest-req-46]
def test_a_check_that_stops_at_once_observes_nothing(project, capsys, monkeypatch):
    monkeypatch.delenv("EARNEST_JUDGE")
    assert observed(capsys) == {
        "correlation": "attempt-1",
        "exit": 2,
        "plan": None,
        "binding": "",
        "pending": False,
        "outcomes": [],
        "verdicts": [],
        "mutations": {},
        "equivalents": [],
        "unchecked": [],
    }


# [utest->earnest-req-46]
def test_the_observed_binding_is_the_one_that_the_measurement_of_the_planned_cases_uses(project, capsys):
    write(project, delta("add"), section("ADDED", item(2)))
    offline(project, 1, 2)
    attempts = (UUID(int=number) for number in count(1))
    with (
        mutmut(caught(REQ), caught(SECOND)),
        patch.object(coverage, "uuid4", side_effect=lambda: next(attempts)),
        patch.object(pytest_runner, "run", wraps=pytest_runner.run) as tests,
        patch.object(coverage, "discover", wraps=coverage.discover) as measured,
    ):
        facts = observed(capsys, "add")
    assert facts["exit"] == 0
    version = evidence.input_version(project, "change:add")
    key = [UUID(int=1).hex, str(project.resolve()), "change:add", version]
    assert facts["binding"] == digest(reporter.canonical(key).encode())
    assert tests.call_args.args[2] == facts["binding"]
    _, index, required = measured.call_args.args
    assert required == evidence.required_cases(project, index)


# [utest->earnest-req-33]
def test_an_edit_before_the_measurement_stops_the_check_before_any_test_runs(project, capsys):
    bind = coverage.attempt_binding

    def edited(*args):
        write(project, VALUE, "def value():\n    return 1  # edited\n")
        return bind(*args)

    with (
        patch.object(coverage, "attempt_binding", side_effect=edited),
        patch.object(pytest_runner, "run", wraps=pytest_runner.run) as tests,
    ):
        assert checked(capsys) == (2, {}, "earnest: evidence: project inputs changed during the check\n")
    tests.assert_not_called()
    assert not (project / reporter.RECORD).exists()


# [utest->earnest-req-33]
def test_a_required_test_that_runs_no_production_line_is_a_gap_that_names_it(project, capsys):
    write(project, "tests/test_1.py", f"# [utest->{REQ}]\ndef test_count_1():\n    assert True\n")
    with mutmut() as campaign:
        code, run, _ = checked(capsys)
    campaign.assert_not_called()
    assert code == 1
    (gap,) = messages(run, "earnest/gap")
    assert "tests/test_1.py::test_count_1 ran no implementation code" in gap
    assert run["properties"]["traceLevels"] == {REQ: "untraced"}


# [utest->earnest-req-41]
# [utest->earnest-req-42]
def test_a_pending_link_alone_stops_judgement_with_exit_1_and_is_observed_as_pending(project, capsys):
    pending_change(project)
    with patch.object(judge, "judge") as judged:
        code, run, err = checked(capsys, "--change", "add")
        facts = observed(capsys, "add")
    judged.assert_not_called()
    assert code == facts["exit"] == 1
    assert facts["pending"] is True
    assert {result["ruleId"] for result in run["results"]} == {"earnest/pending"}
    assert "earnest: pending required test links prevent judgement\n" in err


# [utest->earnest-req-52]
def test_a_blocked_check_still_reports_that_no_comparison_is_possible(project, capsys):
    pending_change(project)
    write(project, VALUE, "def value():\n    return 1\n\n\ndef unused():\n    return 2\n")
    code, run, err = checked(capsys, "--change", "add")
    assert code == 1
    reason = "mandatory evidence is unmet, so a line can lack a test only until that is fixed"
    assert run["properties"]["coverageComparison"] == {"status": "unavailable", "reasons": [reason]}
    assert f"coverage comparison: unavailable: {reason}\n" in err


# [utest->earnest-req-52]
def test_a_check_of_a_change_compares_its_gaps_with_the_main_assessment(project, capsys):
    with mutmut(caught(REQ), caught(SECOND)):
        assert checked(capsys)[0] == 0
        write(project, delta("add"), section("ADDED", item(2)))
        offline(project, 1, 2)
        write(project, VALUE, "def value():\n    return 1\n\n\ndef unused():\n    return 2\n")
        with patch.object(coverage, "keep_unjudged") as keep:
            code, run, err = checked(capsys, "--change", "add")
    assert code == 0, err
    assert run["properties"]["coverageComparison"] == {"status": "available", "reasons": []}
    keep.assert_not_called()


# [utest->earnest-req-52]
def test_a_main_check_saves_the_regions_of_a_requirement_that_it_cannot_judge(project, capsys):
    write(project, MAIN, main(item(1), item(2, statement="The counter returns 1.")))
    offline(project, 1, 2)
    with mutmut(caught(REQ), caught(SECOND)):
        checked(capsys)
    entry = record(project)["judge"]["requirements"][SECOND]
    assert entry["verdicts"] == {}
    assert {part["path"] for part in entry["regions"]} >= {VALUE}


# [utest->earnest-req-42]
def test_a_change_whose_capability_folder_is_named_like_a_report_folder_is_checked(project, capsys):
    write(project, delta("add", "reports"), section("ADDED", item(2)))
    offline(project, 1, 2)
    # only the change's own scope counts a spec under `reports/` among its inputs
    assert evidence.input_version(project, "change:add") != evidence.input_version(project)
    with mutmut(caught(REQ), caught(SECOND)):
        code, run, err = checked(capsys, "--change", "add")
    assert code == 0, err
    assert run["properties"]["traceLevels"] == {REQ: "evidenced", SECOND: "evidenced"}


# [utest->earnest-req-104]
@pytest.mark.parametrize(("args", "limit"), [((), evidence.SURVIVOR_LIMIT), (("--all-mutants",), 0)])
def test_the_option_for_all_mutants_lifts_the_survivor_limit_of_the_run(project, capsys, args, limit):
    with mutmut(caught(REQ)) as campaign:
        assert checked(capsys, *args)[0] == 0
    assert campaign.call_args.args[2].effort.limit == limit


# [utest->earnest-req-103]
def test_a_check_that_no_caller_asks_for_all_mutants_keeps_the_survivor_limit(project):
    with mutmut(caught(REQ)) as campaign:
        assert cli._check(project).code == 0
    assert campaign.call_args.args[2].effort.limit == evidence.SURVIVOR_LIMIT


def marked_project(root, capsys):
    """Mark an equivalent mutant of the first requirement and the code of the second, which has nothing to mutate."""
    write(root, MAIN, main(item(1), item(2, statement="The counter SHALL return its argument.")))
    offline(root, 1, 2)
    write(root, "src/pkg/same.py", "def same(value):\n    return value\n")
    test = f"from pkg.same import same\n\n# [utest->{SECOND}]\ndef test_count_2():\n    assert same(1) == 1\n"
    write(root, "tests/test_2.py", test)
    same = "from pkg.same import same"
    pair(root, "shop-scn-2", "Count 2 works", imports=same, assertion="assert same(1) == 1")
    stub(
        root,
        SECOND,
        implemented=answer(file="src/pkg/same.py", line=2),
        tested=answer(file="tests/test_2.py", line=5),
        unmutable=answer(file="tests/test_2.py", line=5, reasoning="The test compares the value."),
    )
    with mutmut(SURVIVOR, caught(REQ)):
        _, run, _ = checked(capsys)
    (error,) = [text for text in messages(run, "earnest/evidence-failed") if "`**Unmutable**: " in text]
    line = error.split("`**Unmutable**: ")[1].split("<reason>")[0]
    write(root, MAIN, read(root, MAIN).replace("its argument.", f"its argument.\n\n**Unmutable**: {line}no operator"))
    equivalent_mark(root)


# [utest->earnest-req-61]
# [utest->earnest-req-123]
def test_confirmed_marks_count_are_saved_and_are_not_asked_about_again(project, capsys):
    marked_project(project, capsys)
    with mutmut(SURVIVOR, caught(REQ)):
        facts = observed(capsys)
        with patch.object(judge.Stub, "equivalent") as again, patch.object(judge.Stub, "unmutable") as code_again:
            code, run, err = checked(capsys)
    again.assert_not_called()
    code_again.assert_not_called()
    assert facts["mutations"] == {REQ: "passed", SECOND: "cleared"}
    assert facts["exit"] == code == 0, err
    assert len(messages(run, "earnest/equivalent")) == len(messages(run, "earnest/unmutable")) == 1
    assert run["properties"]["traceLevels"] == {REQ: "evidenced", SECOND: "judged"}
    saved = record(project)
    assert saved["judge"]["equivalents"][REQ].keys() == {SURVIVOR.fingerprint}
    assert saved["judge"]["unmutable"][SECOND]
    assert saved["evidence"][REQ]["key"]["equivalents"][0]["mark"] == SURVIVOR.fingerprint


# [utest->earnest-req-123]
def test_after_a_failed_request_the_judge_is_not_asked_about_the_marked_code(project, capsys):
    marked_project(project, capsys)
    failed = claude_code.CLIError("no login")
    with (
        mutmut(SURVIVOR, caught(REQ)),
        patch.object(judge.Stub, "equivalent", side_effect=failed),
        patch.object(judge.Stub, "unmutable") as asked,
    ):
        code, run, _ = checked(capsys)
    asked.assert_not_called()
    assert code == 1
    reason = "does not count: the judge was not asked, because an earlier request failed: no login"
    assert any(reason in text for text in messages(run, "earnest/evidence-failed"))


# [utest->earnest-req-123]
def test_an_error_of_code_with_nothing_to_mutate_moves_to_the_unchecked_findings(project):
    index, _, _, held = cli._read(project)
    index = coverage.discover(project, index).index
    error = reporter.Finding(VALUE, 1, "earnest/evidence-failed", REQ, "nothing to mutate")
    model = judge.load_model("stub:stub.json", project)
    proof, _ = cli._settled(project, index, evidence.Evidence(None, (), (), blank=(error,)), model, held)
    assert proof.blank == ()
    assert [each.subject for each in proof.unchecked] == [REQ]


# [utest->earnest-req-61]
def test_a_check_with_a_failing_test_keeps_only_the_saved_rejections(project, capsys):
    write(
        project,
        "tests/test_extra.py",
        f"from pkg.value import value\n\n# [itest->{REQ}]\ndef test_extra():\n    assert value() == 2\n",
    )
    row = {"model": "stub:x", "question": "q", "reasoning": "r", "path": VALUE, "line": 2}
    mutant = {**row, "prompt": "p", "before": "a", "after": "b"}
    rejected = {
        equivalent.SLOT: {REQ: {"a" * 32: {**mutant, "result": "not-equivalent"}}},
        equivalent.UNMUTABLE: {REQ: {"b" * 12: {**row, "result": "not-satisfied"}}},
    }
    held = json.loads(json.dumps(rejected))
    held[equivalent.SLOT][REQ]["c" * 32] = {**mutant, "result": "equivalent"}
    held[equivalent.UNMUTABLE][REQ]["d" * 12] = {**row, "result": "satisfied"}
    reporter.write_record(project, reporter.Record(judge={"requirements": {}, **held}))
    with mutmut() as campaign:
        assert checked(capsys)[0] == 1
    campaign.assert_not_called()
    saved = record(project)["judge"]
    assert {slot: saved.get(slot) for slot in rejected} == rejected


# [utest->earnest-req-67]
# [utest->earnest-req-68]
def test_the_supervisor_gets_the_errors_about_unchecked_code_but_not_the_warnings(project, capsys):
    write(project, MAIN, main(item(1), item(2)))
    offline(project, 1, 2)
    write(project, VALUE, "def value():\n    return 1  # pragma: no mutate\n")
    write(
        project,
        "src/pkg/twice.py",
        "def deco(f):\n    return f\n\n\ndef add(a):\n    return a + 1\n\n\n@deco\ndef double(a):\n    return a * 2\n",
    )
    test = f"from pkg.twice import add, double\n\n# [utest->{SECOND}]\ndef test_count_2():\n"
    write(project, "tests/test_2.py", test + "    assert add(1) == 2\n    assert double(1) == 2\n")
    pair(project, "shop-scn-2", "Count 2 works", imports="from pkg.twice import add", assertion="assert add(1) == 2")
    stub(
        project,
        SECOND,
        implemented=answer(file="src/pkg/twice.py", line=6),
        tested=answer(file="tests/test_2.py", line=5),
    )
    with mutmut(caught(REQ), caught(SECOND, "src/pkg/twice.py", 6)):
        facts = observed(capsys)
        _, run, _ = checked(capsys)
    (hidden,) = messages(run, "earnest/evidence-failed")
    assert facts["unchecked"] == [hidden]
    assert len(messages(run, "earnest/unmutated")) == 1
    assert facts["mutations"] == {SECOND: "passed"}
