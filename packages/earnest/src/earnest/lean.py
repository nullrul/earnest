"""Check the capacity contract against independent cases and bind the observations to a reviewed version."""

import json
import re
import shutil
import subprocess
from dataclasses import dataclass

from earnest.index import digest


_VERSION = "4.19.0"
_COMMIT = "6caaee842e94"
_BUILD = re.compile(rf"Lean \(version {re.escape(_VERSION)}, [\w.-]+, commit {_COMMIT}, Release\)\n?", re.ASCII)
_TRANSLATIONS = ("weak", "overstrict", "candidate")


class ValidationError(ValueError):
    """Lean, the independent cases or the review failed to establish a valid contract."""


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
        raise ValidationError(message) from error
    except (OSError, UnicodeError) as error:
        message = f"Lean {args[1]} failed: {error}"
        raise ValidationError(message) from error
    if done.returncode or done.stderr:
        reason = f"exited with status {done.returncode}" if done.returncode else "wrote diagnostics to stderr"
        message = f"Lean {args[1]} {reason}"
        raise ValidationError(message)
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
        raise ValidationError(message)
    return [row.copy() for row in value]


def run_lean(program: str, count: int) -> list[list[bool]]:
    """Run one trusted, generated challenge on the pinned build. Never supply a stored contract as the program."""
    executable = shutil.which("lean")
    if executable is None:
        message = f"Lean {_VERSION} was not found on PATH"
        raise ValidationError(message)
    if not _BUILD.fullmatch(_invoke([executable, "--version"])):
        message = f"Expected Lean {_VERSION} release build at commit {_COMMIT}"
        raise ValidationError(message)
    output = _invoke([executable, "--stdin", "-j1", "-DwarningAsError=true"], program)
    try:
        decisions = json.loads(output)
    except (ValueError, RecursionError) as error:
        message = "Lean returned unreadable decisions"
        raise ValidationError(message) from error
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
    rows = dict(zip(_TRANSLATIONS, _matrix(decisions, len(expected)), strict=True))
    rejected = {
        name: [case for (case, permitted), actual in zip(expected.items(), row, strict=True) if actual is not permitted]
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


def _encode(data: dict[str, object]) -> bytes:
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def fingerprint(evidence: dict[str, object]) -> str:
    """Identify the exact evidence presented for review."""
    return digest(_encode(evidence))


def record(evidence: dict[str, object], reviewed: str) -> bytes:
    """Bind the matching review to the validated evidence without including it in its own fingerprint."""
    if reviewed != fingerprint(evidence):
        message = "The review fingerprint does not match the current contract validation"
        raise ValidationError(message)
    return _encode({"evidence": evidence, "reviewed": reviewed})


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
