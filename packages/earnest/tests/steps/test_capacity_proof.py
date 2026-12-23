"""Exercise the copied counter command. Only the designated exit can select real Lean."""

import json
import os
import time

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import outputs
from tests.capacity_proof_support import CASES, digest
from tests.capacity_proof_support import InProcessExample as Example


scenarios("capacity_proof.feature")

REVIEWED = {
    "spec": "openspec/specs/remaining-capacity/spec.md",
    "challenges": "IndependentCases.json",
    "contract": "frozen-v1/Contract.lean",
    "review": "frozen-v1/validation.json",
}
VERSIONS = outputs.COUNTER_INPUTS | outputs.PROOF_FIELDS | {"validation"}


def _inputs(example):
    return {key: (example.project / path).read_bytes() for key, path in REVIEWED.items()}


def _plan(example, name):
    return json.loads((example.record(name) / "plan.json").read_text())


def _proof(example, name):
    return example.record(name) / "out/Proof.lean"


def _status(run, status):
    code, result = run
    assert (code, result["status"]) == ({"Verified": 0, "Failed": 1, "Incomplete": 2}[status], status), result
    if code:
        assert result["reasons"]
    return result


def _checked(run, status):
    result = _status(run, status)
    assert result["validation"]["status"] == "verified"
    assert result["proof"]["status"] == "checked"
    assert (
        result["behavior"]["status"] == {"Verified": "passed", "Failed": "failed", "Incomplete": "incomplete"}[status]
    )
    return result


def _rows(result, kind):
    rows = result["behavior"][kind]
    assert len(rows) == len(CASES)
    assert {row["id"] for row in rows} == CASES.keys()
    for row in rows:
        case = CASES[row["id"]]
        assert row["node"] == case.node
        assert row["binding"] == result["binding"]
        assert row["build"] == result["proof"]["build"]
        if kind == "calls":
            assert (row["args"], row["exit"], row["output"]) == (list(case.args), 0, f"{case.expected}\n")
    return {row["id"]: row for row in rows}


@pytest.fixture
def example(tmp_path):
    return Example(tmp_path / "example")


@given("the repo maintainer has the reviewed counter example")
@given("the coding agent has the reviewed counter example")
@given("the CI pipeline has the reviewed counter example")
def reviewed(example):
    assert json.loads(_inputs(example)["review"])["reviewed"]


@when("the translation, independent cases and review are changed one at a time", target_fixture="invalid")
def changed(example):
    attempts = {}
    for key in ("contract", "challenges", "review"):
        path = example.project / REVIEWED[key]
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        before = _inputs(example)
        attempts[key] = example.run(key)
        assert _inputs(example) == before
        path.write_bytes(original)
    return attempts


@then("each validation problem stops generation without rewriting the inputs")
def stopped(example, invalid):
    for key, run in invalid.items():
        result = _status(run, "Failed")
        assert result["validation"]["status"] == "failed"
        assert not _proof(example, key).exists()
        assert result["proof"]["status"] != "checked"
        assert not result["behavior"].get("calls")


@when("the proof is missing, invalid or admitted despite a successful compiler exit", target_fixture="attempts")
def bad_proofs(example, tmp_path):
    before = _inputs(example)
    attempts = [example.run("missing", candidate=tmp_path / "absent.lean")]
    assert _inputs(example) == before
    for mode in ("reject", "admit"):
        copy = Example(tmp_path / mode, mode=mode)
        attempts.append(copy.run(mode))
        assert _inputs(copy) == before
    return attempts


@then("validation stands but none of the attempts earns proof credit or changes the contract")
def no_credit(attempts):
    for run, expected in zip(attempts, ("missing", "rejected", "rejected"), strict=True):
        result = _status(run, "Incomplete" if expected == "missing" else "Failed")
        assert result["validation"]["status"] == "verified"
        assert result["proof"]["status"] == expected
        assert not result["behavior"].get("calls")


@when("the coding agent submits a valid theorem for another natural subtraction function", target_fixture="attempts")
def unrelated(example, tmp_path):
    candidate = tmp_path / "Other.lean"
    candidate.write_text(
        "def other (c n : Nat) := c - n\ntheorem other_correct (c n : Nat) : other c n = c - n := rfl\n"
    )
    return example.run("submitted", candidate=candidate), Example(tmp_path / "witness", mode="unrelated").run("witness")


@then("the unrelated theorem is rejected even if its own proof checks")
def reject_other(attempts):
    for run in attempts:
        result = _status(run, "Failed")
        assert result["validation"]["status"] == "verified"
        assert result["proof"]["status"] == "rejected"
        assert not result["behavior"].get("calls")


