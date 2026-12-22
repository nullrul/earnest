"""Observe pytest phases and read the matching coverage.py contexts from a single run."""

from __future__ import annotations

import inspect
import json
import os
import shlex
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from _pytest.junitxml import bin_xml_escape, mangle_test_address

from earnest import evidence


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import FunctionType

    from pytest_bdd.parser import Feature, Scenario, Step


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


def _relative(source: str | Path | None) -> str | None:
    """Record only files in this attempt's copy, even when a step changes directory."""
    if source is None:
        return None
    try:
        root = Path(os.environ.get("PYTEST_EARNEST_ROOT", ".")).resolve()
        file = (root / source).resolve(strict=True)
        return file.relative_to(root).as_posix() if file.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _wrapped_callback(function: FunctionType) -> object | None:
    """Prefer explicit metadata. A plain decorator must capture a single unambiguous callback."""
    if "__wrapped__" in function.__dict__:
        target: object = function.__dict__["__wrapped__"]
        if not callable(target):
            msg = "invalid wrapped callback"
            raise ValueError(msg)
        return target
    captured = {id(value): value for cell in function.__closure__ or () if callable(value := cell.cell_contents)}
    if len(captured) > 1:
        msg = "ambiguous wrapped callback"
        raise ValueError(msg)
    return next(iter(captured.values()), None)


def _callback_sources(function: object, *, scenario: bool = False) -> list[str] | None:
    """Keep the local callback and its wrappers, rejecting a cycle or an unknown source."""
    framework = sys.modules.get("pytest_bdd.scenario") if scenario else None
    seen: set[int] = set()
    paths: set[str] = set()
    while True:
        if inspect.ismethod(function):
            function = function.__func__
        if not inspect.isfunction(function) or id(function) in seen:
            return None
        seen.add(id(function))
        try:
            source = inspect.getsourcefile(function)
            wrapped = _wrapped_callback(function)
        except (OSError, TypeError, ValueError):
            return None
        if source and framework is not None and source == framework.__file__:
            # pytest-bdd's wrapper holds the callback. scenarios() supplies its own no-op callback.
            if wrapped is None and (len(seen) == 1 or function.__closure__):
                return None
        else:
            path = _relative(source)
            if path is None:
                return None
            paths.add(path)
        if wrapped is None:
            return sorted(paths)
        function = wrapped


def _bdd_event(
    event: str,
    request: pytest.FixtureRequest,
    feature: Feature,
    scenario: Scenario,
    step: tuple[Step, Callable[..., object]] | None = None,
) -> None:
    row: dict[str, object] = {
        "binding": os.environ["PYTEST_EARNEST_BINDING"],
        "event": event,
        "node": request.node.nodeid,
        "source": _relative(request.node.path),
        "callbacks": _callback_sources(getattr(request, "function", None), scenario=True),
        "path": _relative(feature.filename),
        "line": scenario.line_number,
        "title": scenario.name,
        "tags": sorted(scenario.tags),
    }
    if step is None:
        row["expected"] = [(s.line_number, s.name) for s in scenario.steps]
    else:
        item, function = step
        row["step"] = (item.line_number, item.name)
        row["helpers"] = _callback_sources(function)
    with Path(os.environ["PYTEST_EARNEST_BDD"]).open("a", encoding="utf-8") as output:
        output.write(json.dumps(row) + "\n")


@pytest.hookimpl(optionalhook=True)
def pytest_bdd_before_scenario(request: pytest.FixtureRequest, feature: Feature, scenario: Scenario) -> None:
    """Start an execution with the full rendered scenario, including Background steps."""
    _bdd_event("start", request, feature, scenario)


@pytest.hookimpl(optionalhook=True)
def pytest_bdd_before_step(
    request: pytest.FixtureRequest, feature: Feature, scenario: Scenario, step: Step, step_func: Callable[..., object]
) -> None:
    """Keep all helper paths even if this step skips or fails."""
    _bdd_event("attempt", request, feature, scenario, (step, step_func))


