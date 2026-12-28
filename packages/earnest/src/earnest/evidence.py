import ast
import configparser
import contextlib
import difflib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tokenize
import tomllib
import warnings
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import cache, cached_property, partial
from importlib.metadata import PackageNotFoundError, version
from itertools import takewhile
from operator import eq
from pathlib import Path, PurePosixPath
from typing import IO, Any, Literal, NamedTuple, NoReturn, TypedDict
from uuid import uuid4

from coverage.config import DEFAULT_EXCLUDE
from coverage.exceptions import NotPython
from coverage.parser import PythonParser

from earnest import adapters, jest_runner, judge, specs, structural
from earnest.collection import Collected, Starts, git_lines, parsed
from earnest.index import BddExample, BddPair, Id, Index, Item, Link, Region, digest, shaped
from earnest.judge import equivalent
from earnest.judge.change import entry_parts, matches_scenario_ids
from earnest.reporter import Finding, canonical, evidence_message


_OUTER_TEST_RUN_PREFIXES = ("PYTEST_", "COV_CORE_", "COVERAGE_")

RUN_TIMEOUT = 900
ORIGINAL_TIMEOUT = 4 * 60 * 60
MUTATION_TIMEOUT = 4 * 60 * 60
SURVIVOR_LIMIT = 20
_POLL = 0.5
# Tests make Unix sockets below these folders, and a socket's path has a short limit. pytest numbers its folders up to
# `pytest-10` and beyond in a campaign, which takes more of it than in the original run.
ORIGINAL_PREFIX = "earn-"
CAMPAIGN_PREFIX = "m-"
_TEST_TYPES = frozenset({"utest", "itest"})
_MEASURED = adapters.TYPESCRIPT | {".py"}
_DEF = re.compile(r"([ \t]*)(?:async[ \t]+)?def[ \t]+(test\w*)[ \t]*\(")
_CLASS = re.compile(r"class[ \t]+(Test\w*)\b")
MUTMUT_MAJOR = "3"
_DETECTION = "linked-test-failure-v9"
_NO_COVER_PATTERN = DEFAULT_EXCLUDE[0]
_MUTMUT_CLASS_SEPARATOR = "\u01c1"
_VERSION = "import importlib.metadata as m; print(m.version('mutmut'))"
# mutmut reads its settings from the current folder and caches them.
_TARGETS = """
import json
import sys
from pathlib import Path
from mutmut.mutation.file_mutation import mutate_file_contents
from mutmut.utils.format_utils import get_mutant_name

def variants(path):
    made = mutate_file_contents(path, Path(path).read_text(encoding="utf-8"))
    return [made.code, [get_mutant_name(Path(path), name) for name in made.mutant_names]]

print(json.dumps({path: variants(path) for path in sys.argv[1:]}))
"""
# Taking a pragma comment or a decorator away never takes a mutant of mutmut away.
_HIDDEN = """
import json
from collections import Counter
from pathlib import Path
import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider
from mutmut.mutation.file_mutation import create_mutations

def mutants_by_line(source, lines):
    module, mutations, _, _ = create_mutations("source.py", source, covered_lines=set(lines))
    at = MetadataWrapper(module, unsafe_skip_copy=True).resolve(PositionProvider)
    return Counter(at[each.original_node].start.line for each in mutations
                   if isinstance(each.contained_by_top_level_function, cst.FunctionDef))

found = {}
for path, (lines, excluded, *versions) in json.loads(Path("files.json").read_text(encoding="utf-8")).items():
    real, unmarked, bare = (mutants_by_line(each, lines) for each in versions)
    found[path] = [sorted(unmarked - real), sorted(set(real) & set(excluded)), sorted(bare - unmarked)]
print(json.dumps(found))
"""
# mutmut 3.8's `status_by_exit_code`: 0 is survived, 5 and 33 are no tests.
_SURVIVING = frozenset({0, 5, 33})
# mutmut also calls pytest's internal error (3) a kill.
_KILLED = frozenset({1})
_NO_FAILURE = 256
_UNTRIED = 257
_OBSERVER = Path(__file__).with_name("mutmut_observer.py")
_RUNNER = Path(__file__).with_name("mutmut_runner.py")
_INCOMPLETE: dict[int | None, str] = {
    -9: "segfault",
    -11: "segfault",
    34: "skipped",
    35: "suspicious",
    2: "interrupted",
    3: "pytest internal error",
    37: "caught by type check",
    _NO_FAILURE: "stopped with exit 1 although no test reported a failure (check pytest hooks, `conftest.py`, collection,"
    " warnings treated as errors after the last test or a process exit such as a `pytest-timeout` thread timeout)",
    **dict.fromkeys((36, 24, -24, 152, 255), "timeout"),
    None: "not checked",
}


def _environment() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if not name.startswith(_OUTER_TEST_RUN_PREFIXES)}


class PrivateFolder:
    """A temporary folder, deleted after the block as far as Python can.

    The deletion can raise despite `ignore_cleanup_errors`. mutmut changes nothing in a `contextlib.contextmanager`
    function, so this is a class.
    """

    def __init__(self, prefix: str) -> None:
        """Name the start of the folder's name."""
        self._prefix = prefix

    def __enter__(self) -> str:
        """Make the folder and return its path."""
        self._folder = tempfile.TemporaryDirectory(prefix=self._prefix, ignore_cleanup_errors=True)
        return self._folder.name

    def __exit__(self, *error: object) -> None:
        """Delete the folder."""
        with contextlib.suppress(OSError, RecursionError):
            self._folder.cleanup()


def _refuse_setting(reason: str) -> NoReturn:
    raise EvidenceError(f"evidence: {adapters.SETTINGS}: {reason}")


class Settings(NamedTuple):
    """What `earnest.toml` can set: where the tests run, and how fast and how long mutants are tried."""

    folder: str = "."
    workers: int = 1
    time_limit: int = MUTATION_TIMEOUT


_SETTINGS = {"pytest": {"folder"}, "mutation": {"workers", "time_limit"}}


