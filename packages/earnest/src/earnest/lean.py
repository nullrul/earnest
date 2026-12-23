"""Validate the capacity contract, check its theorem and execute the checked counter."""

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from earnest import outputs
from earnest.index import digest, encode


_VERSION = "4.19.0"
_COMMIT = "6caaee842e94"
_BUILD = re.compile(rf"Lean \(version {re.escape(_VERSION)}, [\w.-]+, commit {_COMMIT}, Release\)\n?", re.ASCII)
_FLAGS = ("-j1", "-DwarningAsError=true")
_TRANSLATIONS = ("weak", "overstrict", "candidate")


class ValidationError(ValueError):
    """Lean, the independent cases or the review failed to establish a valid contract."""


class CheckerUnavailableError(ValidationError):
    """The selected compiler could not supply a current, complete observation."""


class ProofRejectedError(ValidationError):
    """Lean rejected the theorem or reported a dependency on an unapproved assumption."""


@dataclass(frozen=True)
class Inputs:
    """The exact sources of a challenge and the OpenSpec IDs they describe."""

    spec: bytes
    cases: bytes
    contract: bytes
    requirement: str
    scenarios: tuple[str, ...]


def _invoke(args: list[str], program: str = "") -> str:
    try:
        done = subprocess.run(  # noqa: S603
            args, input=program, text=True, encoding="utf-8", capture_output=True, timeout=30, check=False
        )
    except subprocess.TimeoutExpired as error:
        message = f"Lean {args[1]} timed out"
        raise CheckerUnavailableError(message) from error
    except (OSError, UnicodeError) as error:
        message = f"Lean {args[1]} failed: {error}"
        raise CheckerUnavailableError(message) from error
    if done.returncode or done.stderr:
        reason = f"exited with status {done.returncode}" if done.returncode else "wrote diagnostics to stderr"
        message = f"Lean {args[1]} {reason}"
        raise CheckerUnavailableError(message)
    return done.stdout


def _matrix(value: object, count: int) -> list[list[bool]]:
    if (
        count <= 0
        or not isinstance(value, list)
        or len(value) != len(_TRANSLATIONS)
        or any(
            not isinstance(row, list) or len(row) != count or not all(isinstance(item, bool) for item in row)
            for row in value
        )
    ):
        message = f"Expected three rows of {count} boolean decisions from Lean"
        raise CheckerUnavailableError(message)
    return [row.copy() for row in value]


def _require_build(executable: Path) -> None:
    if not executable.is_absolute() or not _BUILD.fullmatch(_invoke([str(executable), "--version"])):
        message = f"Expected an absolute path to Lean {_VERSION} release build at commit {_COMMIT}"
        raise CheckerUnavailableError(message)


def run_lean(program: str, count: int, *, executable: Path | None = None) -> list[list[bool]]:
    """Run one trusted, generated challenge on the pinned build. Never supply a stored contract as the program."""
    if executable is None:
        selected = shutil.which("lean")
        if selected is None:
            message = f"Lean {_VERSION} was not found on PATH"
            raise CheckerUnavailableError(message)
        executable = Path(selected).absolute()
    _require_build(executable)
    output = _invoke([str(executable), "--stdin", *_FLAGS], program)
    try:
        decisions = json.loads(output)
    except (ValueError, RecursionError) as error:
        message = "Lean returned unreadable decisions"
        raise CheckerUnavailableError(message) from error
    return _matrix(decisions, count)


def _identity(inputs: Inputs) -> dict[str, object]:
    return {
        "version": 1,
        "lean": {"version": _VERSION, "commit": _COMMIT},
        "requirement": inputs.requirement,
        "scenarios": list(inputs.scenarios),
        "spec": digest(inputs.spec),
        "cases": digest(inputs.cases),
        "contract": digest(inputs.contract),
    }


def validate(inputs: Inputs, expected: dict[str, bool], decisions: list[list[bool]]) -> dict[str, object]:
    """Require both counterexamples and exact candidate agreement, preserving the independent case order."""
    matrix = _matrix(decisions, len(expected))
    # _matrix fixed both sizes, so rows and columns are read by position.
    rows = {name: matrix[number] for number, name in enumerate(_TRANSLATIONS)}
    rejected = {
        name: [case for number, (case, permitted) in enumerate(expected.items()) if row[number] is not permitted]
        for name, row in rows.items()
    }
    missing = []
    if expected.get("C02") is not False or "C02" not in rejected["weak"]:
        missing.append("Missing counterexample C02: the weak contract must admit the forbidden result")
    if expected.get("C04") is not True or "C04" not in rejected["overstrict"]:
        missing.append("Missing counterexample C04: the overstrict contract must exclude the permitted result")
    if missing or rejected["candidate"]:
        details = [f"{name} {', '.join(cases)}" for name, cases in rejected.items() if cases]
        message = ". ".join(["Contract disagreement", *missing, *details])
        raise ValidationError(message)
    return {
        **_identity(inputs),
        "case_ids": list(expected),
        "expected": list(expected.values()),
        **rows,
        "rejected": rejected,
    }


