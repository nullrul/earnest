"""Use real mutation runs over code that several requirements share."""

import json
from shutil import copytree, ignore_patterns
from unittest.mock import patch

from pytest_bdd import given, scenarios, then, when

from earnest import coverage, evidence, reporter
from tests.counts_support import FIRST, SECOND, SOURCE, counts
from tests.open_changes_support import invoke
from tests.sarif import located, read, record, write


scenarios("bdd_mutations.feature")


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


NEXT = "def count(n):\n    return n + 1\n"  # two mutants: `n - 1` and `n + 2`
EXACT, HALF, NOTHING = "assert count(1) == 2", "assert count(1) > 1", "assert count(1) is not None"


def shared(files_repo, first, second):
    """Give two requirements one line. Each test text goes into both a unit test and a BDD case, or as a pair."""
    texts = [each if isinstance(each, tuple) else (each, each) for each in (first, second)]
    names = [("First count", "The first count SHALL be one more."), ("Next count", "The next count SHALL be one more.")]
    return counts(files_repo, NEXT, [(*name, *text) for name, text in zip(names, texts, strict=True)])


@given(
    "the repo maintainer has a shared count that the first tests check in part and only the second BDD case exactly",
    target_fixture="repo",
)
def shared_detection(files_repo):
    return shared(files_repo, HALF, (HALF, EXACT))


@given(
    "the repo maintainer has two requirements whose tests miss the same change of a shared count", target_fixture="repo"
)
def shared_miss(files_repo):
    return shared(files_repo, HALF, HALF)


@given("a test without a tag checks that count exactly")
def untagged(repo):
    write(repo, "tests/test_free.py", f"from pkg.counts import count\n\ndef test_free():\n    {EXACT}\n")


@given(
    "the repo maintainer has two requirements for a shared count and only the tests of the second detect a change",
    target_fixture="repo",
)
def no_own_detection(files_repo):
    return shared(files_repo, NOTHING, EXACT)


@given("the coding agent has checked two requirements that share a line and both are evidenced", target_fixture="repo")
def both_checked(files_repo, capsys):
    repo = shared(files_repo, HALF, EXACT)
    result = invoke(repo, capsys, "check")
    assert result.code == 0, result.err
    assert invoke(repo, capsys, "lint").levels == {FIRST: "evidenced", SECOND: "evidenced"}
    return repo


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


@then("both changes count as detected for both requirements")
def owners(observed):
    _, _, mutants = observed
    assert len(mutants) == 4
    for req in (FIRST, SECOND):
        assert [(m.path, m.line, m.code) for m in mutants if m.subject == req] == [(SOURCE, 2, 1)] * 2


@then("both requirements reach evidenced and the check exits 0")
def both_evidenced(observed):
    result, _, _ = observed
    assert result.code == 0, result.err
    assert not result.results
    assert result.levels == {FIRST: "evidenced", SECOND: "evidenced"}


def subjects(result):
    return [obs["subject"] for finding in result.results for obs in finding["properties"]["observations"]]


@then("each requirement gets a surviving mutant error at the shared line")
def missed_twice(observed):
    result, _, _ = observed
    assert sorted(subjects(result)) == [FIRST, SECOND]
    for finding in result.results:
        assert (finding["ruleId"], finding["level"]) == ("earnest/evidence-failed", "error")
        assert located(finding) == (SOURCE, 2)
        assert "survives the tests of every requirement" in finding["message"]["text"]


@then("both requirements stay judged and the check exits 1")
def both_judged(observed):
    result, _, _ = observed
    assert result.code == 1, result.err
    assert result.levels == {FIRST: "judged", SECOND: "judged"}


@when("the coding agent checks it as it is, with --all-mutants and with three workers", target_fixture="runs")
def each_way(repo, capsys):
    found = [invoke(repo, capsys, "check"), invoke(repo, capsys, "check", "--all-mutants")]
    write(repo, "earnest.toml", "[mutation]\nworkers = 3\n")
    return [*found, invoke(repo, capsys, "check")]


@then("each check reports only that the first requirement's own tests detect nothing, and exits 1")
def only_own(runs):
    for result in runs:
        assert result.code == 1, result.err
        assert subjects(result) == [FIRST]
        assert located(result.results[0]) == (SOURCE, 2)
        assert "its own linked tests catch none of the 2 mutants" in result.results[0]["message"]["text"]


@then("only the second requirement reaches evidenced each time")
def second_evidenced(runs):
    assert [result.levels for result in runs] == [{FIRST: "judged", SECOND: "evidenced"}] * 3


@when("the agent edits only the tagged test of the second requirement and runs earnest lint", target_fixture="linted")
def edited_neighbour(repo, capsys):
    path = "tests/test_counter_2.py"
    write(repo, path, read(repo, path).replace("== 2", "== 2 and True"))
    return invoke(repo, capsys, "lint")


@then("both requirements are traced and the assessment is unchanged")
def both_traced(linted):
    assert linted.levels == {FIRST: "traced", SECOND: "traced"}
    assert linted.before == linted.after


@when(
    "the saved list of linked tests of the first is removed, emptied or changed and earnest lint runs",
    target_fixture="forged",
)
def forged_entries(repo, capsys):
    saved = read(repo, reporter.RECORD)
    held = json.loads(saved)
    key = held["evidence"][FIRST]["key"]
    pool = key["pool"]
    found = []
    for wrong in (None, {}, [], {**pool, "tests": "sha256:0"}, {**pool, "files": []}, {**pool, "files": "x"}):
        if wrong is None:
            del key["pool"]
        else:
            key["pool"] = wrong
        write(repo, reporter.RECORD, json.dumps(held))
        found.append(invoke(repo, capsys, "lint"))
    write(repo, reporter.RECORD, saved)
    return found


@then("the first requirement is traced each time and the second stays evidenced")
def forgery_ignored(forged):
    assert [run.levels for run in forged] == [{FIRST: "traced", SECOND: "evidenced"}] * len(forged)


@when(
    "a step file of the second is weakened, its row is removed from the first's list and earnest lint runs",
    target_fixture="linted",
)
def hidden_step_file(repo, capsys):
    path = "tests/test_shop_scn_2.py"
    weaker = read(repo, path).replace(EXACT, HALF)
    assert weaker != read(repo, path)
    write(repo, path, weaker)
    held = record(repo)
    files = held["evidence"][FIRST]["key"]["pool"]["files"]
    kept = [row for row in files if row["path"] != path]
    assert len(kept) == len(files) - 1
    held["evidence"][FIRST]["key"]["pool"]["files"] = kept
    write(repo, reporter.RECORD, json.dumps(held))
    return invoke(repo, capsys, "lint")