def settings(root: Path) -> Settings:
    """Read `earnest.toml`, whose absence leaves every setting at its default."""
    if (root / adapters.SETTINGS).is_symlink():
        _refuse_setting("it must be a file of its own, not a link")
    try:
        data = tomllib.loads((root / adapters.SETTINGS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as error:
        _refuse_setting(f"cannot read it: {error}")
    unknown = sorted(data.keys() - _SETTINGS.keys())
    for name, table in data.items():
        if name in _SETTINGS:
            unknown += sorted(table.keys() - _SETTINGS[name]) if isinstance(table, dict) else [f"a plain `{name}`"]
    if unknown:
        _refuse_setting(
            "only `folder` under `[pytest]`, and `workers` and `time_limit` under `[mutation]`, can be set, not "
            + ", ".join(unknown)
        )
    mutation = data.get("mutation", {})
    for name, value in mutation.items():
        if type(value) is not int or value < 1:
            _refuse_setting(f"`{name}` must be a whole number of 1 or more")
    return Settings(folder=_named_folder(root, data.get("pytest", {}).get("folder", ".")), **mutation)


def _named_folder(root: Path, name: object) -> str:
    if not isinstance(name, str) or not name:
        _refuse_setting("`folder` must be the path of a folder")
    path = PurePosixPath(name)
    inside = not path.is_absolute() and ".." not in path.parts
    linked = inside and any((root / part).is_symlink() for part in (path, *path.parents[:-1]))
    if not inside or linked or not (root / path).is_dir():
        _refuse_setting(f"`folder` names {name}, which is no folder of the project")
    return path.as_posix()


def test_folder(root: Path) -> str:
    """Return the folder in which the project runs pytest, relative to root, and `.` when `earnest.toml` names none."""
    return settings(root).folder


def within(folder: str, name: str) -> str:
    """Name a file or a case from the test folder, for a tool that runs there."""
    if folder == ".":
        return name
    local = name.removeprefix(f"{folder}/")
    if local == name:
        raise EvidenceError(
            f"evidence: {name} lies outside {folder}, the folder in {adapters.SETTINGS}, so mutmut cannot use it"
        )
    return local


def verify_mutable(root: Path, index: Index, levels: Mapping[str, str]) -> None:
    """Refuse measured code outside the test folder before the judge is asked, since no mutation check can follow."""
    folder = test_folder(root)
    found = measured_code(index, levels, {".py"}).values()
    for path in sorted({region.path for _, code in found for region in code}):
        within(folder, path)


def python_path(project: Path, copy: Path) -> list[str]:
    """Return the `PYTHONPATH` entries for a run in copy, resolving relative ones against project."""
    value = os.environ.get("PYTHONPATH")
    if not value:
        return []
    base = project.resolve()
    entries = []
    for entry in value.split(os.pathsep):
        path = base / entry
        real = path.resolve()
        if real.is_relative_to(base) and (moved := copy / real.relative_to(base)).exists():
            path = moved
        entries.append(str(path))
    return entries


def _in_mutants(tree: Path, entry: str) -> str:
    return _moved(entry, tree, tree / "mutants") if Path(entry).is_dir() else entry


def _moved(entry: str, tree: Path, own: Path) -> str:
    path = Path(entry)
    return str(own / path.relative_to(tree)) if path.is_relative_to(tree) else entry


def _spawn(
    command: Sequence[str],
    cwd: Path | None,
    env: Mapping[str, str],
    stdout: int | IO[bytes] = subprocess.PIPE,
    stderr: int = subprocess.PIPE,
) -> subprocess.Popen[bytes]:
    return subprocess.Popen(  # noqa: S603
        command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True
    )


def _process(
    command: list[str], root: Path | None, env: Mapping[str, str], over: Callable[[], bool] | None = None
) -> subprocess.CompletedProcess[bytes] | None:
    with _spawn(command, root, env) as child:
        try:
            while True:
                try:
                    out, err = child.communicate(timeout=RUN_TIMEOUT if over is None else _POLL)
                    break
                except subprocess.TimeoutExpired:  # communicate keeps what it has read for the next call
                    if over is None or over():
                        raise
        except BaseException as error:
            _end(child)
            if isinstance(error, subprocess.TimeoutExpired):
                return None
            raise
    return subprocess.CompletedProcess(command, child.returncode, out, err)


def tagged_tests(root: Path, index: Index, keys: Collection[tuple[str, int]]) -> list[str]:
    """Return the pytest node ids of the test functions in the regions of the test tags that name one of keys."""
    return sorted(
        {node for link, nodes in _test_tags(root, index, keys) if link.path.endswith(".py") for node in nodes}
    )


def jest_nodes(index: Index, keys: Collection[tuple[str, int]] | None = None) -> list[str]:
    """Return the Jest node names of the tagged tests, from the calls the index holds, for all requirements or keys."""
    tags = _tag_regions(index, _req_keys(index) if keys is None else keys)
    return sorted({node for link, last in tags for node in _declared_ids(index, link, last)})


def _test_tags(root: Path, index: Index, keys: Collection[tuple[str, int]]) -> Iterator[tuple[Link, list[str]]]:
    read_once = cache(partial(_test_file, root))
    for link, last in _tag_regions(index, keys):
        if link.path.endswith(".py"):
            yield link, _node_ids(link.path, read_once(link.path), link.line, last)
        else:
            yield link, _declared_ids(index, link, last)


def _declared_ids(index: Index, link: Link, last: int) -> list[str]:
    found = []
    for call in index.declarations:
        if call.path != link.path or not link.line <= call.line <= last or call.form == "scenario":
            continue
        if call.form != "test":
            raise EvidenceError(
                f"jest: {call.path}:{call.line} registers tests for {link.target} through `{call.form}`, which cannot"
                " be bound to one place: write each required case as its own `test` or `it` call"
            )
        found.append(f"{call.path}::{call.line}:{call.column}")
    return found


def _tag_regions(index: Index, keys: Collection[tuple[str, int]]) -> Iterator[tuple[Link, int]]:
    for link in index.links:
        item = index.resolutions[link.target].item
        if link.type not in _TEST_TYPES or item is None or item.id.key not in keys:
            continue
        for region in index.regions_at(link.path, link.line):
            if region.target == link.target:
                yield link, region.last


def _test_file(root: Path, path: str) -> tuple[str, list[int], ast.Module | None]:
    try:
        text = (root / path).read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        text = ""
    try:
        return text, git_lines(text), parsed(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return text, git_lines(text), None


def _node_ids(path: str, source: tuple[str, list[int], ast.Module | None], first: int, last: int) -> list[str]:
    text, git_line_numbers, tree = source
    if tree is None:
        return _scanned_ids(path, text.split("\n"), first, last)
    python_lines = {at for at, line in enumerate(git_line_numbers, 1) if first <= line <= last}
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            found += [f"{path}::{node.name}::{name}" for name in _test_names(node.body, python_lines)]
        found += [f"{path}::{name}" for name in _test_names([node], python_lines)]
    return found


def _test_names(body: Iterable[ast.stmt], python_lines: Collection[int]) -> list[str]:
    return [
        node.name
        for node in body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test")
        and node.lineno in python_lines
    ]


def _scanned_ids(path: str, lines: Sequence[str], first: int, last: int) -> list[str]:
    found: list[str] = []
    test_class: str | None = None
    method_indent: str | None = None
    for number, text in enumerate(lines, 1):
        indent = text[: len(text) - len(text.lstrip(" \t"))]
        if text.strip() and not indent:
            match = _CLASS.match(text)
            test_class, method_indent = (match[1] if match else None), None
        elif text.strip() and test_class is not None and method_indent is None:
            method_indent = indent
        defined = _DEF.match(text)
        if defined is None or not first <= number <= last:
            continue
        if not defined[1]:
            found.append(f"{path}::{defined[2]}")
        elif test_class is not None and defined[1] == method_indent:
            found.append(f"{path}::{test_class}::{defined[2]}")
    return found


class EvidenceError(Exception):
    """The evidence layer cannot run: a tool is missing or of another version, or a run gives no reliable result."""


@dataclass(frozen=True)
class RequiredCase:
    """One mandatory link and named case, retaining an absent link or an empty binding."""

    item: Item
    kind: str
    link: Link | None
    node: str | None
    pair: BddPair | None = None
    example: BddExample | None = None
    missing_scenario: str = field(default="", compare=False)


@dataclass(frozen=True)
class Phase:
    """One original test outcome in pytest's terms, with its complete node ID and reported source file."""

    node: str
    when: str
    outcome: str
    location: str | None = None


@dataclass(frozen=True)
class Source:
    """The executable lines of one production file, or the reason why it is unmeasured."""

    lines: frozenset[int] = frozenset()
    ran_without_hit: frozenset[int] = frozenset()
    holds_declaration: frozenset[int] = frozenset()
    reason: str = ""


@dataclass(frozen=True)
class Measurement:
    """The original run, distinguishing a measured empty set from no observation."""

    index: Index
    phases: tuple[Phase, ...]
    hits: Mapping[str, frozenset[tuple[str, int]]]
    failing: tuple[str, ...]
    incomplete: Mapping[tuple[Id, Id, int], str] = field(default_factory=dict)
    jest: "jest_runner.Result | None" = None
    unresolved: tuple[str, ...] = ()
    sources: Mapping[str, Source] = field(default_factory=dict)
    collected: tuple[Collected, ...] = ()


class CaseOutcome(TypedDict):
    """The actual node and its measured outcome for one prebound obligation."""

    case: int
    node: str
    status: Literal["passed", "failed", "incomplete"]
    hits: int


@dataclass(frozen=True)
class Validation:
    """A global stop, failures at the links and measured gaps for the structural report."""

    blocked: bool
    findings: tuple[Finding, ...]
    empty: Mapping[Id, tuple[str, ...]]
    outcomes: tuple[CaseOutcome, ...] = field(default=(), compare=False)


def required_cases(root: Path, index: Index) -> tuple[RequiredCase, ...]:
    """Bind required test kinds and expected BDD examples before seeing any runner results."""
    needs = {(item.id, kind): item for item in index.defined.values() for kind in structural.needs(item)}
    missing = dict(needs)
    tagged = dict(_test_tags(root, index, _req_keys(index)))
    unbound = []
    at_nearest_tag: dict[tuple[Id, str, str], RequiredCase] = {}
    for link in sorted(index.links, key=lambda tag: tag.line):
        key = link.target, link.type
        if key not in needs:
            continue
        missing.pop(key, None)
        nodes = tagged.get(link)
        if not nodes:
            unbound.append(RequiredCase(needs[key], link.type, link, None))
            continue
        for node in nodes:
            at_nearest_tag[link.target, link.type, node] = RequiredCase(needs[key], link.type, link, node)
    absent = (RequiredCase(item, kind, None, None) for (_, kind), item in missing.items())
    return (*absent, *unbound, *at_nearest_tag.values(), *_bdd_cases(index))


def _bdd_cases(index: Index) -> Iterator[RequiredCase]:
    pairs = {(pair.parent, str(pair.scenario.id)): pair for pair in index.pairing.pairs if pair.parent is not None}
    for item in index.defined.values():
        for scenario_id in item.scenario_ids:
            pair = pairs.get((item, scenario_id))
            if pair is None:
                yield RequiredCase(item, "bdd", None, None, missing_scenario=scenario_id)
            else:
                for example in pair.case.examples or (None,):
                    yield RequiredCase(item, "bdd", None, None, pair, example)


def test_name(node: str, path: str | None = None) -> str:  # noqa: PT028 - groups runner IDs in production
    """Group ordinary parameters without changing literal brackets in the path."""
    path = path or jest_runner.case_file(node)
    case = node.removeprefix(path)
    return path + (case.partition("[")[0] if case.endswith("]") else case)


def _unmet(node: str, phases: Sequence[Phase], measured: Measurement) -> str | None:
    for phase in phases:
        if phase.outcome != "passed":
            return f"{phase.when} {phase.outcome} on the unmutated code"
    if not phases:
        return "missing result on the unmutated code"
    if sorted(phase.when for phase in phases) != ["call", "setup", "teardown"]:
        return "missing or duplicate test phase on the unmutated code"
    if node in measured.failing:
        return "failed on the unmutated code"
    if node not in measured.hits:
        return "missing coverage measurement"
    return None


def _outcome(
    position: int,
    node: str | None,
    reason: str | None,
    measured: Measurement,
    phases: Mapping[str, Sequence[Phase]],
) -> CaseOutcome:
    row = CaseOutcome(case=position, node=node or "", status="incomplete", hits=0)
    if node:
        row["hits"] = len(measured.hits.get(node, ()))
        if any(phase.outcome == "failed" for phase in phases.get(node, ())):
            row["status"] = "failed"
        elif reason is None and row["hits"]:
            row["status"] = "passed"
    return row


def _unique_bdd_nodes(index: Index) -> dict[tuple[Id, Id, int], str | None]:
    counts = Counter(binding.node for binding in index.bdd_nodes)
    nodes: dict[tuple[Id, Id, int], str | None] = {}
    for binding in index.bdd_nodes:
        key = binding.owner, binding.scenario, binding.example
        nodes[key] = binding.node if key not in nodes and counts[binding.node] == 1 else None
    return nodes


def _bdd_failures(
    required: Sequence[RequiredCase],
    measured: Measurement,
    phases: Mapping[str, Sequence[Phase]],
    empty: dict[Id, set[str]],
    outcomes: list[CaseOutcome],
) -> Iterator[Finding]:
    nodes = _unique_bdd_nodes(measured.index)
    for position, case in enumerate(required):
        pair = case.pair
        if pair is None:
            continue
        line = case.example.line if case.example else pair.case.line
        key = case.item.id, pair.scenario.id, line
        node = nodes.get(key)
        label = f"required BDD scenario `{pair.scenario.id}`"
        reason: str | None
        if case.example is None:
            node = None
            reason = "no usable examples. Give the outline distinct rows with complete values"
        elif attempt := measured.incomplete.get(key):
            node = attempt
            label += f" ({attempt})"
            reason = _unmet(attempt, phases.get(attempt, ()), measured) or "steps did not complete"
        elif not node or not phases.get(node):
            reason = f"no unique execution. {_binding_hint(measured.index)} and bind the scenario exactly once"
        else:
            label += f" ({node})"
            reason = _unmet(node, phases[node], measured)
            if reason is None and not measured.hits[node]:
                empty.setdefault(case.item.id, set()).add(f"{label} at {pair.case.path}:{line}")
        outcomes.append(_outcome(position, node, reason, measured, phases))
        if reason is not None:
            yield _failed(pair.case.path, line, str(case.item.id), f"{label}: {reason}")


def _unbound_collected_tests(root: Path, measured: Measurement) -> Iterator[Finding]:
    index = measured.index
    keys = _req_keys(index)
    tags: dict[str, list[tuple[Link, int]]] = {}
    for link, last in sorted(_tag_regions(index, keys), key=lambda region: region[0].line):
        tags.setdefault(link.path, []).append((link, last))
    bound = set(tagged_tests(root, index, keys))
    matched = {match.node for match in index.bdd_nodes}.union(measured.incomplete.values())
    starts = Starts(root)
    for case in {each.test: each for each in measured.collected if each.node not in matched}.values():
        paths = {case.path, *(path for path, _ in case.places)}
        if case.test in bound or paths.isdisjoint(tags):
            continue
        places, complete = starts.of(case)
        held = {
            link: f"starts at {path}:{line}, below this tag"
            for path, line in sorted(places)
            for link, last in tags.get(path, ())
            if link.line <= line <= last
        }
        if not held and not complete and case.path in tags:
            held = {tags[case.path][0][0]: "starts at a line that Earnest cannot find, maybe below a tag of this file"}
        advice = (
            "Earnest binds only a `def test…` at the top level of the file or directly in a top-level `class Test…`."
            " Write the test that way, or move it above the first tag or to a file without tags. A pytest-bdd case must"
            " instead run and match a linked scenario by its ID"
        )
        if held and (first := starts.same(case, bound)):
            advice = (
                f"It is {first} again under another name, through an import or a class that inherits it, and a tag binds"
                " only the first. Do not share a tagged test or class: move what they share into a helper function"
                " without a tag, and write a test in each place"
            )
        for link, place in held.items():
            cause = f"pytest collects {case.test}, which {place}. {advice}"
            yield _failed(link.path, link.line, str(link.target), cause)


def _binding_hint(index: Index) -> str:
    if any(call.form == "scenario" for call in index.declarations):
        return "Check the pytest-bdd plugin or the `earnestScenario` arguments"
    return "Check the pytest-bdd plugin"


def _require_resolved(measured: Measurement, *, blocked: bool) -> None:
    if measured.unresolved and not blocked:
        raise EvidenceError(measured.unresolved[0])


def validate(
    root: Path, version: str, required: Sequence[RequiredCase], measured: Measurement, scope: str = "main"
) -> Validation:
    """Require a current pass with individual production hits for every obligation."""
    if measured.index.scope != scope:
        raise EvidenceError("evidence: the measurement belongs to a different scope")
    verify_inputs(root, version, scope)
    phases: dict[str, list[Phase]] = {}
    for phase in measured.phases:
        phases.setdefault(phase.node, []).append(phase)
    jest_files = {case.node: case.file for case in measured.jest.cases} if measured.jest else {}
    observed: dict[str, list[str]] = {}
    for node in sorted(phases.keys() | measured.hits.keys() | {case.node for case in measured.collected}):
        observed.setdefault(test_name(node, jest_files.get(node)), []).append(node)

    missing_link = False
    failures = []
    empty: dict[Id, set[str]] = {}
    outcomes = [
        CaseOutcome(case=position, node="", status="incomplete", hits=0)
        for position, case in enumerate(required)
        if case.node is None and case.pair is None
    ]
    for position, case in enumerate(required):
        link = case.link
        if link is None:
            missing_link = missing_link or case.pair is None
            continue
        subject = str(case.item.id)
        if case.node is None:
            cause = f"the required {case.kind} tag has no bound test"
            failures.append(_failed(link.path, link.line, subject, cause))
            continue
        for node in observed.get(case.node, [case.node]):
            reason = _unmet(node, phases.get(node, ()), measured)
            outcomes.append(_outcome(position, node, reason, measured, phases))
            if reason:
                failures.append(_failed(link.path, link.line, subject, f"required test {node}: {reason}"))
            elif not measured.hits[node]:
                empty.setdefault(case.item.id, set()).add(node)
    failures.extend(_bdd_failures(required, measured, phases, empty, outcomes))
    failures.extend(_unbound_collected_tests(root, measured))
    gaps = {target: tuple(sorted(nodes)) for target, nodes in empty.items()}
    blocked = missing_link or bool(failures or gaps)
    _require_resolved(measured, blocked=blocked)
    return Validation(blocked, tuple(failures), gaps, tuple(outcomes))


@dataclass(frozen=True)
class Change:
    """Both versions of what a mutant changes: a Python function by its name and first line, or a whole TypeScript file."""

    name: str
    first: int
    original: str
    mutated: str


@dataclass(frozen=True)
class Mutant:
    """One mutation outcome in a requirement's lines, from the linked tests of all requirements. None means unchecked."""

    path: str
    line: int
    key: str
    code: int | None
    subject: str
    change: Change | None = field(default=None, compare=False)

    @property
    def fingerprint(self) -> str:
        """Return the 32 hex digits that a mark names, which hold while the function only moves within its file."""
        if self.change is None:
            return ""
        place = [self.path, self.change.name, self.line - self.change.first]
        text = canonical([*place, self.change.original, self.change.mutated])
        return digest(text.encode()).removeprefix("sha256:")[:32]

    @property
    def edit(self) -> tuple[str, str]:
        """Return the changed lines before and after, without the space around them."""
        if self.change is None:
            return "", ""
        before, after = (text.split("\n") for text in (self.change.original, self.change.mutated))
        # unified_diff's first two rows name the files.
        rows = list(difflib.unified_diff(before, after, n=0, lineterm=""))[2:]
        old, new = ("\n".join(row[1:] for row in rows if row[0] == sign).strip() for sign in "-+")
        return old, new


@dataclass(frozen=True)
class Evidence:
    """What `earnest check` found: the mutmut that ran, the failing tagged tests, and every mutant of either runner."""

    tool: str | None
    failing: tuple[str, ...]
    mutants: tuple[Mutant, ...]
    inputs: dict[str, dict[str, object]] = field(default_factory=dict)
    equivalents: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    doubts: Mapping[tuple[str, str], str] = field(default_factory=dict)
    unchecked: tuple[Finding, ...] = ()
    blank: tuple[Finding, ...] = ()
    own: Mapping[str, bool] = field(default_factory=dict)


def settled(found: Evidence, marks: equivalent.Settled) -> Evidence:
    """Take the confirmed equivalent mutants out of the evidence, so that no later rule counts them."""
    mutants = []
    equivalents: dict[str, dict[str, str]] = {}
    for mutant in found.mutants:
        if mutant.code in _SURVIVING and (mutant.subject, mutant.fingerprint) in marks.confirmed:
            equivalents.setdefault(mutant.subject, {})[mutant.fingerprint] = mutant.path
        else:
            mutants.append(mutant)
    return replace(found, mutants=tuple(mutants), equivalents=equivalents, doubts=marks.doubts)


def tool() -> str | None:
    """Return the `tool` of an evidence key: `mutmut <version>` in Earnest's own interpreter, or None without one."""
    try:
        return f"mutmut {version('mutmut')}"
    except PackageNotFoundError:
        return None


def measured_code(
    index: Index, levels: Mapping[str, str], suffixes: Collection[str]
) -> dict[str, tuple[Item, list[Region]]]:
    """Return each requirement that levels has as traced and that covers code in a file with one of suffixes."""
    found = {}
    for req, (item, code) in _covered(index).items():
        kept = [region for region in code if PurePosixPath(region.path).suffix in suffixes]
        if kept and levels.get(req, "untraced") != "untraced":
            found[req] = item, kept
    return found


def _covered(index: Index) -> dict[str, tuple[Item, list[Region]]]:
    return {
        str(item.id): (item, list(code))
        for item in index.defined.values()
        if item.id.kind == "req" and (code := judge.regions(index, item, judge.KINDS["implemented"]))
    }


def _reached(index: Index, levels: Mapping[str, str]) -> dict[str, tuple[Item, list[Region]]]:
    traced = measured_code(index, levels, _MEASURED).values()
    files = {region.path for _, code in traced for region in code}
    return {req: held for req, held in _covered(index).items() if any(region.path in files for region in held[1])}


def _req_keys(index: Index) -> list[tuple[str, int]]:
    return [key for key in index.defined if key[0] == "req"]


verified_survivors: ContextVar[dict[str, object] | None] = ContextVar("earnest_verified_survivors", default=None)


def gather(  # noqa: PLR0913
    root: Path,
    index: Index,
    levels: Mapping[str, str],
    *,
    failing: Sequence[str],
    jest: "jest_runner.Result | None" = None,
    every: bool = False,
) -> Evidence:
    """Measure all requirements with the linked tests of all of them after the original run passes."""
    python = measured_code(index, levels, {".py"})
    name = _tool() if python or jest is None else None
    selected = measured_code(index, levels, _MEASURED)
    source = _KeyInputs(root, index, name)
    inputs = {req: source.key(item) for req, (item, _) in selected.items()}
    # mutmut's own stats run aborts on any failing test.
    if failing:
        untagged = sorted(set(failing).difference(tagged_tests(root, index, _req_keys(index)), jest_nodes(index)))
        if untagged:
            stopped = "the mutations cannot run" if any(map(jest_runner.is_node, untagged)) else "mutmut cannot run"
            raise EvidenceError(
                f"evidence: the untagged test {', '.join(untagged)} fails on the unmutated code, so {stopped}"
            )
        return Evidence(name, tuple(failing), ())

    runs = [_python_campaign(source, python, inputs, every=every), _jest_campaign(index, selected, jest)]
    mutants = [mutant for req in selected for run in runs for mutant in run.mutants if mutant.subject == req]
    own = _own_catches(index, mutants, runs)
    survivors = verified_survivors.get()
    if survivors is not None:
        fresh = _KeyInputs(root, index, name)
        for req in _open_survivors(index, mutants).keys() | {req for req, caught in own.items() if not caught}:
            _verified_key(fresh, selected[req][0], inputs[req])
            survivors[req] = "failed"
    hidden = _hidden(root, [region for _, code in selected.values() for region in code if region.path.endswith(".py")])
    checked = [_unchecked(req, code, mutants, hidden) for req, (_, code) in selected.items()]
    unchecked = tuple(each for found, _ in checked for each in found)
    blank = tuple(error for _, error in checked if error is not None)
    return Evidence(name, (), tuple(mutants), inputs, unchecked=unchecked, blank=blank, own=own)


class _Found(NamedTuple):
    mutants: Sequence[Mutant] = ()
    own: Mapping[str, bool] = {}


def _open_survivors(index: Index, mutants: Iterable[Mutant]) -> Counter[str]:
    marks = equivalent.fingerprints(index)
    return Counter(mutant.subject for mutant in counted(index, mutants) if not marks or mutant.fingerprint not in marks)


def _own_catches(index: Index, mutants: Iterable[Mutant], runs: Iterable[_Found]) -> dict[str, bool]:
    survivors = _open_survivors(index, mutants)
    return {req: caught for req, caught in joined(runs).own.items() if caught or not survivors[req]}


def joined(runs: Iterable[_Found]) -> _Found:
    """Put the results of several runs together. A requirement's own catch in any one of them counts."""
    mutants: list[Mutant] = []
    own: dict[str, bool] = {}
    for run in runs:
        mutants += run.mutants
        for req, caught in run.own.items():
            own[req] = caught or own.get(req, False)
    return _Found(mutants, own)


def _python_campaign(
    source: "_KeyInputs",
    selected: Mapping[str, tuple[Item, Sequence[Region]]],
    expected: Mapping[str, Mapping[str, object]],
    *,
    every: bool,
) -> _Found:
    if not selected:
        return _Found()
    index = source.index
    with tempfile.TemporaryDirectory(prefix="earnest-evidence-") as temporary:
        copy = _copy(source.root, Path(temporary).resolve() / "tree", index.scope)
        copied = _KeyInputs(copy, index, source.mutmut_tool, source.root)
        for req, (item, _) in selected.items():
            _verified_key(copied, item, expected[req])
        # mutmut names files and tests from the folder that it runs in.
        found = settings(copy)
        folder = found.folder
        owners = {}
        for req, (item, regions) in selected.items():
            cases = _campaign_nodes(copy, index, item.id)
            if not cases.nodes:  # an empty mutmut selection means the entire project
                continue
            owners[req] = _Owner(
                tuple(replace(region, path=within(folder, region.path)) for region in regions),
                _Selection(
                    tuple(within(folder, node) for node in cases.nodes),
                    frozenset(within(folder, node) for node in cases.exact),
                ),
            )
        if not owners:
            return _Found()
        paths = tuple(_in_mutants(copy / folder, entry) for entry in python_path(source.root, copy))
        limit = 0 if every else SURVIVOR_LIMIT
        effort = _Effort(folder, limit, found.workers, found.time_limit, equivalent.fingerprints(index))
        if (stale := copy / folder / "mutants").exists():  # mutmut would reuse the results of an earlier run
            shutil.rmtree(stale)
        return _campaign(copy, owners, _union(owners, paths, effort))


def _union(owners: Mapping[str, "_Owner"], paths: tuple[str, ...], effort: "_Effort") -> "_Selection":
    functions = {node for owner in owners.values() for node in set(owner.tests.nodes) - owner.tests.exact}
    exact = frozenset(
        node for owner in owners.values() for node in owner.tests.exact if test_name(node) not in functions
    )
    return _Selection(tuple(sorted(functions | exact)), exact, paths, effort)


def _from_root(folder: str, mutant: Mutant) -> Mutant:
    return replace(mutant, path=(PurePosixPath(folder) / mutant.path).as_posix())


def _jest_campaign(
    index: Index, selected: Mapping[str, tuple[Item, Sequence[Region]]], jest: "jest_runner.Result | None"
) -> _Found:
    owners = {
        str(item.id): nodes
        for item in index.defined.values()
        if item.id.kind == "req" and (nodes := _owned_jest_nodes(index, item))
    }
    if not owners:
        return _Found()
    if jest is None:
        raise EvidenceError(
            f"jest: the original run of {min(owners)}'s TypeScript tests is missing, so no change can be checked"
        )
    outcomes: dict[jest_runner.Site, Mutant] = {}
    tried: dict[str, set[jest_runner.Site]] = {}
    caught: dict[str, set[jest_runner.Site]] = {}
    for req, nodes in owners.items():
        sites = [
            site
            for site in jest_runner.sites(jest, nodes)
            if site not in outcomes or outcomes[site].code not in _KILLED
        ]
        fresh = _jest_outcomes(jest, req, nodes, sites)
        outcomes.update(fresh)
        tried[req] = set(sites)
        caught[req] = {site for site, mutant in fresh.items() if mutant.code in _KILLED}
    mutants: list[Mutant] = []
    own: dict[str, bool] = {}
    for req in owners.keys() & selected.keys():
        _, code = selected[req]
        held = {site: replace(each, subject=req) for site, each in outcomes.items() if _inside(each, code)}
        mutants += held.values()
        killed = {site for site, mutant in held.items() if mutant.code in _KILLED}
        if killed and not (caught[req] & killed or _open_survivors(index, held.values())):
            caught_by_others = sorted(killed.intersection(jest_runner.sites(jest, owners[req])) - tried[req])
            found = _jest_outcomes(jest, req, owners[req], caught_by_others, first=True)
            caught[req] |= {site for site, mutant in found.items() if mutant.code in _KILLED}
        if killed:
            own[req] = bool(caught[req] & killed)
    return _Found(sorted(mutants, key=lambda mutant: (mutant.path, mutant.line, mutant.key)), own)


def _jest_outcomes(
    jest: "jest_runner.Result",
    req: str,
    nodes: Sequence[str],
    sites: Sequence["jest_runner.Site"],
    *,
    first: bool = False,
) -> "dict[jest_runner.Site, Mutant]":
    if not sites:
        return {}
    found = jest_runner.campaign(jest, req, nodes, sites, first=first)
    expected = [(site.path, site.line, site.key, req) for site in sites]
    if first and found and found[-1].code in _KILLED:
        expected = expected[: len(found)]
    if [(each.path, each.line, each.key, each.subject) for each in found] != expected:
        raise EvidenceError(
            f"jest: the changes for {req} do not match the operators its tests ran, so its campaign is incomplete"
        )
    return dict(zip(sites, found, strict=False))


def _owned_jest_nodes(index: Index, item: Item) -> list[str]:
    examples = {
        case.node for case in index.bdd_nodes if case.owner == item.id and jest_runner.is_node(case.node, case.paths)
    }
    return sorted(examples.union(jest_nodes(index, [item.id.key])))


def verify_tools(root: Path, measured: Measurement) -> None:
    """Reject a package change since the original Jest run, as verify_inputs does for the project's files."""
    if measured.jest is not None and jest_runner.identity(root) != measured.jest.versions:
        raise EvidenceError("jest: the installed packages changed during the check")


class _Effort(NamedTuple):
    folder: str = "."
    survivor_limit: int = 0
    workers: int = 1
    time_limit: int = MUTATION_TIMEOUT
    marked_fingerprints: frozenset[str] = frozenset()


@dataclass(frozen=True)
class _Selection:
    nodes: tuple[str, ...]
    exact: frozenset[str]
    pythonpath: tuple[str, ...] = field(default=(), compare=False)
    effort: _Effort = field(default=_Effort(), compare=False)


class _Owner(NamedTuple):
    regions: tuple[Region, ...]
    tests: _Selection


def _hidden(
    root: Path, regions: Sequence[Region]
) -> tuple[list[tuple[str, int, str]], dict[tuple[str, int], tuple[str, list[int]]]]:
    files: dict[str, list[object]] = {}
    skipped: dict[str, list[tuple[range, str]]] = {}
    try:
        for path in sorted({region.path for region in regions}):
            source = (root / path).read_text(encoding="utf-8-sig")
            unmarked = _without_no_mutate(source)
            bare, skipped[path] = _without_skipping_decorators(unmarked)
            excluded = _excluded(source)
            if bare != source or excluded:
                spans = (range(each.first, each.last + 1) for each in regions if each.path == path)
                files[path] = [sorted({line for span in spans for line in span}), excluded, source, unmarked, bare]
    except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
        raise EvidenceError(f"evidence: cannot look for code that mutmut leaves out: {error}")  # noqa: B904
    if not files:
        return [], {}
    with tempfile.TemporaryDirectory(prefix="earnest-evidence-") as temporary:
        (Path(temporary) / "files.json").write_bytes(json.dumps(files).encode())
        # mutmut reads its settings on the first use
        (Path(temporary) / "setup.cfg").write_bytes(b"[mutmut]\nsource_paths = .\n")
        done = _process([sys.executable, "-I", "-c", _HIDDEN], Path(temporary), _environment())
    if done is None or done.returncode != 0:
        raise EvidenceError(f"evidence: mutmut could not tell what it leaves out of {', '.join(files)}")
    pragmas: list[tuple[str, int, str]] = []
    decorated: dict[tuple[str, int], tuple[str, list[int]]] = {}
    for path, (marked, excluded, undecorated) in json.loads(done.stdout).items():
        hides = "no mutate` comment hides a mutant here, so no test has to catch it: remove the pragma"
        pragmas += [(path, line, hides) for line in marked]
        uncovered = (
            "no cover` comment excludes code here that the tests run and that holds a mutant: move the pragma to lines"
            " that no test runs, or remove it"
        )
        pragmas += [(path, line, uncovered) for line in excluded]
        for line in undecorated:
            outermost, name = next((span, name) for span, name in skipped[path] if line in span)
            decorated.setdefault((path, outermost.start), (name, []))[1].append(line)
    return pragmas, decorated


def _excluded(source: str) -> list[int]:
    # coverage's own pattern would also match inside a string, so only the comments that match it get a mark.
    mark = uuid4().hex
    lines = source.split("\n")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and re.search(_NO_COVER_PATTERN, token.string):
            lines[token.start[0] - 1] += mark
    parser = PythonParser(text="\n".join(lines), exclude=mark)
    with warnings.catch_warnings(action="ignore", category=SyntaxWarning):
        parser.parse_source()
    return [line for line, _ in enumerate(lines, 1) if parser.first_line(line) in parser.excluded]


def _without_no_mutate(source: str) -> str:
    lines = source.split("\n")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            row, column = token.start
            lines[row - 1] = lines[row - 1][:column] + lines[row - 1][column:].replace("no mutate", "no_mutate")
    return "\n".join(lines)


def _without_skipping_decorators(source: str) -> tuple[str, list[tuple[range, str]]]:
    lines = source.split("\n")
    skipped = []
    tree = parsed(source)
    classes = (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
    owners = {method: f"{owner.name}." for owner in classes for method in owner.body}
    for node in ast.walk(tree):  # outer definitions come first
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or not node.decorator_list:
            continue
        only = node.decorator_list[0] if len(node.decorator_list) == 1 else None
        if isinstance(only, ast.Name):
            # mutmut 3.8 compares the spelling. The AST normalizes names and counts columns in UTF-8 bytes.
            spelling = lines[only.lineno - 1].encode("utf-8")[only.col_offset : only.end_col_offset]
            if spelling in (b"staticmethod", b"classmethod"):
                continue
        first = node.decorator_list[0].lineno
        while not lines[first - 1].lstrip().startswith("@"):
            first -= 1
        name = owners.get(node, "") + node.name
        skipped.append((range(first, (node.end_lineno or node.lineno) + 1), name))
        lines[first - 1 : node.lineno - 1] = [""] * (node.lineno - first)
    return "\n".join(lines), skipped


def _unchecked(
    req: str,
    code: Sequence[Region],
    mutants: Sequence[Mutant],
    hidden: tuple[Sequence[tuple[str, int, str]], Mapping[tuple[str, int], tuple[str, Sequence[int]]]],
) -> tuple[list[Finding], Finding | None]:
    measured = {(region.path, line) for region in code for line in range(region.first, region.last + 1)}
    pragmas, functions = hidden
    decorated = [
        (path, min(here), name)
        for (path, _), (name, lines) in functions.items()
        if (here := [line for line in lines if (path, line) in measured])
    ]
    advice = "then add tests or mark a truly equivalent mutant with an `**Equivalent**` line"
    found = [
        _failed(path, line, req, f"a `# pragma: {does}, {advice}")
        for path, line, does in pragmas
        if (path, line) in measured
    ]
    if not found and not any(mutant.subject == req and (mutant.path, mutant.line) in measured for mutant in mutants):
        first = min(code, key=lambda region: (region.path, region.first))
        cause = (
            "mutation testing can check nothing in the requirement's measured code, so nothing shows its tests check"
            " anything"
        )
        if decorated:
            names = ", ".join(f"`{name}` at {path}:{line}" for path, line, name in decorated)
            cause += f": mutmut changes no decorated function, and here that is {names}"
        cause += ". The requirement needs a test that runs code mutation testing can change"
        return [], _failed(first.path, first.first, req, cause)
    found += [
        Finding(
            path,
            line,
            "earnest/unmutated",
            req,
            f"`{req}` stays judged: `{name}` at {path}:{line} is decorated, and mutmut changes no decorated function,"
            " so no test has to catch a change there",
        )
        for path, line, name in decorated
    ]
    return found, None


def _campaign_nodes(root: Path, index: Index, owner: Id) -> _Selection:
    tagged = set(tagged_tests(root, index, [owner.key]))
    examples = {
        case.node for case in index.bdd_nodes if case.owner == owner and not jest_runner.is_node(case.node, case.paths)
    }
    tagged.difference_update(test_name(node) for node in examples)
    return _Selection(tuple(sorted(tagged | examples)), frozenset(examples))


def _targets(copy: Path, req: str, files: Sequence[str]) -> dict[str, tuple[str, list[Mutant]]]:
    done = _process([sys.executable, "-I", "-c", _TARGETS, *files], copy, _environment())
    if done is not None and done.returncode == 0:
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError):
            data = json.loads(done.stdout)
            if data.keys() == set(files):
                return {path: (text, _variants(copy, path, text, names, req)) for path, (text, names) in data.items()}
    raise EvidenceError(f"evidence: mutmut could not confirm mutation targets for {req}, so its run is incomplete")


def _inside(mutant: Mutant, regions: Iterable[Region]) -> bool:
    return any(region.holds(mutant.path, mutant.line) for region in regions)


class _Part(NamedTuple):
    copy: Path
    observer: Path
    names: frozenset[str]
    command: list[str]
    env: dict[str, str]


@dataclass(frozen=True)
class _Lines:
    holders: Mapping[str, list[str]]
    counted_for: Mapping[str, list[str]]

    @classmethod
    def of(cls, mutants: Sequence[Mutant], owners: Mapping[str, _Owner], effort: _Effort) -> "_Lines":
        holders, counted_for = {}, {}
        places: dict[tuple[str, int], list[str]] = {}
        for mutant in mutants:
            place = mutant.path, mutant.line
            if place not in places:
                places[place] = [req for req, owner in owners.items() if _inside(mutant, owner.regions)]
            holders[mutant.key] = places[place]
            could_be_marked = places[place] and effort.marked_fingerprints
            marked = could_be_marked and _from_root(effort.folder, mutant).fingerprint in effort.marked_fingerprints
            counted_for[mutant.key] = [] if marked else places[place]
        return cls(holders, counted_for)

    def survivors(self, mutants: Iterable[Mutant]) -> Counter[str]:
        return Counter(req for each in mutants if each.code in _SURVIVING for req in self.counted_for[each.key])


class _Try(NamedTuple):
    name: str
    reqs: frozenset[str]
    code: int


def _campaign(tree: Path, owners: Mapping[str, _Owner], selection: _Selection) -> _Found:
    copy = tree / selection.effort.folder
    measured = [req for req, owner in owners.items() if owner.regions]
    label = _named(measured)
    files = sorted({region.path for req in measured for region in owners[req].regions})
    plugin = f"earnest_observer_{uuid4().hex}"
    _configure(copy, files, selection.nodes, ("-p", plugin))
    targets = _targets(copy, label, files)
    held = _Lines.of([each for _, mutants in targets.values() for each in mutants], owners, selection.effort)
    wanted = [each for _, mutants in targets.values() for each in mutants if held.holders[each.key]]
    if not wanted:
        return _Found()
    parts = _parts(tree, plugin, wanted, (owners, held), selection)
    _mutate(parts, label, files, selection.effort.time_limit * len(measured))
    found: list[Mutant] = []
    tries: list[_Try] = []
    for part in parts:
        found += _proven(_tried(part, targets), part.observer)
        tries += _tries(part)
        _check_campaign(part.copy, label, selection.nodes, exact=selection.exact)
    _conclusive_survivors(found)
    _require_reasons(found, held, selection.effort.survivor_limit)
    own = _own(found, tries, held)
    found.sort(key=lambda mutant: (mutant.path, mutant.line, mutant.key))
    folder = selection.effort.folder
    return _Found(
        [replace(_from_root(folder, each), subject=req) for each in found for req in held.holders[each.key]], own
    )


def _named(reqs: Sequence[str]) -> str:
    shown = 3
    more = f" and {len(reqs) - shown} more" if len(reqs) > shown else ""
    return ", ".join(reqs[:shown]) + more


def _require_reasons(found: Sequence[Mutant], held: _Lines, limit: int) -> None:
    survivors = held.survivors(found)
    for mutant in found:
        reqs = held.holders[mutant.key]
        all_failed = (
            bool(limit) and held.counted_for[mutant.key] == reqs and all(survivors[req] >= limit for req in reqs)
        )
        if mutant.code == _UNTRIED and not all_failed:
            raise EvidenceError(
                f"evidence: the mutation run left out {mutant.key} at {mutant.path}:{mutant.line} although"
                f" {_named(reqs)} had not failed yet, so its run is incomplete"
            )


def _tries(part: _Part) -> list[_Try]:
    try:
        rows = (part.observer / "tries").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    return [_Try(name, frozenset(reqs), code) for name, reqs, code in map(json.loads, rows)]


def _own(found: Sequence[Mutant], tries: Sequence[_Try], held: _Lines) -> dict[str, bool]:
    mutants = {mutant.key: mutant for mutant in found}
    _conclusive_survivors(replace(mutants[each.name], code=each.code) for each in tries)
    killed = {key for key, mutant in mutants.items() if mutant.code in _KILLED}
    if {each.name for each in tries if each.code in _KILLED} != killed:
        raise EvidenceError(
            "evidence: the runs of the mutants do not fit mutmut's results, so the mutation run is incomplete"
        )
    caught: set[str] = set()
    seen: set[tuple[str, str]] = set()
    for each in tries:
        seen.update((each.name, req) for req in each.reqs)
        if each.code in _KILLED:
            caught.update(each.reqs.intersection(held.holders[each.name]))
    own = dict.fromkeys(caught, True)
    survivors = held.survivors(found)
    for key in killed:
        for req in held.holders[key]:
            if req in caught or survivors[req]:
                continue
            if (key, req) not in seen:
                raise EvidenceError(
                    f"evidence: the own tests of {req} did not run on {key}, so the mutation run is incomplete"
                )
            own[req] = False
    return own


def _shares(wanted: Sequence[Mutant], workers: int) -> list[list[Mutant]]:
    size = -(-len(wanted) // workers)
    functions: dict[tuple[str, str], list[Mutant]] = {}
    for mutant in wanted:
        functions.setdefault((mutant.path, mutant.key.rpartition("__mutmut_")[0]), []).append(mutant)
    pieces = [each[at : at + size] for each in functions.values() for at in range(0, len(each), size)]
    shares: list[list[Mutant]] = [[] for _ in range(workers)]
    for piece in sorted(pieces, key=len, reverse=True):
        min(shares, key=len).extend(piece)
    return [share for share in shares if share]


def _parts(
    tree: Path,
    plugin: str,
    wanted: Sequence[Mutant],
    holders: tuple[Mapping[str, _Owner], _Lines],
    selection: _Selection,
) -> list[_Part]:
    effort = selection.effort
    owners, held = holders
    shares = _shares(wanted, effort.workers)
    trees = [tree, *(tree.parent / str(at) / "tree" for at in range(1, len(shares)))]
    for other in trees[1:]:
        shutil.copytree(tree, other)
    tests = {
        req: {"functions": sorted(set(owner.tests.nodes) - owner.tests.exact), "exact": sorted(owner.tests.exact)}
        for req, owner in owners.items()
    }
    parts: list[_Part] = []
    for share, own in zip(shares, trees, strict=True):
        place = own / effort.folder
        observer = own.parent / plugin
        observer.mkdir()
        shutil.copyfile(_OBSERVER, observer / f"{plugin}.py")
        runner = shutil.copyfile(_RUNNER, observer / f"{plugin}_mutmut.py")
        names = [mutant.key for mutant in share]
        order = {
            "lines": {name: held.holders[name] for name in names},
            "counts": {name: held.counted_for[name] for name in names},
            "tests": tests,
            "surviving": sorted(_SURVIVING),
            "killed": sorted(_KILLED),
            "unproven": _NO_FAILURE,
            "limit": effort.survivor_limit,
            "folder": str(observer),
            "shared": str(tree.parent / plugin),
        }
        (observer / "order.json").write_text(json.dumps(order), encoding="utf-8")
        entries = [_moved(entry, tree, own) for entry in selection.pythonpath]
        for entry in entries:
            if Path(entry).is_relative_to(place / "mutants"):
                Path(entry).mkdir(parents=True, exist_ok=True)  # Python skips for good a path it first finds missing
        env = _environment()
        env["PYTHONPATH"] = os.pathsep.join((str(observer), *entries))
        # `-I` would also ignore the `PYTHON*` variables that the original pytest run sees, hence `-P` and `-s`.
        # `-u` keeps an error after what was printed before it.
        command = [sys.executable, "-P", "-s", "-u", str(runner), str(observer / "order.json")]
        parts.append(_Part(place, observer, frozenset(names), command, env))
    return parts


def _mutate(parts: Sequence[_Part], req: str, files: Sequence[str], time_limit: float) -> None:
    started = time.monotonic()
    children: list[subprocess.Popen[bytes]] = []
    with contextlib.ExitStack() as folders:
        try:
            for part in parts:
                # A user's pytest runs delete old folders in one shared place, where two deleting the same one can fail.
                temporary = folders.enter_context(PrivateFolder(CAMPAIGN_PREFIX))
                env = part.env | {"PYTEST_DEBUG_TEMPROOT": temporary}
                if len(parts) > 1:
                    env["TMPDIR"] = temporary
                with (part.observer / "output").open("wb") as output:
                    children.append(_spawn(part.command, part.copy, env, output, subprocess.STDOUT))
            last = [(started, _progress(part, files)) for part in parts]
            while running := [at for at, child in enumerate(children) if child.returncode is None]:
                for at in running:
                    try:
                        status = children[at].wait(timeout=_POLL)
                    except subprocess.TimeoutExpired:
                        now, progress = time.monotonic(), _progress(parts[at], files)
                        if progress != last[at][1]:
                            last[at] = now, progress
                        _require_time(req, now - last[at][0], now - started, time_limit)
                        continue
                    _end(children[at])  # at once, before a new process group can have its number
                    if status != 0:  # a completed mutmut 3.8 campaign returns zero even with survivors
                        msg = f"evidence: mutmut exited with {status} for {req}, so its run is incomplete"
                        raise EvidenceError(msg + _last_lines(parts[at].observer / "output"))
        finally:
            for child in children:
                if child.returncode is None:
                    _end(child)


def _end(child: subprocess.Popen[bytes]) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):  # macOS refuses a group of ended processes
        os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def _last_lines(output: Path) -> str:
    with output.open("rb") as file:
        file.seek(max(0, output.stat().st_size - 2000))
        text = file.read().decode(errors="replace").replace("\r\n", "\n")
    lines = [line.rpartition("\r")[2] for line in text.split("\n") if line.strip()][-10:]  # a spinner's last state
    return "\n  ".join([":", *map(judge.escaped, lines)]) if lines else ""


def _progress(part: _Part, files: Sequence[str]) -> list[int]:
    own = (part.observer / name for name in ("finished", "unchanged"))
    results = (*own, *(part.copy / "mutants" / f"{path}.meta" for path in files))
    return [result.stat().st_mtime_ns for result in results if result.exists()]


def _require_time(req: str, idle: float, total: float, time_limit: float) -> None:
    if idle > RUN_TIMEOUT:
        msg = f"evidence: the mutmut run timed out for {req}: it finished no test and no mutant for {RUN_TIMEOUT} s"
    elif total > time_limit:
        msg = (
            f"evidence: the mutmut run timed out for {req}: it took more than {time_limit} s in total. Speed up the"
            f" tests, or raise `workers` or `time_limit` under `[mutation]` in {adapters.SETTINGS}"
        )
    else:
        return
    raise EvidenceError(msg)


def _proven(found: Sequence[Mutant], observer: Path) -> list[Mutant]:
    # Exit 1 alone proves nothing: a pytest hook, `conftest.py` or the tested code can end the run with it.
    try:
        seen_failures = set((observer / "failures").read_text(encoding="utf-8").split("\n"))
    except (OSError, ValueError):
        seen_failures = set()
    return [
        replace(mutant, code=_NO_FAILURE)
        if mutant.code in _KILLED and f"{observer.name} {mutant.key}" not in seen_failures
        else mutant
        for mutant in found
    ]


def _check_campaign(copy: Path, req: str, tests: Sequence[str], *, exact: frozenset[str] = frozenset()) -> None:
    try:
        stats = json.loads((copy / "mutants" / "mutmut-stats.json").read_text(encoding="utf-8"))
        durations = stats["duration_by_test"]
        if isinstance(durations, dict) and exact.issubset(durations):
            ordinary = {test_name(node) for node in durations.keys() - exact}
            if ordinary == set(tests) - exact:
                return
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise EvidenceError(f"evidence: mutmut did not confirm the linked test scope for {req}, so its run is incomplete")


def _tool() -> str:
    try:
        own = version("mutmut")
    except PackageNotFoundError:
        raise EvidenceError("evidence: mutmut is not installed") from None
    if own.split(".")[0] != MUTMUT_MAJOR:
        raise EvidenceError(f"evidence: mutmut {own} is not mutmut {MUTMUT_MAJOR}, whose results Earnest reads")
    try:
        done = _process([sys.executable, "-I", "-c", _VERSION], None, _environment())
    except OSError:
        done = None
    there = done.stdout.decode(errors="replace").strip() if done is not None and done.returncode == 0 else "missing"
    if there != own:
        raise EvidenceError(f"evidence: mutmut under {sys.executable} is {there}, not the {own} that Earnest reads")
    return f"mutmut {own}"


def _project_paths(root: Path, *, inputs_only: bool = False, scope: str = "main") -> list[str]:
    mutmut_results = adapters.mutmut_folders(root)

    def left_out(folder: Path) -> bool:
        return (
            (folder.parent == root and folder.name.startswith(".") and folder.name != ".github")
            or folder.name in {"node_modules", "__pycache__"}
            or folder in mutmut_results  # mutmut would reuse a hand-run's results by their mtimes
            or adapters.is_virtual_environment(folder)
            or (folder / ".git").exists()
            or (folder / "CACHEDIR.TAG").is_file()
        )

    for folder in ("openspec", "openspec/specs"):
        _verify_link(root, folder)
    active_specs = set(specs.main_paths(root))
    if scope != "main":
        if not scope.startswith("change:"):
            raise EvidenceError(f"evidence: invalid scope {scope!r}")
        active_specs.update(specs.change_paths(root, scope.removeprefix("change:")))
    paths = adapters.walk(root, left_out)
    if inputs_only:
        paths = [path for path in paths if _input(Path(path), fixtures=True)]
    paths = sorted(active_specs.union(paths))
    for path in paths if inputs_only else active_specs:
        _verify_link(root, path, active_specs)
    return paths


def _verify_link(root: Path, path: str, active: set[str] | None = None) -> None:
    file = root / path
    if not file.is_symlink() or (active is not None and path not in active and not file.is_file()):
        return
    target = file.resolve()
    base = root.resolve()
    reason = "outside the project"
    if target.is_relative_to(base):
        relative = target.relative_to(base)
        visible = not any(part.startswith(".") for part in relative.parts)
        if active is None or relative.as_posix() in active or _input(relative, fixtures=visible and path not in active):
            return
        if path in active and relative.suffix == ".md" and visible and target.is_file():
            return
        if not visible:
            reason = "into a hidden folder or to a hidden file"
        elif path in active:
            reason = "to no `.md` file"
        else:
            reason = "to a file that is not a bound input"
    raise EvidenceError(f"evidence: cannot verify linked input {path}: the link leads {reason}")


def _input(path: Path, *, fixtures: bool = False) -> bool:
    folders = path.parts[:-1]
    if {"build", "dist", ".earnest", ".pytest_cache", ".ruff_cache", ".mypy_cache"}.intersection(folders):
        return False
    if path.name.startswith(".env"):
        return False
    if path.suffix in {".py", ".ts", ".tsx", ".mts", ".cts", ".feature"} or path.name in {
        ".coveragerc",
        "pyproject.toml",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "setup.cfg",
        "tox.ini",
    }:
        return True
    return (
        fixtures
        and not path.name.startswith(".")
        and all(not parent.name.startswith(".") or "fixtures" in parent.parent.parts for parent in path.parents)
        and not {"reports", "coverage", "htmlcov", "secrets"}.intersection(folders)
        and path.name not in {"coverage.json", "coverage.xml", "junit.xml", "outcomes.jsonl"}
        and path.stem.casefold() not in {"credentials", "secret", "secrets", "token", "id_rsa", "id_ed25519"}
        and path.suffix.casefold() not in {".pyc", ".pyo", ".log", ".sarif", ".key", ".pem", ".p12", ".pfx"}
    )


def input_version(root: Path, scope: str = "main") -> str:
    """Bind sorted relative paths and file contents, identically in a project and its temporary copy."""
    inputs = []
    for path in _project_paths(root, inputs_only=True, scope=scope):
        file = root / path
        if file.is_file():
            inputs.append((path, digest(file.read_bytes())))
    return digest(canonical(inputs).encode("ascii"))


def verify_inputs(root: Path, version: str, scope: str = "main") -> None:
    """Reject an edit made after the initial inventory, including an edit to the measured copy."""
    msg = "evidence: project inputs changed during the check"
    try:
        current = input_version(root, scope)
    except specs.SpecsError as error:
        raise EvidenceError(f"{msg}: {error}") from error
    if current != version:
        raise EvidenceError(msg)


def _copy(root: Path, copy: Path, scope: str = "main") -> Path:
    paths = _project_paths(root, scope=scope)
    base = root.resolve()
    copy.mkdir()
    for path in paths:
        file = root / path
        # a worktree's `.git` file leads Git back to the real repository
        if not file.is_file() or path == ".git" or file.name == ".env":
            continue
        if file.is_symlink():
            file = file.resolve()
            if not file.is_relative_to(base):
                continue
        (copy / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, copy / path)
    return copy


class _CaseSensitiveConfig(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _configure(copy: Path, files: Sequence[str], tests: Sequence[str], options: Sequence[str] = ()) -> None:
    try:
        tool = tomllib.loads((copy / "pyproject.toml").read_text(encoding="utf-8")).get("tool", {})
    except (OSError, tomllib.TOMLDecodeError):
        tool = {}
    except UnicodeDecodeError as error:
        raise EvidenceError(f"evidence: pyproject.toml is not UTF-8, so [tool.mutmut] cannot be looked for ({error})")  # noqa: B904
    if not isinstance(tool, dict):
        raise EvidenceError("evidence: pyproject.toml's tool is not a table, so [tool.mutmut] cannot be looked for")
    # mutmut reads `setup.cfg` only without a `[tool.mutmut]`.
    own = "mutmut" in tool
    if own:
        raise EvidenceError(
            "evidence: pyproject.toml has its own [tool.mutmut], which mutmut would read instead of Earnest's"
        )
    config = _CaseSensitiveConfig(interpolation=None)
    try:
        config.read(copy / "setup.cfg", encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError) as error:
        raise EvidenceError(  # noqa: B904
            f"evidence: setup.cfg cannot be read, so mutmut's section cannot be merged into it ({error})"
        )
    if config.has_section("mutmut"):
        raise EvidenceError("evidence: setup.cfg has its own [mutmut], which Earnest's section would replace")
    # mutmut always copies `setup.cfg`, so it need not be among the entries when only the section below creates it.
    entries = sorted(path.name for path in copy.iterdir())
    if any("\n" in value or "\r" in value for value in (*files, *entries, *tests)):
        raise EvidenceError("evidence: mutmut cannot represent a path containing a line break")
    # mutmut reads lists one line at a time, with interpolation on.
    config["mutmut"] = {
        "source_paths": ("\n" + "\n".join(files)).replace("%", "%%"),
        "also_copy": ("\n" + "\n".join(entries)).replace("%", "%%"),
        "pytest_add_cli_args": "".join(f"\n{option}" for option in options),
        "pytest_add_cli_args_test_selection": "".join(f"\n./{node}" for node in tests).replace("%", "%%"),
    }
    with (copy / "setup.cfg").open("w", encoding="utf-8") as out:
        config.write(out)


def junit_suite(report: Path) -> ET.Element:
    """Read the single xunit1 suite written by pytest, with or without its wrapper."""
    try:
        suite = ET.parse(report).getroot()  # noqa: S314
    except (OSError, ET.ParseError, ValueError, LookupError) as error:
        raise EvidenceError(f"evidence: cannot read collected test paths from JUnit report ({error})")  # noqa: B904
    if suite.tag == "testsuites" and len(suite) == 1:
        suite = suite[0]
    if suite.tag != "testsuite" or any(child.tag not in {"testcase", "properties"} for child in suite):
        raise EvidenceError("evidence: cannot read collected test paths from JUnit report: expected one pytest suite")
    return suite


def _variants(copy: Path, path: str, text: str, keys: Sequence[str], req: str) -> list[Mutant]:
    variants, lines = _functions(text), text.split("\n")
    original = _functions((copy / path).read_text(encoding="utf-8"))
    # mutmut 3.8 qualifies each name with its module and encodes the class in the method name.
    module = path.removesuffix(".py").replace("/", ".").removeprefix("src.")
    generated = [
        f"{module}.{node.name}".replace(".__init__.", ".")
        for name, node in variants.items()
        if name not in original and re.search(r"__mutmut_\d+$", node.name)
    ]
    if sorted(keys) != sorted(generated):
        raise EvidenceError(
            f"evidence: mutmut's names for {path} do not match the generated variants, so its run is incomplete"
        )
    found = []
    for key in keys:
        change = _change(original, variants, lines, key)
        found.append(Mutant(path, _changed_line(change), key, None, req, change))
    return found


def _tried(part: _Part, targets: Mapping[str, tuple[str, Sequence[Mutant]]]) -> list[Mutant]:
    stopped = part.observer / "stopped"
    left_out = set(stopped.read_text(encoding="utf-8").splitlines()) if stopped.exists() else set()
    found = []
    for path, (text, mutants) in targets.items():
        try:
            results = json.loads((part.copy / "mutants" / f"{path}.meta").read_text(encoding="utf-8"))
            codes = {key: _code(code) for key, code in results["exit_code_by_key"].items()}
            generated = (part.copy / "mutants" / path).read_text(encoding="utf-8")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise EvidenceError(f"evidence: mutmut gave no readable result for {path}")  # noqa: B904
        unexpected = [
            key for key, code in codes.items() if (key not in part.names or key in left_out) and code is not None
        ]
        if generated != text or codes.keys() != {mutant.key for mutant in mutants} or unexpected:
            raise EvidenceError(
                f"evidence: mutmut results for {path} do not match the expected variants, so its run is incomplete"
            )
        found += [
            replace(mutant, code=_UNTRIED if mutant.key in left_out else codes[mutant.key])
            for mutant in mutants
            if mutant.key in part.names
        ]
    return found


def _code(code: object) -> int | None:
    if code is not None and (not isinstance(code, int) or isinstance(code, bool)):
        raise TypeError
    return code


def _functions(text: str) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    found: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    tree = parsed(text)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for inner in node.body:
                if isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{inner.name}"] = inner
    return found


def _function(key: str) -> tuple[str, str]:
    base = key.rpartition(".")[2].rpartition("__mutmut_")[0]
    if base.startswith(f"x{_MUTMUT_CLASS_SEPARATOR}"):  # a method, `x<click>Class<click>method`
        owner, method = base[2:].split(_MUTMUT_CLASS_SEPARATOR)  # mutmut refuses a name that holds its separator
        return f"{owner}.{method}", f"{owner}."
    return base.removeprefix("x_"), ""


def _change(
    original: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    variants: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    lines: Sequence[str],
    key: str,
) -> Change:
    name = key.rpartition(".")[2]
    base = name.rpartition("__mutmut_")[0]
    qualified, prefix = _function(key)

    def text(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        head, *rest = lines[node.lineno - 1 : node.end_lineno or node.lineno]
        return "\n".join([head.replace(node.name, original[qualified].name, 1), *rest])

    unchanged, changed = text(variants[f"{prefix}{base}__mutmut_orig"]), text(variants[prefix + name])
    return Change(qualified, original[qualified].lineno, unchanged, changed)


def _changed_line(change: Change) -> int:
    unchanged, changed = change.original.split("\n"), change.mutated.split("\n")
    return change.first + len(list(takewhile(bool, map(eq, changed, unchanged))))


def evidence_failed(root: Path, index: Index, found: Evidence) -> list[Finding]:
    """Return the `evidence-failed` findings of an evidence result, by the Region rule and mutmut's statuses."""
    return [
        *_mutant_findings(counted(index, found.mutants), found.doubts),
        *_untried_findings(found.mutants),
        *_own_findings(found),
        *_test_findings(root, index, found.failing),
    ]


def entries(
    root: Path, index: Index, levels: Mapping[str, str], found: Evidence, failed: Iterable[Finding]
) -> dict[str, dict[str, object]]:
    """Return the evidence entry of each requirement with a covered region in a measured file."""
    against = {each.subject for each in failed}
    unchecked = {each.subject for each in found.unchecked}
    kept: dict[str, dict[str, object]] = {}
    source = _KeyInputs(root, index, found.tool)
    for req, (item, code) in _reached(index, levels).items():
        tested = found.inputs.get(req)
        if tested is not None:
            _verified_key(source, item, tested)
        if req in against:
            result = "failed"
        elif req not in unchecked and levels.get(req) == "judged" and found.own.get(req) and _killed(code, found, req):
            result = "passed"
        else:
            continue
        kept[req] = {"key": source.marked(tested or source.key(item), found.equivalents.get(req, {})), "result": result}
    return kept


def _verified_key(source: "_KeyInputs", item: Item, expected: Mapping[str, object]) -> None:
    with contextlib.suppress(FileNotFoundError):
        if source.key(item) == expected:
            return
    raise EvidenceError(
        f"evidence: the code or tests for {item.id} changed during the mutation run, so its run is incomplete"
    )


def _no_mutate_lines(path: Path, source: str) -> dict[int, set[int]]:
    if "# pragma:" not in source or "no mutate" not in source or _without_no_mutate(source) == source:
        return {}
    # Load the pinned visitor only for Python pragmas. Its get_ignored_lines wrapper reads project settings.
    import libcst as cst  # noqa: PLC0415
    from mutmut.mutation.pragma_handling import PragmaParseError, PragmaVisitor  # noqa: PLC0415

    visitor = PragmaVisitor(str(path))
    try:
        wrapper = cst.MetadataWrapper(cst.parse_module(source), unsafe_skip_copy=True)
        wrapper.visit(visitor)
    except (PragmaParseError, cst.ParserSyntaxError, cst.CSTValidationError) as exc:
        raise EvidenceError(f"evidence: cannot read mutation pragmas in {path}: {exc}") from exc
    # A mutation can delete part of an expression or statement. mutmut omits it if that part has an
    # ignored line, even when only the enclosing node's first line is measured.
    ignored = visitor.no_mutate_lines | visitor.ignore_node_lines
    affected = {line: {line} for line in ignored}
    for node, span in wrapper.resolve(cst.metadata.PositionProvider).items():
        # Of the compound statements, only a match can lose a child in mutmut 3.8.
        if not isinstance(node, cst.BaseExpression | cst.BaseSmallStatement | cst.Match):
            continue
        first, last = span.start.line, span.end.line
        if first < last and (inside := ignored.intersection(range(first + 1, last + 1))):
            affected.setdefault(first, set()).update(inside)
    return affected


def _python_lines(path: Path) -> list[bytes]:
    # Controls outside a measured range can change which mutants are tried inside it.
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
        source = io.StringIO(text, newline=None).read()
        _, skipped = _without_skipping_decorators(source)
        excluded = _excluded(source) if re.search(_NO_COVER_PATTERN, source) else []
        ignored = _no_mutate_lines(path, source)
    except (ImportError, ValueError, SyntaxError, tokenize.TokenError, NotPython, RecursionError) as exc:
        raise EvidenceError(f"evidence: cannot read mutation controls in {path}: {exc}") from exc

    lines = raw.split(b"\n")
    numbers = git_lines(text)
    # NUL cannot occur in Python source. Mark only affected lines, retaining the exact original bytes.
    decorated = {line for span, _ in skipped for line in span}
    for mark, affected in ((b"\0decorated", decorated), (b"\0no cover", excluded)):
        for line in affected:
            lines[numbers[line - 1] - 1] += mark
    for line, blocked in ignored.items():
        lines[numbers[line - 1] - 1] += b"\0no mutate" + str(sorted(blocked)).encode("ascii")
    return lines


def region_hash(root: Path, found: Sequence[Region], *, python: dict[str, list[bytes]] | None = None) -> str:
    """Hash each region's path, lines and text in order, including mutation controls for implementation code."""
    chunks: list[bytes] = []
    for region in sorted(found, key=lambda each: (each.path, each.first, each.last)):
        chunks.append(f"{region.path}:{region.first}-{region.last}\n".encode("utf-8", "surrogateescape"))
        if python is not None and region.path.endswith(".py"):
            if region.path not in python:
                python[region.path] = _python_lines(root / region.path)
            text = b"\n".join(python[region.path][region.first - 1 : region.last])
        else:
            text = judge.region_bytes(root, region)
        chunks.append(text + b"\n")
    return digest(b"".join(chunks))


class _Binding(NamedTuple):
    scenario: str
    example: int
    feature: str
    node: str
    paths: tuple[str, ...]


_BAD_BINDING = "evidence: missing or incompatible BDD binding for the current scenarios"
_ROW = {"scenario": str, "example": int, "feature": str, "node": str, "paths": list, "digest": str}
_MALFORMED_CLAIM_ERRORS = (EvidenceError, OSError, KeyError, TypeError, AttributeError)


def _saved_binding(row: object) -> _Binding:
    if (
        not shaped(row, _ROW)
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"])
        or not all(isinstance(path, str) for path in row["paths"])
        or sorted(set(row["paths"])) != row["paths"]
    ):
        raise EvidenceError(_BAD_BINDING)
    return _Binding(row["scenario"], row["example"], row["feature"], row["node"], tuple(row["paths"]))


def _saved_bindings(value: object) -> list[_Binding]:
    if not isinstance(value, dict) or "bdd" not in value:
        return []
    raw = value["bdd"]
    if not isinstance(raw, list) or not raw:
        raise EvidenceError(_BAD_BINDING)
    return [_saved_binding(row) for row in raw]


def _binding_source(row: _Binding) -> bool:
    path = jest_runner.case_file(row.node, row.paths)
    case = row.node.removeprefix(path).removeprefix("::")
    suffixes = adapters.TYPESCRIPT if PurePosixPath(path).suffix in adapters.TYPESCRIPT else {".py"}
    return (
        bool(case.strip())
        and path in row.paths
        and not any(char in row.node for char in "\r\n\0")
        and row.feature.endswith(".feature")
        and all(PurePosixPath(source).suffix in suffixes for source in row.paths)
    )


def _bindings(index: Index, item: Item, saved: list[_Binding] | None = None) -> list[_Binding]:
    cases = {
        pair.scenario.id: pair.case
        for pair in index.pairing.pairs
        if pair.parent is not None and pair.parent.id == item.id
    }
    if cases and (len(cases) != len(item.scenario_ids) or not all(case.examples for case in cases.values())):
        raise EvidenceError(_BAD_BINDING)
    expected = sorted((str(scenario), row.line, case.path) for scenario, case in cases.items() for row in case.examples)
    if saved is None:
        saved = []
        for match in index.bdd_nodes:
            if match.owner != item.id:
                continue
            if match.scenario not in cases:
                raise EvidenceError(_BAD_BINDING)
            feature = cases[match.scenario].path
            saved.append(
                _Binding(str(match.scenario), match.example, feature, match.node, tuple(sorted(set(match.paths))))
            )
        saved.sort()
    if (
        [(row.scenario, row.example, row.feature) for row in saved] != expected
        or len({row.node for row in saved}) != len(saved)
        or not all(_binding_source(row) for row in saved)
    ):
        raise EvidenceError(_BAD_BINDING)
    return saved


@dataclass
class _KeyInputs:
    root: Path
    index: Index
    mutmut_tool: str | None
    original_project: Path | None = None
    _hashes: dict[str, str] = field(default_factory=dict, init=False)
    _python: dict[str, list[bytes]] = field(default_factory=dict, init=False)

    @cached_property
    def _lint_sources(self) -> frozenset[str]:
        def excluded(folder: Path) -> bool:
            return folder.name == "__pycache__" or (folder / ".git").exists() or (folder / "CACHEDIR.TAG").is_file()

        return frozenset(path for path in adapters.source_paths(self.root, exclude=excluded) if _input(Path(path)))

    @cached_property
    def _linked_tests_digest(self) -> str:
        items = [item for item in self.index.defined.values() if item.id.kind == "req"]
        found = [region for item in items for region in judge.regions(self.index, item, judge.KINDS["tested"])]
        cases = sorted(
            (str(pair.parent.id), str(pair.scenario.id), pair.case.path, [row.line for row in pair.case.examples])
            for pair in self.index.pairing.pairs
            if pair.parent is not None
        )
        return digest(canonical([region_hash(self.root, found), cases]).encode("ascii"))

    def _pool(self, rows: Sequence[_Binding], step_paths: Collection[str] | None) -> dict[str, object]:
        features = {pair.case.path for pair in self.index.pairing.pairs if pair.parent is not None}
        if step_paths is None:
            step_paths = {path for match in self.index.bdd_nodes for path in match.paths}
        sources = {path for path in step_paths if not path.endswith(".feature")}.union(*(row.paths for row in rows))
        files = [{"path": path, "digest": self._source(path)} for path in sorted(features | sources)]
        return {"tests": self._linked_tests_digest, "files": files}

    @cached_property
    def _packages(self) -> dict[str, str]:
        return jest_runner.identity(self.original_project or self.root)

    def _jest(self, item: Item, rows: Sequence[_Binding]) -> dict[str, object] | None:
        nodes = {row.node for row in rows if jest_runner.is_node(row.node, row.paths)}.union(
            jest_nodes(self.index, [item.id.key])
        )
        if not nodes:
            return None
        return {"rule": jest_runner.DETECTION_RULE_VERSION, "versions": dict(self._packages), "tests": sorted(nodes)}

    def file(self, path: str) -> Path | None:
        if path not in self._lint_sources or self.root.is_symlink():
            return None
        file = self.root
        for part in Path(path).parts:
            file /= part
            if file.is_symlink():
                return None
        return file if file.is_file() else None

    def _source(self, path: str) -> str:
        if path not in self._hashes:
            file = self.file(path)
            if file is None:
                raise EvidenceError(_BAD_BINDING)
            self._hashes[path] = digest(file.read_bytes())
        return self._hashes[path]

    def _record(self, row: _Binding) -> dict[str, object]:
        fields = {**row._asdict(), "paths": list(row.paths)}
        hashes = [self._source(path) for path in (row.feature, *row.paths)]
        return {**fields, "digest": digest(canonical([fields, hashes]).encode("ascii"))}

    def key(
        self,
        item: Item,
        code: Sequence[Region] | None = None,
        *,
        saved: list[_Binding] | None = None,
        pool: Collection[str] | None = None,
    ) -> dict[str, object]:
        rows = _bindings(self.index, item, saved)
        if code is None:
            code = judge.regions(self.index, item, judge.KINDS["implemented"])
        jest = self._jest(item, rows)
        name = self.mutmut_tool
        if jest is not None and not any(region.path.endswith(".py") for region in code):
            name = f"jest {self._packages['jest']}"
        if name is None:
            raise EvidenceError(f"evidence: mutmut is not installed, and the Python code of {item.id} needs it")
        result: dict[str, object] = {
            "regions": region_hash(self.root, code, python=self._python),
            "tests": region_hash(self.root, judge.regions(self.index, item, judge.KINDS["tested"])),
            "tool": name,
            "detection": _DETECTION,
            "pool": self._pool(rows, pool),
        }
        if self.index.scope != "main":
            result["scope"] = self.index.scope
        if rows:
            result["bdd"] = [self._record(row) for row in rows]
        if jest is not None:
            result["jest"] = jest
        return result

    def marked(self, key: dict[str, object], equivalents: Mapping[str, str]) -> dict[str, object]:
        rows = [
            {"mark": mark, "path": path, "digest": self._source(path)} for mark, path in sorted(equivalents.items())
        ]
        return {**key, "equivalents": rows} if rows else key


def _recorded_code(source: _KeyInputs, item: Item, entry: object, version: int) -> list[Region]:
    if (
        not isinstance(entry, dict)
        or not judge.compatible(entry, version, item, source.index.scope)
        or not matches_scenario_ids(entry, item)
    ):
        return []
    code = []
    for part in entry_parts(entry.get("regions")) or ():
        if part.type != "impl":
            continue
        if part.path.endswith(".feature") or source.file(part.path) is None:
            return []
        code.append(Region(item.id, part.path, part.first, part.last))
    return code


def keys(
    root: Path,
    index: Index,
    held: Mapping[str, Any],
    *,
    recorded: Mapping[str, Any],
    version: int,
) -> dict[str, dict[str, object]]:
    """Rehash current files at the measured locations of the saved evidence, for lint."""
    if not held:
        return {}
    source = _KeyInputs(root, index, tool())
    named = _all_saved_binding_paths(index, held)
    current = {}
    for item in index.defined.values():
        req = str(item.id)
        if req not in held:
            continue
        try:
            saved_key = held[req]["key"]
            rows = _saved_bindings(saved_key)
            pool = named.union(os.fspath(row["path"]) for row in saved_key["pool"]["files"])
            marks = _still_confirmed_marks(index, item, saved_key, recorded)
            code = _recorded_code(source, item, recorded["requirements"].get(req), version)
        except _MALFORMED_CLAIM_ERRORS:
            continue
        if code:
            with contextlib.suppress(EvidenceError, OSError):
                current[req] = source.marked(source.key(item, code, saved=rows, pool=pool), marks)
    return current


def _all_saved_binding_paths(index: Index, held: Mapping[str, Any]) -> set[str]:
    paths: set[str] = set()
    for item in index.defined.values():
        entry = held.get(str(item.id))
        key = entry.get("key") if isinstance(entry, dict) else None
        with contextlib.suppress(EvidenceError):
            paths.update(path for row in _saved_bindings(key) for path in row.paths)
    return paths


def _still_confirmed_marks(
    index: Index, item: Item, key: Mapping[str, Any], recorded: Mapping[str, object]
) -> dict[str, str]:
    marks = equivalent.fingerprints(index)
    return {
        row["mark"]: row["path"]
        for row in key.get("equivalents", [])
        if row["mark"] in marks
        and (saved := equivalent.confirmed(recorded, str(item.id), row["mark"]))
        and saved["path"] == row["path"]
    }


def merged(
    held: Mapping[str, dict[str, object]],
    fresh: Mapping[str, dict[str, object]],
    index: Index,
    levels: Mapping[str, str],
) -> dict[str, dict[str, object]]:
    """Return the evidence slot as a run leaves it: held, with the run's own requirements' entries replaced."""
    reached = _reached(index, levels)
    kept = {req: entry for req, entry in held.items() if req not in reached}
    for req, entry in fresh.items():
        previous = held.get(req, {})
        unchanged = all(previous.get(part) == entry[part] for part in ("key", "result"))
        kept[req] = {**previous, **entry} if unchanged else entry
    return kept


def _killed(code: Sequence[Region], found: Evidence, req: str) -> bool:
    return any(each.code in _KILLED and each.subject == req and _inside(each, code) for each in found.mutants)


def evidenced(
    levels: Mapping[str, str],
    held: Mapping[str, Mapping[str, object]],
    current: Mapping[str, Mapping[str, object]],
) -> dict[str, str]:
    """Return lint's levels with each traced requirement raised to evidenced whose entry passed under its current key."""

    def counts(req: str) -> bool:
        entry = held.get(req, {})
        return entry.get("result") == "passed" and req in current and entry.get("key") == current[req]

    return {req: "evidenced" if level == "traced" and counts(req) else level for req, level in levels.items()}


def credited(levels: Mapping[str, str], kept: Mapping[str, Mapping[str, object]]) -> dict[str, str]:
    """Return a check's levels with each requirement raised to evidenced whose entry from this run passed."""
    return {req: "evidenced" if kept.get(req, {}).get("result") == "passed" else level for req, level in levels.items()}


def _conclusive_survivors(mutants: Iterable[Mutant]) -> list[Mutant]:
    kept = []
    for mutant in mutants:
        if mutant.code in _SURVIVING:
            kept.append(mutant)
        elif mutant.code not in _KILLED | {_UNTRIED}:
            status = _INCOMPLETE.get(mutant.code, f"the exit code {mutant.code}, which mutmut does not list")
            raise EvidenceError(
                f"evidence: mutmut left {mutant.key} at {mutant.path}:{mutant.line} {status}, so its run is incomplete"
            )
    return kept


def counted(index: Index, mutants: Iterable[Mutant]) -> list[Mutant]:
    """Return the survivors that count against their requirement: those within its measured code."""
    code = _covered(index)
    return [
        each for each in _conclusive_survivors(mutants) if each.subject in code and _inside(each, code[each.subject][1])
    ]


def _mutant_findings(survivors: Iterable[Mutant], doubts: Mapping[tuple[str, str], str]) -> list[Finding]:
    lines: dict[tuple[str, int, str], list[Mutant]] = {}
    for mutant in survivors:
        lines.setdefault((mutant.path, mutant.line, mutant.subject), []).append(mutant)
    return [
        _failed(
            path,
            line,
            req,
            f"the mutant {', '.join(map(_short, found))} survives the tests of every requirement: add a test that kills it"
            + "".join(_shown(mutant, doubts.get((req, mutant.fingerprint))) for mutant in found if mutant.change),
        )
        for (path, line, req), found in sorted(lines.items())
    ]


def _untried_findings(mutants: Iterable[Mutant]) -> list[Finding]:
    untried: dict[str, list[tuple[str, int]]] = {}
    for mutant in mutants:
        if mutant.code == _UNTRIED:
            untried.setdefault(mutant.subject, []).append((mutant.path, mutant.line))
    cause = (
        f"measured mutants not tried, because {SURVIVOR_LIMIT} others that survived failed the requirement:"
        " run `earnest check --all-mutants` for the full list"
    )
    return [_failed(*min(places), req, f"{len(places)} {cause}") for req, places in untried.items()]


def _own_findings(found: Evidence) -> list[Finding]:
    findings = []
    for req in sorted(req for req, caught in found.own.items() if not caught):
        places = [(each.path, each.line) for each in found.mutants if each.subject == req and each.code in _KILLED]
        cause = (
            f"its own linked tests catch none of the {len(places)} mutants in its measured code that the tests of other"
            " requirements catch, so nothing shows that they check it: make one of them fail when this code is wrong"
        )
        findings.append(_failed(*min(places), req, cause))
    return findings


def _short(mutant: Mutant) -> str:
    return mutant.key.rpartition(".")[2]


def _shown(mutant: Mutant, doubt: str | None) -> str:
    before, after = map(judge.escaped, mutant.edit)
    advice = doubt or (
        "if both always behave the same, put this line with your reason into the requirement's text and the judge checks"
        " it, once for every requirement that measures this code:"
        f" `**Equivalent**: {mutant.subject} at {mutant.fingerprint}, <reason>`"
    )
    return f"; {_short(mutant)} turns `{before}` into `{after}`: {advice}"


def _test_findings(root: Path, index: Index, failing: Collection[str]) -> list[Finding]:
    if not failing:
        return []
    nearest: dict[tuple[str, tuple[str, int]], Link] = {}
    tagged = _test_tags(root, index, _req_keys(index))
    for link, nodes in sorted(tagged, key=lambda pair: (pair[0].path, pair[0].line)):
        for node in set(nodes) & set(failing):
            nearest[node, link.target.key] = link
    tags: dict[Link, list[str]] = {}
    for (node, _), link in sorted(nearest.items()):
        tags.setdefault(link, []).append(node)
    return [
        _failed(
            link.path,
            link.line,
            str(index.defined[link.target.key].id),
            f"its test {', '.join(nodes)} fails on the unmutated code: fix the test or the code",
        )
        for link, nodes in tags.items()
    ]


def _failed(path: str, line: int, req: str, cause: str) -> Finding:
    return Finding(path, line, "earnest/evidence-failed", req, evidence_message(req, path, line, cause))
