"""Exercise the copied capacity example with the Lean process replaced."""

import codecs
import hashlib
import json
import os
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import specs


scenarios("capacity_contract.feature")

_EXAMPLE = "examples/capacity-counter"
# mutmut runs a copy of the tests one folder deeper, so the depth of this file is not fixed.
EXAMPLE = next(top / _EXAMPLE for top in Path(__file__).resolve().parents if (top / _EXAMPLE).is_dir())
SPEC = "openspec/specs/remaining-capacity/spec.md"
CASES = "IndependentCases.json"
VERSION = "Lean (version 4.19.0, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)"
SHAPE = "Expected three rows of 26 boolean decisions from Lean"
NO_C02 = "Missing counterexample C02: the weak contract must admit the forbidden result"
NO_C04 = "Missing counterexample C04: the overstrict contract must exclude the permitted result"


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
        self.error = None
        self.challenges = 0

    def run(self, args, **kwargs):
        assert Path(args[0]).name == "lean"
        assert 0 < kwargs["timeout"] <= 60  # a hung Lean must not hang a check
        assert codecs.lookup(kwargs.get("encoding") or "ascii").name == "utf-8"  # the program is not ASCII
        if list(args[1:]) == ["--version"]:
            # Empty, not absent: a step without its own input would read the caller's stdin.
            assert kwargs.get("input") == ""
            output, status, error = self.version, 0, ""
        else:
            assert {"--stdin", "-j1", "-DwarningAsError=true"} <= set(args)
            assert kwargs.get("input")
            self.challenges += 1
            output, status = self.output, self.status
            error = self.error if self.error is not None else "Lean failed" if status else ""
        if not (kwargs.get("text") or kwargs.get("encoding")):
            output, error = output.encode(), error.encode()
        if not kwargs.get("capture_output"):
            output = error = None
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


def _with_decision_changed(lean, report, row, case):
    matrix = [decisions.copy() for decisions in lean.matrix]
    column = report["evidence"]["case_ids"].index(case)
    matrix[row][column] = not matrix[row][column]
    return json.dumps(matrix)


@then("the weak contract admits the forbidden result 0 for 5 slots and 2 occupied")
def weak_witness(report, invoke, lean):
    assert "C02" in report["evidence"]["rejected"]["weak"]
    lean.output = _with_decision_changed(lean, report, 0, "C02")
    run = invoke("prepare")
    _refusal(run)
    assert run.stderr.startswith(f"Capacity validation failed: Contract disagreement. {NO_C02}")


@then("the overstrict contract excludes the valid result 0 for 5 slots and 5 occupied")
def overstrict_witness(report, invoke, lean):
    assert "C04" in report["evidence"]["rejected"]["overstrict"]
    lean.output = _with_decision_changed(lean, report, 1, "C04")
    run = invoke("prepare")
    _refusal(run)
    assert run.stderr.startswith(f"Capacity validation failed: Contract disagreement. {NO_C04}")


@then("the correction matches all cases including over capacity and zero capacity")
def all_decisions(report, cases, lean, counter):
    for identifier in ("capacity-req-1", "capacity-scn-1", "capacity-scn-2", "capacity-scn-3", "capacity-scn-4"):
        assert identifier in report["contract"]
    for name, row in zip(("weak", "overstrict", "candidate"), lean.matrix, strict=True):
        expected = [case["id"] for case, decision in zip(cases, row, strict=True) if decision != case["permitted"]]
        assert report["evidence"]["rejected"][name] == expected
    data = {"spec": (counter / SPEC).read_bytes(), "cases": (counter / CASES).read_bytes()}
    data["contract"] = report["contract"].encode()
    assert report["evidence"] == {
        "version": 1,
        "lean": {"version": "4.19.0", "commit": "6caaee842e94"},
        "requirement": "capacity-req-1",
        "scenarios": [f"capacity-scn-{number}" for number in range(1, 5)],
        **{name: "sha256:" + hashlib.sha256(content).hexdigest() for name, content in data.items()},
        "case_ids": [case["id"] for case in cases],
        "expected": [case["permitted"] for case in cases],
        **dict(zip(("weak", "overstrict", "candidate"), lean.matrix, strict=True)),
        "rejected": report["evidence"]["rejected"],
    }
    assert report["fingerprint"] == json.loads((EXAMPLE / "frozen-v1/validation.json").read_bytes())["reviewed"]


