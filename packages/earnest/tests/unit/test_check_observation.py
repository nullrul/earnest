"""Observe the same current check that serves the command line, using only a file stub."""

import json
import re
from unittest.mock import patch

import pytest

from earnest import cli, evidence, judge, reporter
from tests.open_changes_support import MAIN, delta, item, main, offline, section
from tests.sarif import read, record, sarif_run, write


REQ = "shop-req-1"
SECOND = "shop-req-2"
CORRELATION = "check-observation-1"


@pytest.fixture
def project(files_repo, monkeypatch):
    root = files_repo({MAIN: main(item(1))})
    offline(root, 1)
    monkeypatch.chdir(root)
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    return root


def observe(root, capsys, expected, change=None):
    plan: cli.CheckPlan = cli.plan_check(root, change)
    assert plan["project"] == str(root.resolve())
    assert plan["scope"] == ("main" if change is None else f"change:{change}")
    assert plan["version"] == evidence.input_version(root, plan["scope"])
    code = cli.observe_check(CORRELATION, change)
    out, err = capsys.readouterr()
    assert err == ""
    facts = json.loads(out)
    assert facts["exit"] == code == expected
    assert facts["plan"] == plan
    assert facts["correlation"] == CORRELATION
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", facts["binding"])
    return facts


# [utest->earnest-req-46]
def test_each_example_keeps_its_own_result_and_a_missing_unit_stays_incomplete(project, capsys):
    write(project, delta("add"), section("ADDED", item(2)))
    write(
        project,
        "tests/count.feature",
        """Feature: Counts
  @shop-scn-2
  Scenario Outline: Count 2 works
    Then check <mode>
    Examples:
      | mode |
      | good |
      | skip |
      | fail |
      | empty |
""",
    )
    write(
        project,
        "tests/test_rows.py",
        """import pytest
from pytest_bdd import parsers, scenario, then
from pkg.value import value

@scenario("count.feature", "Count 2 works")
def test_row():
    pass

@then(parsers.parse("check {mode}"))
def check(mode):
    if mode == "empty":
        return
    count = value()
    if mode == "skip":
        pytest.skip("skipped after a production hit")
    assert count == (2 if mode == "fail" else 1)
""",
    )
    with patch.object(judge, "judge") as judged, patch.object(evidence, "gather") as gathered:
        facts = observe(project, capsys, 1, "add")
    judged.assert_not_called()
    gathered.assert_not_called()
    assert not facts["verdicts"]
    assert not facts["mutations"]
    assert facts["plan"]["requirements"] == [REQ, "shop-req-2"]
    cases = facts["plan"]["cases"]
    assert len(cases) == len(facts["outcomes"]) == 7
    (unit,) = [case for case in cases if case["owner"] == REQ and case["kind"] == "utest"]
    assert (unit["path"], unit["line"], unit["node"]) == ("tests/test_1.py", 3, "tests/test_1.py::test_count_1")
    rows = {r["case"]: r for r in facts["outcomes"]}
    expected = {7: ("good", "passed"), 8: ("skip", "incomplete"), 9: ("fail", "failed"), 10: ("empty", "incomplete")}
    assert sorted(c["example"] for c in cases if c["scenario"] == "shop-scn-2") == sorted(expected)
    for i, case in enumerate(cases):
        row = rows[i]
        if case["owner"] == REQ:
            assert row["status"] == "passed"
            assert row["hits"] > 0
        elif case["kind"] == "utest":
            assert (case["owner"], case["node"], row["status"], row["hits"]) == ("shop-req-2", "", "incomplete", 0)
        else:
            assert (case["scenario"], case["path"]) == ("shop-scn-2", "tests/count.feature")
            mode, status = expected[case["example"]]
            assert (row["node"], row["status"]) == (f"tests/test_rows.py::test_row[{mode}]", status)
            assert (row["hits"] > 0) == (mode != "empty")


