"""Check the capacity proof protocol with an offline process double and independently planned executions."""

import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from earnest import lean, outputs, supervisor
from tests.capacity_proof_support import CASES, _offline_lean, digest


COUNTER = b"def remaining (capacity occupied : Nat) : Nat := capacity - occupied\n"
CANDIDATE = b"""import Counter
abbrev accepts (capacity occupied result : Nat) : Prop :=
  if occupied < capacity then result + occupied = capacity else result = 0

theorem remaining_correct (c n : Nat) : accepts c n (remaining c n) := by
  unfold accepts remaining
  split <;> omega
"""
INPUTS = (
    "spec",
    "challenges",
    "contract",
    "review",
    "counter",
    "feature",
    "tests",
    "validate",
    "generator",
    "lean",
    "checker",
)
PROOF_FIELDS = ("source", "theorem", "proofModule", "counterModule", "driver", "toolchain", "build")


def _compiler(tmp_path, mode="ok"):
    folder = tmp_path / "build"
    folder.mkdir()
    return _offline_lean(tmp_path / "selected", mode), folder


# [utest->earnest-req-47]
def test_check_uses_the_selected_compiler_and_an_independent_witness_for_the_counter(tmp_path, monkeypatch):
    executable, folder = _compiler(tmp_path)
    monkeypatch.setenv("PATH", str(_offline_lean(tmp_path / "other", "reject").parent))
    monkeypatch.setenv("LEAN_PATH", str(tmp_path / "old"))
    run = subprocess.run
    witnesses = []

    def observe(argv, **kwargs):
        assert Path(argv[0]) == executable
        if "--version" not in argv:
            assert Path(kwargs["cwd"]) == folder
            assert str(tmp_path / "old") not in kwargs["env"].get("LEAN_PATH", "")
            if "-o" not in argv:
                if "--stdin" in argv:
                    program = kwargs["input"]
                    witnesses.append(program.decode() if isinstance(program, bytes) else program)
                else:
                    (source,) = (folder / arg for arg in argv if str(arg).endswith(".lean"))
                    witnesses.append(source.read_text())
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert proof["status"] == "checked"
    assert (folder / "Counter.lean").read_bytes() == COUNTER
    assert (folder / "Proof.lean").read_bytes() == CANDIDATE
    witness = "\n".join(witnesses)
    assert "#print axioms remaining_correct" in witness
    assert witness.count("remaining_correct") >= 2
    assert re.search(r"accepts\s+(\w+)\s+(\w+)\s+\(remaining\s+\1\s+\2\)", witness)
    assert "import Counter" in (folder / "Main.lean").read_text()


# [utest->earnest-req-47]
@pytest.mark.parametrize("mode", ["reject", "unrelated", "admit", "other-axiom"])
def test_invalid_proof_wrong_witness_or_unapproved_assumption_is_conclusive(tmp_path, mode):
    executable, folder = _compiler(tmp_path, "admit" if mode == "other-axiom" else mode)
    if mode == "other-axiom":
        executable.write_text(executable.read_text().replace("sorryAx", "unreviewedAssumption"))
    with pytest.raises(lean.ValidationError) as error:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert isinstance(error.value, lean.ProofRejectedError)


# [utest->earnest-req-47]
@pytest.mark.parametrize("mode", ["absent", "wrong-version", "no-module", "no-witness"])
def test_unavailable_evidence_cannot_reject_a_proof_or_use_a_replacement_compiler(tmp_path, monkeypatch, mode):
    executable, folder = _compiler(tmp_path, mode if mode != "absent" else "ok")
    if mode == "absent":
        executable = tmp_path / "missing"
    monkeypatch.setenv("PATH", str(_offline_lean(tmp_path / "fallback", "ok").parent))
    with pytest.raises(lean.ValidationError) as error:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert not isinstance(error.value, lean.ProofRejectedError)


