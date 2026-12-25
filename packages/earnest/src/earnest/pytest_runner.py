"""Run pytest once under `pytest_observer` and read the phases and the matching coverage.py contexts from a single run."""

from __future__ import annotations

import json
import os
import posixpath
import shlex
import shutil
import sys
import time
from collections import Counter
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import pytest
from _pytest.junitxml import bin_xml_escape, mangle_test_address

from earnest import evidence
from earnest.collection import Collected


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


_OBSERVER = Path(__file__).with_name("pytest_observer.py")
# `coverage json`, without the sections of the functions and classes, which Earnest does not read. coverage.py repeats all
# the contexts of a file in each of them, so the report of a large suite would not fit in memory.
_REPORT = """\
import sys
from coverage.cmdline import main
from coverage.python import PythonFileReporter
PythonFileReporter.code_region_kinds = lambda _: []
sys.exit(main(sys.argv[1:]))
"""


@dataclass(frozen=True)
class FileCoverage:
    """All statement starts, the executed subset and the contexts on each physical line."""

    statements: tuple[int, ...]
    executed: frozenset[int]
    contexts: dict[str, list[str]]


@dataclass(frozen=True)
class BddExecution:
    """One rendered case, its expected steps and the Python files involved in its execution."""

    node: str
    path: str
    line: int
    tags: tuple[str, ...]
    title: str
    steps: tuple[str, ...]
    paths: tuple[str, ...]
    complete: bool


@dataclass(frozen=True)
class RunnerResult:
    """Observations from the original run, including JUnit failures and test file paths."""

    phases: tuple[evidence.Phase, ...]
    files: dict[str, FileCoverage]
    failing: tuple[str, ...]
    tests: set[str]
    bdd: tuple[BddExecution, ...] = ()
    collected: tuple[Collected, ...] = ()


def _at(folder: str, name: str) -> str:
    """Name a file or a case of the test folder from the project root, as the rest of Earnest does."""
    if folder == ".":
        return name
    path, separator, case = name.partition("::")
    return posixpath.normpath(f"{folder}/{path}") + separator + case


def _read(path: Path, what: str, decode: Callable[[Any], Any]) -> tuple[Any, ...]:
    """Decode each row of one report of the observer. An absent report, or a row cut short, stops the check."""
    try:
        with path.open(encoding="utf-8") as stream:
            return tuple(decode(json.loads(line)) for line in stream)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        msg = f"coverage: cannot read {what}: {error}"
        raise evidence.EvidenceError(msg) from error


def _execution(row: dict[str, Any], folder: str) -> BddExecution:
    """Require the scenario, its binding and its steps to be files of the project."""
    node = _at(folder, row["node"])
    if None in (row["path"], row["source"], row["callbacks"]) or not all(row["helpers"]):
        msg = f"missing or external source of {node}"
        raise ValueError(msg)
    if not node.startswith(row["source"] + "::"):
        msg = f"{node} is not bound in {row['source']}"
        raise ValueError(msg)
    expected, passed = row["expected"], row["passed"]
    return BddExecution(
        node,
        row["path"],
        row["line"],
        tuple(row["tags"]),
        row["title"],
        tuple(name for _, name in expected),
        tuple(sorted({row["source"], *row["callbacks"], *(path for paths in row["helpers"] for path in paths)})),
        # Each step was attempted and then passed, all in the order of the scenario.
        bool(expected) and passed == expected and len(row["helpers"]) == len(expected),
    )


def read_bdd(path: Path, folder: str = ".") -> tuple[BddExecution, ...]:
    """Require one execution per full node ID."""
    executions = _read(path, "pytest-bdd executions", partial(_execution, folder=folder))
    if len({each.node for each in executions}) < len(executions):
        msg = "coverage: cannot read pytest-bdd executions: repeated execution of one case"
        raise evidence.EvidenceError(msg)
    return executions


def _phase(row: list[Any]) -> evidence.Phase:
    phase = evidence.Phase(*row)
    if phase.when not in ("setup", "call", "teardown") or phase.outcome not in ("passed", "failed", "skipped"):
        msg = "invalid pytest phase"
        raise ValueError(msg)
    return phase


def read_outcomes(path: Path) -> tuple[evidence.Phase, ...]:
    """Read complete pytest phase records without combining cases."""
    return _read(path, "pytest outcomes", _phase)


def _collected(row: dict[str, Any], folder: str) -> Collected:
    return Collected(_at(folder, row["node"]), tuple(row["names"]), tuple(map(tuple, row["places"])), row["inherited"])


def read_collected(path: Path, folder: str = ".") -> tuple[Collected, ...]:
    """Read every case that pytest collected. A place already starts at the root of the copy."""
    return _read(path, "which tests pytest collected", partial(_collected, folder=folder))


def _require_collected(collected: tuple[Collected, ...], phases: tuple[evidence.Phase, ...]) -> None:
    """Refuse a run whose collection report lacks a case that ran, since it could lack one that did not run too."""
    if missing := {phase.node for phase in phases} - {case.node for case in collected}:
        msg = f"coverage: pytest ran {min(missing)}, but did not report that it collected this case"
        raise evidence.EvidenceError(msg)


