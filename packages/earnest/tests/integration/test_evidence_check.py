"""Integration: the evidence that `earnest check` runs, with mutmut for real on seeded-change and its evidence overlay."""

import configparser

from earnest import adapters, cli, coverage, evidence, judge, specs, structural
from earnest.index import build_index
from tests.conftest import lay_over, verdicts_file


def test_only_requirements_with_mutable_lines_run_a_campaign(fixture_repo, monkeypatch):
    """The three requirements share one file. Only the message has a mutation target."""
    repo = fixture_repo("seeded-change")
    index, failures = coverage.discover(repo, build_index(specs.read(repo), adapters.scan(repo)))
    assert not failures
    levels = dict.fromkeys(structural.traced(index), "judged")
    launch = evidence._run
    selections = []

    def observe(command, root, env):
        if "mutmut" in command:
            config = configparser.ConfigParser()
            config.read(root / "setup.cfg")
            selections.append(config["mutmut"]["pytest_add_cli_args_test_selection"].strip())
        return launch(command, root, env)

    monkeypatch.setattr(evidence, "_run", observe)
    found = evidence.gather(repo, index, levels, failing=failures)
    assert selections == ["./tests/test_auth.py::test_lockout_message"]
    assert {mutant.subject for mutant in found.mutants} == {"checkout-req-2"}
    fresh = evidence.entries(repo, index, levels, found, evidence.evidence_failed(repo, index, found))
    assert {key: value["result"] for key, value in fresh.items()} == {"checkout-req-2": "passed"}
    held = {"checkout-req-1": {"result": "passed"}, "checkout-req-3": {"result": "passed"}}
    assert evidence.merged(held, fresh, index, levels) == fresh


def test_pin_the_run_kills_the_five_mutants_of_the_rate_limit_requirement(fixture_repo, monkeypatch):
    """A pin, green from the start: `checkout-req-1` is evidenced by five killed mutants, not by a skipped run."""
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    index = build_index(specs.read(repo), adapters.scan(repo))
    index, failures = coverage.discover(repo, index)
    assert not failures
    levels = structural.traced(index)
    launch = evidence._run
    exits = []

    def observe(command, root, env):
        code = launch(command, root, env)
        if "mutmut" in command:
            exits.append(code)
        return code

    monkeypatch.setattr(evidence, "_run", observe)
    found = evidence.gather(repo, index, levels, failing=failures)
    assert exits == [0, 0, 0]
    region = [
        mutant
        for mutant in found.mutants
        if mutant.subject == "checkout-req-1" and mutant.key.rpartition(".")[2].startswith("x_count_failed_logins_")
    ]
    assert sorted(mutant.key.rpartition(".")[2] for mutant in region) == [
        f"x_count_failed_logins__mutmut_{n}" for n in range(1, 6)
    ]
    assert {(mutant.path, mutant.line) for mutant in region} == {("src/checkout/auth.py", 10)}
    assert all(mutant.code in evidence._KILLED for mutant in region)
    missed = [item for item in evidence.evidence_failed(repo, index, found) if item.line == 10]
    assert [(item.path, item.subject) for item in missed] == [("src/checkout/auth.py", "checkout-req-3")]
    assert any(
        mutant.code == 0 and mutant.subject == "checkout-req-3" and mutant.key in {hit.key for hit in region}
        for mutant in found.mutants
    )


def test_notice_questions_use_the_measured_production_and_linked_test_bodies(fixture_repo, monkeypatch, capsys):
    """Observe the inputs at the judge boundary because canned verdicts alone cannot prove attribution."""
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file('seeded-change', 'evidence-verdicts.json')}")
    original = judge.Stub.ask
    questions = []

    def observe(stub, question):
        if question.subject == "checkout-req-2":
            questions.append(question)
        return original(stub, question)

    monkeypatch.setattr(judge.Stub, "ask", observe)
    code = cli.main(["check"])
    assert code == 1, capsys.readouterr().err
    assert sorted(q.kind for q in questions) == ["implemented", "tested"]
    for question in questions:
        impl = question.tagged["implemented"]
        assert {r.path for r in impl} == {"src/checkout/auth.py"}
        covered = {line for region in impl for line in range(region.first, region.last + 1)}
        assert covered & {5, 10, 15, 19, 24, 28} == {15, 19}
        tests = question.tagged["tested"]
        assert {r.path for r in tests} == {"tests/test_auth.py"}
        tested = {line for region in tests for line in range(region.first, region.last + 1)}
        assert tested & {6, 7, 12, 17} == {12}
