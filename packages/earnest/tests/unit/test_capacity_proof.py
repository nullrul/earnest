"""Check the capacity proof protocol with an offline process double and independently planned executions."""

import errno
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from earnest import lean, outputs, supervisor
from earnest.index import ID_ENTRY, to_id
from tests.capacity_proof_support import _SOURCE, CASES, Example, _offline_lean, digest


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
VERSIONS = frozenset((*INPUTS, "validation", *PROOF_FIELDS))


def _compiler(tmp_path, mode="ok"):
    folder = tmp_path / "build"
    folder.mkdir()
    return _offline_lean(tmp_path / "selected", mode), folder


_MISMATCH = "Proof.lean:5:3: error: type mismatch\n"


def _hang(monkeypatch, step):
    """Let the given compiler step run until its caller's own limit stops it, and return what stopped it."""
    run, stopped = subprocess.run, []

    def hang(argv, **kwargs):
        if step not in argv:
            return run(argv, **kwargs)
        assert kwargs["timeout"], "nothing would stop this compiler"
        stopped.append(subprocess.TimeoutExpired(argv, kwargs["timeout"]))
        raise stopped[0]

    monkeypatch.setattr(subprocess, "run", hang)
    return stopped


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


# [utest->earnest-req-47]
@pytest.mark.parametrize("stage", ["--version", "-o", "--stdin"])
def test_a_compiler_that_never_finishes_is_stopped_and_leaves_the_proof_unverified(tmp_path, monkeypatch, stage):
    executable, folder = _compiler(tmp_path)
    run = subprocess.run

    def hang(argv, **kwargs):
        if stage in argv:
            assert kwargs["timeout"], "nothing would stop this compiler"
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(lean.CheckerUnavailableError, match="timed out"):
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)


# [utest->earnest-req-47]
@pytest.mark.parametrize(
    ("code", "streams", "error"),
    [
        (0, (b"Proof.lean:5:3: error: type mismatch\n", b""), lean.ProofRejectedError),
        (0, (b"", b"Proof.lean:5:3: error: unsolved goals\n"), lean.ProofRejectedError),
        (0, (b"", b"cannot write the module cache\n"), lean.CheckerUnavailableError),
        (2, (b"", b""), lean.CheckerUnavailableError),
    ],
    ids=["reported-error", "reported-to-stderr", "noise", "silent-failure"],
)
def test_neither_exit_zero_nor_silence_alone_makes_a_proof_checked(tmp_path, monkeypatch, code, streams, error):
    executable, folder = _compiler(tmp_path)
    run = subprocess.run

    def observe(argv, **kwargs):
        done = run(argv, **kwargs)
        return subprocess.CompletedProcess(argv, code, *streams) if "Proof.lean" in argv else done

    monkeypatch.setattr(subprocess, "run", observe)
    with pytest.raises(lean.ValidationError) as failure:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert type(failure.value) is error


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
    executable.write_text(executable.read_text() + "# another build of the same version\n")
    third = tmp_path / "other-compiler"
    third.mkdir()
    other = lean.check_proof(executable, third, COUNTER, CANDIDATE)
    assert {key for key in proof if other[key] != proof[key]} == {"toolchain", "build"}


# [utest->earnest-req-48]
def test_every_step_of_a_check_sees_only_the_selected_compiler_and_its_own_fresh_modules(tmp_path, monkeypatch):
    executable, folder = _compiler(tmp_path)
    monkeypatch.setenv("LEAN_PATH", str(tmp_path / "old"))
    run = subprocess.run
    steps = []

    def observe(argv, **kwargs):
        assert Path(argv[0]) == executable
        if "--version" not in argv:
            assert (Path(kwargs["cwd"]) / kwargs["env"]["LEAN_PATH"]).resolve() == folder
            assert kwargs["env"] == {"LANG": "C.UTF-8", "LEAN_PATH": "."}, "the caller's settings have no bound version"
        step = next(arg for arg in argv if arg in ("--version", "--stdin") or arg.endswith(".lean"))
        # Without an input of its own, a step would read whatever the caller's standard input holds.
        steps.append((step, kwargs["input"]))
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert proof["status"] == "checked"
    *others, (last, witness) = steps
    assert others == [("--version", ""), ("Counter.lean", b""), ("Proof.lean", b"")]
    assert (last, digest(witness)) == ("--stdin", proof["theorem"])


# [utest->earnest-req-48]
def test_the_approved_review_still_names_its_validation_in_any_key_order():
    """The saved fingerprint, not a computed one, shows that the version of unchanged evidence never moves."""
    saved = json.loads((_SOURCE / "frozen-v1/validation.json").read_bytes())
    evidence = dict(reversed(saved["evidence"].items()))
    assert lean.fingerprint(evidence) == saved["reviewed"]
    assert lean.fingerprint({**evidence, "contract": digest(b"edited")}) != saved["reviewed"]
    with pytest.raises(ValueError, match="JSON"):
        lean.fingerprint({**evidence, "version": float("nan")})


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("problem", "reason"),
    [
        ("relative", "Expected an absolute path to Lean 4.19.0 release build at commit 6caaee842e94"),
        ("failing", "Lean --version exited with status 3"),
        ("complaining", "Lean --version wrote diagnostics to stderr"),
        ("hanging", "Lean --version timed out"),
    ],
)
def test_a_toolchain_that_does_not_cleanly_identify_itself_is_bound_to_nothing(tmp_path, monkeypatch, problem, reason):
    executable, folder = _compiler(tmp_path)
    if problem == "relative":
        monkeypatch.chdir(tmp_path)
        executable = executable.relative_to(tmp_path)
    elif problem == "hanging":
        _hang(monkeypatch, "--version")
    else:
        # Lean's own banner is correct in both cases.
        extra = "raise SystemExit(3)" if problem == "failing" else "print('incompatible library', file=sys.stderr)"
        executable.write_text(executable.read_text() + f"    {extra}\n")
    with pytest.raises(lean.CheckerUnavailableError) as error:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert str(error.value) == reason
    assert not list(folder.iterdir())


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("step", "answer", "error", "reason"),
    [
        ("Proof.lean", (0, _MISMATCH, ""), lean.ProofRejectedError, "Lean rejected Proof"),
        ("Proof.lean", (1, "", _MISMATCH), lean.ProofRejectedError, "Lean rejected Proof"),
        ("--stdin", (1, _MISMATCH, ""), lean.ProofRejectedError, "Lean rejected the remaining_correct witness"),
        ("Proof.lean", (2, "", ""), lean.CheckerUnavailableError, "Lean could not finish checking Proof"),
        (
            "--stdin",
            (0, "", "no space left"),
            lean.CheckerUnavailableError,
            "Lean could not finish checking the witness",
        ),
    ],
    ids=["error-at-exit-zero", "error-on-stderr", "wrong-witness", "silent-failure", "noise"],
)
def test_only_a_build_that_lean_finishes_and_accepts_has_versions_to_bind(tmp_path, step, answer, error, reason):
    """The compiler leaves every module that a passing build leaves, so only its answer can withhold the record."""
    executable, folder = _compiler(tmp_path)
    code, stdout, stderr = answer
    with executable.open("a") as script:
        script.write(f"""    if {step!r} in sys.argv:
        print({stdout!r}, end="")
        print({stderr!r}, end="", file=sys.stderr)
        sys.exit({code})
""")
    with pytest.raises(lean.ValidationError) as failure:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert (type(failure.value), str(failure.value)) == (error, reason)
    assert (folder / "Proof.olean").is_file()


# [utest->earnest-req-48]
@pytest.mark.parametrize("step", ["-o", "--stdin"])
def test_a_build_that_never_finishes_has_no_versions_to_bind(tmp_path, monkeypatch, step):
    executable, folder = _compiler(tmp_path)
    stopped = _hang(monkeypatch, step)
    with pytest.raises(lean.CheckerUnavailableError) as failure:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert str(failure.value) == f"Lean {step} unavailable: {stopped[0]}"


# [utest->earnest-req-48]
@pytest.mark.parametrize("step", ["--version", "-o", "--stdin"])
@pytest.mark.parametrize(("seconds", "bound"), [(30, True), (30.5, False)])
def test_a_lean_step_over_30_seconds_binds_nothing(tmp_path, monkeypatch, step, seconds, bound):
    """The step takes no real time: the double only says whether it would have ended within the limit it was given."""
    executable, folder = _compiler(tmp_path)
    run = subprocess.run

    def slow(argv, **kwargs):
        if step in argv and seconds > kwargs["timeout"]:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", slow)
    if bound:
        assert lean.check_proof(executable, folder, COUNTER, CANDIDATE)["status"] == "checked"
    else:
        with pytest.raises(lean.CheckerUnavailableError):
            lean.check_proof(executable, folder, COUNTER, CANDIDATE)


