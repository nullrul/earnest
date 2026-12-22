"""Integration: the evidence that `earnest check` runs, with mutmut for real on seeded-change and its evidence overlay."""

import configparser
import json
from pathlib import Path

import pytest

from earnest import adapters, cli, coverage, evidence, judge, pytest_runner, specs, structural
from earnest.index import build_index, digest
from tests.conftest import lay_over, verdicts_file
from tests.spec_text import HEAD, SPEC, requirement


BDD = "tests/test_lockout_bdd.py"
RATE = f"{BDD}::test_a_member_is_locked_out_after_five_failed_logins"
NOTICE = f"{BDD}::test_a_lockedout_member_is_told_when_to_try_again"
AUDIT = f"{BDD}::test_a_lockout_is_recorded"
RATE_SELECTION = ["./tests/test_auth.py::test_count_failed_logins", f"./{RATE}"]
NOTICE_SELECTION = ["./tests/test_auth.py::test_lockout_message", f"./{NOTICE}"]
AUDIT_SELECTION = ["./tests/test_auth.py::test_audit_lockout", f"./{AUDIT}"]


@pytest.fixture
def siblings(files_repo):
    repo = files_repo(
        {
            SPEC: HEAD + requirement(),
            "value.py": "def value():\n    return 1\n",
            "tests/test_value.py": (
                "from value import value\n"
                "# [utest->shop-req-1]\ndef test_value():\n    assert value() == 1\n"
                "# [utest->shop-req-1]\ndef test_empty():\n    assert 1 == 1\n"
            ),
        }
    )
    return repo, build_index(specs.read(repo), adapters.scan(repo))


def _observe_report(monkeypatch, observe):
    launch = evidence._process

    def run(command, root, env):
        done = launch(command, root, env)
        if command[1:4] == ["-m", "coverage", "json"]:
            assert done.returncode == 0
            observe(Path(command[command.index("-o") + 1]))
        return done

    monkeypatch.setattr(evidence, "_process", run)


def test_passing_sibling_with_zero_hits_differs_from_an_absent_measurement(siblings, monkeypatch):
    repo, index = siblings
    empty = "tests/test_value.py::test_empty"
    populated = {"tests/test_value.py::test_value": {("value.py", 2)}}
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    assert measured.hits == populated | {empty: frozenset()}

    def omit_sibling(report):
        data = json.loads(report.read_bytes())
        for file in data["files"].values():
            for contexts in file["contexts"].values():
                contexts[:] = [name for name in contexts if empty not in name]
        report.write_text(json.dumps(data))

    _observe_report(monkeypatch, omit_sibling)
    missing = coverage.discover(repo, index)
    assert missing.failing == ()
    assert missing.hits == populated


def test_same_nodes_real_coverage_requires_the_original_attempt(siblings, monkeypatch, tmp_path):
    repo, index = siblings
    report = tmp_path / "prior.json"
    _observe_report(monkeypatch, lambda path: report.write_bytes(path.read_bytes()))
    required = evidence.required_cases(repo, index)
    version = evidence.input_version(repo)
    first = digest(b"first attempt")
    measured = coverage.discover(repo, index, required, binding=first, version=version)
    assert measured.failing == ()
    assert measured.hits["tests/test_value.py::test_value"] == {("value.py", 2)}
    pytest_runner.read_contexts(report, first)
    with pytest.raises(evidence.EvidenceError):
        pytest_runner.read_contexts(report, digest(b"next attempt"))


@pytest.fixture
def campaigns(monkeypatch):
    """Keep the exact configured nodes and the exit of each real mutmut run."""
    launch = evidence._run
    runs = []

    def observe(command, root, env):
        if "mutmut" not in command:
            return launch(command, root, env)
        config = configparser.ConfigParser()
        config.read(root / "setup.cfg")
        selected = config["mutmut"]["pytest_add_cli_args_test_selection"].strip().splitlines()
        code = launch(command, root, env)
        runs.append((sorted(selected), code))
        return code

    monkeypatch.setattr(evidence, "_run", observe)
    return runs