def _line_numbers(value: object) -> set[int]:
    if not isinstance(value, list) or not all(type(number) is int and number > 0 for number in value):
        msg = "invalid statement line numbers"
        raise ValueError(msg)
    return set(value)


def _context(name: str, binding: str, folder: str) -> str:
    """Strip only the static prefix. A pytest node ID can itself contain a pipe."""
    if name == binding:
        return ""  # Static context alone may identify an import, never a case.
    attempt, _, label = name.partition("|")
    node, _, phase = label.rpartition("|")
    if attempt != binding or not node or phase not in ("setup", "run", "teardown"):
        msg = "invalid test context or mismatched attempt"
        raise ValueError(msg)
    return _at(folder, label)


def _contexts(value: object, binding: str, folder: str) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        msg = "missing per-line test contexts"
        raise TypeError(msg)
    contexts: dict[str, list[str]] = {}
    for number, names in value.items():
        if not number.isdecimal() or not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            msg = "invalid per-line test contexts"
            raise ValueError(msg)
        contexts[number] = [_context(name, binding, folder) for name in names]
    return contexts


def read_contexts(path: Path, binding: str, folder: str = ".") -> dict[str, FileCoverage]:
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
                tuple(sorted(executed | missing)), frozenset(executed), _contexts(data["contexts"], binding, folder)
            )
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
        msg = f"coverage: cannot read coverage report: {error}"
        raise evidence.EvidenceError(msg) from error
    return files


def _expected_cases(phases: tuple[evidence.Phase, ...]) -> Iterator[tuple[str, str, str, tuple[str, ...]]]:
    """Mirror pytest's xunit1 names and outcomes without dropping class or parameter identities."""
    results: dict[str, tuple[str, list[str]]] = {}
    for phase in phases:
        source = phase.location or phase.node.partition("::")[0]
        location, tags = results.setdefault(phase.node, (source, []))
        if location != source:
            msg = "coverage: inconsistent pytest source locations for the same case"
            raise evidence.EvidenceError(msg)
        if phase.outcome == "failed":
            tags.append("failure" if phase.when == "call" else "error")
        elif phase.outcome == "skipped":
            tags.append("skipped")
    for node, (location, tags) in results.items():
        *owners, name = mangle_test_address(node)
        identity = location, ".".join(owners), bin_xml_escape(name)
        if tags == ["failure", "error"]:  # pytest splits a failed call and failed teardown across two cases.
            yield (*identity, ("failure",))
            yield (*identity, ("error",))
        else:
            yield (*identity, tuple(tags))


def _collected_files(junit: Path, phases: tuple[evidence.Phase, ...] | None = None) -> set[str]:
    """Accept test paths only from a complete report consistent with this attempt."""
    suite = evidence.junit_suite(junit)
    cases = suite.findall("testcase")
    files = {case.get("file", "") for case in cases}
    totals = {
        # A skipped teardown adds one event to the suite count, but no second testcase.
        "tests": len(cases) + sum(p.when == "teardown" and p.outcome == "skipped" for p in phases or ()),
        "failures": len(suite.findall("testcase/failure")),
        "errors": len(suite.findall("testcase/error")),
        "skipped": len(suite.findall("testcase/skipped")),
    }
    if not files or "" in files or any(suite.get(key) != str(count) for key, count in totals.items()):
        msg = "coverage: cannot read collected test paths: incomplete or inconsistent JUnit summary"
        raise evidence.EvidenceError(msg)
    reported = Counter(
        (
            case.get("file"),
            case.get("classname"),
            case.get("name"),
            tuple(child.tag for child in case if child.tag not in {"properties", "system-out", "system-err"}),
        )
        for case in cases
    )
    if phases is not None and reported != Counter(_expected_cases(phases)):
        msg = "coverage: JUnit test cases do not match the current pytest outcomes"
        raise evidence.EvidenceError(msg)
    # A generated scenario's source can be the framework wrapper, not the project's step file.
    return files | {phase.node.partition("::")[0] for phase in phases or ()}


def _hook(row: list[str]) -> tuple[str, str]:
    file, hook = row
    return file, hook


def _refuse_hooks(path: Path) -> None:
    """Stop on a hook of the project that runs outside collection.

    Its lines would count as hits of the current test, and its failure would count as detecting a mutation.
    """
    rows = _read(path, "the project's pytest hooks", _hook)
    if rows:
        found = ", ".join(f"{hook} in {file}" for file, hook in sorted(set(rows)))
        msg = (
            f"coverage: the project defines pytest hooks that can earn credit for a test that checks nothing: {found}."
            " Move their work into fixtures or the tests, or use an installed plugin."
            " A project may define only the hooks of session start and collection"
        )
        raise evidence.EvidenceError(msg)