# [utest->earnest-req-48]
def test_the_challenge_reaches_lean_unchanged_in_a_locale_without_its_symbols(tmp_path):
    executable = _offline_lean(tmp_path / "selected", "ok")
    program = "-- result ≤ capacity\n#eval [decide (weak 5 2 0), decide (overstrict 5 2 0), decide (accepts 5 2 0)]"
    question = [str(executable), "--stdin", *lean._FLAGS]
    ask = "import json, sys; from earnest import lean\n"
    ask += "print(sys.flags.utf8_mode, lean._invoke(*json.loads(sys.argv[1])), end='')"
    done = subprocess.run(
        [sys.executable, "-c", ask, json.dumps([question, program])],
        env={
            **os.environ,
            "PYTHONPATH": str(Path(lean.__file__).parents[1]),
            "PYTHONUTF8": "0",
            "PYTHONCOERCECLOCALE": "0",
            "LC_ALL": "C",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    answer = lean._invoke(question, program)
    assert json.loads(answer) == [[True], [False], [False]]
    assert (done.returncode, done.stdout) == (0, f"0 {answer}"), done.stderr


# [utest->earnest-req-48]
@pytest.mark.parametrize("name", ["capacity-req-1", "capacity-scn-4"])
def test_an_id_is_read_as_written_whatever_the_line_says_after_it(name):
    line = re.fullmatch(ID_ENTRY.pattern + r" at (\w+), (.+)", f"{name} at 01ab, a reason")
    assert str(to_id(line)) == name


# [utest->earnest-req-48]
@pytest.mark.parametrize("leftover", ["file", "alias"])
def test_modules_are_fresh_only_in_an_empty_folder_of_their_own(tmp_path, leftover):
    executable, folder = _compiler(tmp_path)
    if leftover == "file":
        (folder / "Earlier.olean").write_bytes(b"earlier")
    else:
        folder = tmp_path / "alias"
        folder.symlink_to(tmp_path / "build", target_is_directory=True)
    before = list(folder.iterdir())
    with pytest.raises(lean.CheckerUnavailableError, match=r"^A fresh empty Lean build directory is required$"):
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert list(folder.iterdir()) == before


# [utest->earnest-req-48]
@pytest.mark.parametrize("problem", ["empty", "shared"])
def test_an_empty_or_shared_module_has_no_version_to_bind(tmp_path, monkeypatch, problem):
    executable, folder = _compiler(tmp_path)
    run = subprocess.run

    def spoil(argv, **kwargs):
        done = run(argv, **kwargs)
        if "Counter.lean" in argv:
            module = folder / "Counter.olean"
            if problem == "empty":
                module.write_bytes(b"")
            else:
                (tmp_path / "elsewhere.olean").hardlink_to(module)
        return done

    monkeypatch.setattr(subprocess, "run", spoil)
    with pytest.raises(lean.CheckerUnavailableError) as error:
        lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert str(error.value) == "Missing or unstable file: Counter.olean"


# [utest->earnest-req-48]
@pytest.mark.parametrize("replacement", ["edit", "pipe"])
def test_a_file_that_changes_while_it_is_read_has_no_version(tmp_path, monkeypatch, replacement):
    path = tmp_path / "Counter.lean"
    path.write_bytes(COUNTER)
    module, name = (hashlib, "file_digest") if replacement == "edit" else (os, "open")
    original = getattr(module, name)

    def swap(*args):
        if replacement == "edit":
            read = original(*args)
            path.write_bytes(COUNTER + b"\n")
            return read
        path.unlink()
        os.mkfifo(path)
        return original(*args)

    monkeypatch.setattr(module, name, swap)
    previous = signal.signal(signal.SIGALRM, lambda *_: pytest.fail("waited for a pipe writer"))
    signal.alarm(5)
    try:
        assert outputs.fingerprint(path) is None
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


# [utest->earnest-req-48]
def test_a_link_that_replaces_a_file_is_refused_before_its_target_is_opened(tmp_path, monkeypatch):
    """Opening alone can act, as on a pipe or a device, so a later look at the opened file is too late."""
    path, target = tmp_path / "Counter.lean", tmp_path / "target"
    path.write_bytes(COUNTER)
    target.write_bytes(COUNTER)
    real, refused = os.open, []

    def swap(name, flags):
        path.unlink()
        path.symlink_to(target)
        try:
            return real(name, flags)
        except OSError as error:
            refused.append(error.errno)
            raise

    monkeypatch.setattr(os, "open", swap)
    assert outputs.fingerprint(path) is None
    assert refused == [errno.ELOOP]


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
        assert (result.returncode, result.stdout) == (0, b"7\n")  # only the change can spoil this answer
        target.write_bytes(changed)
        return result

    monkeypatch.setattr(subprocess, "run", observe)
    if when == "before":
        target.write_bytes(changed)
    with pytest.raises(lean.CheckerUnavailableError, match=r"^The checked capacity build changed"):
        lean.invoke_counter(executable, folder, proof, 7, 0)
    assert target.read_bytes() == changed


# [utest->earnest-req-48]
def test_a_record_of_another_version_cannot_use_the_checked_build(tmp_path, monkeypatch):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=AssertionError("must not launch")))
    for key in ("status", *PROOF_FIELDS):
        for other in ({**proof, key: digest(b"edited")}, {name: proof[name] for name in proof if name != key}):
            with pytest.raises(lean.CheckerUnavailableError, match=r"^The checked capacity build changed"):
                lean.invoke_counter(executable, folder, other, 5, 2)


# [utest->earnest-req-48]
def test_each_changed_or_absent_version_is_stale_even_when_missing_from_both_observations():
    prior = {key: digest(key.encode()) for key in (*INPUTS, "validation", *PROOF_FIELDS)}
    assert outputs.stale_fields(prior, prior.copy(), required=VERSIONS) == []
    for key in prior:
        missing = prior.copy()
        del missing[key]
        assert outputs.stale_fields(missing, missing.copy(), required=VERSIONS) == [key]
        for other in (missing, {**prior, key: None}, {**prior, key: digest(b"edited")}):
            assert outputs.stale_fields(prior, other, required=VERSIONS) == [key]
            assert outputs.stale_fields(other, prior, required=VERSIONS) == [key]
    unavailable = {**prior, "spec": None, "validation": None, "counter": None}
    assert outputs.stale_fields(unavailable, unavailable.copy(), required=VERSIONS) == ["counter", "spec", "validation"]


# [utest->earnest-req-48]
def test_a_version_beyond_the_required_ones_is_stale_when_it_is_dropped_added_or_edited():
    prior = {key: digest(key.encode()) for key in (*INPUTS, "validation", *PROOF_FIELDS)}
    bound = {**prior, "appendix": digest(b"appendix")}
    assert outputs.stale_fields(bound, bound.copy(), required=VERSIONS) == []
    for one, other in ((bound, prior), (prior, bound), (bound, {**bound, "appendix": digest(b"edited")})):
        assert outputs.stale_fields(one, other, required=VERSIONS) == ["appendix"]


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


# The bound theorem speaks only of natural numbers, so its evidence covers no other input.
# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize("values", [(-1, 0), (5, -1), (5.0, 2), (5, True), ("5", 2)])
def test_only_natural_numbers_reach_the_checked_counter(tmp_path, monkeypatch, values):
    executable, folder = _compiler(tmp_path)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=AssertionError("must not launch")))
    with pytest.raises(lean.ValidationError, match=r"^Expected two natural numbers for remaining capacity$"):
        lean.invoke_counter(executable, folder, proof, *values)


def _fingerprinted(monkeypatch):
    """Record the path of each file whose version is read, as written. A disk may ignore the letter case of a name."""
    real, paths = outputs.fingerprint, []

    def observe(path):
        paths.append(str(path))
        return real(path)

    monkeypatch.setattr(outputs, "fingerprint", observe)
    return paths


def _names(folder):
    return sorted(path.name for path in folder.iterdir())