def _unusable_runs(lean):
    """Each Lean run that supplies no decisions, as its status, stderr and stdout, with the reason to report."""
    first, second, third = lean.matrix
    complete = json.dumps(lean.matrix)
    return [
        (1, "Lean failed", complete, "Lean --stdin exited with status 1"),
        (1, "", complete, "Lean --stdin exited with status 1"),
        (0, "warning", complete, "Lean --stdin wrote diagnostics to stderr"),
        (0, "", "unreadable", "Lean returned unreadable decisions"),
        (0, "", "5", SHAPE),
        (0, "", json.dumps([first, second]), SHAPE),
        (0, "", json.dumps([first, second, third, third]), SHAPE),
        (0, "", json.dumps([first, second, third[:-1]]), SHAPE),
        (0, "", json.dumps([first, second, 5]), SHAPE),
        (0, "", json.dumps([first, second, [1, *third[1:]]]), SHAPE),
    ]


@when("the coding agent prepares with failed, incomplete and unreadable Lean runs", target_fixture="failures")
def bad_runs(invoke, lean):
    failures = []
    for status, error, output, reason in _unusable_runs(lean):
        lean.status, lean.error, lean.output = status, error, output
        failures.append((invoke("prepare"), f"Capacity validation failed: {reason}\n"))
    return failures


@then("each failure is reported without a verdict")
def no_verdict(failures, lean, counter):
    assert lean.challenges == len(failures)
    for run, reason in failures:
        assert "lean" in _refusal(run)
        assert run.stderr == reason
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
    assert (frozen / "validation.json").read_bytes() == (EXAMPLE / "frozen-v1/validation.json").read_bytes()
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
    assert [run.stderr.removeprefix("Capacity validation failed: ") for run in runs] == [
        "The maintainer must review the changed capacity requirement or scenario IDs\n",
        "The maintainer must resolve the changed scenario capacity-scn-1\n",
        "The review fingerprint does not match the current contract validation\n",
        "Frozen contract differs from the current translation\n",
        "Expected an absolute path to Lean 4.19.0 release build at commit 6caaee842e94\n",
    ]


def _refuse_to_list(patch, folder):
    """Make listing folder fail as a permission does. A file mode cannot stand in for it, since root reads any folder."""
    scandir = os.scandir

    def listing(path="."):
        if Path(path) == folder:
            raise PermissionError(13, "Permission denied", str(path))
        return scandir(path)

    patch.setattr(os, "scandir", listing)


# [utest->earnest-req-31]
# [utest->earnest-req-32]
def test_a_spec_folder_that_cannot_be_read_stops_validation_freeze_and_verification(counter, invoke, lean, monkeypatch):
    """The translator accepts one requirement alone, so a folder of specs that it cannot read is never passed over."""
    report = _success(invoke("prepare"))
    unread = counter / "openspec/specs/unread"
    unread.mkdir()
    with monkeypatch.context() as patch:
        _refuse_to_list(patch, unread)
        runs = [invoke("prepare"), invoke("freeze", "--reviewed", report["fingerprint"])]
    assert not (counter / "frozen-v1").exists()
    _freeze(invoke, counter, report)
    challenges = lean.challenges
    with monkeypatch.context() as patch:
        _refuse_to_list(patch, unread)
        runs.append(invoke("verify"))
    assert lean.challenges == challenges
    for run in runs:
        _refusal(run)
        assert "Permission denied" in run.stderr
        assert str(unread) in run.stderr


