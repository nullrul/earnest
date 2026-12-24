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
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import pytest
from _pytest.junitxml import bin_xml_escape, mangle_test_address

from earnest import evidence
from earnest.collection import Collected


if TYPE_CHECKING:
    from collections.abc import Iterator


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


def _identity(row: dict[str, object]) -> tuple[str, str, int, tuple[str, ...], str, tuple[str, ...]]:
    """Return the node, feature, line, tags, title and sources that every row of one scenario must repeat."""
    tags = row["tags"]
    node = _text(row["node"])
    source = _path(row["source"], ".py")
    if not isinstance(tags, list) or not node.startswith(source + "::"):
        msg = "invalid BDD tags or binding"
        raise ValueError(msg)
    return (
        node,
        _path(row["path"], ".feature"),
        _line(row["line"]),
        tuple(map(_text, tags)),
        _text(row["title"]),
        tuple(sorted({source, *_sources(row["callbacks"], allow_generated=True)})),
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
    node, path, line, tags, title, sources = case
    paths = set(sources)
    events = []
    for row in rows[1:-1]:
        event = _text(row["event"])
        if event not in {"attempt", "passed"}:
            msg = "unexpected BDD event or repeated execution"
            raise ValueError(msg)
        helpers = _sources(row["helpers"])
        paths.update(helpers)
        events.append((event, _step(row["step"]), helpers))
    results = events[1::2]  # each step is one attempt and then its success, by the same functions
    paired = [(kind, step, helpers) for _, step, helpers in results for kind in ("attempt", "passed")]
    complete = bool(expected) and events == paired and [step for _, step, _ in results] == expected
    steps = tuple(name for _, name in expected)
    return BddExecution(node, path, line, tags, title, steps, tuple(sorted(paths)), complete)


def _bound_event(line: str, binding: str) -> dict[str, object]:
    row = json.loads(line)
    if not isinstance(row, dict) or _text(row["binding"]) != binding:
        msg = "invalid event or event from another attempt"
        raise ValueError(msg)
    return row


def read_bdd(path: Path, binding: str, folder: str = ".") -> tuple[BddExecution, ...]:
    """Require one consistent lifecycle per full node ID, bound to this measurement."""
    grouped: dict[str, list[dict[str, object]]] = {}
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = _bound_event(line, binding)
                node = row["node"] = _at(folder, _text(row["node"]))
                grouped.setdefault(node, []).append(row)
        return tuple(_execution(rows) for rows in grouped.values())
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = f"coverage: cannot read pytest-bdd executions: {error}"
        raise evidence.EvidenceError(msg) from error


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


def _collected(row: dict[str, Any], folder: str) -> Collected:
    return Collected(
        _at(folder, _text(row["node"])),
        tuple(map(_text, row["names"])),
        tuple((_text(file), _line(line)) for file, line in row["places"]),
        row["inherited"] is True,
        row["feature"],
    )


def read_collected(path: Path, binding: str, folder: str = ".") -> tuple[Collected, ...]:
    """Read every case that pytest collected in this attempt. A place already starts at the root of the copy."""
    try:
        with path.open(encoding="utf-8") as stream:
            return tuple(_collected(_bound_event(line, binding), folder) for line in stream)
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = f"coverage: cannot read which tests pytest collected: {error}"
        raise evidence.EvidenceError(msg) from error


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


def _from_root(folder: str, files: dict[str, FileCoverage]) -> dict[str, FileCoverage]:
    """Name each case of the line contexts from the project root. The files are already named that way."""
    return {
        name: replace(
            data,
            contexts={
                line: [label and _at(folder, label) for label in labels] for line, labels in data.contexts.items()
            },
        )
        for name, data in files.items()
    }


def _refuse_hooks(path: Path) -> None:
    """Stop on a hook of the project that runs outside collection.

    Its lines would count as hits of the current test, and its failure would count as detecting a mutation.
    """
    try:
        rows = {(file, hook) for file, hook in map(json.loads, path.read_text(encoding="utf-8").splitlines())}
    except (OSError, ValueError, TypeError) as error:
        msg = f"coverage: cannot read the project's pytest hooks: {error}"
        raise evidence.EvidenceError(msg) from error
    if rows:
        found = ", ".join(f"{hook} in {file}" for file, hook in sorted(rows))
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
        collected = directory / "collected.jsonl"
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
            "PYTEST_EARNEST_BINDING": binding,
            "PYTEST_EARNEST_OUTCOMES": str(outcomes),
            "PYTEST_EARNEST_BDD": str(bdd),
            "PYTEST_EARNEST_HOOKS": str(hooks),
            "PYTEST_EARNEST_COLLECTED": str(collected),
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
        phases = read_outcomes(outcomes, binding)
        tests = {_at(folder, path) for path in _collected_files(junit, phases)}
        phases = tuple(
            replace(phase, node=_at(folder, phase.node), location=phase.location and _at(folder, phase.location))
            for phase in phases
        )
        cases = read_collected(collected, binding, folder)
        _require_collected(cases, phases)
        failing = tuple(sorted({evidence.test_name(phase.node) for phase in phases if phase.outcome == "failed"}))
        if bool(failing) != (done.returncode == pytest.ExitCode.TESTS_FAILED):
            msg = f"coverage: pytest exited {done.returncode} inconsistently with the reported failures"
            raise evidence.EvidenceError(msg)
        command = [sys.executable, "-c", _REPORT, "json", "--show-contexts", f"--rcfile={config}", "-o", str(report)]
        if evidence._run(command, copy, env) != 0:
            msg = "coverage: could not read test contexts for the coverage report"
            raise evidence.EvidenceError(msg)
        executions = read_bdd(bdd, binding, folder)
        tests.update(path for execution in executions for path in execution.paths)
        files = _from_root(folder, read_contexts(report, binding))
        return RunnerResult(phases, files, failing, tests, executions, cases)