@when("Lean has the wrong version or leaves no checked module or axiom report", target_fixture="attempts")
def unavailable(example, tmp_path):
    example.lean = example.project / "empty-bin/lean"
    modes = ("wrong-version", "no-module", "no-witness")
    return [example.run("absent"), *(Example(tmp_path / mode, mode=mode).run(mode) for mode in modes)]


@then("the proof stays unverified and the attempt remains incomplete")
def unverified(attempts):
    for run in attempts:
        result = _status(run, "Incomplete")
        assert result["proof"]["status"] != "checked"
        assert not result["behavior"].get("calls")


@given("the repo maintainer has a verified attempt", target_fixture="first")
@given("the coding agent has a verified attempt", target_fixture="first")
def verified(example):
    return _checked(example.run("first"), "Verified")


@when("the repo maintainer changes each bound version separately", target_fixture="comparisons")
def edited(example, first):
    original = first["versions"]
    candidate = _proof(example, "first")
    assert original["source"] == digest(candidate.read_bytes())
    assert original["validation"] == first["validation"]["fingerprint"]
    comparisons = []
    for key, name in {**REVIEWED, "counter": "Counter.lean", "tests": "tests/test_counter.py"}.items():
        path = example.project / name
        before = path.read_bytes()
        assert original[key] == digest(before)
        after = before.replace(b"their difference", b"the difference") if key == "spec" else before + b"\n"
        assert before != after
        path.write_bytes(after)
        code, result = example.run(key, candidate=candidate)
        assert code != 0
        assert result["proof"]["status"] != "checked"
        assert (result["validation"]["status"] == "failed") == (key in REVIEWED), key
        assert result["versions"][key] == digest(after)
        comparisons.append((key, outputs.stale_fields(original, result["versions"], required=VERSIONS)))
        path.write_bytes(before)
    return comparisons


@then("each changed version is stale even for equivalent wording or code")
def stale(first, comparisons):
    for key, changes in comparisons:
        assert key in changes
    original = first["versions"]
    for key in ("theorem", "source", "proofModule", "counterModule", "driver", "build", "toolchain"):
        assert original[key] == first["proof"][key]
        assert outputs.stale_fields(original, {**original, key: digest(b"changed")}, required=VERSIONS) == [key]


@then("restoring the inputs allows a fresh check and preserves the earlier receipt")
def restored(example, first):
    fresh = _checked(example.run("again", candidate=_proof(example, "first")), "Verified")
    assert fresh["attempt"] != first["attempt"]
    assert fresh["binding"] != first["binding"]
    assert fresh["proof"]["source"] == first["proof"]["source"]
    assert json.loads((example.record("first") / "result.json").read_text()) == first


@given("the repo maintainer has the reviewed counter example and the pinned Lean build", target_fixture="demo")
def selected_compiler(tmp_path):
    return Example(tmp_path, real=os.environ.get("EARNEST_TEST_REAL_LEAN") == "1")


@when("the supervisor generates the proof and checks it against the executable", target_fixture="complete")
def generate(demo):
    return _checked(demo.run("full"), "Verified")


@then("the unit case and all four scenarios pass on that build without granting project completion")
def complete_counter(demo, complete):
    plan = _plan(demo, "full")
    assert complete["binding"] == plan["binding"]
    assert complete["proof"]["source"] == digest(_proof(demo, "full").read_bytes())
    assert complete["behavior"]["exit"] == 0
    assert not (demo.project / ".earnest/assessment.json").exists()
    _rows(complete, "calls")
    for row in _rows(complete, "tests").values():
        assert row["setup"] == row["call"] == row["teardown"] == "passed"


@when("the supervisor repeats the check without the over-capacity BDD test", target_fixture="partial")
def withheld(demo):
    demo.withhold()
    return _checked(demo.run("partial"), "Incomplete")


@then("the same five cases are planned and the missing case blocks verification despite a checked proof")
def over_capacity_missing(demo, complete, partial):
    before, after = _plan(demo, "full"), _plan(demo, "partial")
    assert before["cases"] == after["cases"]
    assert {row["id"]: (row["args"], row["expected"]) for row in after["cases"]} == {
        key: (list(case.args), case.expected) for key, case in CASES.items()
    }
    assert before["versions"]["spec"] == after["versions"]["spec"]
    assert before["versions"]["feature"] == after["versions"]["feature"]
    assert complete["binding"] != partial["binding"] == after["binding"]
    assert "capacity-scn-3" in " ".join(partial["reasons"])
    assert {row["id"] for row in partial["behavior"]["calls"]} == CASES.keys() - {"capacity-scn-3"}