def fingerprint(evidence: dict[str, object]) -> str:
    """Identify the exact evidence presented for review."""
    return digest(encode(evidence))


def record(evidence: dict[str, object], reviewed: str) -> bytes:
    """Bind the matching review to the validated evidence without including it in its own fingerprint."""
    if reviewed != fingerprint(evidence):
        message = "The review fingerprint does not match the current contract validation"
        raise ValidationError(message)
    return encode({"evidence": evidence, "reviewed": reviewed})


def verify(inputs: Inputs, evidence: dict[str, object], pin: str, frozen_contract: bytes, frozen_record: bytes) -> None:
    """Check current inputs and fresh observations against the pinned review and both frozen files."""
    if any(evidence.get(key) != value for key, value in _identity(inputs).items()):
        message = "Stale validation evidence for the current inputs or Lean build"
        raise ValidationError(message)
    if not frozen_contract or frozen_contract != inputs.contract:
        message = "Frozen contract differs from the current translation"
        raise ValidationError(message)
    if frozen_record != record(evidence, pin):
        message = "Frozen validation record differs from the reviewed evidence"
        raise ValidationError(message)


def approved(frozen_record: Path, versions: dict[str, str | None]) -> str | None:
    """Return the reviewed fingerprint if the frozen record validates exactly these versions of the contract's inputs."""
    if versions["review"] is None:
        return None
    try:
        data = frozen_record.read_bytes()
        saved = json.loads(data)
        evidence: dict[str, object] = saved["evidence"]
        reviewed: str = saved["reviewed"]
        bound = {"spec": versions["spec"], "cases": versions["challenges"], "contract": versions["contract"]}
        if (
            digest(data) != versions["review"]
            or data != record(evidence, reviewed)
            or any(evidence[key] != version for key, version in bound.items())
        ):
            return None
    except (OSError, ValueError, RecursionError, TypeError, KeyError):
        return None
    return reviewed


COUNTER = b"def remaining (capacity occupied : Nat) : Nat := capacity - occupied\n"
_WITNESS = b"""import Proof

example (c n : Nat) : accepts c n (remaining c n) := remaining_correct c n
#print axioms remaining_correct
"""
_DRIVER = b"""import Counter

def main (args : List String) : IO UInt32 := do
  let [c, n] := args | return 2
  let some capacity := c.toNat? | return 2
  let some occupied := n.toNat? | return 2
  IO.println (remaining capacity occupied)
  return 0
"""