# [utest->earnest-req-46]
def test_a_mutation_error_retains_the_effective_negative_answer_without_saving_a_run(project, capsys):
    stub = json.loads(read(project, "stub.json"))
    stub[REQ]["tested"].update(result="not-satisfied", reasoning="fixture-only-detail from judge")
    write(project, "stub.json", json.dumps(stub))
    with patch.object(
        evidence, "gather", side_effect=evidence.EvidenceError("fixture-only-detail from tool")
    ) as gather:
        facts = observe(project, capsys, 2)
    gather.assert_called_once()
    assert "fixture-only-detail" not in json.dumps(facts)
    assert [(v["subject"], v["question"], v["result"]) for v in facts["verdicts"]] == [
        (REQ, "implemented", "satisfied"),
        (REQ, "tested", "not-satisfied"),
    ]
    assert not facts["mutations"]
    assert not (project / reporter.RECORD).exists()
    with patch.object(evidence, "gather", side_effect=evidence.EvidenceError("ordinary tool failure")):
        assert cli.main(["check"]) == 2
    assert capsys.readouterr() == ("", "earnest: ordinary tool failure\n")


# [utest->earnest-req-46]
def test_current_mutations_exclude_retained_history_and_the_next_command_still_writes_sarif(project, capsys):
    previous = {"shop-req-99": {"result": "failed"}}
    reporter.write_record(project, reporter.Record(evidence=previous))
    facts = observe(project, capsys, 0)
    assert facts["mutations"] == {REQ: "passed"}
    assert record(project)["evidence"]["shop-req-99"] == previous["shop-req-99"]
    assert CORRELATION not in read(project, reporter.RECORD)
    assert cli.main(["lint"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["version"] == "2.1.0"
    assert sarif_run(out)["properties"]["traceLevels"] == {REQ: "evidenced"}
    assert err.startswith("traced 100%, judged 100%, evidenced 100%; requirements: 1\n")
    assert CORRELATION not in out + err


@pytest.fixture
def two_requirements(project):
    write(project, MAIN, main(item(1), item(2)))
    offline(project, 1, 2)
    return project


# [utest->earnest-req-46]
def test_later_judge_error_keeps_only_the_completed_pair(two_requirements, capsys):
    root = two_requirements
    answers = json.loads(read(root, "stub.json"))
    answers[REQ]["implemented"].update(result="not-satisfied", reasoning="private rejection detail")
    del answers[SECOND]["tested"]
    write(root, "stub.json", json.dumps(answers))
    reporter.write_record(root, reporter.Record(extra={"preserve": "previous run"}))
    before = read(root, reporter.RECORD)
    facts = observe(root, capsys, 2)
    assert read(root, reporter.RECORD) == before
    assert len(facts["outcomes"]) == 4
    assert {row["status"] for row in facts["outcomes"]} == {"passed"}
    assert not facts["mutations"]
    assert "private rejection detail" not in json.dumps(facts)
    assert facts["verdicts"] == [
        {"subject": REQ, "question": "implemented", "author": "judge", "result": "not-satisfied"},
        {"subject": REQ, "question": "tested", "author": "judge", "result": "satisfied"},
    ]


# [utest->earnest-req-46]
@pytest.mark.parametrize("unavailable", [False, True], ids=["completed", "later-error"])
@pytest.mark.parametrize("cause", ["survivor", "no catch of its own"])
def test_a_later_error_keeps_the_verified_failure_of_a_finished_run(two_requirements, capsys, unavailable, cause):
    path, key = "src/pkg/value.py", "pkg.value.x_value__mutmut_1"
    code, own = (0, {SECOND: True}) if cause == "survivor" else (1, {REQ: False, SECOND: True})
    found = evidence._Found([evidence.Mutant(path, 2, key, code, REQ), evidence.Mutant(path, 2, key, 1, SECOND)], own)
    later = evidence.EvidenceError("private later detail") if unavailable else None
    failing = patch.object(evidence, "_hidden", side_effect=later, wraps=evidence._hidden)
    with patch.object(evidence, "_campaign", return_value=found) as campaign, failing:
        facts = observe(two_requirements, capsys, 2 if unavailable else 1)
    campaign.assert_called_once()
    assert set(campaign.call_args.args[1]) == {REQ, SECOND}
    assert len(facts["verdicts"]) == 4
    assert {v["result"] for v in facts["verdicts"]} == {"satisfied"}
    if unavailable:
        assert not (two_requirements / reporter.RECORD).exists()
        assert "private later detail" not in json.dumps(facts)
        assert facts["mutations"] == {REQ: "failed"}
    else:
        assert facts["mutations"] == {REQ: "failed", SECOND: "passed"}
        assert record(two_requirements)["evidence"][REQ]["result"] == "failed"


# [utest->earnest-req-46]
def test_optional_tagged_failure_is_not_a_mutation_result(project, capsys):
    write(
        project,
        "tests/test_extra.py",
        f"from pkg.value import value\n# [itest->{REQ}]\ndef test_extra():\n    assert value() == 2\n",
    )
    with patch.object(evidence, "_campaign") as campaign:
        facts = observe(project, capsys, 1)
    campaign.assert_not_called()
    assert {case["kind"] for case in facts["plan"]["cases"]} == {"utest", "bdd"}
    assert [row["status"] for row in facts["outcomes"]] == ["passed", "passed"]
    assert record(project)["evidence"][REQ]["result"] == "failed"
    assert facts["mutations"] == {}


# [utest->earnest-req-46]
def test_unpaired_scenarios_keep_distinct_planned_ids_and_incomplete_results(project, capsys):
    extra = "".join(
        f"#### Scenario: Count {n} works\n\n`shop-scn-{n}`\n\n"
        f"- **WHEN** {n} orders arrive\n- **THEN** the count is {n}\n\n"
        for n in (2, 3)
    )
    write(project, MAIN, main(item(1) + extra))
    facts = observe(project, capsys, 1)
    assert not facts["verdicts"]
    missing = [row for row in facts["outcomes"] if row["status"] == "incomplete"]
    cases = [facts["plan"]["cases"][row["case"]] for row in missing]
    assert sorted(case["scenario"] for case in cases) == ["shop-scn-2", "shop-scn-3"]
    assert {(case["owner"], case["kind"]) for case in cases} == {(REQ, "bdd")}
    assert {(row["node"], row["hits"]) for row in missing} == {("", 0)}


# [utest->earnest-req-46]
def test_receipt_node_matches_only_the_planned_unit_and_its_parameters(project):
    (unit,) = [case for case in cli.plan_check(project)["cases"] if case["kind"] == "utest"]
    for suffix in ("", "[east]", "[west]"):
        assert cli.matches_case_node(unit, f"tests/test_1.py::test_count_1{suffix}")
    assert not cli.matches_case_node(unit, "tests/test_1.py::test_other[east]")
    assert not cli.matches_case_node(unit, "tests/test_other.py::test_count_1[east]")


# [utest->earnest-req-46]
def test_receipt_node_requires_a_bound_bdd_example(two_requirements):
    cases = cli.plan_check(two_requirements)["cases"]
    examples = {case["scenario"]: case for case in cases if case["kind"] == "bdd"}
    assert set(examples) == {"shop-scn-1", "shop-scn-2"}
    for number in (1, 2):
        case = examples[f"shop-scn-{number}"]
        node = f"tests/test_shop_scn_{number}.py::test_shop_scn_{number}"
        assert cli.matches_case_node(case, node)
        assert not cli.matches_case_node({**case, "example": 0}, node)


# [utest->earnest-req-46]
@pytest.mark.parametrize("node", ["::", "path::", "::name", "path"])
def test_receipt_node_requires_both_file_and_case(project, node):
    (example,) = [case for case in cli.plan_check(project)["cases"] if case["kind"] == "bdd"]
    assert not cli.matches_case_node(example, node)


# [utest->earnest-req-46]
@pytest.mark.parametrize(
    ("node", "matches"),
    [
        ("tests/test_shop.py::TestShop::test_count[east]", True),
        ("tests/test_shop.py::TestShop::[east]", False),
        ("tests/test_shop.py::::test_count", False),
        ("tests/a::::b.test.ts::2:1[3]", True),
        ("::a.test.ts::2:1[3]", True),
    ],
)
def test_receipt_node_requires_every_class_and_method_name(project, node, matches):
    (example,) = [case for case in cli.plan_check(project)["cases"] if case["kind"] == "bdd"]
    assert cli.matches_case_node(example, node) is matches
