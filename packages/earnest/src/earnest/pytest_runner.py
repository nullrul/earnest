"""Observe pytest phases and read the matching coverage.py contexts from a single run."""

from __future__ import annotations

import json
import os
import shlex
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import pytest

from earnest import evidence


@dataclass(frozen=True)
class FileCoverage:
    """All statement starts, the executed subset and the contexts on each physical line."""

    statements: tuple[int, ...]
    executed: frozenset[int]
    contexts: dict[str, list[str]]


@dataclass(frozen=True)
class RunnerResult:
    """Observations from the original run, including JUnit failures and test file paths."""

    phases: tuple[evidence.Phase, ...]
    files: dict[str, FileCoverage]
    failing: tuple[str, ...]
    tests: set[str]


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record each phase in the pytest process, including skips and failed teardowns."""
    record = {
        "binding": os.environ["PYTEST_EARNEST_BINDING"],
        "node": report.nodeid,
        "when": report.when,
        "outcome": report.outcome,
    }
    with Path(os.environ["PYTEST_EARNEST_OUTCOMES"]).open("a", encoding="utf-8") as output:
        output.write(json.dumps(record) + "\n")


def _phase(line: str, binding: str) -> evidence.Phase:
    row = json.loads(line)
    if row["binding"] != binding:
        msg = "phase belongs to another attempt"
        raise ValueError(msg)
    node, when, outcome = row["node"], row["when"], row["outcome"]
    if (
        not isinstance(node, str)
        or not node
        or when not in ("setup", "call", "teardown")
        or outcome not in ("passed", "failed", "skipped")
    ):
        msg = "invalid pytest phase"
        raise ValueError(msg)
    return evidence.Phase(node, when, outcome)


def read_outcomes(path: Path, binding: str) -> tuple[evidence.Phase, ...]:
    """Read complete pytest phase records for this attempt without combining cases."""
    try:
        with path.open(encoding="utf-8") as stream:
            return tuple(_phase(line, binding) for line in stream)
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = f"coverage: cannot read pytest outcomes: {error}"
        raise evidence.EvidenceError(msg) from error


def _line_numbers(value: object) -> set[int]:
    if not isinstance(value, list) or not all(type(number) is int and number > 0 for number in value):
        msg = "invalid statement line numbers"
        raise ValueError(msg)
    return set(value)


def _context(name: str, binding: str) -> str:
    """Strip only the static prefix. A pytest node ID can itself contain a pipe."""
    if name == binding:
        return ""  # Static context alone may identify an import, never a case.
    attempt, _, label = name.partition("|")
    node, _, phase = label.rpartition("|")
    if attempt != binding or not node or phase not in ("setup", "run", "teardown"):
        msg = "invalid test context or mismatched attempt"
        raise ValueError(msg)
    return label


def _contexts(value: object, binding: str) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        msg = "missing per-line test contexts"
        raise TypeError(msg)
    contexts: dict[str, list[str]] = {}
    for number, names in value.items():
        if not number.isdecimal() or not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            msg = "invalid per-line test contexts"
            raise ValueError(msg)
        contexts[number] = [_context(name, binding) for name in names]
    return contexts


def read_contexts(path: Path, binding: str) -> dict[str, FileCoverage]:
    """Verify every context, including those in test files, before attributing production hits."""
    files: dict[str, FileCoverage] = {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))["files"]
        for name, data in raw.items():
            executed = _line_numbers(data["executed_lines"])
            missing = _line_numbers(data["missing_lines"])
            if executed & missing:
                msg = f"coverage: inconsistent coverage report for {name}: same line executed and missing"
                raise evidence.EvidenceError(msg)
            files[name] = FileCoverage(
                tuple(sorted(executed | missing)), frozenset(executed), _contexts(data["contexts"], binding)
            )
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
        msg = f"coverage: cannot read coverage report: {error}"
        raise evidence.EvidenceError(msg) from error
    return files


def _collected_files(junit: Path) -> set[str]:
    try:
        suite = ET.parse(junit).getroot()  # noqa: S314 - pytest's temporary report
    except (OSError, ET.ParseError, ValueError) as error:
        msg = f"coverage: cannot read collected test paths: {error}"
        raise evidence.EvidenceError(msg) from error
    if suite.tag not in {"testsuite", "testsuites"}:
        msg = "coverage: cannot read collected test paths: expected a JUnit test suite"
        raise evidence.EvidenceError(msg)
    return {case.get("file", "") for case in suite.iter("testcase")}


def run(copy: Path, options: list[str], binding: str) -> RunnerResult:
    """Measure pytest once in the provided copy and read its private attempt reports."""
    with tempfile.TemporaryDirectory(prefix="earnest-pytest-") as temporary:
        directory = Path(temporary)
        junit = directory / "junit.xml"
        outcomes = directory / "outcomes.jsonl"
        report = directory / "coverage.json"
        config = directory / "coverage.ini"
        config.write_text(f"[run]\ncontext = {binding}\n", encoding="utf-8")
        env = evidence._environment() | {
            "COVERAGE_FILE": str(directory / "coverage.db"),
            "PYTEST_EARNEST_BINDING": binding,
            "PYTEST_EARNEST_OUTCOMES": str(outcomes),
        }
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_cov",
            "-p",
            "earnest.pytest_runner",
            "--cov=.",
            "--cov-context=test",
            "--cov-report=",
            f"--cov-config={config}",
            f"--junitxml={junit}",
            "-o",
            "junit_family=xunit1",
            "-p",
            "no:cacheprovider",
            "-o",
            f"addopts={shlex.join(options)}",
            "-q",
        ]
        done = evidence._process(command, copy, env)
        if done is None:
            msg = f"coverage: pytest timed out after {evidence.RUN_TIMEOUT} s"
            raise evidence.EvidenceError(msg)
        if done.returncode == pytest.ExitCode.NO_TESTS_COLLECTED:
            return RunnerResult((), {}, (), set())
        if done.returncode not in (0, 1):
            msg = f"coverage: pytest exited {done.returncode}: {(done.stdout + done.stderr).decode(errors='replace')[-1000:]}"
            raise evidence.EvidenceError(msg)
        failing = tuple(evidence.failures(junit))
        phases = read_outcomes(outcomes, binding)
        command = [sys.executable, "-m", "coverage", "json", "--show-contexts", f"--rcfile={config}", "-o", str(report)]
        if evidence._run(command, copy, env) != 0:
            msg = "coverage: could not read test contexts for the coverage report"
            raise evidence.EvidenceError(msg)
        return RunnerResult(phases, read_contexts(report, binding), failing, _collected_files(junit))