def _isolated(
    executable: Path, folder: Path, args: tuple[str, ...], program: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(  # noqa: S603
            [str(executable), *_FLAGS, *args],
            cwd=folder,
            env={"LANG": "C.UTF-8", "LEAN_PATH": "."},
            input=program,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f"Lean {args[0]} unavailable: {error}"
        raise CheckerUnavailableError(message) from error


# Restrict definitive failures to complete source diagnostics. Import and tool
# errors can carry the same file/line prefix without saying anything about the proof.
_SOURCE_ERROR = re.compile(
    rb"^(?:Counter\.lean|Proof\.lean|Witness\.lean|<stdin>):\d+:\d+: error: "
    rb"(?:(?:application )?type mismatch|unsolved goals|declaration uses 'sorry'|tactic '[^'\n]+' failed|"
    rb"unknown identifier|unknown constant|unexpected token|unexpected end of input)[^\n]*\n",
    re.MULTILINE,
)
# Both reviewed Nat subtraction lemmas depend on propositional extensionality in Lean 4.19.0.
_AXIOM_REPORTS = (
    b"'remaining_correct' does not depend on any axioms\n",
    b"'remaining_correct' depends on axioms: [propext]\n",
)


def _check_lean(executable: Path, folder: Path, module: str | None = None) -> None:
    if module:
        result = _isolated(executable, folder, ("-o", f"{module}.olean", f"{module}.lean"))
    else:
        result = _isolated(executable, folder, ("--stdin",), _WITNESS)
    if result.returncode in (0, 1) and any(_SOURCE_ERROR.search(stream) for stream in (result.stdout, result.stderr)):
        message = f"Lean rejected {module or 'the remaining_correct witness'}"
        raise ProofRejectedError(message)
    if result.returncode or result.stderr:
        message = f"Lean could not finish checking {module or 'the witness'}"
        raise CheckerUnavailableError(message)
    if result.stdout in ((b"",) if module else _AXIOM_REPORTS):
        return
    if not module and re.fullmatch(rb"'remaining_correct' depends on axioms: \[[^\[\]\n]+\]\n", result.stdout):
        message = "remaining_correct depends on an unapproved axiom"
        raise ProofRejectedError(message)
    message = f"Missing or unexpected output checking {module or 'the witness'}"
    raise CheckerUnavailableError(message)


def _version(path: Path) -> str:
    version = outputs.fingerprint(path)
    if version is None or version == digest(b""):
        message = f"Missing or unstable file: {path.name}"
        raise CheckerUnavailableError(message)
    return version


def _build(proof: dict[str, str]) -> str:
    return fingerprint({key: proof[key] for key in ("toolchain", "counterModule", "driver")})


def _require_current(executable: Path, folder: Path, proof: dict[str, str]) -> None:
    files = {
        "toolchain": executable,
        "counterModule": folder / "Counter.olean",
        "proofModule": folder / "Proof.olean",
        "source": folder / "Proof.lean",
        "driver": folder / "Main.lean",
    }
    if (
        not executable.is_absolute()
        or proof.get("status") != "checked"
        or _version(folder / "Counter.lean") != digest(COUNTER)
        or proof.get("driver") != digest(_DRIVER)
        or proof.get("theorem") != digest(_WITNESS)
        or any(proof.get(key) != _version(path) for key, path in files.items())
        or proof.get("build") != _build(proof)
    ):
        message = "The checked capacity build changed or is incomplete"
        raise CheckerUnavailableError(message)


def check_proof(executable: Path, folder: Path, implementation: bytes, candidate: bytes) -> dict[str, str]:
    """Compile only the trusted generator's reconstructed candidate in a fresh private folder."""
    if implementation != COUNTER:
        message = "Expected the reviewed remaining-capacity implementation"
        raise ProofRejectedError(message)
    toolchain = _version(executable)
    _require_build(executable)
    try:
        if folder.is_symlink() or any(folder.iterdir()):
            message = "A fresh empty Lean build directory is required"
            raise CheckerUnavailableError(message)
        for name, source in (("Counter", implementation), ("Proof", candidate), ("Main", _DRIVER)):
            with (folder / f"{name}.lean").open("xb") as target:
                target.write(source)
    except OSError as error:
        message = f"Cannot prepare the private Lean build: {error}"
        raise CheckerUnavailableError(message) from error
    _check_lean(executable, folder, "Counter")
    counter = _version(folder / "Counter.olean")
    _check_lean(executable, folder, "Proof")
    proof = {
        "status": "checked",
        "source": digest(candidate),
        "theorem": digest(_WITNESS),
        "proofModule": _version(folder / "Proof.olean"),
        "counterModule": counter,
        "driver": digest(_DRIVER),
        "toolchain": toolchain,
    }
    proof["build"] = _build(proof)
    _check_lean(executable, folder)
    _require_current(executable, folder, proof)
    return proof


def invoke_counter(
    executable: Path, folder: Path, proof: dict[str, str], capacity: int, occupied: int
) -> tuple[int, str]:
    """Run the same module as the theorem and preserve the actual process exit and stdout."""
    if any(type(value) is not int or value < 0 for value in (capacity, occupied)):
        message = "Expected two natural numbers for remaining capacity"
        raise ValidationError(message)
    _require_current(executable, folder, proof)
    result = _isolated(executable, folder, ("--run", "Main.lean", str(capacity), str(occupied)))
    _require_current(executable, folder, proof)
    if result.returncode > 0:
        return result.returncode, result.stdout.decode("utf-8", errors="backslashreplace")
    if result.returncode < 0 or result.stderr:
        message = "The counter driver was interrupted or wrote unexpected diagnostics"
        raise CheckerUnavailableError(message)
    try:
        return result.returncode, result.stdout.decode("utf-8")
    except UnicodeError as error:
        message = "The counter driver returned unreadable output"
        raise CheckerUnavailableError(message) from error
