"""Exercise the copied capacity example with only the Lean process replaced."""

import json
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when


scenarios("capacity_contract.feature")

_EXAMPLE = "examples/capacity-counter"
# mutmut runs a copy of the tests one folder deeper, so the depth of this file is not fixed.
EXAMPLE = next(top / _EXAMPLE for top in Path(__file__).resolve().parents if (top / _EXAMPLE).is_dir())
SPEC = "openspec/specs/remaining-capacity/spec.md"
CASES = "IndependentCases.json"
VERSION = "Lean (version 4.19.0, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)"


class _Lean:
    """Supply observations from the triples alone, without consulting the permit flags."""

    def __init__(self, cases):
        triples = [(case["capacity"], case["occupied"], case["result"]) for case in cases]
        self.matrix = [
            [r <= c for c, _, r in triples],
            [r > 0 if n == c else r == max(c - n, 0) for c, n, r in triples],
            [r == max(c - n, 0) for c, n, r in triples],
        ]
        self.version = VERSION
        self.output = json.dumps(self.matrix)
        self.status = 0
        self.challenges = 0

    def run(self, args, **kwargs):
        assert Path(args[0]).name == "lean"
        assert kwargs["timeout"] > 0
        if list(args[1:]) == ["--version"]:
            output, status = self.version, 0
        else:
            assert {"--stdin", "-j1", "-DwarningAsError=true"} <= set(args)
            assert kwargs["input"]
            self.challenges += 1
            output, status = self.output, self.status
        error = "Lean failed" if status else ""
        if not (kwargs.get("text") or kwargs.get("encoding")):
            output, error = output.encode(), error.encode()
        done = subprocess.CompletedProcess(args, status, output, error)
        if kwargs.get("check"):
            done.check_returncode()
        return done


@pytest.fixture
def counter(tmp_path):
    return shutil.copytree(EXAMPLE, tmp_path / "counter", ignore=shutil.ignore_patterns("frozen-v1", "__pycache__"))


@pytest.fixture
def lean(counter, monkeypatch):
    process = _Lean(json.loads((counter / CASES).read_text())["cases"])
    monkeypatch.setattr(shutil, "which", lambda name: "/offline/lean" if name == "lean" else None)
    monkeypatch.setattr(subprocess, "run", process.run)
    return process


@pytest.fixture
def invoke(counter, lean, capsys):
    def command(*args):
        main = runpy.run_path(str(counter / "validate.py"))["main"]
        status = main(list(args))
        output = capsys.readouterr()
        return subprocess.CompletedProcess(args, status, output.out, output.err)

    return command


def _success(run):
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def _refusal(run):
    assert run.returncode != 0
    assert not run.stdout
    assert run.stderr.strip()
    return run.stderr.lower()


@given("the repo maintainer has independent cases for capacity, occupancy and proposed result", target_fixture="cases")
def independent_cases(counter):
    cases = json.loads((counter / CASES).read_text())["cases"]
    triples = {c["id"]: (c["capacity"], c["occupied"], c["result"], c["permitted"]) for c in cases}
    assert triples["C02"] == (5, 2, 0, False)
    assert triples["C04"] == (5, 5, 0, True)
    assert triples["C06"] == (5, 6, 0, True)
    assert triples["C08"] == (0, 0, 0, True)
    return cases


@when("the coding agent prepares the three translations", target_fixture="report")
@given("the repo maintainer has a corrected contract matching the independent cases", target_fixture="report")
def prepared(invoke, lean, counter):
    report = _success(invoke("prepare"))
    assert lean.challenges == 1
    assert not (counter / "frozen-v1").exists()
    assert report["evidence"]["rejected"]["candidate"] == []
    return report


@then("the weak contract admits the forbidden result 0 for 5 slots and 2 occupied")
def weak_witness(report):
    assert "C02" in report["evidence"]["rejected"]["weak"]


@then("the overstrict contract excludes the valid result 0 for 5 slots and 5 occupied")
def overstrict_witness(report):
    assert "C04" in report["evidence"]["rejected"]["overstrict"]


@then("the correction matches all cases including over capacity and zero capacity")
def all_decisions(report, cases, lean):
    for identifier in ("capacity-req-1", "capacity-scn-1", "capacity-scn-2", "capacity-scn-3", "capacity-scn-4"):
        assert identifier in report["contract"]
    for name, row in zip(("weak", "overstrict", "candidate"), lean.matrix, strict=True):
        expected = [case["id"] for case, decision in zip(cases, row, strict=True) if decision != case["permitted"]]
        assert report["evidence"]["rejected"][name] == expected


