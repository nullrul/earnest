import configparser
import json
from pathlib import Path

import pytest

from earnest import adapters, cli, coverage, evidence, judge, pytest_runner, specs, structural
from earnest.index import build_index, digest
from tests.conftest import lay_over, verdicts_file
from tests.own_package_support import FOLDER, small_package
from tests.sarif import located, run_earnest, sarif_run, write
from tests.spec_text import HEAD, SPEC, requirement


BDD = "tests/test_lockout_bdd.py"
RATE = f"{BDD}::test_a_member_is_locked_out_after_five_failed_logins"
NOTICE = f"{BDD}::test_a_lockedout_member_is_told_when_to_try_again"
AUDIT = f"{BDD}::test_a_lockout_is_recorded"
UNITS = ("test_count_failed_logins", "test_lockout_message", "test_audit_lockout")
EVERY_LINKED_TEST = sorted(
    [*(f"./tests/test_auth.py::{name}" for name in UNITS), *(f"./{n}" for n in (RATE, NOTICE, AUDIT))]
)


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

    def run(command, root, env, *over):
        done = launch(command, root, env, *over)
        if command[3:4] == ["json"]:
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
    launch = evidence._mutate
    runs = []

    def observe(parts, *args):
        config = configparser.ConfigParser()
        config.read(parts[0].copy / "setup.cfg")
        selected = config["mutmut"]["pytest_add_cli_args_test_selection"].strip().splitlines()
        launch(parts, *args)
        runs.append(sorted(selected))

    monkeypatch.setattr(evidence, "_mutate", observe)
    return runs


@pytest.mark.parametrize(
    ("source", "use"),
    [
        (
            "def rate(value=2):\n    return value\n",
            (
                "    code = 'from price import rate; print(rate())'\n"
                "    done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True)\n"
                "    assert int(done.stdout) > 0\n"
            ),
        ),
        (
            "def rate(value=2):\n    return value\n",
            "    assert inspect.signature(price.rate).parameters['value'].default > 0\n",
        ),
        ("async def rate(value=2):\n    return value\n", "    price.rate().close()\n"),
        ("def rate(value=2):\n    return value\n", ""),
    ],
    ids=["subprocess", "signature", "never-awaited", "unused"],
)
def test_a_default_counts_even_when_no_call_of_its_function_is_seen(files_repo, source, use):
    """A test can use a default without a call that mutmut sees."""
    repo = files_repo(
        {
            SPEC: HEAD + requirement(),
            "price.py": f"def net(value):\n    return value + 1\n\n\n{source}",
            "tests/test_price.py": (
                "import inspect\nimport subprocess\nimport sys\n\nimport price\n\n\n"
                f"# [utest->shop-req-1]\ndef test_net():\n    assert price.net(3) == 4\n{use}"
            ),
        }
    )
    measured = coverage.discover(repo, build_index(specs.read(repo), adapters.scan(repo)))
    index = measured.index
    found = evidence.gather(repo, index, {"shop-req-1": "judged"}, failing=measured.failing)
    failed = evidence.evidence_failed(repo, index, found)
    assert [(each.path, each.line, each.subject) for each in failed] == [("price.py", 5, "shop-req-1")]
    entries = evidence.entries(repo, index, {"shop-req-1": "judged"}, found, failed)
    assert entries["shop-req-1"]["result"] == "failed"


def test_only_requirements_with_mutable_lines_hold_mutants_of_the_one_run(fixture_repo, campaigns):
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
    assert campaigns == [EVERY_LINKED_TEST]
    assert {mutant.subject for mutant in found.mutants} == {"checkout-req-2"}
    fresh = evidence.entries(repo, index, levels, found, evidence.evidence_failed(repo, index, found))
    assert {key: value["result"] for key, value in fresh.items()} == {"checkout-req-2": "passed"}
    held = {"checkout-req-1": {"result": "passed"}, "checkout-req-3": {"result": "passed"}}
    assert evidence.merged(held, fresh, index, levels) == fresh