def _install_observer(directory: Path) -> str:
    """Copy the plugin to directory under a name that no project file has, and return that name."""
    name = f"earnest_observer_{uuid4().hex}"
    shutil.copyfile(_OBSERVER, directory / f"{name}.py")
    return name


class _Limits:
    """The two limits of the original run, which makes progress while the observer's outcomes grow."""

    def __init__(self, outcomes: Path) -> None:
        """Start both clocks."""
        self._outcomes = outcomes
        self._started = self._grown = time.monotonic()
        self._size = 0
        self.passed = ""  # the limit that the run went over

    def over(self) -> bool:
        """Look at the outcomes and say whether the run is over a limit."""
        now = time.monotonic()
        size = self._outcomes.stat().st_size if self._outcomes.exists() else 0
        if size != self._size:
            self._size, self._grown = size, now
        if now - self._grown > evidence.RUN_TIMEOUT:
            self.passed = f"it finished no test phase for {evidence.RUN_TIMEOUT} s"
        elif now - self._started > evidence.ORIGINAL_TIMEOUT:
            self.passed = f"it took more than {evidence.ORIGINAL_TIMEOUT} s in total"
        return bool(self.passed)


def run(copy: Path, options: list[str], binding: str, folder: str = ".", project: Path | None = None) -> RunnerResult:
    """Measure pytest once in the copy's test folder and read its private attempt reports.

    pytest names files and cases from that folder. The result names them from the root of the copy.
    project is the original of copy, against which `PYTHONPATH` entries resolve.
    """
    copy = copy.resolve()
    with evidence.PrivateFolder(evidence.ORIGINAL_PREFIX) as temporary:
        directory = Path(temporary)
        junit = directory / "junit.xml"
        outcomes = directory / "outcomes.jsonl"
        bdd = directory / "bdd.jsonl"
        bdd.touch()  # A project without pytest-bdd has no callbacks.
        hooks = directory / "hooks.jsonl"
        hooks.touch()
        report = directory / "coverage.json"
        config = directory / "coverage.ini"
        # Nothing is excluded here, so all code that the tests run is mutated. coverage's default patterns also match
        # in comments, so none of them is safe. `(?!)` matches no line.
        config.write_text(f"[run]\ncontext = {binding}\n[report]\nexclude_lines = (?!)\n", encoding="utf-8")
        plugin = _install_observer(directory)
        env = evidence._environment()
        env |= {
            # Only the plugin's folder is added, so the project's own path still finds the code under test.
            "PYTHONPATH": os.pathsep.join((temporary, *evidence.python_path(project or copy, copy))),
            "COVERAGE_FILE": str(directory / "coverage.db"),
            "PYTEST_DEBUG_TEMPROOT": temporary,  # not the folder that every pytest run of the user cleans up
            "PYTEST_EARNEST_FOLDER": temporary,
            "PYTEST_EARNEST_ROOT": str(copy),
        }
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_cov",
            "-p",
            plugin,
            f"--cov={copy}",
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
            "--rootdir=.",
            "--junit-prefix=",  # Keep private class names independent of project report prefixes.
            "-q",
        ]
        limits = _Limits(outcomes)
        done = evidence._process(command, copy / folder, env, limits.over)
        if done is None:
            msg = f"coverage: pytest timed out: {limits.passed}"
            raise evidence.EvidenceError(msg)
        _refuse_hooks(hooks)  # before the exit code, which such a hook can change
        if done.returncode == pytest.ExitCode.NO_TESTS_COLLECTED:
            return RunnerResult((), {}, (), set())
        if done.returncode not in (0, 1):
            msg = f"coverage: pytest exited {done.returncode}: {(done.stdout + done.stderr).decode(errors='replace')[-1000:]}"
            raise evidence.EvidenceError(msg)
        phases = read_outcomes(outcomes)
        tests = {_at(folder, path) for path in _collected_files(junit, phases)}
        phases = tuple(
            replace(phase, node=_at(folder, phase.node), location=phase.location and _at(folder, phase.location))
            for phase in phases
        )
        cases = read_collected(directory / "collected.jsonl", folder)
        _require_collected(cases, phases)
        failing = tuple(sorted({evidence.test_name(phase.node) for phase in phases if phase.outcome == "failed"}))
        if bool(failing) != (done.returncode == pytest.ExitCode.TESTS_FAILED):
            msg = f"coverage: pytest exited {done.returncode} inconsistently with the reported failures"
            raise evidence.EvidenceError(msg)
        command = [sys.executable, "-c", _REPORT, "json", "--show-contexts", f"--rcfile={config}", "-o", str(report)]
        if (reported := evidence._process(command, copy, env)) is None or reported.returncode != 0:
            msg = "coverage: could not read test contexts for the coverage report"
            raise evidence.EvidenceError(msg)
        executions = read_bdd(bdd, folder)
        tests.update(path for execution in executions for path in execution.paths)
        files = read_contexts(report, binding, folder)
        return RunnerResult(phases, files, failing, tests, executions, cases)