# [utest->earnest-req-48]
def test_the_checked_build_reads_and_runs_exactly_the_files_it_names(tmp_path, monkeypatch):
    executable, folder = _compiler(tmp_path)
    names = ["Counter.lean", "Counter.olean", "Main.lean", "Proof.lean", "Proof.olean"]
    bound = {str(executable), *(f"{folder}/{name}" for name in names)}
    run, commands = subprocess.run, []

    def observe(argv, **kwargs):
        commands.append(argv[1:])
        if "--run" in argv:
            raise FileNotFoundError
        return run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    paths = _fingerprinted(monkeypatch)
    proof = lean.check_proof(executable, folder, COUNTER, CANDIDATE)
    assert set(paths) == bound
    assert _names(folder) == names
    paths.clear()
    commands.clear()
    with pytest.raises(lean.CheckerUnavailableError, match=r"^Lean --run unavailable"):
        lean.invoke_counter(executable, folder, proof, 7, 2)
    assert set(paths) == bound
    assert commands == [["-j1", "-DwarningAsError=true", "--run", "Main.lean", "7", "2"]]


EXPECTED = {"C01": True, "C02": False, "C04": True}
DECISIONS = [[True, True, True], [True, False, False], [True, False, True]]


def _contract(text):
    return lean.Inputs(b"spec", b"cases", text, "capacity-req-1", ("capacity-scn-1", "capacity-scn-2"))


# [utest->earnest-req-48]
def test_a_changed_contract_is_refused_until_it_is_validated_and_reviewed_again():
    approved, changed = _contract(b"approved"), _contract(b"changed")
    evidence = lean.validate(approved, EXPECTED, DECISIONS)
    assert evidence == {
        "version": 1,
        "lean": {"version": "4.19.0", "commit": "6caaee842e94"},
        "requirement": "capacity-req-1",
        "scenarios": ["capacity-scn-1", "capacity-scn-2"],
        "spec": digest(b"spec"),
        "cases": digest(b"cases"),
        "contract": digest(b"approved"),
        "case_ids": ["C01", "C02", "C04"],
        "expected": [True, False, True],
        "weak": DECISIONS[0],
        "overstrict": DECISIONS[1],
        "candidate": DECISIONS[2],
        "rejected": {"weak": ["C02"], "overstrict": ["C04"], "candidate": []},
    }
    pin = lean.fingerprint(evidence)
    frozen = lean.record(evidence, pin)
    assert json.loads(frozen) == {"evidence": evidence, "reviewed": pin}
    lean.verify(approved, evidence, pin, b"approved", frozen)

    def refused(reason, *args):
        with pytest.raises(lean.ValidationError) as error:
            lean.verify(changed, *args)
        assert str(error.value) == reason

    # Each step of a new approval is missing in turn: the validation, the frozen contract, the review and its record.
    refused("Stale validation evidence for the current inputs or Lean build", evidence, pin, b"changed", frozen)
    fresh = lean.validate(changed, EXPECTED, DECISIONS)
    for contract in (b"approved", b""):
        refused("Frozen contract differs from the current translation", fresh, pin, contract, frozen)
    refused("The review fingerprint does not match the current contract validation", fresh, pin, b"changed", frozen)
    review = lean.fingerprint(fresh)
    refused("Frozen validation record differs from the reviewed evidence", fresh, review, b"changed", frozen)
    lean.verify(changed, fresh, review, b"changed", lean.record(fresh, review))
    lean.verify(approved, evidence, pin, b"approved", frozen)


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("row", "decisions", "reason"),
    [
        (
            0,
            [True, False, False],
            "Missing counterexample C02: the weak contract must admit the forbidden result. weak C04. overstrict C04",
        ),
        (
            1,
            [False, True, True],
            "Missing counterexample C04: the overstrict contract must exclude the permitted result. weak C02. overstrict C01, C02",
        ),
        (2, [True, True, False], "weak C02. overstrict C04. candidate C02, C04"),
    ],
)
def test_a_new_contract_validation_needs_both_counterexamples_and_an_exact_candidate(row, decisions, reason):
    changed = [decisions if number == row else answers for number, answers in enumerate(DECISIONS)]
    with pytest.raises(lean.ValidationError) as error:
        lean.validate(_contract(b"changed"), EXPECTED, changed)
    assert str(error.value) == f"Contract disagreement. {reason}"


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "decisions",
    [
        "no rows",
        DECISIONS[:2],
        [*DECISIONS, DECISIONS[0]],
        [*DECISIONS[:2], "yes"],
        [*DECISIONS[:2], [True, False]],
        [*DECISIONS[:2], [True, False, 1]],
    ],
)
def test_incomplete_decisions_validate_no_contract(decisions):
    """Every case needs one answer from each translation, and there must be a case."""
    with pytest.raises(lean.CheckerUnavailableError, match=r"^Expected three rows of 3 boolean decisions from Lean$"):
        lean.validate(_contract(b"changed"), EXPECTED, decisions)
    with pytest.raises(lean.CheckerUnavailableError, match=r"^Expected three rows of 0 boolean decisions from Lean$"):
        lean.validate(_contract(b"changed"), {}, [[], [], []])


# [utest->earnest-req-48]
def test_one_case_is_a_complete_decision_but_not_both_counterexamples():
    with pytest.raises(lean.ValidationError) as error:
        lean.validate(_contract(b"changed"), {"C02": False}, [[True], [False], [False]])
    assert str(error.value) == (
        "Contract disagreement. Missing counterexample C04: "
        "the overstrict contract must exclude the permitted result. weak C02"
    )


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


def _incomplete(kind, *cases):
    return [f"{case}: expected one complete current result for {kind}" for case in cases]


def _gap(evidence, kind, case):
    assert outputs.assess_counter(*evidence) == ([], _incomplete(kind, case))


# [utest->earnest-req-49]
def test_one_pass_and_one_current_call_for_each_case_are_matched_independently_of_order(evidence):
    evidence[2]["calls"].reverse()
    assert outputs.assess_counter(*evidence) == ([], [])


# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize("kind", ["tests", "calls"])
@pytest.mark.parametrize("problem", ["absent", "duplicate", "other-zero", "node", "id", "binding", "build"])
def test_missing_duplicate_unrelated_and_stale_observations_do_not_count(evidence, kind, problem):
    rows = evidence[2][kind]
    gaps = _incomplete(kind, "capacity-scn-3")
    if problem == "absent":
        rows.pop(3)
    elif problem == "duplicate":
        rows.append(rows[3].copy())
    elif problem == "other-zero":
        rows[3] = rows[2].copy()
        gaps = _incomplete(kind, "capacity-scn-2", "capacity-scn-3")
    else:
        rows[3][problem] = digest(b"unrelated")
    if problem in ("absent", "duplicate"):
        gaps.insert(0, f"Unexpected number of counter {kind}")
    assert outputs.assess_counter(*evidence) == ([], gaps)


# [utest->earnest-req-48]
@pytest.mark.parametrize("kind", ["tests", "calls"])
@pytest.mark.parametrize("rows", [None, {}, ["passed"] * 5], ids=["absent", "no-list", "no-records"])
def test_observations_without_records_bind_no_result_to_any_case(evidence, kind, rows):
    evidence[2][kind] = rows
    count = [] if rows else [f"Unexpected number of counter {kind}"]
    assert outputs.assess_counter(*evidence) == ([], count + _incomplete(kind, *CASES))


# Results count only for a checked build and the five planned cases, each with a test of its own.
# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "problem",
    ["unchecked", "no-build", "no-binding", "no-cases", "missing-case", "other-case", "repeated-case", "shared-test"],
)
def test_results_without_a_checked_build_or_a_complete_plan_are_bound_to_nothing(evidence, problem):
    plan, proof, _ = evidence
    cases = plan["cases"]
    if problem == "unchecked":
        proof["status"] = "stale"
    elif problem == "no-build":
        del proof["build"]
    elif problem == "no-binding":
        del plan["binding"]
    elif problem == "no-cases":
        del plan["cases"]
    elif problem == "missing-case":
        cases.pop()
    elif problem == "other-case":
        cases[4]["id"] = "capacity-scn-5"
    elif problem == "repeated-case":
        cases.append({**cases[4], "node": "tests/test_counter.py::test_again"})
    else:
        cases[4]["node"] = cases[3]["node"]
    assert outputs.assess_counter(*evidence) == ([], ["Missing counter plan or checked build"])