@pytest.hookimpl(optionalhook=True)
def pytest_bdd_after_step(
    request: pytest.FixtureRequest, feature: Feature, scenario: Scenario, step: Step, step_func: Callable[..., object]
) -> None:
    """Only this callback records a successful step."""
    _bdd_event("passed", request, feature, scenario, (step, step_func))


@pytest.hookimpl(optionalhook=True)
def pytest_bdd_after_scenario(request: pytest.FixtureRequest, feature: Feature, scenario: Scenario) -> None:
    """Close the execution, including a scenario whose steps did not finish."""
    _bdd_event("end", request, feature, scenario)


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        msg = "missing or invalid BDD text"
        raise ValueError(msg)
    return value


def _line(value: object) -> int:
    if type(value) is not int or value <= 0:
        msg = "invalid BDD line"
        raise ValueError(msg)
    return value


def _path(value: object, suffix: str) -> str:
    if value is None:
        msg = f"missing or external {suffix} source"
        raise ValueError(msg)
    name = _text(value)
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != name or path.suffix != suffix:
        msg = "invalid project-relative BDD path"
        raise ValueError(msg)
    return name


def _identity(row: dict[str, object]) -> BddExecution:
    tags = row["tags"]
    node = _text(row["node"])
    source = _path(row["source"], ".py")
    if not isinstance(tags, list) or not node.startswith(source + "::"):
        msg = "invalid BDD tags or binding"
        raise ValueError(msg)
    return BddExecution(
        node,
        _path(row["path"], ".feature"),
        _line(row["line"]),
        tuple(map(_text, tags)),
        _text(row["title"]),
        (),
        tuple(sorted({source, *_sources(row["callbacks"], allow_generated=True)})),
        False,
    )


def _step(value: object) -> tuple[int, str]:
    if not isinstance(value, list):
        msg = "invalid BDD step"
        raise TypeError(msg)
    line, name = value
    return _line(line), _text(name)


def _expected(row: dict[str, object]) -> list[tuple[int, str]]:
    steps = row["expected"]
    if not isinstance(steps, list):
        msg = "invalid BDD scenario steps"
        raise TypeError(msg)
    return [_step(step) for step in steps]


def _sources(value: object, *, allow_generated: bool = False) -> tuple[str, ...]:
    if not isinstance(value, list) or (not value and not allow_generated):
        msg = "missing or external BDD callback source"
        raise ValueError(msg)
    paths = [_path(path, ".py") for path in value]
    if paths != sorted(set(paths)):
        msg = "inconsistent BDD callback sources"
        raise ValueError(msg)
    return tuple(paths)


def _execution(rows: list[dict[str, object]]) -> BddExecution:
    first, last = rows[0], rows[-1]
    if first["event"] != "start" or last["event"] != "end":
        msg = "missing BDD scenario start or end"
        raise ValueError(msg)
    case = _identity(first)
    expected = _expected(first)
    if _expected(last) != expected or any(_identity(row) != case for row in rows[1:]):
        msg = "inconsistent BDD scenario identity"
        raise ValueError(msg)
    paths = set(case.paths)
    events = []
    for row in rows[1:-1]:
        event = _text(row["event"])
        if event not in {"attempt", "passed"}:
            msg = "unexpected BDD event or repeated execution"
            raise ValueError(msg)
        helpers = _sources(row["helpers"])
        paths.update(helpers)
        events.append((event, _step(row["step"]), helpers))
    passed = [(step, sources) for event, step, sources in events if event == "passed"]
    complete = bool(expected) and [step for step, _ in passed] == expected
    paired = [(kind, step, sources) for step, sources in passed for kind in ("attempt", "passed")]
    complete = complete and events == paired
    return replace(case, steps=tuple(name for _, name in expected), paths=tuple(sorted(paths)), complete=complete)