# [utest->earnest-req-31]
# [utest->earnest-req-32]
def test_the_translation_starts_from_the_whole_requirement_and_its_four_scenarios(counter):
    """The translator reads the requirement and its four scenarios as written, with their IDs."""
    source = specs.read(counter)
    assert (source.project, source.scope, source.problems, source.near_misses) == ("capacity", "main", (), ())
    names = ("Room remains", "Exactly full", "Over capacity", "No capacity")
    ids = tuple(f"capacity-scn-{number}" for number in range(1, 5))
    steps = tuple(
        (
            f"- **GIVEN** a capacity of {capacity} and {occupied} occupied slots",
            "- **WHEN** remaining capacity is calculated",
            f"- **THEN** the result is {result}",
        )
        for capacity, occupied, result in ((5, 2, 3), (5, 5, 0), (5, 6, 0), (0, 0, 0))
    )
    requirement, *children = source.items
    assert (str(requirement.id), requirement.path) == ("capacity-req-1", SPEC)
    assert requirement.name == "Return the number of unoccupied slots"
    assert requirement.statement == (
        "Given capacity and occupied slots as nonnegative whole numbers, the counter SHALL return their difference "
        "when occupancy is below capacity. If occupancy is at or above capacity, it SHALL return zero."
    )
    assert (requirement.steps, requirement.scenario_ids) == (steps, ids)
    assert [(str(item.id), item.name) for item in children] == list(zip(ids, names, strict=True))
    (block,) = source.blocks
    assert [(str(child.id), child.name, child.steps) for child in block.scenarios] == list(
        zip(ids, names, steps, strict=True)
    )


_HEADING = "### Requirement: Return the number of unoccupied slots\n"
_CLOSED = """### Requirement: Return nothing on closed days

`capacity-req-2`

The counter SHALL return zero on closed days.

#### Scenario: Closed

`capacity-scn-5`

- **THEN** the result is 0

"""
_RESOLVE = "The maintainer must resolve the example requirement and its IDs"
_REVIEW = "The maintainer must review the changed capacity requirement or scenario IDs"


def _edit(counter, path, old, new):
    """Replace old in a file of the copy, or write new to another file when old is None."""
    target = counter / path
    target.parent.mkdir(parents=True, exist_ok=True)
    text = "" if old is None else target.read_text()
    assert old is None or old in text
    text = new if old is None else text.replace(old, new, 1)
    target.write_text(text)


# [utest->earnest-req-31]
# [utest->earnest-req-32]
@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        pytest.param((SPEC, _HEADING, _CLOSED + _HEADING), _RESOLVE, id="second-requirement"),
        pytest.param(
            ("openspec/specs/closed/spec.md", None, "## Requirements\n\n" + _CLOSED), _RESOLVE, id="second-spec"
        ),
        pytest.param((SPEC, "zero.\n", "zero. <!-- Closed days return one. -->\n"), _REVIEW, id="comment"),
        pytest.param((SPEC, "zero.\n", "zero.\n\n##### Closed days\n\nOne.\n"), _REVIEW, id="detail-heading"),
        pytest.param(
            (SPEC, "zero.\n", "zero.\n\n#### Closed\n\n`capacity-scn-5`\n\nOne.\n"), _REVIEW, id="fifth-scenario"
        ),
        pytest.param((SPEC, "`capacity-scn-3`\n", ""), _RESOLVE, id="lost-id"),
        pytest.param((SPEC, "`capacity-scn-3`", "`capacity-scn-03`"), _RESOLVE, id="malformed-id"),
        pytest.param((SPEC, "`capacity-scn-3`", "`capacity-scn-5`"), _REVIEW, id="renumbered-scenario"),
        pytest.param((SPEC, "`capacity-req-1`", "`capacity-req-2`"), _REVIEW, id="renumbered-requirement"),
        pytest.param(
            (SPEC, "is 3\n", "is 3\n- **AND** closed days return 1\n"),
            "The maintainer must resolve the changed scenario capacity-scn-1",
            id="added-step",
        ),
    ],
)
def test_text_that_would_alter_the_requirement_stops_the_translation(counter, invoke, lean, edit, reason):
    """The contract derives from one whole requirement, so other text goes to the maintainer before Lean runs."""
    pin = _success(invoke("prepare"))["fingerprint"]
    _edit(counter, *edit)
    for run in (invoke("prepare"), invoke("freeze", "--reviewed", pin)):
        _refusal(run)
        assert run.stderr == f"Capacity validation failed: {reason}\n"
    assert lean.challenges == 1
    assert not (counter / "frozen-v1").exists()