# A failure counts as one only for the attempt and the build that it was observed on.
# [utest->earnest-req-48]
@pytest.mark.parametrize("stale", [None, "binding", "build"])
@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("tests", {"setup": "failed", "call": "missing"}),
        ("tests", {"call": "failed"}),
        ("tests", {"call": "skipped", "teardown": "failed"}),
        ("calls", {"output": "0\n"}),
        ("calls", {"exit": 1}),
    ],
)
def test_a_failure_decides_only_against_the_version_that_it_was_observed_on(evidence, kind, change, stale):
    evidence[2][kind][1].update(change)
    if stale is None:
        assert outputs.assess_counter(*evidence) == ([f"capacity-scn-1: counter {kind} failed"], [])
    else:
        evidence[2][kind][1][stale] = digest(b"earlier")
        _gap(evidence, kind, "capacity-scn-1")


def _with_optional_test(evidence, **change):
    """Add the record of a skipped test outside the plan, as pytest leaves it for this very attempt and build."""
    plan, proof, behavior = evidence
    bound = {"binding": plan["binding"], "build": proof["build"]}
    phases = {"setup": "passed", "call": "skipped", "teardown": "passed"}
    behavior["tests"].append({"node": "tests/test_display.py::test_display", "id": "", **bound, **phases, **change})
    return outputs.assess_counter(*evidence)


# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize(
    "phases",
    [("skipped", "missing", "passed"), ("passed", "skipped", "passed"), ("passed", "passed", "skipped")],
)
def test_an_optional_test_that_skips_on_the_checked_build_leaves_its_evidence_complete(evidence, phases):
    change = dict(zip(("setup", "call", "teardown"), phases, strict=True))
    assert _with_optional_test(evidence, **change) == ([], [])


# A skip is set aside only if its record names this attempt, the checked build and a test that the plan does not bind.
# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize(
    "change",
    [
        {"binding": digest(b"earlier")},
        {"build": digest(b"another build")},
        {"id": "capacity-scn-3"},
        {"node": CASES["capacity-req-1"].node},
        {"node": CASES["capacity-scn-4"].node},
        {"node": "test_display"},
        {"node": "::test_display"},
        {"node": "tests/test_display.py::"},
        {"node": None},
        {"args": [5, 2]},
    ],
    ids=lambda change: "-".join(f"{key}={str(value)[:24]}" for key, value in change.items()),
)
def test_a_skip_that_is_not_bound_to_this_build_and_outside_the_plan_leaves_a_gap(evidence, change):
    assert _with_optional_test(evidence, **change) == ([], ["Unexpected number of counter tests"])


# [utest->earnest-req-49]
@pytest.mark.parametrize(
    "phases",
    [("passed", "passed", "passed"), ("skipped", "passed", "passed"), ("passed", "skipped", "skipped")],
)
def test_a_test_outside_the_plan_that_did_not_simply_skip_leaves_a_gap(evidence, phases):
    change = dict(zip(("setup", "call", "teardown"), phases, strict=True))
    assert _with_optional_test(evidence, **change) == ([], ["Unexpected number of counter tests"])


# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize("phase", ["setup", "call", "teardown"])
@pytest.mark.parametrize("outcome", ["skipped", "missing", None])
def test_the_unit_call_alone_cannot_cover_an_incomplete_test_phase(evidence, phase, outcome):
    test = evidence[2]["tests"][0]
    if outcome is None:
        del test[phase]
    else:
        test[phase] = outcome
    _gap(evidence, "tests", "capacity-req-1")


# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize(
    "change", [{"args": [5, 6]}, {"args": [False, 0]}, {"exit": False}, {"output": None}, {"note": "unplanned"}]
)
def test_a_zero_answer_for_the_wrong_inputs_or_malformed_call_is_a_gap(evidence, change):
    evidence[2]["calls"][4].update(change)
    _gap(evidence, "calls", "capacity-scn-4")


# [utest->earnest-req-49]
@pytest.mark.parametrize("code", [1, 2, 5, None, False])
def test_an_unsuccessful_or_malformed_pytest_exit_alone_cannot_establish_a_failed_test(evidence, code):
    evidence[2]["exit"] = code
    assert outputs.assess_counter(*evidence) == ([], ["No successful pytest exit"])


# [utest->earnest-req-50]
@pytest.mark.parametrize(("kind", "change"), [("tests", {"call": "failed"}), ("calls", {"output": "0\n"})])
def test_failure_from_an_earlier_attempt_does_not_decide_the_current_one(evidence, kind, change):
    evidence[2][kind][1].update(change, binding=digest(b"earlier"))
    _gap(evidence, kind, "capacity-scn-1")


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


def _review(**contract_inputs):
    """Return the fingerprint and the frozen record of a review, built without Earnest's own code."""

    def text(data):
        return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()

    evidence = {key: digest(data) for key, data in contract_inputs.items()}
    return digest(text(evidence)), text({"evidence": evidence, "reviewed": digest(text(evidence))})


REVIEWED, RECORD = _review(spec=b"spec", cases=b"challenges", contract=b"contract")
# What `_declared` writes to each input: its own name, except for the review of three of them.
CONTENT = {key: key.encode() for key in INPUTS} | {"review": RECORD}


def _declared(tmp_path):
    project = tmp_path / "project"
    project.mkdir(parents=True)
    inputs = {key: project / key for key in INPUTS}
    for key, path in inputs.items():
        path.write_bytes(CONTENT[key])
    return project, inputs, (sys.executable, "-B", str(inputs["generator"]))


VALIDATED = {"status": "verified", "fingerprint": REVIEWED}
GENERATED = {"status": "generated", "source": digest(CANDIDATE)}


def _answered(tmp_path, monkeypatch, generated, checked=None, *, submitted=None, artifact=CANDIDATE, edits=None):
    """Supervise one attempt whose generator, and then whose checker, answers with the given fields or raw result."""
    project, inputs, command = _declared(tmp_path)
    for key, data in (edits or {}).items():
        inputs[key].write_bytes(data)
    folder = tmp_path / "attempt"
    answers = [("generate", generated), ("check", checked)]
    launched = []

    def launch(argv, attempt):
        assert attempt.folder == folder
        action, answer = answers[len(launched)]
        launched.append(action)
        assert answer is not None, f"unexpected {action}"
        target = [str(folder / "out/Proof.lean")] if action == "check" else []
        assert list(argv) == [*command, action, str(folder / "plan.json"), *target]
        plan = json.loads((folder / "plan.json").read_bytes())
        if action == "generate" and checked and artifact is not None:
            (folder / "out/Proof.lean").write_bytes(artifact)
        reply = {"binding": plan["binding"], "reasons": []}
        if callable(answer):
            return answer(reply)
        return 0, json.dumps(reply | answer).encode()

    monkeypatch.setattr(supervisor, "_run", launch)
    result = supervisor.supervise_counter(
        project,
        folder,
        command=command,
        inputs=inputs,
        cases=_cases(),
        deadline=time.time() + 60,
        candidate=submitted,
    )
    assert result == json.loads((folder / "result.json").read_bytes())
    assert launched == ["generate", "check"][: len(launched)]
    return result


# [utest->earnest-req-48]
@pytest.mark.parametrize("submitted", [False, True], ids=["generated", "submitted"])
def test_the_plan_and_the_receipt_bind_every_input_and_command_by_its_exact_version(tmp_path, monkeypatch, submitted):
    candidate = tmp_path / "Submitted.lean" if submitted else None
    if candidate:
        candidate.write_bytes(CANDIDATE)
    # The receipts are staged beside their final place, so that no reader finds a partial one on any file system.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "absent"))
    result = _answered(
        tmp_path, monkeypatch, {"validation": VALIDATED, "proof": {"status": "missing"}}, submitted=candidate
    )
    project, folder = tmp_path / "project", tmp_path / "attempt"
    command = [sys.executable, "-B", str(project / "generator")]
    versions = {key: digest(CONTENT[key]) for key in INPUTS}
    plan = json.loads((folder / "plan.json").read_bytes())
    assert re.fullmatch(r"[0-9a-f]{32}", result["attempt"]), (
        "without a name of its own no receipt identifies its attempt"
    )
    assert time.time() < plan["deadline"] <= time.time() + 60
    expected = {
        "run": "capacity-counter",
        "attempt": result["attempt"],
        "worker": "proof-generator",
        "deadline": plan["deadline"],
        "project": str(project),
        "command": digest(json.dumps([*command, "generate", str(folder / "plan.json")]).encode()),
        "validator": digest(json.dumps([*command, "check", str(folder / "plan.json")]).encode()),
        "inputs": {key: str(project / key) for key in INPUTS},
        "versions": versions,
        "cases": _cases(),
        "output": "Proof.lean",
        "candidate": str(candidate) if candidate else None,
        "candidateDigest": digest(CANDIDATE) if candidate else None,
    }
    binding = digest(json.dumps(expected, sort_keys=True).encode())
    assert plan == {**expected, "binding": binding}
    assert (result["worker"], result["binding"]) == ("proof-generator", binding)
    assert result["versions"] == {**versions, "validation": VALIDATED["fingerprint"], **dict.fromkeys(PROOF_FIELDS)}