@when("the coding agent prepares with failed, incomplete and unreadable Lean runs", target_fixture="failures")
def bad_runs(invoke, lean):
    lean.status = 1
    failed = invoke("prepare")
    lean.status = 0
    lean.output = json.dumps([*lean.matrix[:2], lean.matrix[2][:-1]])
    short = invoke("prepare")
    lean.output = "unreadable"
    return failed, short, invoke("prepare")


@then("each failure is reported without a verdict")
def no_verdict(failures, lean, counter):
    assert lean.challenges == len(failures)
    for run in failures:
        assert "lean" in _refusal(run)
    assert not (counter / "frozen-v1").exists()


@given("the coding agent removes the equality rule and the exactly full scenario in a copy", target_fixture="edited")
def remove_equality(counter):
    spec = counter / SPEC
    text = spec.read_text().replace("at or above capacity", "above capacity")
    edited = text[: text.index("#### Scenario: Exactly full")] + text[text.index("#### Scenario: Over capacity") :]
    spec.write_text(edited)
    return edited


@when("the coding agent tries to validate and freeze the counter for 5 slots and 5 occupied", target_fixture="attempts")
def unresolved(invoke):
    return invoke("prepare"), invoke("freeze", "--reviewed", "0" * 64)


@then("the maintainer is asked to resolve the full case before Lean runs")
def refer_to_maintainer(attempts, lean):
    assert lean.challenges == 0
    for run in attempts:
        reason = _refusal(run)
        assert "maintainer" in reason
        assert "full" in reason or "equal" in reason


@then("the requirement is unchanged and no contract is frozen")
def unchanged(counter, edited):
    assert (counter / SPEC).read_text() == edited
    assert not (counter / "frozen-v1").exists()


@when("the coding agent tries to freeze it with missing and mismatched review fingerprints", target_fixture="attempts")
def no_review(invoke, report):
    pin = report["fingerprint"]
    wrong = ("1" if pin[0] == "0" else "0") + pin[1:]
    return invoke("freeze"), invoke("freeze", "--reviewed", wrong)


@then("neither attempt creates frozen output")
def no_freeze(counter, attempts):
    for run in attempts:
        assert "review" in _refusal(run)
    assert not (counter / "frozen-v1").exists()


def _freeze(invoke, counter, report):
    # The copied validator must independently pin this version. Tests never set its pin.
    run = invoke("freeze", "--reviewed", report["fingerprint"])
    assert run.returncode == 0, run.stderr
    frozen = counter / "frozen-v1"
    assert (frozen / "Contract.lean").read_bytes() == report["contract"].encode()
    assert (frozen / "validation.json").is_file()
    return frozen


@when("the coding agent freezes the reviewed version and verifies it without changes", target_fixture="verification")
def verify_review(invoke, counter, report, lean):
    _freeze(invoke, counter, report)
    before = lean.challenges
    return before, invoke("verify")


@then("verification repeats the challenges and confirms the same reviewed version")
def fresh(verification, report, lean):
    before, run = verification
    assert lean.challenges == before + 1
    assert _success(run)["fingerprint"] == report["fingerprint"]


@given("the repo maintainer has a frozen contract and its evidence", target_fixture="frozen")
def reviewed(invoke, counter):
    report = _success(invoke("prepare"))
    frozen = _freeze(invoke, counter, report)
    assert _success(invoke("verify"))["fingerprint"] == report["fingerprint"]
    return frozen


@when(
    "the coding agent changes only the requirement, scenario, case, contract or Lean version in turn",
    target_fixture="runs",
)
def change_inputs(invoke, counter, frozen, lean):
    runs = []
    for path, old, new in [
        (counter / SPEC, "their difference", "the difference"),
        (counter / SPEC, "Room remains", "Space remains"),
        (counter / CASES, "Three slots", "3 slots"),
        (frozen / "Contract.lean", "\n", "\n\n"),
    ]:
        original = path.read_text()
        assert old in original
        path.write_text(original.replace(old, new, 1))
        runs.append(_check_read_only(invoke, frozen))
        path.write_text(original)
    lean.version = VERSION.replace("4.19.0", "4.19.1")
    runs.append(_check_read_only(invoke, frozen))
    return runs


def _check_read_only(invoke, frozen):
    before = {path: path.read_bytes() for path in frozen.iterdir()}
    run = invoke("verify")
    assert {path: path.read_bytes() for path in frozen.iterdir()} == before
    return run


@then("verification refuses each change without rewriting the frozen files")
def stale(runs):
    for run in runs:
        _refusal(run)