def _bound_event(line: str, binding: str) -> dict[str, object]:
    row = json.loads(line)
    if not isinstance(row, dict) or _text(row["binding"]) != binding:
        msg = "invalid event or event from another attempt"
        raise ValueError(msg)
    return row


def read_bdd(path: Path, binding: str) -> tuple[BddExecution, ...]:
    """Require one consistent lifecycle per full node ID, bound to this measurement."""
    grouped: dict[str, list[dict[str, object]]] = {}
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = _bound_event(line, binding)
                grouped.setdefault(_text(row["node"]), []).append(row)
        return tuple(_execution(rows) for rows in grouped.values())
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = f"coverage: cannot read pytest-bdd executions: {error}"
        raise evidence.EvidenceError(msg) from error


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record each phase in the pytest process, including skips and failed teardowns."""
    record = {
        "binding": os.environ["PYTEST_EARNEST_BINDING"],
        "node": report.nodeid,
        "location": report.location[0],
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
    location = row.get("location")
    if (
        not isinstance(node, str)
        or not node
        or ("location" in row and (not isinstance(location, str) or not location))
        or when not in ("setup", "call", "teardown")
        or outcome not in ("passed", "failed", "skipped")
    ):
        msg = "invalid pytest phase"
        raise ValueError(msg)
    return evidence.Phase(node, when, outcome, location)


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
            case.get("file", ""),
            case.get("classname", ""),
            case.get("name", ""),
            tuple(child.tag for child in case if child.tag not in {"properties", "system-out", "system-err"}),
        )
        for case in cases
    )
    if phases is not None and reported != Counter(_expected_cases(phases)):
        msg = "coverage: JUnit test cases do not match the current pytest outcomes"
        raise evidence.EvidenceError(msg)
    # A generated scenario's source can be the framework wrapper, not the project's step file.
    return files | {phase.node.partition("::")[0] for phase in phases or ()}


def run(copy: Path, options: list[str], binding: str) -> RunnerResult:
    """Measure pytest once in the provided copy and read its private attempt reports."""
    with tempfile.TemporaryDirectory(prefix="earnest-pytest-") as temporary:
        directory = Path(temporary)
        junit = directory / "junit.xml"
        outcomes = directory / "outcomes.jsonl"
        bdd = directory / "bdd.jsonl"
        bdd.touch()  # A project without pytest-bdd has no callbacks.
        report = directory / "coverage.json"
        config = directory / "coverage.ini"
        config.write_text(f"[run]\ncontext = {binding}\n", encoding="utf-8")
        env = evidence._environment() | {
            "COVERAGE_FILE": str(directory / "coverage.db"),
            "PYTEST_EARNEST_BINDING": binding,
            "PYTEST_EARNEST_OUTCOMES": str(outcomes),
            "PYTEST_EARNEST_BDD": str(bdd),
            "PYTEST_EARNEST_ROOT": str(copy.resolve()),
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
            "--junit-prefix=",  # Keep private class names independent of project report prefixes.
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
        phases = read_outcomes(outcomes, binding)
        tests = _collected_files(junit, phases)
        failing = tuple(sorted({evidence.test_name(phase.node) for phase in phases if phase.outcome == "failed"}))
        if bool(failing) != (done.returncode == pytest.ExitCode.TESTS_FAILED):
            msg = f"coverage: pytest exited {done.returncode} inconsistently with the reported failures"
            raise evidence.EvidenceError(msg)
        command = [sys.executable, "-m", "coverage", "json", "--show-contexts", f"--rcfile={config}", "-o", str(report)]
        if evidence._run(command, copy, env) != 0:
            msg = "coverage: could not read test contexts for the coverage report"
            raise evidence.EvidenceError(msg)
        executions = read_bdd(bdd, binding)
        tests.update(path for execution in executions for path in execution.paths)
        return RunnerResult(phases, read_contexts(report, binding), failing, tests, executions)
