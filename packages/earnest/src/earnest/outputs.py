"""Verify declared artifacts independently of the worker that produced them."""

import hashlib
import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any
from unicodedata import normalize


_Launch = Callable[[tuple[str, ...]], tuple[int | None, bytes]]


@dataclass(frozen=True)
class Output:
    """One required file relative to the worker's output directory and its trusted validator command."""

    path: str
    validator: tuple[str, ...]


def _portable_key(name: str) -> Path:
    path = Path(name)
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or "\\" in name
        or PureWindowsPath(name).drive
        or not name.isprintable()
    ):
        message = "Expected a canonical relative output path"
        raise ValueError(message)
    # Use canonical caseless matching for comparisons only. Validators receive the original spelling.
    return Path(normalize("NFD", normalize("NFD", name).casefold()))


def runnable(argv: object) -> bool:
    """Return whether argv is a tuple of arguments that starts with an absolute executable."""
    return (
        isinstance(argv, tuple)
        and bool(argv)
        and all(isinstance(arg, str) and "\0" not in arg for arg in argv)
        and Path(argv[0]).is_absolute()
    )


def validate_outputs(expected: tuple[Output, ...]) -> None:
    """Require distinct file paths and absolute validator executables before worker launch."""
    if not isinstance(expected, tuple) or not expected:
        message = "Declare at least one output"
        raise ValueError(message)
    paths = set()
    for item in expected:
        if not isinstance(item, Output) or not isinstance(item.path, str) or not item.path.strip():
            message = "Invalid output declaration"
            raise ValueError(message)
        paths.add(_portable_key(item.path))
        if not runnable(item.validator):
            message = "Expected output validator arguments with an absolute executable"
            raise ValueError(message)
    if len(paths) != len(expected) or any(parent in paths for path in paths for parent in path.parents):
        message = "Duplicate or overlapping output paths"
        raise ValueError(message)


def _identity(info: os.stat_result) -> tuple[int, ...] | None:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def current(path: Path) -> tuple[int, ...] | None:
    """Return what tells this very file from an edited or replaced one, or None without a regular file of its own."""
    try:
        if any(parent.is_symlink() for parent in reversed(path.parents)):
            return None
        return _identity(path.lstat())
    except (OSError, ValueError):
        return None


def fingerprint(path: Path) -> str | None:
    """Return the content digest of a stable regular file with one link, refusing redirects."""
    before = current(path)
    if before is None:
        return None
    try:
        # A concurrent replacement by a pipe must never block the deadline.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if _identity(os.fstat(stream.fileno())) != before:
                return None
            version = hashlib.file_digest(stream, hashlib.sha256).hexdigest()
    except OSError:
        return None
    return "sha256:" + version if current(path) == before else None


def _decision(argv: tuple[str, ...], launch: _Launch) -> str:
    try:
        code, reply = launch(argv)
    except OSError:
        return "unavailable"
    match = re.fullmatch(rb"(accepted|rejected)(?:\r?\n)?", reply)
    return match.group(1).decode() if code == 0 and match else "unavailable"


def verify(folder: Path, expected: tuple[Output, ...], launch: _Launch) -> dict[str, dict[str, str | None]]:
    """Check every available artifact once and keep each verdict bound to its own bytes."""
    validate_outputs(expected)
    folder = folder.absolute()
    # A validator cannot supply a missing sibling or replace another validator's input.
    originals = {item.path: current(folder / item.path) for item in expected}
    results: dict[str, dict[str, str | None]] = {}
    for item in expected:
        path = folder / item.path
        before = originals[item.path]
        version = fingerprint(path) if before is not None else None
        status = "missing" if before is None else "unavailable"
        if version is not None and current(path) == before:
            status = _decision((*item.validator, str(path)), launch)
        results[item.path] = {"status": status, "version": version}
    for name, before in originals.items():
        if before is not None and current(folder / name) != before:
            results[name]["status"] = "unavailable"
    return results