# The checker answers without a build, so that only the contract and the files of the attempt are at stake.
UNCHECKED = {"proof": {"status": "unavailable"}, "behavior": {}}


# [utest->earnest-req-48]
def test_an_attempt_reads_and_leaves_exactly_the_files_it_names(tmp_path, monkeypatch):
    paths = _fingerprinted(monkeypatch)
    result = _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, UNCHECKED)
    assert result["reasons"] == ["Validation verified, proof unavailable, behavior incomplete"]
    folder = tmp_path / "attempt"
    assert {path for path in paths if path.startswith(str(folder))} == {
        f"{folder}/plan.json",
        f"{folder}/out/Proof.lean",
    }
    assert _names(folder) == ["out", "plan.json", "result.json"]
    assert _names(folder / "out") == ["Proof.lean"]


# [utest->earnest-req-48]
@pytest.mark.parametrize(("key", "bound"), [("contract", "contract"), ("spec", "spec"), ("challenges", "cases")])
def test_a_contract_change_needs_a_new_validation_and_review_whatever_the_generator_claims(
    tmp_path, monkeypatch, key, bound
):
    """The generator says "verified" each time. Only the review of these exact files lets its proof be checked."""
    before = {"spec": b"spec", "cases": b"challenges", "contract": b"contract"}
    fingerprint, record = _review(**{**before, bound: b"changed"})

    def attempt(name, claimed, **edits):
        folder = tmp_path / name
        folder.mkdir()
        reply = {"validation": {"status": "verified", "fingerprint": claimed}, "proof": GENERATED}
        return _answered(folder, monkeypatch, reply, UNCHECKED, edits={key: b"changed", **edits})

    for name, claimed in (("old-review", REVIEWED), ("own-review", fingerprint), ("no-review", digest(b"other"))):
        result = attempt(name, claimed)
        assert _unbound(result) == "The contract has no matching validation and review"
        assert result["validation"] == {"status": "unavailable"}
        assert result["versions"][key] == digest(b"changed")
    assert _unbound(attempt("stale-claim", REVIEWED, review=record)).startswith("The contract has no matching")
    result = attempt("reviewed", fingerprint, review=record)
    assert result["reasons"] == ["Validation verified, proof unavailable, behavior incomplete"]
    assert result["versions"]["validation"] == fingerprint
    assert result["versions"]["source"] == GENERATED["source"], "the reviewed contract lets the proof be checked"


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "review",
    [
        pytest.param(b"", id="empty"),
        pytest.param(RECORD + b"\n", id="edited"),
        pytest.param(RECORD.replace(REVIEWED.encode(), digest(b"other").encode()), id="other-review"),
        pytest.param(_review(spec=b"spec", cases=b"challenges")[1], id="no-contract"),
        pytest.param(b"{}\n", id="no-evidence"),
        pytest.param(b"[]\n", id="no-record"),
        pytest.param(b"[" * 100_000, id="too-deep"),
    ],
)
def test_a_damaged_review_approves_no_contract(tmp_path, monkeypatch, review):
    result = _answered(
        tmp_path,
        monkeypatch,
        {"validation": VALIDATED, "proof": GENERATED},
        UNCHECKED,
        edits={"review": review},
    )
    assert _unbound(result) == "The contract has no matching validation and review"


# [utest->earnest-req-48]
def test_a_review_that_cannot_be_read_safely_approves_no_contract(tmp_path):
    versions = {key: digest(CONTENT[key]) for key in INPUTS}
    path = tmp_path / "review"
    path.write_bytes(RECORD)
    assert lean.approved(path, versions) == REVIEWED
    assert lean.approved(path, {**versions, "review": None}) is None
    assert lean.approved(tmp_path / "absent", versions) is None


# [utest->earnest-req-48]
def test_a_record_that_is_not_the_reviewed_version_of_the_plan_approves_no_contract(tmp_path):
    """Another writer can replace the file after its version entered the plan and before this read."""
    versions = {key: digest(CONTENT[key]) for key in INPUTS}
    path = tmp_path / "review"
    path.write_bytes(RECORD)
    assert lean.approved(path, {**versions, "review": digest(b"the version in the plan")}) is None


def _snapshot(folder):
    return {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.rglob("*") if path.is_file()}


# [utest->earnest-req-48]
def test_restored_inputs_pass_a_fresh_check_and_leave_the_earlier_receipt_unchanged(tmp_path):
    example = Example(tmp_path)
    code, first = example.run("first")
    assert (code, first["status"]) == (0, "Verified")
    receipt = _snapshot(example.record("first"))
    assert {path.name for path in receipt} == {"plan.json", "result.json", "Proof.lean"}
    proof = example.record("first") / "out/Proof.lean"
    for key, name in (
        ("spec", "openspec/specs/remaining-capacity/spec.md"),
        ("contract", "frozen-v1/Contract.lean"),
        ("counter", "Counter.lean"),
    ):
        path = example.project / name
        original = path.read_bytes()
        path.write_bytes(
            original.replace(b"their difference", b"the difference") if key == "spec" else original + b"\n"
        )
        code, edited = example.run(f"edited-{key}", candidate=proof)
        assert code != 0
        assert edited["proof"]["status"] != "checked"
        assert key in outputs.stale_fields(first["versions"], edited["versions"], required=VERSIONS)
        path.write_bytes(original)
        code, fresh = example.run(f"restored-{key}", candidate=proof)
        assert (code, fresh["status"], fresh["proof"]["status"]) == (0, "Verified", "checked")
        assert outputs.stale_fields(first["versions"], fresh["versions"], required=VERSIONS) == []
        assert fresh["attempt"] != first["attempt"]
        assert fresh["binding"] != first["binding"]
        assert _snapshot(example.record("first")) == receipt


# [utest->earnest-req-48]
def test_a_fresh_check_refuses_a_changed_contract_until_its_new_validation_and_review(tmp_path):
    example = Example(tmp_path)
    code, first = example.run("first")
    assert (code, first["status"]) == (0, "Verified")
    receipt = _snapshot(example.record("first"))
    frozen, translator = example.project / "frozen-v1", example.project / "validate.py"

    def command(*args):
        return subprocess.run(
            [sys.executable, "-B", str(translator), *args],
            env={"PATH": str(example.lean.parent), "LANG": "C.UTF-8"},
            capture_output=True,
            text=True,
            check=False,
        )

    def refused(name, reason):
        before = _snapshot(frozen)
        code, result = example.run(name)
        assert (code, result["status"], result["validation"]) == (1, "Failed", {"status": "failed"})
        assert reason in " ".join(result["reasons"])
        assert result["proof"] == {"status": "unavailable"}
        assert not (example.record(name) / "out/Proof.lean").exists()
        assert _snapshot(frozen) == before  # a check never adopts the change by itself

    # The new relation has the same meaning and proof, so nothing but the missing approval stands against it.
    old = "if occupied < capacity then result + occupied = capacity else result = 0"
    source = translator.read_text()
    assert source.count(old) == 1
    source = source.replace(old, "if capacity > occupied then result + occupied = capacity else result = 0")
    translator.write_text(source)
    refused("changed", "Frozen contract differs from the current translation")
    prepared = json.loads(command("prepare").stdout)
    assert prepared["fingerprint"] != first["versions"]["validation"]
    assert "if capacity > occupied then" in prepared["contract"]
    (frozen / "Contract.lean").write_text(prepared["contract"])
    refused("validated", "The review fingerprint does not match the current contract validation")
    pin = json.loads((frozen / "validation.json").read_bytes())["reviewed"]
    assert source.count(pin) == 1
    translator.write_text(source.replace(pin, prepared["fingerprint"]))
    refused("no-new-record", "Frozen validation record differs from the reviewed evidence")

    frozen.rename(example.project / "frozen-before")
    done = command("freeze", "--reviewed", prepared["fingerprint"])
    assert done.returncode == 0, done.stderr
    code, fresh = example.run("reviewed")
    assert (code, fresh["status"], fresh["proof"]["status"]) == (0, "Verified", "checked"), fresh["reasons"]
    assert fresh["versions"]["validation"] == prepared["fingerprint"]
    stale = outputs.stale_fields(first["versions"], fresh["versions"], required=VERSIONS)
    assert {"contract", "review", "validation", "source"} <= set(stale)
    assert _snapshot(example.record("first")) == receipt