def test_pin_the_run_kills_the_five_mutants_of_the_rate_limit_requirement(fixture_repo, campaigns):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    index = build_index(specs.read(repo), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert not measured.failing
    index = measured.index
    levels = structural.traced(index)
    found = evidence.gather(repo, index, levels, failing=measured.failing)
    assert campaigns == [EVERY_LINKED_TEST]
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
    also_held_by_audit = [
        mutant for mutant in found.mutants if mutant.subject == "checkout-req-3" and mutant.line == 10
    ]
    assert [mutant.key for mutant in also_held_by_audit] == [mutant.key for mutant in region]
    assert all(mutant.code in evidence._KILLED for mutant in also_held_by_audit)
    assert not [item for item in evidence.evidence_failed(repo, index, found) if item.line == 10]
    assert found.own["checkout-req-1"]


def test_notice_questions_use_the_measured_production_and_linked_test_bodies(fixture_repo, monkeypatch, capsys):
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


def test_tests_that_need_their_order_pass_mutmuts_own_clean_run_but_prove_no_detection(tmp_path, monkeypatch):
    root = small_package(tmp_path / "project")
    path = f"{FOLDER}/tests/test_unit.py"
    cases = "".join(
        f"# [utest->shop-req-1]\ndef test_{at}():\n    {'seen.append' if at else 'seen[:] = '}({at if at else [0]})\n"
        f"    assert seen == list(range({at + 1}))\n    assert value() == 1\n"
        for at in range(8)
    )
    cases = cases.replace("seen[:] =", "time.sleep(0.1); seen[:] =")  # mutmut runs the fastest test first
    write(root, path, f"import time\nfrom pkg.value import value\nseen = []\n{cases}")
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    run = run_earnest(root, "check")
    assert run.returncode == 2, run.stderr
    assert "Failed to run clean test" not in run.stderr
    assert "does not pass on the unchanged code (exit 1) before their first mutant" in run.stderr


def test_a_child_in_another_folder_can_catch_a_mutant_without_adding_coverage(tmp_path, monkeypatch):
    root = small_package(tmp_path / "project")
    source = f"{FOLDER}/src/pkg/value.py"
    write(root, source, "def value():\n    return 1\n\ndef other():\n    return 2\n\ndef child_only():\n    return 3\n")
    write(
        root,
        f"{FOLDER}/tests/test_unit.py",
        "import os, subprocess, sys\nfrom pkg.value import other\n"
        "# [utest->shop-req-1]\ndef test_unit(tmp_path):\n"
        "    other()  # Only the child checks its result.\n"
        "    code = 'from pkg.value import other, child_only; assert other() == 2 and child_only() == 3'\n"
        "    env = dict(os.environ, PYTHONPATH=os.path.abspath('src'))\n"
        "    subprocess.run([sys.executable, '-c', code], cwd=tmp_path, env=env, check=True)\n",
    )
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    run = run_earnest(root, "check")
    assert run.returncode == 0, run.stderr
    report = sarif_run(run.stdout)
    assert report["properties"]["traceLevels"] == {"shop-req-1": "evidenced"}
    assert [located(r) for r in report["results"] if r["ruleId"] == "earnest/uncovered"] == [(source, 8)]


def test_a_failure_of_the_unmutated_run_shows_what_the_test_said(tmp_path, monkeypatch):
    root = small_package(tmp_path / "project")
    write(
        root,
        f"{FOLDER}/tests/test_unit.py",
        "import os\nfrom pkg.value import value\n# [utest->shop-req-1]\ndef test_unit():\n    assert value() == 1\n"
        '    assert os.environ.get("MUTANT_UNDER_TEST") != "", "the second run differs"\n',
    )
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    run = run_earnest(root, "check")
    assert run.returncode == 2, run.stderr
    assert "mutmut exited with 1 for shop-req-1, so its run is incomplete:" in run.stderr
    assert "the second run differs" in run.stderr
    assert not (root / ".earnest").exists()