# [utest->earnest-req-47]
@pytest.mark.parametrize(
    ("code", "diagnostic"),
    [
        (-signal.SIGTERM, b"Proof.lean:5:3: error: type mism"),
        (1, b"Proof.lean:1:0: error: object file './Counter.olean' of module Counter does not exist\n"),
    ],
    ids=["interrupted", "missing-import"],
)
def test_incomplete_compiler_or_missing_dependency_is_not_a_proof_rejection(tmp_path, monkeypatch, code, diagnostic):
    executable, folder = _compiler(tmp_path)
    run = subprocess.run
    reported = []

    def observe(argv, **kwargs):
        if "Proof.lean" in argv:
            reported.append(diagnostic)
            return subprocess.CompletedProcess(argv, code, diagnostic, b"")
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    with pytest.raises(lean.CheckerUnavailableError):
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert reported == [diagnostic]


def _check_report(tmp_path, monkeypatch, report):
    executable, folder = _compiler(tmp_path)
    run = subprocess.run

    def observe(argv, **kwargs):
        if "--stdin" in argv:
            assert b"#print axioms remaining_correct" in kwargs["input"]
            return subprocess.CompletedProcess(argv, 0, report, b"")
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    return lean.check_proof(executable, folder, COUNTER, CANDIDATE)


# [utest->earnest-req-47]
def test_the_standard_propext_report_for_natural_subtraction_is_permitted(tmp_path, monkeypatch):
    proof = _check_report(tmp_path, monkeypatch, b"'remaining_correct' depends on axioms: [propext]\n")
    assert proof["status"] == "checked"


# [utest->earnest-req-47]
@pytest.mark.parametrize("extra", [b"sorryAx", b"unreviewedAssumption"])
def test_a_permitted_axiom_does_not_cover_an_additional_unapproved_one(tmp_path, monkeypatch, extra):
    report = b"'remaining_correct' depends on axioms: [propext, " + extra + b"]\n"
    with pytest.raises(lean.ProofRejectedError):
        _check_report(tmp_path, monkeypatch, report)


# [utest->earnest-req-47]
@pytest.mark.parametrize("report", [b"", b"'remaining_correct' depends on axioms: [propext"])
def test_missing_or_truncated_axiom_report_never_earns_credit(tmp_path, monkeypatch, report):
    with pytest.raises(lean.ValidationError):
        _check_report(tmp_path, monkeypatch, report)


# [utest->earnest-req-47]
def test_validation_uses_the_same_selected_binary_without_path_fallback(tmp_path, monkeypatch):
    executable = _offline_lean(tmp_path / "selected", "ok")
    program = "#eval [decide (weak 5 2 0), decide (overstrict 5 2 0), decide (accepts 5 2 0)]"
    monkeypatch.setenv("PATH", str(_offline_lean(tmp_path / "other", "wrong-version").parent))
    assert lean.run_lean(program, 1, executable=executable) == [[True], [False], [False]]
    monkeypatch.setenv("PATH", str(executable.parent))
    with pytest.raises(lean.ValidationError):
        lean.run_lean(program, 1, executable=tmp_path / "absent")


# [utest->earnest-req-48]
def test_checked_versions_identify_the_exact_sources_and_fresh_modules(tmp_path):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert proof["source"] == digest(CANDIDATE)
    for key in PROOF_FIELDS:
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", proof[key])
    for key, name in (("proofModule", "Proof.olean"), ("counterModule", "Counter.olean"), ("driver", "Main.lean")):
        assert proof[key] == digest((folder / name).read_bytes())
    second = tmp_path / "again"
    second.mkdir()
    assert lean.check_proof(executable, second, COUNTER, CANDIDATE) == proof


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "artifact", ["Counter.lean", "Counter.olean", "Proof.lean", "Proof.olean", "Main.lean", "lean"]
)
@pytest.mark.parametrize("when", ["before", "during"])
def test_every_source_module_and_the_compiler_must_still_match_the_checked_build(tmp_path, monkeypatch, artifact, when):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    target = executable if artifact == "lean" else folder / artifact
    changed = target.read_bytes() + b"\n"
    run = subprocess.run

    def observe(argv, **kwargs):
        if "--run" not in argv:
            return run(argv, **kwargs)
        assert when == "during", "a changed artifact must stop invocation"
        result = run(argv, **kwargs)
        target.write_bytes(changed)
        return result

    monkeypatch.setattr(subprocess, "run", observe)
    if when == "before":
        target.write_bytes(changed)
    with pytest.raises(lean.ValidationError):
        lean.invoke_counter(executable, folder, proof, 5, 2)
    assert target.read_bytes() == changed