def _unbound(result, status="Incomplete"):
    """No version of a proof may enter the receipt, and the reason must say why."""
    assert result["status"] == status
    assert [result["versions"][key] for key in PROOF_FIELDS] == [None] * len(PROOF_FIELDS)
    (reason,) = result["reasons"]
    return reason


# [utest->earnest-req-48]
@pytest.mark.parametrize("status", ["missing", "stale", "rejected", "unavailable"])
def test_a_validated_contract_without_a_generated_proof_binds_only_the_validation(tmp_path, monkeypatch, status):
    result = _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": {"status": status}})
    reason = _unbound(result, "Failed" if status == "rejected" else "Incomplete")
    assert reason == f"Validation verified, proof {status}, behavior incomplete"
    assert result["versions"]["validation"] == VALIDATED["fingerprint"]
    assert result["proof"] == {"status": status}


# [utest->earnest-req-48]
@pytest.mark.parametrize(("status", "decision"), [("failed", "Failed"), ("unavailable", "Incomplete")])
def test_a_contract_without_a_current_validation_binds_no_proof(tmp_path, monkeypatch, status, decision):
    reply = {"validation": {"status": status}, "proof": {"status": "unavailable"}}
    result = _answered(tmp_path, monkeypatch, reply)
    assert _unbound(result, decision) == f"Validation {status}, proof unavailable, behavior incomplete"
    assert result["validation"] == {"status": status}
    assert result["versions"]["validation"] is None


def _raw(change):
    """Alter the text of an otherwise valid reply."""

    def answer(reply):
        text = json.dumps(reply | {"validation": VALIDATED, "proof": GENERATED})
        return 0, change(text).encode()

    return answer


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({"validation": VALIDATED, "proof": GENERATED, "binding": digest(b"earlier")}, id="other-attempt"),
        pytest.param({"validation": VALIDATED, "proof": GENERATED, "note": {}}, id="unknown-field"),
        pytest.param({"validation": VALIDATED, "proof": GENERATED, "reasons": [1]}, id="unreadable-reason"),
        pytest.param({"validation": VALIDATED, "proof": {**GENERATED, "size": float("nan")}}, id="not-a-number"),
        pytest.param(_raw(lambda _text: "[]"), id="no-record"),
        pytest.param(_raw(lambda text: text[:-1] + ', "proof": {"status": "generated"}}'), id="two-proofs"),
        pytest.param(_raw(lambda text: text[:-1]), id="truncated"),
        pytest.param(
            lambda reply: (1, json.dumps(reply | {"validation": VALIDATED, "proof": GENERATED}).encode()), id="failed"
        ),
    ],
)
def test_a_reply_that_is_not_one_exact_record_of_this_attempt_binds_nothing(tmp_path, monkeypatch, answer):
    result = _answered(tmp_path, monkeypatch, answer)
    assert _unbound(result) == "Missing or invalid validation response"
    assert result["validation"] == {"status": "unavailable"}


# [utest->earnest-req-48]
@pytest.mark.parametrize("status", ["checked", "rejected"])
def test_a_reply_too_deep_for_a_receipt_binds_nothing_and_still_gets_a_receipt(tmp_path, monkeypatch, status):
    """Python parses nesting that it cannot write again, so only an answer that a receipt can hold may count."""

    def check(reply):
        proof = {**GENERATED, "status": status}
        if status == "checked":
            proof, _ = _observations(json.loads((tmp_path / "attempt/plan.json").read_bytes()))
        text = json.dumps(reply | {"proof": proof, "behavior": {"note": "deep"}})
        return 0, text.replace('"deep"', "[" * 2000 + "]" * 2000).encode()

    result = _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, check)
    assert (result["status"], result["reasons"]) == ("Incomplete", ["Missing or invalid behavior response"])
    assert result["proof"] == {**GENERATED, "status": "unavailable"}
    assert result["behavior"] == {"status": "incomplete", "tests": [], "calls": [], "exit": None}


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("validation", "proof", "reason"),
    [
        ({"status": "verified"}, GENERATED, "Invalid contract validation metadata"),
        ({**VALIDATED, "fingerprint": "sha256:edited"}, GENERATED, "Invalid contract validation metadata"),
        ({**VALIDATED, "status": "reviewed"}, GENERATED, "Invalid contract validation metadata"),
        ({**VALIDATED, "note": "x"}, GENERATED, "Invalid contract validation metadata"),
        ({"status": "failed"}, GENERATED, "Invalid contract validation metadata"),
        (VALIDATED, {"status": "generated"}, "Invalid generated proof metadata"),
        (VALIDATED, {**GENERATED, "status": "missing"}, "Invalid generated proof metadata"),
        (VALIDATED, {**GENERATED, "status": "written"}, "Invalid generated proof metadata"),
        (VALIDATED, {"status": "written"}, "Invalid generated proof metadata"),
        (VALIDATED, {**GENERATED, "source": digest(b"other")}, "Generated proof differs from submission"),
    ],
)
def test_a_generated_proof_needs_an_exact_validation_and_source_version(
    tmp_path, monkeypatch, validation, proof, reason
):
    submitted = tmp_path / "Submitted.lean"
    submitted.write_bytes(CANDIDATE)
    result = _answered(tmp_path, monkeypatch, {"validation": validation, "proof": proof}, submitted=submitted)
    assert _unbound(result) == reason
    assert result["proof"] == {"status": "unavailable"}


# [utest->earnest-req-48]
@pytest.mark.parametrize("named", [False, True], ids=["implicit", "named-source"])
@pytest.mark.parametrize("status", ["rejected", "stale", "unavailable"])
def test_an_unchecked_proof_binds_its_source_but_no_build(tmp_path, monkeypatch, status, named):
    proof = {**GENERATED, "status": status} if named else {"status": status}
    result = _answered(
        tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, {"proof": proof, "behavior": {}}
    )
    assert result["status"] == ("Failed" if status == "rejected" else "Incomplete")
    assert result["reasons"] == [f"Validation verified, proof {status}, behavior incomplete"]
    assert result["proof"] == {**GENERATED, "status": status}
    assert {key: result["versions"][key] for key in PROOF_FIELDS} == {
        **dict.fromkeys(PROOF_FIELDS),
        "source": GENERATED["source"],
    }


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    "proof",
    [
        pytest.param({"status": "checked", **dict.fromkeys(PROOF_FIELDS, digest(b"other"))}, id="other-source"),
        pytest.param({**GENERATED, "status": "checked"}, id="no-build"),
        pytest.param({**dict.fromkeys(PROOF_FIELDS, GENERATED["source"]), "status": "accepted"}, id="other-status"),
        pytest.param({"status": "rejected", "source": digest(b"other")}, id="other-rejection"),
        pytest.param({**GENERATED, "status": "stale", "build": digest(b"other")}, id="stale-build"),
    ],
)
def test_the_checker_can_speak_only_for_the_generated_proof(tmp_path, monkeypatch, proof):
    result = _answered(
        tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, {"proof": proof, "behavior": {}}
    )
    assert result["status"] == "Incomplete"
    assert result["reasons"] == ["Invalid or mismatched checked proof metadata"]
    assert result["proof"] == {**GENERATED, "status": "unavailable"}


# [utest->earnest-req-48]
def test_a_proof_file_that_differs_from_its_reported_version_is_never_checked(tmp_path, monkeypatch):
    def check(_reply):
        pytest.fail("checked a file of another version")

    result = _answered(
        tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, check, artifact=CANDIDATE + b"\n"
    )
    assert result["status"] == "Incomplete"
    assert result["reasons"][0] == "Changed or unavailable versions: Proof.lean"
    assert "Changed or unavailable proof artifact" in result["reasons"]
    assert result["proof"]["status"] != "checked"


