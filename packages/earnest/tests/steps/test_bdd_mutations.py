"""Use real per-requirement mutation runs to distinguish shared code from shared detection."""

import json
from shutil import copytree, ignore_patterns
from unittest.mock import patch

from pytest_bdd import given, scenarios, then, when

from earnest import coverage, evidence
from tests.bdd_support import pair
from tests.judge_support import answer
from tests.open_changes_support import invoke
from tests.sarif import located, read, write
from tests.spec_text import SPEC, block, spec


scenarios("bdd_mutations.feature")

SOURCE = "src/pkg/counts.py"
FIRST, SECOND = "shop-req-1", "shop-req-2"
IMPORT = "from pkg.counts import count"


def counts(files_repo, body, cases):
    requirements, files, answers = [], {}, {}
    for number, (name, statement, unit, _) in enumerate(cases, 1):
        requirement = f"shop-req-{number}"
        scenario = f"shop-scn-{number}"
        requirements.append(block(name, requirement, scenario, statement=statement))
        path = f"tests/test_counter_{number}.py"
        files[path] = f"{IMPORT}\n\n# [utest->{requirement}]\ndef test_count():\n    {unit}\n"
        answers[requirement] = {"implemented": answer(file=SOURCE, line=2), "tested": answer(file=path, line=5)}
    root = files_repo(
        {
            SPEC: spec(*requirements),
            "src/pkg/__init__.py": "",
            SOURCE: body,
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "stub.json": json.dumps(answers),
            **files,
        }
    )
    for number, (name, _, _, example) in enumerate(cases, 1):
        pair(root, f"shop-scn-{number}", f"{name} works", imports=IMPORT, assertion=example)
    return root


@given(
    "the repo maintainer checks the first count in a unit test and the second count only in a BDD case",
    target_fixture="repo",
)
def branches(files_repo):
    return counts(
        files_repo,
        "def count(second):\n    if second:\n        return 2\n    return 1\n",
        [
            (
                "Second count",
                "The counter SHALL return 1 first and 2 second.",
                "assert count(False) == 1",
                "assert count(True) == 2",
            )
        ],
    )


@given(
    "the repo maintainer has two requirements for a shared count and only the second BDD case checks it exactly",
    target_fixture="repo",
)
def shared(files_repo):
    return counts(
        files_repo,
        "def count():\n    return 1\n",
        [
            ("Initial count", "The initial count SHALL be one.", "assert count() > 0", "assert count() > 0"),
            ("Default count", "The default count SHALL be one.", "assert count() > 0", "assert count() == 1"),
        ],
    )


@when("the coding agent checks the counts with the offline judge and real mutations", target_fixture="observed")
def checked(repo, capsys, monkeypatch):
    measurements, campaigns = [], []
    discover, gather = coverage.discover, evidence.gather

    def measured(*args, **kwargs):
        result = discover(*args, **kwargs)
        measurements.append(result)
        return result

    def gathered(*args, **kwargs):
        result = gather(*args, **kwargs)
        campaigns.append(result)
        return result

    monkeypatch.setattr(coverage, "discover", measured)
    monkeypatch.setattr(evidence, "gather", gathered)
    result = invoke(repo, capsys, "check")
    assert result.code != 2, result.err
    (original,) = measurements
    (proof,) = campaigns
    assert not original.failing
    return result, original, proof.mutants


@then("the two tests share the decision but only the BDD case covers the second count")
def branches_seen(observed):
    _, original, _ = observed
    assert original.hits["tests/test_counter_1.py::test_count"] == {(SOURCE, 2), (SOURCE, 4)}
    assert original.hits["tests/test_shop_scn_1.py::test_shop_scn_1"] == {(SOURCE, 2), (SOURCE, 3)}


@then("the judge sees both branches and only the tagged unit test as test text")
def asked(observed):
    result, _, _ = observed
    assert sorted(question.kind for question in result.questions) == ["implemented", "tested"]
    for question in result.questions:
        assert {region.path for region in question.tagged["tested"]} == {"tests/test_counter_1.py"}
        assert {region.path for region in question.tagged["implemented"]} == {SOURCE}
        lines = {n for region in question.tagged["implemented"] for n in range(region.first, region.last + 1)}
        assert {2, 3, 4} <= lines


@then("that branch's mutants are detected and the requirement is evidenced")
def detected(observed):
    result, _, mutants = observed
    branch = [m for m in mutants if m.subject == FIRST and (m.path, m.line) == (SOURCE, 3)]
    assert branch
    assert {m.code for m in branch} == {1}
    assert result.code == 0, result.err
    assert result.levels == {FIRST: "evidenced"}


@when("the maintainer changes only the second return value in a disposable copy", target_fixture="broken")
def wrong_count(repo, capsys):
    variant = copytree(repo, repo.parent / "altered", ignore=ignore_patterns(".earnest"))
    source = read(variant, SOURCE)
    assert source.count("return 2") == 1
    write(variant, SOURCE, source.replace("return 2", "return 3"))
    measurements = []
    discover = coverage.discover

    def observe(*args, **kwargs):
        result = discover(*args, **kwargs)
        measurements.append(result)
        return result

    with patch.object(coverage, "discover", observe):
        result = invoke(variant, capsys, "check")
    (measured,) = measurements
    return result, measured


@then("just the BDD case fails and the new check stops before judgement")
def bdd_failure(broken):
    result, measured = broken
    assert {p.node: p.outcome for p in measured.phases if p.when == "call"} == {
        "tests/test_counter_1.py::test_count": "passed",
        "tests/test_shop_scn_1.py::test_shop_scn_1": "failed",
    }
    assert result.code == 1, result.err
    assert result.judgements == result.mutations == 0
    assert result.before is result.after is None


@then("the same mutation survives for the first requirement and is detected for the second")
def owners(observed):
    _, _, mutants = observed
    shared = [m for m in mutants if (m.path, m.line) == (SOURCE, 2)]
    survivors = {m.key for m in shared if m.subject == FIRST and m.code == 0}
    kills = {m.key for m in shared if m.subject == SECOND and m.code == 1}
    assert survivors & kills


@then("only the first requirement gets a finding on the shared line and only the second reaches evidenced")
def one_survivor(observed):
    result, _, _ = observed
    (finding,) = result.results
    assert finding["ruleId"] == "earnest/evidence-failed"
    assert located(finding) == (SOURCE, 2)
    assert finding["level"] == "error"
    assert {obs["subject"] for obs in finding["properties"]["observations"]} == {FIRST}
    assert result.code == 1, result.err
    assert result.levels == {FIRST: "judged", SECOND: "evidenced"}