# [utest->earnest-req-48]
def test_each_changed_or_absent_version_is_stale_even_when_missing_from_both_observations():
    prior = {key: digest(key.encode()) for key in (*INPUTS, "validation", *PROOF_FIELDS)}
    assert outputs.stale_fields(prior, prior.copy()) == []
    for key in prior:
        missing = prior.copy()
        del missing[key]
        assert outputs.stale_fields(missing, missing.copy()) == [key]
        for other in (missing, {**prior, key: None}, {**prior, key: digest(b"edited")}):
            assert outputs.stale_fields(prior, other) == [key]
            assert outputs.stale_fields(other, prior) == [key]
    unavailable = {**prior, "spec": None, "validation": None, "counter": None}
    assert outputs.stale_fields(unavailable, unavailable.copy()) == ["counter", "spec", "validation"]


# [utest->earnest-req-48]
def test_a_version_beyond_the_required_ones_is_stale_when_it_is_dropped_added_or_edited():
    prior = {key: digest(key.encode()) for key in (*INPUTS, "validation", *PROOF_FIELDS)}
    bound = {**prior, "appendix": digest(b"appendix")}
    assert outputs.stale_fields(bound, bound.copy()) == []
    for one, other in ((bound, prior), (prior, bound), (bound, {**bound, "appendix": digest(b"edited")})):
        assert outputs.stale_fields(one, other) == ["appendix"]


# [utest->earnest-req-48]
def test_in_flight_comparisons_require_every_input_without_expecting_proof_results():
    required = frozenset(INPUTS)
    inputs = {key: digest(key.encode()) for key in INPUTS}
    assert outputs.stale_fields(inputs, inputs.copy(), required=required) == []
    for key in INPUTS:
        missing = inputs.copy()
        del missing[key]
        assert outputs.stale_fields(missing, missing.copy(), required=required) == [key]


# [utest->earnest-req-49]
@pytest.mark.parametrize(
    ("mode", "expected"), [("ok", (0, "3\n")), ("wrong-output", (0, "0\n")), ("call-error", (1, ""))]
)
def test_invocation_preserves_the_actual_exit_and_output_for_the_validator(tmp_path, mode, expected):
    executable, folder = _compiler(tmp_path, mode)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert lean.invoke_counter(executable, folder, proof, 5, 2) == expected
    assert lean.invoke_counter(executable, folder, proof, 17, 16) == (0, "1\n")


# [utest->earnest-req-49]
def test_nonzero_driver_exit_still_fails_the_case_with_unreadable_stdout(tmp_path, monkeypatch):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)

    def errored(argv, **kwargs):
        assert argv[argv.index("--run") + 1 :] == ["Main.lean", "5", "2"]
        return subprocess.CompletedProcess(argv, 7, b"\xff\n", b"")

    monkeypatch.setattr(subprocess, "run", errored)
    code, output = lean.invoke_counter(executable, folder, proof, 5, 2)
    assert code == 7
    assert isinstance(output, str)
    assert output.strip()
    plan = {"binding": digest(b"current"), "cases": _cases(), "versions": {"lean": proof["toolchain"]}}
    behavior = _behavior(plan, proof)
    behavior["calls"][1].update(exit=code, output=output)
    failures, gaps = outputs.assess_counter(plan, proof, behavior)
    assert "capacity-scn-1" in " ".join(failures)
    assert not gaps