# [utest->earnest-req-48]
def test_a_reported_proof_without_its_file_is_never_checked(tmp_path, monkeypatch):
    def check(_reply):
        pytest.fail("checked a proof that is not there")

    result = _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, check, artifact=None)
    assert result["status"] == "Incomplete"
    # The missing file itself stops the attempt, before the comparison of all versions for the receipt finds it too.
    assert result["reasons"] == [
        "Changed or unavailable proof artifact",
        "Changed or unavailable versions: Proof.lean",
        "Validation verified, proof unavailable, behavior incomplete",
    ]
    assert result["proof"] == {**GENERATED, "status": "unavailable"}


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("status", "reasons"),
    [
        (
            "rejected",
            ["Changed or unavailable proof artifact", "Validation verified, proof rejected, behavior incomplete"],
        ),
        ("unavailable", ["Validation verified, proof unavailable, behavior incomplete"]),
    ],
    ids=["verdict", "no-verdict"],
)
def test_a_verdict_does_not_carry_over_to_a_file_that_replaced_the_checked_one(tmp_path, monkeypatch, status, reasons):
    """The new file has the same text, so only a verdict on the old one can be lost. An untouched rejection is Failed."""

    def check(reply):
        copy = tmp_path / "copy.lean"
        copy.write_bytes(CANDIDATE)
        copy.replace(tmp_path / "attempt/out/Proof.lean")
        return 0, json.dumps(reply | {"proof": {**GENERATED, "status": status}, "behavior": {}}).encode()

    result = _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, check)
    assert (result["status"], result["reasons"]) == ("Incomplete", reasons)


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"drop": "contract"}, "Expected the counter inputs and trusted command"),
        ({"relative": "contract"}, "Expected absolute declared input paths"),
        ({"candidate": Path("Submitted.lean")}, "Expected absolute declared input paths"),
        ({"command": ()}, "Expected the counter inputs and trusted command"),
        ({"command": ("python",)}, "Expected an absolute worker executable"),
        ({"command": (sys.executable, 5)}, "Expected worker arguments"),
        ({"command": (sys.executable, "prove.py\0")}, "Expected worker arguments"),
        ({"deadline": float("inf")}, "Expected a finite absolute deadline"),
    ],
    ids=[
        "missing-input",
        "relative-input",
        "relative-proof",
        "no-command",
        "relative-command",
        "no-text-command",
        "cut-command",
        "no-deadline",
    ],
)
def test_an_attempt_that_leaves_a_version_open_never_starts(tmp_path, monkeypatch, options, reason):
    project, inputs, command = _declared(tmp_path)
    monkeypatch.chdir(project)
    Path("Submitted.lean").write_bytes(CANDIDATE)
    if key := options.get("drop"):
        del inputs[key]
    if key := options.get("relative"):
        inputs[key] = Path(key)
    monkeypatch.setattr(supervisor, "_run", Mock(side_effect=AssertionError("must not launch")))
    with pytest.raises(ValueError, match=f"^{reason}$"):
        supervisor.supervise_counter(
            project,
            tmp_path / "attempt",
            command=options.get("command", command),
            inputs=inputs,
            cases=_cases(),
            deadline=options.get("deadline", time.time() + 60),
            candidate=options.get("candidate"),
        )
    assert not (tmp_path / "attempt").exists()


def _verified(tmp_path, behavior="passed"):
    """Build an attempt that has checked its proof and seen its tests, and is about to write its receipt."""
    _, inputs, command = _declared(tmp_path)
    folder, submitted = tmp_path / "attempt", tmp_path / "Submitted.lean"
    (folder / "out").mkdir(parents=True)
    for path in (submitted, folder / "out/Proof.lean"):
        path.write_bytes(CANDIDATE)
    plan = {
        "binding": digest(b"plan"),
        "inputs": {key: str(path) for key, path in inputs.items()},
        "versions": {key: digest(CONTENT[key]) for key in INPUTS},
        "output": "Proof.lean",
        "candidate": str(submitted),
        "candidateDigest": digest(CANDIDATE),
    }
    saved = json.dumps(plan).encode()
    (folder / "plan.json").write_bytes(saved)
    now = time.time()
    job = supervisor.Attempt("capacity-counter", "first", "proof-generator", now + 60, command, (), ())
    proof = {key: digest(key.encode()) for key in PROOF_FIELDS} | {**GENERATED, "status": "checked"}
    paths = inputs | {
        "plan.json": folder / "plan.json",
        "submitted proof": submitted,
        "Proof.lean": folder / "out/Proof.lean",
    }
    attempt = supervisor._CounterAttempt(
        folder,
        job,
        time.monotonic() + 60,
        plan,
        digest(saved),
        REVIEWED,
        validation=VALIDATED,
        proof=proof,
        behavior={"status": behavior, "tests": [], "calls": [], "exit": 0},
    )
    return attempt, paths


# [utest->earnest-req-48]
@pytest.mark.parametrize(("behavior", "status"), [("passed", "Verified"), ("failed", "Failed")])
def test_a_late_edit_of_any_bound_file_makes_a_checked_proof_stale_whatever_its_tests_said(tmp_path, behavior, status):
    attempt, paths = _verified(tmp_path / "current", behavior)
    result = attempt.finish()
    assert (result["status"], result["proof"]["status"]) == (status, "checked")
    assert result["reasons"] == (
        [] if status == "Verified" else ["Validation verified, proof checked, behavior failed"]
    )
    for name in paths:
        attempt, paths = _verified(tmp_path / name, behavior)
        paths[name].write_bytes(paths[name].read_bytes() + b"\n")
        result = attempt.finish()
        assert result["status"] == "Incomplete"
        assert (result["proof"]["status"], result["behavior"]["status"]) == ("stale", "incomplete")
        assert result["reasons"][0] == f"Changed or unavailable versions: {name}"
    attempt, paths = _verified(tmp_path / "two", behavior)
    for name in ("spec", "counter"):
        paths[name].unlink()
    assert attempt.finish()["reasons"][0] == "Changed or unavailable versions: counter, spec"


# The deadline is part of the bound plan: a checked proof is stale from then on.
# [utest->earnest-req-48]
# [utest->earnest-req-50]
@pytest.mark.parametrize(
    ("wall", "steady", "current"),
    [(0.5, 9, True), (9, 0.5, True), (0, 9, False), (9, 0, False), (-1, 9, False), (9, -1, False)],
)
def test_either_clock_can_expire_a_checked_attempt_before_its_receipt(tmp_path, monkeypatch, wall, steady, current):
    attempt, _ = _verified(tmp_path / "current")
    clock = Mock()
    clock.time.return_value = attempt.job.deadline - wall
    clock.monotonic.return_value = attempt.end - steady
    monkeypatch.setattr(supervisor, "time", clock)
    result = attempt.finish()
    if current:
        assert (result["status"], result["proof"]["status"]) == ("Verified", "checked")
    else:
        assert (result["status"], result["proof"]["status"]) == ("Incomplete", "stale")
        assert "Attempt deadline expired" in result["reasons"]


# [utest->earnest-req-48]
# [utest->earnest-req-50]
@pytest.mark.parametrize(
    ("event", "reason"), [("interrupt", "Attempt interrupted"), ("slow", "Attempt deadline expired")]
)
def test_an_attempt_that_stops_during_generation_stays_incomplete(tmp_path, monkeypatch, event, reason):
    clock = Mock(wraps=time)
    clock.time.return_value = time.time()  # a stopped wall clock cannot extend the attempt
    clock.monotonic.return_value = time.monotonic()
    monkeypatch.setattr(supervisor, "time", clock)

    def generate(reply):
        if event == "interrupt":
            raise KeyboardInterrupt
        clock.monotonic.return_value += 120
        return 0, json.dumps(reply | {"validation": VALIDATED, "proof": GENERATED}).encode()

    def check(_reply):
        pytest.fail("checked a proof after the attempt stopped")

    result = _answered(tmp_path, monkeypatch, generate, check)
    assert result["status"] == "Incomplete"
    assert reason in result["reasons"]
    assert result["proof"]["status"] != "checked"
    assert result["versions"]["build"] is None


# [utest->earnest-req-48]
# [utest->earnest-req-50]
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_a_signal_that_would_end_the_supervisor_leaves_a_receipt_that_binds_no_proof(tmp_path, monkeypatch, sig):
    def generate(_reply):
        # Checked first: an unhandled signal would end the test run itself.
        assert signal.getsignal(sig) is signal.default_int_handler
        signal.raise_signal(sig)
        pytest.fail("went on after the signal")

    previous = signal.signal(sig, signal.SIG_DFL)
    try:
        result = _answered(tmp_path, monkeypatch, generate)
        assert signal.getsignal(sig) is signal.SIG_DFL
    finally:
        signal.signal(sig, previous)
    assert (result["status"], result["reasons"][0]) == ("Incomplete", "Attempt interrupted")
    assert result["proof"] == {"status": "unavailable"}