@when(
    "a passing test has no call, a prior call, another build or a duplicate call with the same answer",
    target_fixture="decisions",
)
def replace_call(example, first):
    current = _checked(example.run("current"), "Verified")
    plan = _plan(example, "current")
    calls = _rows(current, "calls")
    target = calls.pop("capacity-scn-3")
    old = _rows(first, "calls")["capacity-scn-3"]
    assert old["binding"] != current["binding"]
    decisions = []
    for replacement in ([], [old], [{**target, "build": digest(b"other")}], [calls["capacity-scn-2"]]):
        behavior = {**current["behavior"], "calls": [*calls.values(), *replacement]}
        decisions.append(outputs.assess_counter(plan, current["proof"], behavior))
    return decisions


@then("the validator reports the missing current case as a gap")
def gap(decisions):
    for failures, gaps in decisions:
        assert not failures
        assert "capacity-scn-3" in " ".join(gaps)


def _after_call(copy, case, action):
    tests = copy.project / "tests/test_counter.py"
    with tests.open("a") as source:
        source.write(f"""
import pytest

@pytest.fixture(autouse=True)
def require_full_pass(request):
    yield
    if request.node.nodeid == {CASES[case].node!r}:
        {action}
""")


@when(
    "a result is wrong, the counter exits unsuccessfully or a required test fails alongside a missing case",
    target_fixture="attempts",
)
def failed(example, tmp_path):
    attempts = {}
    for mode in ("wrong-output", "call-error", "assertion"):
        if mode == "assertion":
            copy = example
            _after_call(copy, "capacity-scn-1", "assert False")
        else:
            copy = Example(tmp_path / mode, mode=mode)
        copy.withhold()
        attempts[mode] = copy.run(mode)
    return attempts


@then("each failure names the case and takes precedence over the gap while the proof stays checked")
def failure_wins(attempts):
    for mode, run in attempts.items():
        result = _checked(run, "Failed")
        assert "capacity-scn-1" in " ".join(result["reasons"])
        calls = {row["id"]: row for row in result["behavior"]["calls"]}
        assert "capacity-scn-3" not in calls
        room = calls["capacity-scn-1"]
        if mode == "call-error":
            assert room["exit"] != 0
        elif mode == "wrong-output":
            assert (room["exit"], room["output"]) == (0, "0\n")
        else:
            assert (room["exit"], room["output"]) == (0, "3\n")
            assert any(r["id"] == "capacity-scn-1" and r["teardown"] == "failed" for r in result["behavior"]["tests"])


@given("the coding agent has a slow compiler", target_fixture="slow")
def slow_compiler(tmp_path):
    return Example(tmp_path, mode="timeout")


@when("the attempt reaches its deadline during the build", target_fixture="expired")
def expire(slow):
    deadline = time.time() + 3
    return deadline, slow.run("expired", deadline=deadline)


@then("the attempt stays incomplete despite the generated candidate")
def deadline_wins(slow, expired):
    deadline, run = expired
    result = _status(run, "Incomplete")
    assert _plan(slow, "expired")["deadline"] == deadline
    assert _proof(slow, "expired").is_file()
    assert result["validation"]["status"] == "verified"
    assert result["proof"]["status"] != "checked"
    assert result["behavior"]["status"] == "incomplete"


@when("a unit case or a scenario lacks a full pass after all five correct calls", target_fixture="skipped")
def skip_pass(example, tmp_path):
    skipped = {}
    for key, copy in (("capacity-req-1", example), ("capacity-scn-3", Example(tmp_path / "bdd"))):
        _after_call(copy, key, "pytest.skip('no full pass')")
        skipped[key] = copy.run("skip"), _plan(copy, "skip")
    return skipped


@then("the supervisor reports the affected case as incomplete despite the matching output")
def missing_pass(skipped):
    for key, (run, plan) in skipped.items():
        result = _checked(run, "Incomplete")
        assert key in " ".join(result["reasons"])
        _rows(result, "calls")
        tests = _rows(result, "tests")
        assert tests.pop(key)["teardown"] == "skipped"
        behavior = {**result["behavior"], "tests": list(tests.values())}
        failures, gaps = outputs.assess_counter(plan, result["proof"], behavior)
        assert not failures
        assert key in " ".join(gaps)