COUNTER_INPUTS = frozenset(
    {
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
    }
)
PROOF_FIELDS = frozenset({"source", "theorem", "proofModule", "counterModule", "driver", "toolchain", "build"})


def stale_fields(
    prior: dict[str, str | None], current: dict[str, str | None], *, required: frozenset[str]
) -> list[str]:
    """Name each version that changed or is absent, including a required one absent from both."""
    keys = prior.keys() | current.keys() | required
    return sorted(key for key in keys if prior.get(key) is None or prior[key] != current.get(key))


_CASE_IDS = {"capacity-req-1", "capacity-scn-1", "capacity-scn-2", "capacity-scn-3", "capacity-scn-4"}
_IDENTITY = {"node", "id", "binding", "build"}
_PHASES = {"setup", "call", "teardown"}


def _optional_skip(row: object, plan: dict[str, Any], build: str) -> bool:
    return (
        isinstance(row, dict)
        and row.keys() == _IDENTITY | _PHASES
        and row["binding"] == plan["binding"]
        and row["build"] == build
        and row["id"] == ""
        and isinstance(row["node"], str)
        and re.fullmatch(r".+::.+", row["node"]) is not None
        and all(row["node"] != case["node"] for case in plan["cases"])
        and (row["setup"], row["call"], row["teardown"])
        in (("skipped", "missing", "passed"), ("passed", "skipped", "passed"), ("passed", "passed", "skipped"))
    )


def _counter_result(case: dict[str, Any], row: dict[str, Any], kind: str) -> bool | None:
    """Return whether the case passed, or None if the row is not a complete result."""
    if kind == "tests":
        if row.keys() != _IDENTITY | _PHASES:
            return None
        phases = [row[key] for key in _PHASES]
        if any(phase not in ("passed", "failed", "skipped", "missing") for phase in phases):
            return None
        if "failed" in phases:
            return False
        return True if all(phase == "passed" for phase in phases) else None
    if (
        row.keys() != _IDENTITY | {"args", "exit", "output"}
        or row["args"] != case["args"]
        or not all(type(arg) is int for arg in row["args"])
        or type(row["exit"]) is not int
        or not isinstance(row["output"], str)
    ):
        return None
    return bool(row["exit"] == 0 and row["output"] == f"{case['expected']}\n")


def assess_counter(
    plan: dict[str, Any], proof: dict[str, Any], behavior: dict[str, Any]
) -> tuple[list[str], list[str]]:
    """Compare actual test phases and driver calls separately against the five predeclared cases."""
    cases = plan.get("cases", [])
    if (
        proof.get("status") != "checked"
        or not proof.get("build")
        or not plan.get("binding")
        or len(cases) != len(_CASE_IDS)
        or {case["id"] for case in cases} != _CASE_IDS
        or len({case["node"] for case in cases}) != len(cases)
    ):
        return [], ["Missing counter plan or checked build"]
    failures: list[str] = []
    gaps: list[str] = []
    if type(behavior.get("exit")) is not int or behavior["exit"] != 0:
        gaps.append("No successful pytest exit")
    for kind in ("tests", "calls"):
        rows = behavior.get(kind)
        if not isinstance(rows, list):
            rows = []
        if kind == "tests":
            rows = [row for row in rows if not _optional_skip(row, plan, proof["build"])]
        if len(rows) != len(cases):
            gaps.append(f"Unexpected number of counter {kind}")
        for case in cases:
            current = [
                _counter_result(case, row, kind)
                for row in rows
                if isinstance(row, dict)
                and row.get("binding") == plan["binding"]
                and row.get("build") == proof["build"]
                and row.get("id") == case["id"]
                and row.get("node") == case["node"]
            ]
            if current not in ([True], [False]):
                gaps.append(f"{case['id']}: expected one complete current result for {kind}")
            if False in current:
                failures.append(f"{case['id']}: counter {kind} failed")
    return failures, gaps