# [utest->earnest-req-48]
# [utest->earnest-req-50]
def test_an_attempt_on_another_thread_leaves_the_signals_alone_and_gets_its_receipt(tmp_path, monkeypatch):
    """Python sets signal handlers on the main thread only, so an attempt that tried would end without a receipt."""
    previous = signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        with ThreadPoolExecutor(1) as pool:
            answer = {"validation": {"status": "failed"}, "proof": {"status": "unavailable"}}
            result = pool.submit(_answered, tmp_path, monkeypatch, answer).result()
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert (result["status"], result["validation"]) == ("Failed", {"status": "failed"})


# A receipt inside the project, or in the folder of another run, could change a bound input or an earlier receipt.
# [utest->earnest-req-48]
# [utest->earnest-req-49]
@pytest.mark.parametrize("place", ["inside", "alias"])
def test_an_attempt_keeps_its_records_in_a_folder_of_its_own_outside_the_project(tmp_path, monkeypatch, place):
    project, inputs, command = _declared(tmp_path)
    folder = project / "attempt" if place == "inside" else tmp_path / "attempt"
    if place == "alias":
        folder.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    monkeypatch.setattr(supervisor, "_run", Mock(side_effect=AssertionError("must not launch")))
    with pytest.raises(ValueError, match=r"^Expected a new independent directory outside the counter project$"):
        supervisor.supervise_counter(
            project, folder, command=command, inputs=inputs, cases=_cases(), deadline=time.time() + 60
        )
    assert not (project / "attempt").exists()
    assert not (tmp_path / "elsewhere").exists()


def _supervised(tmp_path, monkeypatch, *, missing=False, wrong=False, other_compiler=False, edit=lambda _: None):
    project, inputs, command = _declared(tmp_path)
    folder = tmp_path / "attempt"

    def launch(argv, *args, **kwargs):
        plan = json.loads((folder / "plan.json").read_bytes())
        artifact = folder / "out/Proof.lean"
        reply = {"binding": plan["binding"], "reasons": []}
        if argv[len(command)] == "generate":
            artifact.write_bytes(CANDIDATE)
            reply.update(validation=VALIDATED, proof=GENERATED)
        else:
            assert tuple(argv[len(command) :]) == ("check", str(folder / "plan.json"), str(artifact))
            proof, behavior = _observations(plan, other_compiler=other_compiler)
            if missing:
                behavior["tests"].pop(3)
            if wrong:
                behavior["calls"][1]["output"] = "0\n"
            edit(behavior)
            reply.update(proof=proof, behavior=behavior)
        return 0, json.dumps(reply).encode()

    monkeypatch.setattr(supervisor, "_run", launch)
    result = supervisor.supervise_counter(
        project, folder, command=command, inputs=inputs, cases=_cases(), deadline=time.time() + 60
    )
    assert result == json.loads((folder / "result.json").read_bytes())
    assert result["validation"]["status"] == "verified"
    assert result["versions"]["validation"] == VALIDATED["fingerprint"]
    assert result["versions"]["source"] == digest(CANDIDATE)
    return result


# The plan names no environment, terminal or standard input, so a command that saw them could depend on something that
# no version binds. Its own messages must not mix with the receipt either.
# [utest->earnest-req-48]
def test_a_launched_command_sees_nothing_of_the_caller_that_the_plan_does_not_bind(tmp_path, monkeypatch, capfd):
    project, inputs, command = _declared(tmp_path)
    inputs["generator"].write_text("""import json, os, sys
seen = {"env": dict(os.environ), "stdin": sys.stdin.read(), "leader": os.getsid(0) == os.getpid()}
with open("seen.json", "w") as out:
    json.dump(seen, out)
print("a message of the generator", file=sys.stderr)
""")
    monkeypatch.setenv("LEAN_PATH", "/another/build")
    text = tmp_path / "stdin"
    text.write_text("an answer of the caller")
    saved = os.dup(0)
    try:
        with text.open("rb") as stream:
            os.dup2(stream.fileno(), 0)
        result = supervisor.supervise_counter(
            project, tmp_path / "attempt", command=command, inputs=inputs, cases=_cases(), deadline=time.time() + 60
        )
    finally:
        os.dup2(saved, 0)
        os.close(saved)
    assert result["reasons"] == ["Missing or invalid validation response"]
    seen = json.loads((tmp_path / "attempt/out/seen.json").read_bytes())
    for added in ("LC_CTYPE", "__CF_USER_TEXT_ENCODING"):  # by Python or macOS at the start of a process
        seen["env"].pop(added, None)
    assert seen == {
        "env": {"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"},
        "stdin": "",
        "leader": True,
    }
    assert capfd.readouterr().err == ""


# [utest->earnest-req-48]
@pytest.mark.parametrize(
    ("before", "after", "data", "result"),
    [
        (0.5, 0.5, b"reply", (0, b"reply")),
        (0.5, 0.5, b"", (0, b"")),
        (0, 0, b"reply", (None, b"")),
        (0.5, 0, b"reply", (None, b"")),
    ],
    ids=["in-time", "silent", "expired-before", "expired-after"],
)
def test_a_reply_is_bound_to_the_plan_only_before_its_deadline(tmp_path, monkeypatch, *, before, after, data, result):
    # No process stands behind this one. A mock's own pid counts as 1, and a stop would signal the group of init.
    process = MagicMock(returncode=0, pid=None)
    monkeypatch.setattr(supervisor, "_stop", Mock(side_effect=AssertionError("must not signal a process")))
    process.communicate.return_value = (data, None)
    process.__exit__.return_value = None
    launch = Mock(return_value=process)
    monkeypatch.setattr(supervisor.subprocess, "Popen", launch)
    plan = Mock(folder=tmp_path)
    plan.remaining.side_effect = [before, before, after]
    assert supervisor._run(("generate",), plan) == result
    assert launch.called == (before > 0)
    if before > 0:
        process.communicate.assert_called_once_with(timeout=before)


# [utest->earnest-req-48]
def test_a_well_formed_build_for_another_toolchain_cannot_verify_this_attempt(tmp_path, monkeypatch):
    result = _supervised(tmp_path, monkeypatch, other_compiler=True)
    assert result["proof"]["status"] != "checked"
    assert result["behavior"]["status"] == "incomplete"
    assert result["status"] == "Incomplete"
    assert result["reasons"] == ["Checked proof toolchain differs from the planned Lean executable"]


def _failed_test(behavior):
    behavior["tests"][1]["call"] = "failed"


# The receipt keeps the proof of the checked build, but verifies the attempt only with results of that very build.
# [utest->earnest-req-48]
# [utest->earnest-req-50]
@pytest.mark.parametrize(
    ("edit", "status", "behavior_status", "reasons"),
    [
        pytest.param(lambda _: None, "Verified", "passed", [], id="current"),
        pytest.param(
            lambda behavior: behavior["calls"][1].update(build=digest(b"another build")),
            "Incomplete",
            "incomplete",
            _incomplete("calls", "capacity-scn-1"),
            id="other-build",
        ),
        pytest.param(
            lambda behavior: (_failed_test(behavior), behavior["calls"].pop(3)),
            "Failed",
            "failed",
            [
                "capacity-scn-1: counter tests failed",
                "Unexpected number of counter calls",
                *_incomplete("calls", "capacity-scn-3"),
            ],
            id="failed-and-missing",
        ),
        pytest.param(
            lambda behavior: behavior.update(note="unplanned"),
            "Incomplete",
            "incomplete",
            ["Unexpected behavior metadata"],
            id="unknown-field",
        ),
        pytest.param(
            lambda behavior: (_failed_test(behavior), behavior.update(exit=2)),
            "Incomplete",
            "incomplete",
            [
                "capacity-scn-1: counter tests failed",
                "No successful pytest exit",
                "pytest interrupted after proof checking",
            ],
            id="interrupted",
        ),
        pytest.param(
            lambda behavior: behavior.update(exit=2.0),
            "Incomplete",
            "incomplete",
            ["No successful pytest exit"],
            id="malformed-exit",
        ),
    ],
)
def test_a_checked_proof_is_verified_only_by_complete_results_of_its_own_build(
    tmp_path, monkeypatch, *, edit, status, behavior_status, reasons
):
    result = _supervised(tmp_path, monkeypatch, edit=edit)
    assert (result["status"], result["proof"]["status"]) == (status, "checked")
    assert (result["behavior"]["status"], result["reasons"]) == (behavior_status, reasons)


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