# [utest->earnest-req-49]
@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("lean", 1)])
def test_an_unavailable_driver_cannot_supply_a_result_or_a_failed_case(tmp_path, monkeypatch, error):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)

    def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", unavailable)
    with pytest.raises(lean.ValidationError) as failure:
        lean.invoke_counter(executable, folder, proof, 5, 2)
    assert not isinstance(failure.value, lean.ProofRejectedError)


def _cases():
    return [
        {"id": key, "title": case.title, "node": case.node, "args": list(case.args), "expected": case.expected}
        for key, case in CASES.items()
    ]


def _observations(plan, *, other_compiler=False):
    proof = {key: digest(key.encode()) for key in PROOF_FIELDS}
    proof.update(status="checked", source=digest(CANDIDATE))
    proof["toolchain"] = digest(b"another compiler") if other_compiler else plan["versions"]["lean"]
    proof["build"] = lean.fingerprint({key: proof[key] for key in ("toolchain", "counterModule", "driver")})
    return proof, _behavior(plan, proof)


def _behavior(plan, proof):
    tests, calls = [], []
    for case in plan["cases"]:
        row = {"node": case["node"], "id": case["id"], "binding": plan["binding"], "build": proof["build"]}
        tests.append({**row, "setup": "passed", "call": "passed", "teardown": "passed"})
        calls.append({**row, "args": case["args"].copy(), "exit": 0, "output": f"{case['expected']}\n"})
    return {"tests": tests, "calls": calls, "exit": 0}


@pytest.fixture
def evidence():
    plan = {"binding": digest(b"current"), "cases": _cases(), "versions": {"lean": digest(b"lean")}}
    return plan, *_observations(plan)


def _gap(evidence, case):
    failures, gaps = outputs.assess_counter(*evidence)
    assert not failures
    assert case in " ".join(gaps)


# [utest->earnest-req-49]
def test_one_pass_and_one_current_call_for_each_case_are_matched_independently_of_order(evidence):
    evidence[2]["calls"].reverse()
    assert outputs.assess_counter(*evidence) == ([], [])


# [utest->earnest-req-49]
@pytest.mark.parametrize("kind", ["tests", "calls"])
@pytest.mark.parametrize("problem", ["absent", "duplicate", "other-zero", "node", "id", "binding", "build"])
def test_missing_duplicate_unrelated_and_stale_observations_do_not_count(evidence, kind, problem):
    rows = evidence[2][kind]
    if problem == "absent":
        rows.pop(3)
    elif problem == "duplicate":
        rows.append(rows[3].copy())
    elif problem == "other-zero":
        rows[3] = rows[2].copy()
    else:
        rows[3][problem] = digest(b"unrelated")
    _gap(evidence, "capacity-scn-3")


# [utest->earnest-req-49]
@pytest.mark.parametrize("phase", ["setup", "call", "teardown"])
@pytest.mark.parametrize("outcome", ["skipped", "missing", None])
def test_the_unit_call_alone_cannot_cover_an_incomplete_test_phase(evidence, phase, outcome):
    test = evidence[2]["tests"][0]
    if outcome is None:
        del test[phase]
    else:
        test[phase] = outcome
    _gap(evidence, "capacity-req-1")


# [utest->earnest-req-49]
@pytest.mark.parametrize("change", [{"args": [5, 6]}, {"args": [False, 0]}, {"exit": False}, {"output": None}])
def test_a_zero_answer_for_the_wrong_inputs_or_malformed_call_is_a_gap(evidence, change):
    evidence[2]["calls"][4].update(change)
    _gap(evidence, "capacity-scn-4")


# [utest->earnest-req-49]
@pytest.mark.parametrize("code", [1, 2, 5, None, False])
def test_an_unsuccessful_or_malformed_pytest_exit_alone_cannot_establish_a_failed_test(evidence, code):
    evidence[2]["exit"] = code
    failures, gaps = outputs.assess_counter(*evidence)
    assert not failures
    assert gaps