def test_a_default_counts_only_for_a_requirement_whose_tests_call_the_function(files_repo):
    """Loading the module runs every `def` line, also that of a function which only another requirement calls."""
    repo = files_repo(
        {
            SPEC: HEAD + requirement() + requirement("shop-req-2", "shop-scn-2", name="Rate"),
            "price.py": (
                "def net(value):\n    return value + 1\n\n\n"
                'def gross(value, rate=2):\n    """Add the rate."""\n    return value + rate\n'
            ),
            "tests/test_price.py": (
                "from price import gross, net\n"
                "# [utest->shop-req-1]\ndef test_net():\n    assert net(3) == 4\n"
                "# [utest->shop-req-2]\ndef test_gross():\n    assert gross(3) > 3\n"
            ),
        }
    )
    measured = coverage.discover(repo, build_index(specs.read(repo), adapters.scan(repo)))
    index = measured.index
    levels = {"shop-req-1": "judged", "shop-req-2": "judged"}
    found = evidence.gather(repo, index, levels, failing=measured.failing)
    default = {(each.subject, each.code) for each in found.mutants if (each.path, each.line) == ("price.py", 5)}
    assert default == {("shop-req-1", 33), ("shop-req-2", 0)}
    failed = evidence.evidence_failed(repo, index, found)
    assert [(each.path, each.line, each.subject) for each in failed] == [("price.py", 5, "shop-req-2")]
    entries = evidence.entries(repo, index, levels, found, failed)
    assert {req: entry["result"] for req, entry in entries.items()} == {"shop-req-1": "passed", "shop-req-2": "failed"}


def test_only_requirements_with_mutable_lines_run_a_campaign(fixture_repo, campaigns):
    """The three requirements share one file. Only the message has a mutation target."""
    repo = fixture_repo("seeded-change")
    measured = coverage.discover(repo, build_index(specs.read(repo), adapters.scan(repo)))
    assert not measured.failing
    index = measured.index
    assert sorted((str(n.owner), str(n.scenario), n.example, n.node, n.paths) for n in index.bdd_nodes) == [
        ("checkout-req-1", "checkout-scn-1", 4, RATE, (BDD,)),
        ("checkout-req-2", "checkout-scn-2", 10, NOTICE, (BDD,)),
        ("checkout-req-3", "checkout-scn-3", 16, AUDIT, (BDD,)),
    ]
    levels = dict.fromkeys(structural.traced(index), "judged")
    found = evidence.gather(repo, index, levels, failing=measured.failing)
    assert campaigns == [(NOTICE_SELECTION, 0)]
    assert {mutant.subject for mutant in found.mutants} == {"checkout-req-2"}
    fresh = evidence.entries(repo, index, levels, found, evidence.evidence_failed(repo, index, found))
    assert {key: value["result"] for key, value in fresh.items()} == {"checkout-req-2": "passed"}
    held = {"checkout-req-1": {"result": "passed"}, "checkout-req-3": {"result": "passed"}}
    assert evidence.merged(held, fresh, index, levels) == fresh


def test_pin_the_run_kills_the_five_mutants_of_the_rate_limit_requirement(fixture_repo, campaigns):
    """A pin, green from the start: `checkout-req-1` is evidenced by five killed mutants, not by a skipped run."""
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    index = build_index(specs.read(repo), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert not measured.failing
    index = measured.index
    levels = structural.traced(index)
    found = evidence.gather(repo, index, levels, failing=measured.failing)
    assert sorted(campaigns) == sorted([(RATE_SELECTION, 0), (NOTICE_SELECTION, 0), (AUDIT_SELECTION, 0)])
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
        rendered = judge.question_text(repo, question)
        assert "the member is told when they may try again" in rendered
        assert "return 15 if failures >= 5 else 0" in rendered
        assert 'assert lockout_message().startswith("Try again")' in rendered
        assert "the notice starts with Try again" not in rendered
        assert "def notice_prefix" not in rendered
        assert "tests/lockout.feature" not in rendered
        assert BDD not in rendered