# [utest->earnest-req-31]
# [utest->earnest-req-32]
@pytest.mark.parametrize(
    ("path", "old", "new"),
    [
        pytest.param(
            "openspec/changes/closed/specs/remaining-capacity/spec.md",
            None,
            "## ADDED Requirements\n\n" + _CLOSED,
            id="unapplied-change",
        ),
        pytest.param(
            SPEC, "## Requirements\n", f"```\n## Requirements\n{_CLOSED}```\n## Requirements\n", id="fenced-example"
        ),
    ],
)
def test_text_outside_the_requirement_never_enters_the_translation(counter, invoke, path, old, new):
    """Text that is no part of the requirement changes no contract. The fingerprint still binds the whole counter spec."""
    report = _success(invoke("prepare"))
    _edit(counter, path, old, new)
    fresh = _success(invoke("prepare"))
    assert fresh["contract"] == report["contract"]
    assert fresh["evidence"]["spec"] == "sha256:" + hashlib.sha256((counter / SPEC).read_bytes()).hexdigest()
    assert (fresh["fingerprint"] == report["fingerprint"]) is (path != SPEC)


# [utest->earnest-req-31]
# [utest->earnest-req-32]
def test_another_layout_of_the_same_text_gives_the_same_contract_under_another_fingerprint(counter, invoke):
    """Where the statement wraps and how lines end are not the requirement, but the review binds the bytes."""
    report = _success(invoke("prepare"))
    text = (counter / SPEC).read_text()
    wrapped = text.replace("below capacity. If", "below capacity.\nIf")
    assert wrapped != text
    data = wrapped.encode().replace(b"\n", b"\r\n")
    assert data != wrapped.encode()
    (counter / SPEC).write_bytes(data)
    fresh = _success(invoke("prepare"))
    assert fresh["contract"] == report["contract"]
    assert fresh["evidence"]["spec"] == "sha256:" + hashlib.sha256(data).hexdigest()
    assert fresh["fingerprint"] != report["fingerprint"]


# [utest->earnest-req-32]
def test_the_reviewed_fingerprint_does_not_freeze_a_run_that_fails_validation(counter, invoke, lean):
    """Freezing needs a successful validation as well as the review."""
    report = _success(invoke("prepare"))
    weak = "weak C02, C03, C05, C07, C11, C15, C17, C23, C24, C26"
    overstrict = "overstrict C04, C05, C08, C09, C18"
    for row, case, disagreement in [
        (0, "C02", f"{NO_C02}. weak C03, C05, C07, C11, C15, C17, C23, C24, C26. {overstrict}"),
        (1, "C04", f"{NO_C04}. {weak}. overstrict C05, C08, C09, C18"),
        (2, "C01", f"{weak}. {overstrict}. candidate C01"),
    ]:
        lean.output = _with_decision_changed(lean, report, row, case)
        run = invoke("freeze", "--reviewed", report["fingerprint"])
        _refusal(run)
        assert run.stderr == f"Capacity validation failed: Contract disagreement. {disagreement}\n"
    for status, error, output, reason in _unusable_runs(lean):
        lean.status, lean.error, lean.output = status, error, output
        run = invoke("freeze", "--reviewed", report["fingerprint"])
        _refusal(run)
        assert run.stderr == f"Capacity validation failed: {reason}\n"
    assert not (counter / "frozen-v1").exists()


# [utest->earnest-req-32]
def test_a_valid_run_that_nobody_reviewed_is_not_frozen_under_its_own_fingerprint(counter, invoke):
    """Freezing needs the review of this version: a fingerprint that matches the run is not a review of it."""
    reviewed = _success(invoke("prepare"))
    cases = counter / CASES
    original = cases.read_text()
    assert "Three slots" in original
    cases.write_text(original.replace("Three slots", "3 slots", 1))  # a note, so the run still validates
    report = _success(invoke("prepare"))
    assert report["fingerprint"] != reviewed["fingerprint"]
    run = invoke("freeze", "--reviewed", report["fingerprint"])
    _refusal(run)
    assert run.stderr == (
        "Capacity validation failed: Freeze needs the independently reviewed fingerprint for version 1\n"
    )
    assert not (counter / "frozen-v1").exists()