# [utest->earnest-req-50]
@pytest.mark.parametrize(("kind", "change"), [("tests", {"call": "failed"}), ("calls", {"output": "0\n"})])
def test_failure_from_an_earlier_attempt_does_not_decide_the_current_one(evidence, kind, change):
    evidence[2][kind][1].update(change, binding=digest(b"earlier"))
    _gap(evidence, "capacity-scn-1")


# [utest->earnest-req-50]
@pytest.mark.parametrize(
    ("kind", "change"),
    [("tests", {phase: "failed"}) for phase in ("setup", "call", "teardown")]
    + [("calls", {"output": "0\n"}), ("calls", {"exit": 1})],
)
def test_current_failure_and_missing_other_case_are_both_retained(evidence, kind, change):
    behavior = evidence[2]
    behavior[kind][1].update(change)
    behavior["tests"].pop(3)
    failures, gaps = outputs.assess_counter(*evidence)
    assert "capacity-scn-1" in " ".join(failures)
    assert "capacity-scn-3" in " ".join(gaps)


def _supervised(tmp_path, monkeypatch, *, missing=False, wrong=False, other_compiler=False):
    project, folder = tmp_path / "project", tmp_path / "attempt"
    project.mkdir()
    inputs = {key: project / key for key in INPUTS}
    for key, path in inputs.items():
        path.write_text(key)
    command = (sys.executable, "-B", str(inputs["generator"]))
    validation = {"status": "verified", "fingerprint": digest(b"validated")}

    def launch(argv, *args, **kwargs):
        plan = json.loads((folder / "plan.json").read_bytes())
        artifact = folder / "out/Proof.lean"
        reply = {"binding": plan["binding"], "reasons": []}
        if argv[len(command)] == "generate":
            artifact.write_bytes(CANDIDATE)
            reply.update(validation=validation, proof={"status": "generated", "source": digest(CANDIDATE)})
        else:
            assert tuple(argv[len(command) :]) == ("check", str(folder / "plan.json"), str(artifact))
            proof, behavior = _observations(plan, other_compiler=other_compiler)
            if missing:
                behavior["tests"].pop(3)
            if wrong:
                behavior["calls"][1]["output"] = "0\n"
            reply.update(proof=proof, behavior=behavior)
        return 0, json.dumps(reply).encode()

    monkeypatch.setattr(supervisor, "_run", launch)
    result = supervisor.supervise_counter(
        project, folder, command=command, inputs=inputs, cases=_cases(), deadline=time.time() + 60
    )
    assert result == json.loads((folder / "result.json").read_bytes())
    assert result["validation"]["status"] == "verified"
    assert result["versions"]["validation"] == validation["fingerprint"]
    assert result["versions"]["source"] == digest(CANDIDATE)
    return result


# [utest->earnest-req-48]
def test_a_well_formed_build_for_another_toolchain_cannot_verify_this_attempt(tmp_path, monkeypatch):
    result = _supervised(tmp_path, monkeypatch, other_compiler=True)
    assert result["proof"]["status"] != "checked"
    assert result["behavior"]["status"] == "incomplete"
    assert result["status"] == "Incomplete"
    assert result["reasons"]


# [utest->earnest-req-50]
@pytest.mark.parametrize(
    ("missing", "wrong", "status", "behavior_status"),
    [(False, False, "Verified", "passed"), (True, False, "Incomplete", "incomplete"), (True, True, "Failed", "failed")],
)
def test_the_supervisor_retains_a_checked_proof_but_decides_against_the_current_executions(
    tmp_path, monkeypatch, *, missing, wrong, status, behavior_status
):
    result = _supervised(tmp_path, monkeypatch, missing=missing, wrong=wrong)
    assert result["proof"]["status"] == "checked"
    assert result["proof"]["toolchain"] == result["versions"]["lean"]
    assert result["behavior"]["status"] == behavior_status
    assert result["status"] == status
    if missing:
        assert "capacity-scn-3" in " ".join(result["reasons"])
    if wrong:
        assert "capacity-scn-1" in " ".join(result["reasons"])
