"""Evidence: the linked pytest and Jest tests and the changes `earnest check` runs, and what they leave in the record."""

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
from functools import cached_property
from importlib.metadata import PackageNotFoundError, version
from itertools import takewhile
from operator import eq
from pathlib import Path, PurePosixPath
from typing import Literal, NamedTuple, NoReturn, TypedDict
from uuid import uuid4

from coverage.config import DEFAULT_EXCLUDE
from coverage.parser import PythonParser

from earnest import adapters, jest_runner, judge, specs, structural
from earnest.collection import Collected, Starts, git_lines
from earnest.index import BddExample, BddPair, Id, Index, Item, Link, Region, digest
from earnest.judge import equivalent
from earnest.judge.change import entry_parts, matches_scenario_ids
from earnest.reporter import Finding, canonical, evidence_message


# The variables of a test run that is already going, which would steer the evidence run into that run's data and options.
_INHERITED = ("PYTEST_", "COV_CORE_", "COVERAGE_")

# Seconds a run may take, generous for a slow suite, so a hanging test cannot hang the gate. The original pytest run may
# take them for each test phase, up to ORIGINAL_TIMEOUT. A mutation run may take them for each test and mutant, up to the
# total of its requirements.
RUN_TIMEOUT = 900
ORIGINAL_TIMEOUT = 4 * 60 * 60
MUTATION_TIMEOUT = 4 * 60 * 60
SURVIVOR_LIMIT = 20  # this many survivors fail a requirement as surely as all of them, and each reruns all its tests
_POLL = 0.5  # seconds between two looks at a mutation run or at the original run
# The names of the runs' temporary folders. A Unix socket below tmp_path has a short limit on its path. A campaign's
# pytest folders reach `pytest-10` and beyond, so its name stays at least 3 characters shorter than the original run's.
# Else a path that just fits in the original run fails under a mutation, and counts as a detected mutation.
ORIGINAL_PREFIX = "earn-"
CAMPAIGN_PREFIX = "m-"
_TEST_TYPES = frozenset({"utest", "itest"})
_DEF = re.compile(r"([ \t]*)(?:async[ \t]+)?def[ \t]+(test\w*)[ \t]*\(")
_CLASS = re.compile(r"class[ \t]+(Test\w*)\b")
MUTMUT_MAJOR = "3"  # the major whose result format the reader parses
_DETECTION = "linked-test-failure-v8"
_NO_COVER = DEFAULT_EXCLUDE[0]  # coverage's pattern of `# pragma: no cover`
_CLICK = "\u01c1"  # mutmut's separator of class and method in a mutant's name (U+01C1)
_VERSION = "import importlib.metadata as m; print(m.version('mutmut'))"
# mutmut reads and caches settings from the current project. Use the campaign's interpreter and copy.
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
# Ask mutmut itself which measured lines gain a mutant without the pragma comments, and then without the decorators too.
# Taking those away never takes a mutant away, so a line with more mutants than before is such a line.
_HIDDEN = """
import json
from collections import Counter
from pathlib import Path
import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider
from mutmut.mutation.file_mutation import create_mutations

def mutated(source, lines):
    # the mutants that mutmut makes, counted by the line of the code that each one changes
    module, mutations, _, _ = create_mutations("source.py", source, covered_lines=set(lines))
    at = MetadataWrapper(module, unsafe_skip_copy=True).resolve(PositionProvider)
    return Counter(at[each.original_node].start.line for each in mutations
                   if isinstance(each.contained_by_top_level_function, cst.FunctionDef))

found = {}
for path, (lines, excluded, *versions) in json.loads(Path("files.json").read_text(encoding="utf-8")).items():
    real, unmarked, bare = (mutated(each, lines) for each in versions)
    found[path] = [sorted(unmarked - real), sorted(set(real) & set(excluded)), sorted(bare - unmarked)]
print(json.dumps(found))
"""
# mutmut 3.8's `status_by_exit_code`, read once: no test killed the mutant, or a test or the type check stopped it
_SURVIVING = frozenset({0, 5, 33})  # survived, no tests
# Only a failed executable test proves detection. mutmut also labels pytest's internal error (3) a kill.
_KILLED = frozenset({1})
_NO_FAILURE = 256  # Earnest's own, above any exit code: the run ended with 1, but no test of it reported a failure
_UNTRIED = 257  # Earnest's own too: each requirement of this measured mutant had failed, so the run left it out
_OBSERVER = Path(__file__).with_name("mutmut_observer.py")
_RUNNER = Path(__file__).with_name("mutmut_runner.py")
_INCOMPLETE: dict[int | None, str] = {
    -9: "segfault",
    -11: "segfault",
    34: "skipped",  # mutmut only lists it. Here a test process must have ended itself with it
    35: "suspicious",
    2: "interrupted",
    3: "pytest internal error",
    37: "caught by type check",
    _NO_FAILURE: "stopped with exit 1 although no test reported a failure (a pytest hook, `conftest.py`, the collection or"
    " an exit of the process ended it: check this code in a test or a fixture instead)",
    **dict.fromkeys((36, 24, -24, 152, 255), "timeout"),
    None: "not checked",
}


def _environment() -> dict[str, str]:
    """Return Earnest's environment less the variables of a test run already going, for the runs Earnest starts."""
    return {name: value for name, value in os.environ.items() if not name.startswith(_INHERITED)}


class PrivateFolder:
    """Make a temporary folder for the block, and then delete as much of it as Python can.

    What the tests leave in it can make the deletion raise, despite `ignore_cleanup_errors`. That changes no result.
    A class, since mutmut changes nothing in a `contextlib.contextmanager` function.
    """

    def __init__(self, prefix: str) -> None:
        """Name the start of the folder's name."""
        self._prefix = prefix

    def __enter__(self) -> str:
        """Make the folder and return its path."""
        self._folder = tempfile.TemporaryDirectory(prefix=self._prefix, ignore_cleanup_errors=True)
        return self._folder.name

    def __exit__(self, *error: object) -> None:
        """Delete the folder. An error of the block goes on to the caller."""
        with contextlib.suppress(OSError, RecursionError):
            self._folder.cleanup()


def _refuse_setting(reason: str) -> NoReturn:
    msg = f"evidence: {adapters.SETTINGS}: {reason}"
    raise EvidenceError(msg)


class Settings(NamedTuple):
    """What `earnest.toml` can set: where the tests run, and how fast and how long mutants are tried."""

    folder: str = "."
    workers: int = 1
    time_limit: int = MUTATION_TIMEOUT


_SETTINGS = {"pytest": {"folder"}, "mutation": {"workers", "time_limit"}}


def settings(root: Path) -> Settings:
    """Read `earnest.toml`, whose absence leaves every setting at its default. No setting changes an evidence rule.

    Raises:
        EvidenceError: the file is a link, cannot be read, holds another setting, or a setting has a wrong value.
    """
    if (root / adapters.SETTINGS).is_symlink():  # a dangling one would else count as no file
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
    """Return the folder in which the project runs pytest, relative to root, and `.` when `earnest.toml` names none.

    Raises:
        EvidenceError: a setting is wrong, as for `settings`.
    """
    return settings(root).folder


def within(folder: str, name: str) -> str:
    """Name a file or a case from the test folder, for a tool that runs there.

    Raises:
        EvidenceError: the file lies outside the folder, where mutmut cannot change it.
    """
    if folder == ".":
        return name
    local = name.removeprefix(f"{folder}/")
    if local == name:
        msg = f"evidence: {name} lies outside {folder}, the folder in {adapters.SETTINGS}, so mutmut cannot use it"
        raise EvidenceError(msg)
    return local


def verify_mutable(root: Path, index: Index, levels: Mapping[str, str]) -> None:
    """Refuse measured code outside the test folder before the judge is asked, since no mutation check can follow.

    Raises:
        EvidenceError: a file that mutmut would have to change lies outside the folder.
    """
    folder = test_folder(root)
    for path in mutation_files(index, levels):
        within(folder, path)


def python_path(project: Path, copy: Path) -> list[str]:
    """Return the `PYTHONPATH` entries for a run in copy, resolving relative ones against project.

    An entry that names a part of project that copy holds moves into copy. Lines of the project itself would never count.
    """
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
    """Move a folder of the test folder's copy into the tree that mutmut changes, so that its mutants are imported."""
    return _moved(entry, tree, tree / "mutants") if Path(entry).is_dir() else entry


def _moved(entry: str, tree: Path, own: Path) -> str:
    path = Path(entry)
    return str(own / path.relative_to(tree)) if path.is_relative_to(tree) else entry


def _run(command: list[str], root: Path, env: Mapping[str, str]) -> int | None:
    """Run command as `_process` does, and return its exit code alone; None when it timed out."""
    done = _process(command, root, env)
    return None if done is None else done.returncode


def _process(
    command: list[str], root: Path | None, env: Mapping[str, str], over: Callable[[], bool] | None = None
) -> subprocess.CompletedProcess[bytes] | None:
    """Run command with no stdin, its output captured, for at most `RUN_TIMEOUT` seconds; None when it timed out.

    With over, that total does not apply: over is asked every `_POLL` seconds, and a true answer stops the run.
    The command runs in its own session, so a stop or an interrupt kills its whole process group, such as the workers
    mutmut forks, not the direct child alone.
    """
    with subprocess.Popen(  # noqa: S603
        command,
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as child:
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
    """Return the pytest node ids of the test functions in the regions of the test tags that name one of keys.

    Only Python test files give node ids: a `def test…` at the top of the file, or in a `class Test…`.
    """
    return sorted(
        {node for link, nodes in _test_tags(root, index, keys) if link.path.endswith(".py") for node in nodes}
    )


def jest_nodes(index: Index, keys: Collection[tuple[str, int]] | None = None) -> list[str]:
    """Return the Jest node names of the tagged tests, from the calls the index holds, for all requirements or keys.

    Raises:
        EvidenceError: a tagged region has a call that names no fixed test, such as `it.each`.
    """
    tags = _tag_regions(index, _req_keys(index) if keys is None else keys)
    return sorted({node for link, last in tags for node in _declared_ids(index, link, last)})


def _test_tags(root: Path, index: Index, keys: Collection[tuple[str, int]]) -> Iterator[tuple[Link, list[str]]]:
    """Yield each test tag that names one of keys, with the nodes of the pytest or Jest tests in its region."""
    for link, last in _tag_regions(index, keys):
        if link.path.endswith(".py"):
            yield link, _node_ids(root, link.path, link.line, last)
        else:
            yield link, _declared_ids(index, link, last)


def _declared_ids(index: Index, link: Link, last: int) -> list[str]:
    """Name each test call by its place. A feature binding is matched by its scenario ID, never through a tag."""
    found = []
    for call in index.declarations:
        if call.path != link.path or not link.line <= call.line <= last or call.form == "scenario":
            continue
        if call.form != "test":
            msg = (
                f"jest: {call.path}:{call.line} registers tests for {link.target} through `{call.form}`, which cannot"
                " be bound to one place: write each required case as its own `test` or `it` call"
            )
            raise EvidenceError(msg)
        found.append(f"{call.path}::{call.line}:{call.column}")
    return found


def _tag_regions(index: Index, keys: Collection[tuple[str, int]]) -> Iterator[tuple[Link, int]]:
    """Yield each test tag that names one of keys, with the last line of its region."""
    for link in index.links:
        item = index.resolutions[link.target].item  # none for a tag that names another project than its number's item
        if link.type not in _TEST_TYPES or item is None or item.id.key not in keys:
            continue
        for region in index.regions_at(link.path, link.line):
            if region.target == link.target:
                yield link, region.last


def _node_ids(root: Path, path: str, first: int, last: int) -> list[str]:
    try:
        text = (root / path).read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return []
    numbers = git_lines(text)
    inside = {at for at, line in enumerate(numbers, 1) if first <= line <= last}
    # A file ast cannot read, which pytest cannot import either: the line scan still names its tests.
    try:
        # The parse alone is muted: a SyntaxWarning in a test file is not ours to print.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return _scanned_ids(path, text.split("\n"), first, last)
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            found += [f"{path}::{node.name}::{name}" for name in _tests(node.body, inside)]
        found += [f"{path}::{name}" for name in _tests([node], inside)]
    return found


def _tests(body: Iterable[ast.stmt], lines: Collection[int]) -> list[str]:
    """Return the names of the `test…` functions of body whose `def` line, as Python counts, is one of lines."""
    return [
        node.name
        for node in body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test")
        and node.lineno in lines
    ]


def _scanned_ids(path: str, lines: Sequence[str], first: int, last: int) -> list[str]:
    found: list[str] = []
    owner: str | None = None
    body: str | None = None  # the indentation of the class body, from its first line
    for number, text in enumerate(lines, 1):
        indent = text[: len(text) - len(text.lstrip(" \t"))]
        if text.strip() and not indent:
            match = _CLASS.match(text)
            owner, body = (match[1] if match else None), None
        elif text.strip() and owner is not None and body is None:
            body = indent
        defined = _DEF.match(text)
        if defined is None or not first <= number <= last:
            continue
        if not defined[1]:
            found.append(f"{path}::{defined[2]}")
        elif owner is not None and defined[1] == body:  # a method of the class, not a def nested in one
            found.append(f"{path}::{owner}::{defined[2]}")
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
    missing_scenario: str = field(default="", compare=False)  # Label an absent match without binding an execution.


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
    ran: frozenset[int] = frozenset()  # those known to have run without a hit at the line, such as on load
    mixed: frozenset[int] = frozenset()  # those that also hold a declaration, which a saved region keeps too
    reason: str = ""


@dataclass(frozen=True)
class Measurement:
    """The original run, distinguishing a measured empty set from no observation."""

    index: Index
    phases: tuple[Phase, ...]
    hits: Mapping[str, frozenset[tuple[str, int]]]
    failing: tuple[str, ...]
    # Diagnostics only. An unfinished step cannot bind a scenario to code or a mutation campaign.
    incomplete: Mapping[tuple[Id, Id, int], str] = field(default_factory=dict)
    jest: "jest_runner.Result | None" = None  # The original Jest run, which each TypeScript change repeats.
    unresolved: tuple[str, ...] = ()  # Lines of a passing owner that also hold an arm none of its cases ran.
    sources: Mapping[str, Source] = field(default_factory=dict)  # Every production file, loaded or not.
    collected: tuple[Collected, ...] = ()  # Every case that pytest collected, also one that it then deselected.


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
    # The per-case detail does not change equality of the gate decision.
    outcomes: tuple[CaseOutcome, ...] = field(default=(), compare=False)


def required_cases(root: Path, index: Index) -> tuple[RequiredCase, ...]:
    """Bind required test kinds and expected BDD examples before seeing any runner results."""
    needs = {(item.id, kind): item for item in index.defined.values() for kind in structural.needs(item)}
    missing = dict(needs)
    tagged = dict(_test_tags(root, index, _req_keys(index)))
    unbound = []
    named: dict[tuple[Id, str, str], RequiredCase] = {}
    # Two tags of one group can name one requirement. Report each case at the nearest one.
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
            named[link.target, link.type, node] = RequiredCase(needs[key], link.type, link, node)
    absent = (RequiredCase(item, kind, None, None) for (_, kind), item in missing.items())
    return (*absent, *unbound, *named.values(), *_bdd_cases(index))


def _bdd_cases(index: Index) -> Iterator[RequiredCase]:
    """Start from retained obligations so even a missing or malformed scenario ID blocks credit."""
    pairs = {(pair.parent, str(pair.scenario.id)): pair for pair in index.pairing.pairs if pair.parent is not None}
    for item in index.defined.values():
        for scenario_id in item.scenario_ids:
            pair = pairs.get((item, scenario_id))
            if pair is None:
                yield RequiredCase(item, "bdd", None, None, missing_scenario=scenario_id)
            else:
                for example in pair.case.examples or (None,):
                    yield RequiredCase(item, "bdd", None, None, pair, example)


def test_name(node: str) -> str:
    """Group ordinary parameters without changing literal brackets in the path."""
    path = jest_runner.case_file(node)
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
    """Retain the gate's decision. A missing pass is conclusive only with an observed failure."""
    row = CaseOutcome(case=position, node=node or "", status="incomplete", hits=0)
    if node:
        row["hits"] = len(measured.hits.get(node, ()))
        if any(phase.outcome == "failed" for phase in phases.get(node, ())):
            row["status"] = "failed"
        elif reason is None and row["hits"]:
            row["status"] = "passed"
    return row


def _bdd_bindings(index: Index) -> dict[tuple[Id, Id, int], str | None]:
    """Reject multiple executions per expected row and any full node credited to multiple rows."""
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
    """Check each expected example against its exact execution, including the full parameter suffix."""
    nodes = _bdd_bindings(measured.index)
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


def _unbound(root: Path, measured: Measurement) -> Iterator[Finding]:
    """Report each collected test in a tagged region that no tag binds, at each tag of that region.

    pytest decides what a test is, and `_node_ids` names only the plain forms. Whatever else pytest finds there would be
    skipped without a word. Only a pytest-bdd case that ran and matched a linked scenario by its ID is required by that.
    """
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
    """Stop on a line that cannot be judged for its owner, unless an unmet case is there to report first."""
    if measured.unresolved and not blocked:
        raise EvidenceError(measured.unresolved[0])


def validate(
    root: Path, version: str, required: Sequence[RequiredCase], measured: Measurement, scope: str = "main"
) -> Validation:
    """Require a current pass with individual production hits for every obligation."""
    if measured.index.scope != scope:
        msg = "evidence: the measurement belongs to a different scope"
        raise EvidenceError(msg)
    verify_inputs(root, version, scope)
    phases: dict[str, list[Phase]] = {}
    for phase in measured.phases:
        phases.setdefault(phase.node, []).append(phase)
    observed: dict[str, list[str]] = {}
    for node in sorted(phases.keys() | measured.hits.keys() | {case.node for case in measured.collected}):
        observed.setdefault(test_name(node), []).append(node)

    missing = False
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
            # Bound BDD cases are checked by example below. Structural checks already located missing links.
            missing = missing or case.pair is None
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
    failures.extend(_unbound(root, measured))
    gaps = {target: tuple(sorted(nodes)) for target, nodes in empty.items()}
    blocked = missing or bool(failures or gaps)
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
        rows = list(difflib.unified_diff(before, after, n=0, lineterm=""))[2:]  # the first two name the files
        old, new = ("\n".join(row[1:] for row in rows if row[0] == sign).strip() for sign in "-+")
        return old, new


@dataclass(frozen=True)
class Evidence:
    """What `earnest check` found: the mutmut that ran, the failing tagged tests, and every mutant of either runner.

    With a failing tagged test no mutation runs, so `mutants` is empty. Without Python code to mutate mutmut is not
    needed, and `tool` is None. `equivalents` holds the path of each mutant that `settled` took out, by requirement and
    fingerprint, and `doubts` says why another marked mutant still counts. `unchecked` holds the errors and warnings
    about measured code that no mutation could check; a requirement they name is never evidenced. `blank` holds, apart
    from these, the errors of measured code with nothing to mutate, which only an `Unmutable` mark can clear: `check` asks
    about those marks and moves the errors that stay into `unchecked`. `own` says whether a requirement's own linked
    tests caught a mutant in its measured code. It lacks a requirement for which that was not settled, which then never
    passes.
    """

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


def mutation_files(index: Index, levels: Mapping[str, str]) -> list[str]:
    """Return the files mutmut mutates: the Python files holding a covered region of a traced requirement."""
    return [path for path in _measured_files(index, levels) if path.endswith(".py")]


def _measured_files(index: Index, levels: Mapping[str, str]) -> list[str]:
    """Return the Python and TypeScript files holding a covered region of a traced requirement."""
    paths = {region.path for item, region in _impl_regions(index) if levels.get(str(item.id), "untraced") != "untraced"}
    return sorted(path for path in paths if PurePosixPath(path).suffix in {".py", *adapters.TYPESCRIPT})


def _impl_regions(index: Index) -> Iterator[tuple[Item, Region]]:
    """Yield each `req` item the index defines with each of its covered regions."""
    for item in index.defined.values():
        if item.id.kind == "req":
            for region in judge.regions(index, item, judge.KINDS["implemented"]):
                yield item, region


def _req_keys(index: Index) -> list[tuple[str, int]]:
    return [key for key in index.defined if key[0] == "req"]


# A private check can retain failures before a later campaign raises. Passes still require entries().
verified_survivors: ContextVar[dict[str, object] | None] = ContextVar("earnest_verified_survivors", default=None)


def gather(  # noqa: PLR0913 - the options are passed by name
    root: Path,
    index: Index,
    levels: Mapping[str, str],
    *,
    failing: Sequence[str],
    jest: "jest_runner.Result | None" = None,
    every: bool = False,
) -> Evidence:
    """Measure all requirements with the linked tests of all of them after the original run passes.

    mutmut runs only when failing, the failed tests of the original run, is empty, since mutmut's own stats run
    aborts on any failing test. A failing tagged test gives the result without mutmut. jest is the original Jest run
    of a project with linked TypeScript tests. All linked TypeScript code is then changed under the Jest cases, and
    mutmut is needed only for Python code. A mutant that lies only in requirements that failed anyway is not tried,
    unless every is set.

    Raises:
        EvidenceError: mutmut is missing, of another major, or of another version in isolated mode; the copy's
            config already defines mutmut settings; an untagged test fails; or a run gives no reliable result.
        OSError: the copy cannot be written.
    """
    files = mutation_files(index, levels)
    name = _tool() if files or jest is None else None
    reached = _mutated(index, _measured_files(index, levels))
    selected = {req: pair for req, pair in reached.items() if levels.get(req, "untraced") != "untraced"}
    source = _KeyInputs(root, index, name)
    inputs = {req: source.key(item) for req, (item, _) in selected.items()}
    if failing:
        untagged = sorted(set(failing).difference(tagged_tests(root, index, _req_keys(index)), jest_nodes(index)))
        if untagged:
            stopped = "the mutations cannot run" if any(map(jest_runner.is_node, untagged)) else "mutmut cannot run"
            msg = f"evidence: the untagged test {', '.join(untagged)} fails on the unmutated code, so {stopped}"
            raise EvidenceError(msg)
        return Evidence(name, tuple(failing), ())

    python = {
        req: (item, regions)
        for req, (item, code) in selected.items()
        if (regions := [region for region in code if region.path in files])
    }
    # Both languages must finish before a survivor in either one counts for its owner.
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
    """The mutants of a run, once for each requirement whose lines hold them, and which of these caught one itself."""

    mutants: Sequence[Mutant] = ()
    own: Mapping[str, bool] = {}


def _open_survivors(index: Index, mutants: Iterable[Mutant]) -> Counter[str]:
    """Count the survivors of each requirement that no mark names. The others stay open until the judge has answered."""
    marks = equivalent.fingerprints(index)
    return Counter(mutant.subject for mutant in counted(index, mutants) if not marks or mutant.fingerprint not in marks)


def _own_catches(index: Index, mutants: Iterable[Mutant], runs: Iterable[_Found]) -> dict[str, bool]:
    """Join both languages: one catch in either is enough. With a survivor the search for one stops, so it is open."""
    failed = _open_survivors(index, mutants)
    own: dict[str, bool] = {}
    for run in runs:
        for req, caught in run.own.items():
            own[req] = caught or own.get(req, False)
    return {req: caught for req, caught in own.items() if caught or not failed[req]}


def _python_campaign(
    source: "_KeyInputs",
    selected: Mapping[str, tuple[Item, Sequence[Region]]],
    expected: Mapping[str, Mapping[str, object]],
    *,
    every: bool,
) -> _Found:
    """Mutate the Python code of all requirements in one fresh copy that still matches the original inputs."""
    if not selected:
        return _Found()
    index = source.index
    with tempfile.TemporaryDirectory(prefix="earnest-evidence-") as temporary:
        copy = _copy(source.root, Path(temporary).resolve() / "tree", index.scope)
        copied = _KeyInputs(copy, index, source.name, source.root)
        for req, (item, _) in selected.items():
            _verified_key(copied, item, expected[req])
        # mutmut runs in the test folder and names everything from there. Its results return with their full paths.
        found = settings(copy)
        folder = found.folder
        owners = {}
        for req, (item, regions) in selected.items():  # a test that reaches a mutant has measured lines there too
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
    """Select each linked case once. A function that one requirement tags holds the exact examples of another."""
    functions = {node for owner in owners.values() for node in set(owner.tests.nodes) - owner.tests.exact}
    exact = frozenset(
        node for owner in owners.values() for node in owner.tests.exact if test_name(node) not in functions
    )
    return _Selection(tuple(sorted(functions | exact)), exact, paths, effort)


def _from_root(folder: str, mutant: Mutant) -> Mutant:
    """Name a mutant's file from the project root, as its fingerprint and all reports do."""
    return replace(mutant, path=(PurePosixPath(folder) / mutant.path).as_posix())


def _jest_campaign(
    index: Index, selected: Mapping[str, tuple[Item, Sequence[Region]]], jest: "jest_runner.Result | None"
) -> _Found:
    """Change each operator that a linked Jest case executed, under one requirement's cases after the other.

    A change that one of them detected needs no other. A requirement that detected none in its own lines then tries
    those that others detected there.
    """
    owners = {
        str(item.id): nodes
        for item in index.defined.values()
        if item.id.kind == "req" and (nodes := _owned_jest_nodes(index, item))
    }
    if not owners:
        return _Found()
    if jest is None:
        msg = f"jest: the original run of {min(owners)}'s TypeScript tests is missing, so no change can be checked"
        raise EvidenceError(msg)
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
            open_ = sorted(killed.intersection(jest_runner.sites(jest, owners[req])) - tried[req])
            found = _jest_outcomes(jest, req, owners[req], open_, first=True)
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
    """Try these changes under one requirement's cases, and require exactly one outcome for each.

    With first, the changes after the first detected one are not tried.
    """
    if not sites:
        return {}
    found = jest_runner.campaign(jest, req, nodes, sites, first=first)
    expected = [(site.path, site.line, site.key, req) for site in sites]
    if first and found and found[-1].code in _KILLED:
        expected = expected[: len(found)]
    if [(each.path, each.line, each.key, each.subject) for each in found] != expected:
        msg = f"jest: the changes for {req} do not match the operators its tests ran, so its campaign is incomplete"
        raise EvidenceError(msg)
    return dict(zip(sites, found, strict=False))


def _owned_jest_nodes(index: Index, item: Item) -> list[str]:
    """Select the owner's tagged Jest cases and its matched feature executions."""
    examples = {case.node for case in index.bdd_nodes if case.owner == item.id and jest_runner.is_node(case.node)}
    return sorted(examples.union(jest_nodes(index, [item.id.key])))


def verify_tools(root: Path, measured: Measurement) -> None:
    """Reject a package change since the original Jest run, as verify_inputs does for the project's files."""
    if measured.jest is not None and jest_runner.identity(root) != measured.jest.versions:
        msg = "jest: the installed packages changed during the check"
        raise EvidenceError(msg)


class _Effort(NamedTuple):
    """How a mutation run goes about its mutants. None of it changes a requirement's result or what detects a mutant."""

    folder: str = "."  # the test folder, from which the run names its files
    limit: int = 0  # a requirement has failed once this many mutants without a mark survive, or never before the end
    workers: int = 1
    time_limit: int = MUTATION_TIMEOUT
    marks: frozenset[str] = frozenset()  # what a person marked in any requirement, always tried: the judge needs it


@dataclass(frozen=True)
class _Selection:
    """An ordinary tag selects a function. A BDD link selects only its exact executions."""

    nodes: tuple[str, ...]
    exact: frozenset[str]
    pythonpath: tuple[str, ...] = field(default=(), compare=False)  # where the mutation run imports from
    effort: _Effort = field(default=_Effort(), compare=False)


class _Owner(NamedTuple):
    """A requirement in the mutation run, with its paths from the test folder."""

    regions: tuple[Region, ...]  # its measured Python lines, or none if only its tests take part
    tests: _Selection


def _hidden(
    root: Path, regions: Sequence[Region]
) -> tuple[list[tuple[str, int, str]], dict[tuple[str, int], tuple[str, list[int]]]]:
    """Return the measured lines where a pragma hides a mutant, and those of the decorated functions.

    Each line of the first kind comes with what its pragma does there. `no cover` hides code from coverage, not mutmut.

    A decorated function is keyed by its path and first line, and holds its name and each line with a mutant that mutmut
    would make there without the decorators.
    """
    files: dict[str, list[object]] = {}
    skipped: dict[str, list[tuple[range, str]]] = {}
    try:
        for path in sorted({region.path for region in regions}):
            source = (root / path).read_text(encoding="utf-8-sig")
            unmarked = _unmarked(source)
            bare, skipped[path] = _bare(unmarked)
            excluded = _excluded(source)
            if bare != source or excluded:
                spans = (range(each.first, each.last + 1) for each in regions if each.path == path)
                files[path] = [sorted({line for span in spans for line in span}), excluded, source, unmarked, bare]
    except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
        msg = f"evidence: cannot look for code that mutmut leaves out: {error}"
        raise EvidenceError(msg) from error
    if not files:
        return [], {}
    with tempfile.TemporaryDirectory(prefix="earnest-evidence-") as temporary:
        (Path(temporary) / "files.json").write_bytes(json.dumps(files).encode())
        # mutmut reads its settings on the first use
        (Path(temporary) / "setup.cfg").write_bytes(b"[mutmut]\nsource_paths = .\n")
        done = _process([sys.executable, "-I", "-c", _HIDDEN], Path(temporary), _environment())
    if done is None or done.returncode != 0:
        msg = f"evidence: mutmut could not tell what it leaves out of {', '.join(files)}"
        raise EvidenceError(msg)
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
            span, name = next((span, name) for span, name in skipped[path] if line in span)  # the outermost one
            decorated.setdefault((path, span.start), (name, []))[1].append(line)
    return pragmas, decorated


def _excluded(source: str) -> list[int]:
    """Return each line of a statement that a `no cover` comment excludes, as coverage reads such a comment.

    coverage itself would match the text in a string too, so only a marked comment counts here.
    """
    mark = uuid4().hex
    lines = source.split("\n")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and re.search(_NO_COVER, token.string):
            lines[token.start[0] - 1] += mark  # still within the comment
    parser = PythonParser(text="\n".join(lines), exclude=mark)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        parser.parse_source()
    return [line for line, _ in enumerate(lines, 1) if parser.first_line(line) in parser.excluded]


def _unmarked(source: str) -> str:
    """Return source with no `no mutate` pragma, by a change to its comments alone, so every line keeps its place."""
    lines = source.split("\n")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            row, column = token.start
            lines[row - 1] = lines[row - 1][:column] + lines[row - 1][column:].replace("no mutate", "no_mutate")
    return "\n".join(lines)


def _bare(source: str) -> tuple[str, list[tuple[range, str]]]:
    """Return source without the decorators for which mutmut skips a function, and each such function's lines and name."""
    lines = source.split("\n")
    skipped = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    classes = (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
    owners = {method: f"{owner.name}." for owner in classes for method in owner.body}
    for node in ast.walk(tree):  # outer definitions come first
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or not node.decorator_list:
            continue
        # mutmut 3.8 still changes a function whose only decorator is `staticmethod` or `classmethod`
        only = node.decorator_list[0] if len(node.decorator_list) == 1 else None
        if isinstance(only, ast.Name) and only.id in ("staticmethod", "classmethod"):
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
    """Return what mutation testing left unchecked in one requirement's measured code.

    An error for each line where a pragma hides a mutant. Without one, the error of code with nothing to mutate, apart
    from the findings, when no mutant of the requirement lies in that code at all. Otherwise a warning for each function
    that mutmut skips for its decorators.
    """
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
    """Select the owner's tagged cases and each verified BDD example exactly once."""
    tagged = set(tagged_tests(root, index, [owner.key]))
    examples = {case.node for case in index.bdd_nodes if case.owner == owner and not jest_runner.is_node(case.node)}
    # A tag can also cover a BDD function. Selecting its whole group would repeat the exact rows.
    tagged.difference_update(test_name(node) for node in examples)
    return _Selection(tuple(sorted(tagged | examples)), frozenset(examples))


def _targets(copy: Path, req: str, files: Sequence[str]) -> dict[str, tuple[str, list[Mutant]]]:
    """Predict what mutmut makes of each file: the text it writes, and all its mutants, none of them tried yet."""
    done = _process([sys.executable, "-I", "-c", _TARGETS, *files], copy, _environment())
    if done is not None and done.returncode == 0:
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError):
            data = json.loads(done.stdout)
            if data.keys() == set(files):
                return {path: (text, _variants(copy, path, text, names, req)) for path, (text, names) in data.items()}
    msg = f"evidence: mutmut could not confirm mutation targets for {req}, so its run is incomplete"
    raise EvidenceError(msg)


def _inside(mutant: Mutant, regions: Iterable[Region]) -> bool:
    """Return whether a mutant changes a measured line: the one rule for what is tried, counted and credited."""
    return any(region.holds(mutant.path, mutant.line) for region in regions)


class _Part(NamedTuple):
    """One mutmut process with its own copy of the tree and the names of the mutants it tries."""

    copy: Path
    observer: Path
    names: frozenset[str]
    command: list[str]
    env: dict[str, str]


@dataclass(frozen=True)
class _Lines:
    """Which requirements' measured lines hold each mutant, and for which it counts: none if a mark names it."""

    lines: Mapping[str, list[str]]
    counts: Mapping[str, list[str]]

    @classmethod
    def of(cls, mutants: Sequence[Mutant], owners: Mapping[str, _Owner], effort: _Effort) -> "_Lines":
        """Apply the one rule of `_inside` to each mutant and requirement."""
        lines, counts = {}, {}
        places: dict[tuple[str, int], list[str]] = {}
        for mutant in mutants:
            place = mutant.path, mutant.line
            if place not in places:
                places[place] = [req for req, owner in owners.items() if _inside(mutant, owner.regions)]
            lines[mutant.key] = places[place]
            # a fingerprint costs a digest, so take it only where it can matter
            maybe = places[place] and effort.marks
            marked = maybe and _from_root(effort.folder, mutant).fingerprint in effort.marks
            counts[mutant.key] = [] if marked else places[place]
        return cls(lines, counts)

    def survivors(self, mutants: Iterable[Mutant]) -> Counter[str]:
        """Count the survivors without a mark of each requirement."""
        return Counter(req for each in mutants if each.code in _SURVIVING for req in self.counts[each.key])


class _Try(NamedTuple):
    """One run of a mutant with tests of these requirements, which counts for them."""

    name: str
    reqs: frozenset[str]
    code: int


def _campaign(tree: Path, owners: Mapping[str, _Owner], selection: _Selection) -> _Found:
    """Run the linked tests of all requirements on the mutants of the measured lines, as `mutmut_runner` describes.

    tree is a copy of the whole project. All other paths start at the test folder in it.
    """
    copy = tree / selection.effort.folder
    measured = [req for req, owner in owners.items() if owner.regions]
    label = _named(measured)
    files = sorted({region.path for req in measured for region in owners[req].regions})
    plugin = f"earnest_observer_{uuid4().hex}"  # a name that no project file has
    _configure(copy, files, selection.nodes, ("-p", plugin))
    targets = _targets(copy, label, files)
    held = _Lines.of([each for _, mutants in targets.values() for each in mutants], owners, selection.effort)
    wanted = [each for _, mutants in targets.values() for each in mutants if held.lines[each.key]]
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
    _surviving(found)  # stop on an inconclusive status before anything counts
    _require_reasons(found, held, selection.effort.limit)
    own = _own(found, tries, held)
    found.sort(key=lambda mutant: (mutant.path, mutant.line, mutant.key))
    folder = selection.effort.folder
    return _Found(
        [replace(_from_root(folder, each), subject=req) for each in found for req in held.lines[each.key]], own
    )


def _named(reqs: Sequence[str]) -> str:
    """Name the requirements of a run in a message, or only the first ones of many."""
    shown = 3
    more = f" and {len(reqs) - shown} more" if len(reqs) > shown else ""
    return ", ".join(reqs[:shown]) + more


def _require_reasons(found: Sequence[Mutant], held: _Lines, limit: int) -> None:
    """Accept a mutant that the runner left out only if enough survivors failed each requirement that holds it."""
    survivors = held.survivors(found)
    for mutant in found:
        reqs = held.lines[mutant.key]
        failed = bool(limit) and held.counts[mutant.key] == reqs and all(survivors[req] >= limit for req in reqs)
        if mutant.code == _UNTRIED and not failed:
            msg = (
                f"evidence: the mutation run left out {mutant.key} at {mutant.path}:{mutant.line} although"
                f" {_named(reqs)} had not failed yet, so its run is incomplete"
            )
            raise EvidenceError(msg)


def _tries(part: _Part) -> list[_Try]:
    """Read which requirement's tests ran on which mutant, and how each run ended."""
    try:
        rows = (part.observer / "tries").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:  # no test reaches any mutant of this part
        return []
    return [_Try(name, frozenset(reqs), code) for name, reqs, code in map(json.loads, rows)]


def _own(found: Sequence[Mutant], tries: Sequence[_Try], held: _Lines) -> dict[str, bool]:
    """Say for each requirement with a caught mutant whether its own tests caught one in its measured code.

    The requirement is left out when it has a survivor, since the runner then stops looking.

    Raises:
        EvidenceError: a run ended without a clear result, does not fit mutmut's own result or is missing.
    """
    mutants = {mutant.key: mutant for mutant in found}
    _surviving(replace(mutants[each.name], code=each.code) for each in tries)
    killed = {key for key, mutant in mutants.items() if mutant.code in _KILLED}
    if {each.name for each in tries if each.code in _KILLED} != killed:
        msg = "evidence: the runs of the mutants do not fit mutmut's results, so the mutation run is incomplete"
        raise EvidenceError(msg)
    caught: set[str] = set()
    seen: set[tuple[str, str]] = set()
    for each in tries:
        seen.update((each.name, req) for req in each.reqs)
        if each.code in _KILLED:
            caught.update(each.reqs.intersection(held.lines[each.name]))
    own = dict.fromkeys(caught, True)
    survivors = held.survivors(found)
    for key in killed:
        for req in held.lines[key]:
            if req in caught or survivors[req]:
                continue
            if (key, req) not in seen:
                msg = f"evidence: the own tests of {req} did not run on {key}, so the mutation run is incomplete"
                raise EvidenceError(msg)
            own[req] = False
    return own


def _shares(wanted: Sequence[Mutant], workers: int) -> list[list[Mutant]]:
    """Split the mutants evenly, but keep those of a function together: each worker checks its tests again."""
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
    """Split the mutants over the workers, and give each worker a tree that no other one writes to."""
    effort = selection.effort
    owners, held = holders
    shares = _shares(wanted, effort.workers)
    # Copy before anything of Earnest's own stands beside the files.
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
            "lines": {name: held.lines[name] for name in names},
            "counts": {name: held.counts[name] for name in names},
            "tests": tests,
            "surviving": sorted(_SURVIVING),
            "killed": sorted(_KILLED),
            "unproven": _NO_FAILURE,
            "limit": effort.limit,
            "folder": str(observer),
            "shared": str(tree.parent / plugin),  # so that the survivors of all workers count together
        }
        (observer / "order.json").write_text(json.dumps(order), encoding="utf-8")
        entries = [_moved(entry, tree, own) for entry in selection.pythonpath]
        for entry in entries:
            if Path(entry).is_relative_to(place / "mutants"):
                Path(entry).mkdir(parents=True, exist_ok=True)  # Python skips for good a path it first finds missing
        env = _environment()
        env["PYTHONPATH"] = os.pathsep.join((str(observer), *entries))
        # Not `-I`, which would ignore the `PYTHON*` variables that the original pytest run sees: keep `-P` and `-s`.
        # With `-u` an error comes after what mutmut printed before it.
        command = [sys.executable, "-P", "-s", "-u", str(runner), str(observer / "order.json")]
        parts.append(_Part(place, observer, frozenset(names), command, env))
    return parts


def _mutate(parts: Sequence[_Part], req: str, files: Sequence[str], time_limit: float) -> None:
    """Run the parts side by side until all are done. The first one that fails or takes too long stops the others.

    Raises:
        EvidenceError: a mutmut ended with an error, finished no test and no mutant for `RUN_TIMEOUT` seconds, or all
            of them together took more than time_limit seconds.
    """
    started = time.monotonic()
    children: list[subprocess.Popen[bytes]] = []
    with contextlib.ExitStack() as folders:  # around the `finally`, so the processes end before their folders go
        try:
            for part in parts:
                # pytest deletes old folders in one place that all runs of a user share. Two runs that delete the same one
                # can fail, so each worker has its own place.
                temporary = folders.enter_context(PrivateFolder(CAMPAIGN_PREFIX))
                env = part.env | {"PYTEST_DEBUG_TEMPROOT": temporary}
                if len(parts) > 1:  # tests that use a fixed name in the temporary folder would meet each other there
                    env["TMPDIR"] = temporary  # the same folder, so that `tmp_path` stays below it
                with (part.observer / "output").open("wb") as output:
                    children.append(  # an interrupt must find those already started
                        subprocess.Popen(  # noqa: S603
                            part.command,
                            cwd=part.copy,
                            env=env,
                            stdin=subprocess.DEVNULL,
                            stdout=output,  # where mutmut says why the unmutated tests fail
                            stderr=subprocess.STDOUT,
                            start_new_session=True,
                        )
                    )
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
                    _end(children[at])  # at once, while no new group can have its number
                    if status != 0:  # a completed mutmut 3.8 campaign returns zero even with survivors
                        msg = f"evidence: mutmut exited with {status} for {req}, so its run is incomplete"
                        raise EvidenceError(msg + _last_lines(parts[at].observer / "output"))
        finally:
            for child in children:
                if child.returncode is None:
                    _end(child)


def _end(child: subprocess.Popen[bytes]) -> None:
    """Kill what is left of the child's process group, also when the child itself has already ended."""
    with contextlib.suppress(ProcessLookupError, PermissionError):  # macOS refuses a group of ended processes
        os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def _last_lines(output: Path) -> str:
    """Quote the end of what a failed run wrote, or nothing if it wrote nothing."""
    with output.open("rb") as file:
        file.seek(max(0, output.stat().st_size - 2000))
        text = file.read().decode(errors="replace").replace("\r\n", "\n")
    lines = [line.rpartition("\r")[2] for line in text.split("\n") if line.strip()][-10:]  # a spinner's last state
    return "\n  ".join([":", *map(judge.escaped, lines)]) if lines else ""


def _progress(part: _Part, files: Sequence[str]) -> list[int]:
    """Return a state that changes with each finished test, also of an unchanged run, and with each mutant's result."""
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
    """Take the kill from each mutant for which the plugin in observer saw no failed test.

    Exit 1 alone proves nothing: a pytest hook, `conftest.py` or the tested code can end the run with it.
    """
    try:
        failed = set((observer / "failures").read_text(encoding="utf-8").split("\n"))
    except (OSError, ValueError):
        failed = set()  # the plugin did not load, so nothing is proven
    return [
        replace(mutant, code=_NO_FAILURE)
        if mutant.code in _KILLED and f"{observer.name} {mutant.key}" not in failed
        else mutant
        for mutant in found
    ]


def _check_campaign(copy: Path, req: str, tests: Sequence[str], *, exact: frozenset[str] = frozenset()) -> None:
    """Reject an unconfirmed test scope before crediting any mutation result to this requirement."""
    try:
        stats = json.loads((copy / "mutants" / "mutmut-stats.json").read_text(encoding="utf-8"))
        durations = stats["duration_by_test"]
        if isinstance(durations, dict) and exact.issubset(durations):
            # Remove exact examples before grouping. An unexpected suffix cannot stand in for a plain BDD node.
            ordinary = {test_name(node) for node in durations.keys() - exact}
            if ordinary == set(tests) - exact:
                return
    except (OSError, ValueError, KeyError, TypeError):
        pass
    msg = f"evidence: mutmut did not confirm the linked test scope for {req}, so its run is incomplete"
    raise EvidenceError(msg)


def _tool() -> str:
    try:
        own = version("mutmut")
    except PackageNotFoundError:
        msg = "evidence: mutmut is not installed"
        raise EvidenceError(msg) from None
    if own.split(".")[0] != MUTMUT_MAJOR:
        msg = f"evidence: mutmut {own} is not mutmut {MUTMUT_MAJOR}, whose results Earnest reads"
        raise EvidenceError(msg)
    try:
        done = _process([sys.executable, "-I", "-c", _VERSION], None, _environment())
    except OSError:
        done = None
    there = done.stdout.decode(errors="replace").strip() if done is not None and done.returncode == 0 else "missing"
    if there != own:
        msg = f"evidence: mutmut under {sys.executable} is {there}, not the {own} that Earnest reads"
        raise EvidenceError(msg)
    return f"mutmut {own}"


def _project_paths(root: Path, *, inputs_only: bool = False, scope: str = "main") -> list[str]:
    mutmut = adapters.mutmut_folders(root)

    def left_out(folder: Path) -> bool:
        return (
            (folder.parent == root and folder.name.startswith(".") and folder.name != ".github")
            or folder.name in {"node_modules", "__pycache__"}
            or folder in mutmut  # a hand-run's results, whose mtimes would let mutmut reuse them
            or adapters.is_virtual_environment(folder)
            or (folder / ".git").exists()  # a checkout of its own
            or (folder / "CACHEDIR.TAG").is_file()
        )

    # Check the only linked directories the reader can follow before walking either one.
    for folder in ("openspec", "openspec/specs"):
        _verify_link(root, folder)
    active = set(specs.main_paths(root))
    if scope != "main":
        if not scope.startswith("change:"):
            msg = f"evidence: invalid scope {scope!r}"
            raise EvidenceError(msg)
        active.update(specs.change_paths(root, scope.removeprefix("change:")))
    paths = adapters.walk(root, left_out)
    if inputs_only:
        paths = [path for path in paths if _input(Path(path), fixtures=True)]
    # Every snapshot includes active specs and tasks, even under build/ or reports/.
    paths = sorted(active.union(paths))
    for path in paths if inputs_only else active:
        _verify_link(root, path, active)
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
        elif path in active:  # such a target can be bound as data, but not as a spec
            reason = "to no `.md` file"
        else:
            reason = "to a file that is not a bound input"
    msg = f"evidence: cannot verify linked input {path}: the link leads {reason}"
    raise EvidenceError(msg)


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
    # Tests can read copied data beside the test or anywhere else in the project.
    # A fixture project can itself contain a hidden folder. Keep other hidden paths private.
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
        detail = f"{msg}: {error}"
        raise EvidenceError(detail) from error
    if current != version:
        raise EvidenceError(msg)


def _copy(root: Path, copy: Path, scope: str = "main") -> Path:
    paths = _project_paths(root, scope=scope)
    copy.mkdir()
    for path in paths:
        file = root / path
        # a worktree's `.git` file leads Git back to the real repository
        if file.is_file() and path != ".git" and file.name != ".env":
            (copy / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, copy / path)
    return copy


class _CaseConfig(configparser.ConfigParser):
    """A parser that keeps each option name's case, so a case-sensitive key such as a package name survives."""

    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _configure(copy: Path, files: Sequence[str], tests: Sequence[str], options: Sequence[str] = ()) -> None:
    """Merge mutmut's section into the copy's `setup.cfg`, which mutmut reads only without a `[tool.mutmut]`."""
    try:
        tool = tomllib.loads((copy / "pyproject.toml").read_text(encoding="utf-8")).get("tool", {})
    except (OSError, tomllib.TOMLDecodeError):
        tool = {}
    except UnicodeDecodeError as error:
        msg = f"evidence: pyproject.toml is not UTF-8, so [tool.mutmut] cannot be looked for ({error})"
        raise EvidenceError(msg) from error
    if not isinstance(tool, dict):
        msg = "evidence: pyproject.toml's tool is not a table, so [tool.mutmut] cannot be looked for"
        raise EvidenceError(msg)
    own = "mutmut" in tool
    if own:
        msg = "evidence: pyproject.toml has its own [tool.mutmut], which mutmut would read instead of Earnest's"
        raise EvidenceError(msg)
    config = _CaseConfig(interpolation=None)
    try:
        config.read(copy / "setup.cfg", encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError) as error:
        msg = f"evidence: setup.cfg cannot be read, so mutmut's section cannot be merged into it ({error})"
        raise EvidenceError(msg) from error
    if config.has_section("mutmut"):
        msg = "evidence: setup.cfg has its own [mutmut], which Earnest's section would replace"
        raise EvidenceError(msg)
    # every top-level entry, so the tests find what they need beside `src/` and `tests/`, such as a `pytest.ini`.
    # A `setup.cfg` that only the section below creates is not one yet: mutmut always copies that file.
    entries = sorted(path.name for path in copy.iterdir())
    if any("\n" in value or "\r" in value for value in (*files, *entries, *tests)):
        msg = "evidence: mutmut cannot represent a path containing a line break"
        raise EvidenceError(msg)
    # mutmut reads lists one line at a time with interpolation enabled. Give pytest literal file paths.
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
        suite = ET.parse(report).getroot()  # noqa: S314 - Earnest's own temporary output
    except (OSError, ET.ParseError, ValueError, LookupError) as error:
        msg = f"evidence: cannot read collected test paths from JUnit report ({error})"
        raise EvidenceError(msg) from error
    if suite.tag == "testsuites" and len(suite) == 1:
        suite = suite[0]
    if suite.tag != "testsuite" or any(child.tag not in {"testcase", "properties"} for child in suite):
        msg = "evidence: cannot read collected test paths from JUnit report: expected one pytest suite"
        raise EvidenceError(msg)
    return suite


def _variants(copy: Path, path: str, text: str, keys: Sequence[str], req: str) -> list[Mutant]:
    """Return each mutant in the text that mutmut makes of path, with its change and its line in the original."""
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
        msg = f"evidence: mutmut's names for {path} do not match the generated variants, so its run is incomplete"
        raise EvidenceError(msg)
    found = []
    for key in keys:
        change = _change(original, variants, lines, key)
        found.append(Mutant(path, _line(change), key, None, req, change))
    return found


def _tried(part: _Part, targets: Mapping[str, tuple[str, Sequence[Mutant]]]) -> list[Mutant]:
    """Give each mutant of one part the exit code that mutmut left in `.meta`.

    A missing result is `_UNTRIED` only where the runner says that it left the mutant out, and else stays inconclusive.
    """
    stopped = part.observer / "stopped"
    left = set(stopped.read_text(encoding="utf-8").splitlines()) if stopped.exists() else set()
    found = []
    for path, (text, mutants) in targets.items():
        try:
            results = json.loads((part.copy / "mutants" / f"{path}.meta").read_text(encoding="utf-8"))
            codes = {key: _code(code) for key, code in results["exit_code_by_key"].items()}
            generated = (part.copy / "mutants" / path).read_text(encoding="utf-8")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            msg = f"evidence: mutmut gave no readable result for {path}"
            raise EvidenceError(msg) from error
        others = [key for key, code in codes.items() if (key not in part.names or key in left) and code is not None]
        if generated != text or codes.keys() != {mutant.key for mutant in mutants} or others:
            msg = f"evidence: mutmut results for {path} do not match the expected variants, so its run is incomplete"
            raise EvidenceError(msg)
        found += [
            replace(mutant, code=_UNTRIED if mutant.key in left else codes[mutant.key])
            for mutant in mutants
            if mutant.key in part.names
        ]
    return found


def _code(code: object) -> int | None:
    if code is not None and (not isinstance(code, int) or isinstance(code, bool)):
        raise TypeError
    return code


def _functions(text: str) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return the functions of a module, and the methods of its classes as `Class.method`, by name."""
    found: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for inner in node.body:
                if isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{inner.name}"] = inner
    return found


def _function(key: str) -> tuple[str, str]:
    """Return the name of the function that a mutant's key names, as `Class.method` for a method, and its `Class.`."""
    base = key.rpartition(".")[2].rpartition("__mutmut_")[0]
    if base.startswith(f"x{_CLICK}"):  # a method, `x<click>Class<click>method`
        owner, method = base[2:].split(_CLICK)  # mutmut refuses a name that holds its separator
        return f"{owner}.{method}", f"{owner}."
    return base.removeprefix("x_"), ""


def _change(
    original: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    variants: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    lines: Sequence[str],
    key: str,
) -> Change:
    """Return a mutant's function as mutmut copied it, `__mutmut_orig`, and as it changed it, both under its own name."""
    name = key.rpartition(".")[2]
    base = name.rpartition("__mutmut_")[0]
    qualified, prefix = _function(key)

    def text(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        head, *rest = lines[node.lineno - 1 : node.end_lineno or node.lineno]
        return "\n".join([head.replace(node.name, original[qualified].name, 1), *rest])

    unchanged, changed = text(variants[f"{prefix}{base}__mutmut_orig"]), text(variants[prefix + name])
    return Change(qualified, original[qualified].lineno, unchanged, changed)


def _line(change: Change) -> int:
    """Return the line a mutant changes, counted from the `def` line of its function in the unmutated file.

    The offset is that of the first line where both versions differ, so comments above a `def` never shift it.
    """
    unchanged, changed = change.original.split("\n"), change.mutated.split("\n")
    return change.first + len(list(takewhile(bool, map(eq, changed, unchanged))))  # the lines that both start with


def evidence_failed(root: Path, index: Index, found: Evidence) -> list[Finding]:
    """Return the `evidence-failed` findings of an evidence result, by the Region rule and mutmut's statuses.

    Report one survivor finding per line and requirement whose measured code holds it, since no linked test caught it,
    with the line that marks each as equivalent, or why its mark does not count. A requirement whose run stopped early
    always gets a finding that counts the mutants it left. So does one whose own tests caught nothing that others did.
    A failing tagged test raises a finding at its tag against the requirement the tag names.

    Raises:
        EvidenceError: a mutant's status says the mutmut run is incomplete, or mutmut gave a code it does not list.
    """
    return [
        *_mutant_findings(counted(index, found.mutants), found.doubts),
        *_untried_findings(found.mutants),
        *_own_findings(found),
        *_test_findings(root, index, found.failing),
    ]


def entries(
    root: Path, index: Index, levels: Mapping[str, str], found: Evidence, failed: Iterable[Finding]
) -> dict[str, dict[str, object]]:
    """Return the evidence entry of each requirement with a covered region in a measured file, keyed as E1 gives.

    The key includes the current implementation and test regions, tool and detection rule. A finding against
    the requirement yields a failed entry. A judged requirement passes if linked tests detected every mutation in its
    measured code, and its own detected at least one. A run without a verdict records no entry.

    Raises:
        EvidenceError: the measured code or linked tests changed during the run.
        OSError: a tagged file cannot be read.
    """
    files = set(_measured_files(index, levels))
    against = {each.subject for each in failed}
    unchecked = {each.subject for each in found.unchecked}
    kept: dict[str, dict[str, object]] = {}
    source = _KeyInputs(root, index, found.tool)
    for req, (item, code) in _mutated(index, files).items():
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
    """Check that the campaign copy and the final work tree still match the original inputs."""
    with contextlib.suppress(FileNotFoundError):
        if source.key(item) == expected:
            return
    msg = f"evidence: the code or tests for {item.id} changed during the mutation run, so its run is incomplete"
    raise EvidenceError(msg)


def region_hash(root: Path, found: Sequence[Region]) -> str:
    """Return the digest of regions in root's work tree: each one's path, lines and text, in path and line order."""
    chunks: list[bytes] = []
    for region in sorted(found, key=lambda each: (each.path, each.first, each.last)):
        chunks.append(f"{region.path}:{region.first}-{region.last}\n".encode("utf-8", "surrogateescape"))
        chunks.append(judge.region_bytes(root, region) + b"\n")
    return digest(b"".join(chunks))


class _Binding(NamedTuple):
    """One current or recorded execution. Its source bytes are always read from the project."""

    scenario: str
    example: int
    feature: str
    node: str
    paths: tuple[str, ...]


_BAD_BINDING = "evidence: missing or incompatible BDD binding for the current scenarios"


def _saved_binding(row: object) -> _Binding:
    """Decode a single row without treating any of its strings as a file to open."""
    if not isinstance(row, dict) or row.keys() != {*_Binding._fields, "digest"}:
        raise EvidenceError(_BAD_BINDING)
    paths = row["paths"]
    if (
        not all(isinstance(row[field], str) for field in ("scenario", "feature", "node", "digest"))
        or type(row["example"]) is not int
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"])
        or not isinstance(paths, list)
        or not all(isinstance(path, str) for path in paths)
        or sorted(set(paths)) != paths
    ):
        raise EvidenceError(_BAD_BINDING)
    return _Binding(row["scenario"], row["example"], row["feature"], row["node"], tuple(paths))


def _saved_bindings(value: object) -> list[_Binding]:
    """Legacy keys can still describe owners with no paired BDD scenarios."""
    if not isinstance(value, dict) or "bdd" not in value:
        return []
    raw = value["bdd"]
    if not isinstance(raw, list) or not raw:
        raise EvidenceError(_BAD_BINDING)
    return [_saved_binding(row) for row in raw]


def _binding_source(row: _Binding) -> bool:
    path = jest_runner.case_file(row.node)
    case = row.node.removeprefix(path).removeprefix("::")
    suffixes = adapters.TYPESCRIPT if jest_runner.is_node(row.node) else {".py"}
    return (
        bool(case.strip())
        and path in row.paths
        and not any(char in row.node for char in "\r\n\0")
        and row.feature.endswith(".feature")
        and all(PurePosixPath(source).suffix in suffixes for source in row.paths)
    )


def _bindings(index: Index, item: Item, saved: list[_Binding] | None = None) -> list[_Binding]:
    """Join all rows to the exact owner and feature. Only a measured check can supply new node IDs."""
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
    """Share one lazy project inventory and file fingerprints within a single recheck."""

    root: Path
    index: Index
    name: str | None  # the mutmut that Python code needs, or None without one
    project: Path | None = None  # the original project of a copy, which holds no installed packages
    _hashes: dict[str, str] = field(default_factory=dict, init=False)

    @cached_property
    def _paths(self) -> frozenset[str]:
        # A runner copy also contains fixtures and hidden data that are not sources for lint.
        def excluded(folder: Path) -> bool:
            return folder.name == "__pycache__" or (folder / ".git").exists() or (folder / "CACHEDIR.TAG").is_file()

        return frozenset(path for path in adapters.source_paths(self.root, exclude=excluded) if _input(Path(path)))

    @cached_property
    def _linked(self) -> str:
        """Digest all tagged tests and all matched scenarios: a result can rest on a catch of any of them."""
        items = [item for item in self.index.defined.values() if item.id.kind == "req"]
        found = [region for item in items for region in judge.regions(self.index, item, judge.KINDS["tested"])]
        cases = sorted(
            (str(pair.parent.id), str(pair.scenario.id), pair.case.path, [row.line for row in pair.case.examples])
            for pair in self.index.pairing.pairs
            if pair.parent is not None
        )
        return digest(canonical([region_hash(self.root, found), cases]).encode("ascii"))

    def _pool(self, rows: Sequence[_Binding], saved: Collection[str] | None) -> dict[str, object]:
        """Bind a result to the linked tests of every requirement. For lint only the record names the step files."""
        features = {pair.case.path for pair in self.index.pairing.pairs if pair.parent is not None}
        if saved is None:
            saved = {path for match in self.index.bdd_nodes for path in match.paths}
        sources = {path for path in saved if not path.endswith(".feature")}.union(*(row.paths for row in rows))
        files = [{"path": path, "digest": self._source(path)} for path in sorted(features | sources)]
        return {"tests": self._linked, "files": files}

    @cached_property
    def _packages(self) -> dict[str, str]:
        return jest_runner.identity(self.project or self.root)

    def _jest(self, item: Item, rows: Sequence[_Binding]) -> dict[str, object] | None:
        """Bind an owner's Jest cases to the installed packages. Another owner never reads a manifest."""
        nodes = {row.node for row in rows if jest_runner.is_node(row.node)}.union(jest_nodes(self.index, [item.id.key]))
        if not nodes:
            return None
        return {"rule": jest_runner.RULE, "versions": dict(self._packages), "tests": sorted(nodes)}

    def file(self, path: str) -> Path | None:
        """Accept only a current source and recheck each component before opening it."""
        if path not in self._paths or self.root.is_symlink():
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
        """Compute the detection key from measured rows or a complete set of file-only history claims."""
        rows = _bindings(self.index, item, saved)
        if code is None:
            code = judge.regions(self.index, item, judge.KINDS["implemented"])
        jest = self._jest(item, rows)
        name = self.name
        if jest is not None and not any(region.path.endswith(".py") for region in code):
            name = f"jest {self._packages['jest']}"
        if name is None:
            msg = f"evidence: mutmut is not installed, and the Python code of {item.id} needs it"
            raise EvidenceError(msg)
        result: dict[str, object] = {
            "regions": region_hash(self.root, code),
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
        """Bind a key to the marks its result rests on and to the whole file that the judge saw for each."""
        rows = [
            {"mark": mark, "path": path, "digest": self._source(path)} for mark, path in sorted(equivalents.items())
        ]
        return {**key, "equivalents": rows} if rows else key


def _recorded_code(source: _KeyInputs, item: Item, entry: object, version: int | None) -> list[Region]:
    """Read the last check's measured locations, treating a missing or unsafe location as stale."""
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
        if not (0 < part.first <= part.last) or part.path.endswith(".feature") or source.file(part.path) is None:
            return []
        code.append(Region(item.id, part.path, part.first, part.last))
    return code


def keys(  # noqa: PLR0913 - what the record or the check adds is optional and passed by name
    root: Path,
    index: Index,
    held: Collection[str],
    *,
    recorded: Mapping[str, object] | None = None,
    version: int | None = None,
    equivalents: Mapping[str, Mapping[str, str]] | None = None,
) -> dict[str, dict[str, object]]:
    """Rehash current files at measured locations. Only a raw version 3 slot can omit the record version.

    A check gives the equivalents that it confirmed. For lint a recorded one stands while its mark and answer do.
    """
    if not held:
        return {}
    entries = recorded.get("requirements") if recorded is not None else None
    source = _KeyInputs(root, index, tool())
    named = _named_paths(index, held)
    current = {}
    for item in index.defined.values():
        req = str(item.id)
        if req not in held:
            continue
        if recorded is None:
            if source.name is not None or _owned_jest_nodes(index, item):
                current[req] = source.marked(source.key(item), (equivalents or {}).get(req, {}))
        elif isinstance(entries, dict):
            entry = held.get(req) if isinstance(held, Mapping) else None
            previous = entry.get("key") if isinstance(entry, dict) else None
            # A stale saved claim affects this owner only. Never fall back to a live measurement in lint.
            with contextlib.suppress(EvidenceError, OSError):
                if code := _recorded_code(source, item, entries.get(req), version):
                    bound = source.key(
                        item, code, saved=_saved_bindings(previous), pool=named.union(_saved_pool(previous))
                    )
                    current[req] = source.marked(bound, _standing(index, item, previous, recorded))
    return current


def _named_paths(index: Index, held: Collection[str]) -> set[str]:
    """Return the binding and step files that any saved entry of a present requirement names.

    Each result can rest on all of them, so an entry whose own list lacks one matches no key.
    """
    paths: set[str] = set()
    if isinstance(held, Mapping):
        for item in index.defined.values():
            entry = held.get(str(item.id))
            key = entry.get("key") if isinstance(entry, dict) else None
            with contextlib.suppress(EvidenceError):  # a malformed claim affects its owner only
                paths.update(path for row in _saved_bindings(key) for path in row.paths)
    return paths


def _saved_equivalents(key: object) -> dict[str, str]:
    """Return the path of each mark that a recorded result rests on."""
    rows = key.get("equivalents", []) if isinstance(key, dict) else []
    shape = {"mark", "path", "digest"}
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and row.keys() == shape and all(isinstance(value, str) for value in row.values())
        for row in rows
    ):
        msg = "evidence: malformed equivalent mutants in the assessment"
        raise EvidenceError(msg)
    return {row["mark"]: row["path"] for row in rows}


def _saved_pool(key: object) -> list[str]:
    """Return the files of all linked scenarios that a recorded result rests on. A key without them matches none."""
    pool = key.get("pool") if isinstance(key, dict) else None
    if pool is None:
        return []
    rows = pool.get("files") if isinstance(pool, dict) and pool.keys() == {"tests", "files"} else None
    if (
        not isinstance(rows, list)
        or not all(isinstance(row, dict) and row.keys() == {"path", "digest"} for row in rows)
        or not all(isinstance(value, str) for row in rows for value in (pool["tests"], *row.values()))
    ):
        msg = "evidence: malformed linked tests in the assessment"
        raise EvidenceError(msg)
    return [row["path"] for row in rows]


def _standing(index: Index, item: Item, key: object, recorded: Mapping[str, object]) -> dict[str, str]:
    """Keep the recorded marks that any requirement still holds and whose saved answer still confirms them."""
    marks = equivalent.fingerprints(index)
    return {
        mark: path
        for mark, path in _saved_equivalents(key).items()
        if mark in marks and (row := equivalent.confirmed(recorded, str(item.id), mark)) and row["path"] == path
    }


def _current_key(index: Index, item: Item, value: object) -> bool:
    """Return whether a key has exactly the fields and shapes that this version writes for the item."""
    if not isinstance(value, dict):
        return False
    fields = {"regions", "tests", "tool", "detection", "pool"}
    if index.scope != "main":
        fields.add("scope")
    fields.update(value.keys() & {"bdd", "jest", "equivalents"})
    if value.keys() != fields or value.get("scope", "main") != index.scope:
        return False
    try:
        _bindings(index, item, _saved_bindings(value))
        _saved_equivalents(value)
        _saved_pool(value)
    except EvidenceError:
        return False
    return (
        value["detection"] == _DETECTION
        and _current_tool(value["tool"], value.get("jest"))
        and all(
            isinstance(part, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", part)
            for part in (value["regions"], value["tests"])
        )
    )


def _current_tool(name: object, jest: object) -> bool:
    """Accept mutmut for Python code, and the Jest of a well-formed `jest` field for TypeScript alone."""
    mutmut = isinstance(name, str) and re.fullmatch(rf"mutmut {MUTMUT_MAJOR}\.\d[\w.+-]*", name) is not None
    if jest is None:
        return mutmut
    if not isinstance(jest, dict) or jest.keys() != {"rule", "versions", "tests"}:
        return False
    versions, tests = jest["versions"], jest["tests"]
    return (
        jest["rule"] == jest_runner.RULE
        and isinstance(versions, dict)
        and versions.keys() == jest_runner.PACKAGES.keys()
        and isinstance(tests, list)
        and bool(tests)
        and all(isinstance(node, str) and jest_runner.is_node(node) for node in tests)
        and (mutmut or name == f"jest {versions['jest']}")
    )


def merged(
    held: Mapping[str, dict[str, object]],
    fresh: Mapping[str, dict[str, object]],
    index: Index,
    levels: Mapping[str, str],
) -> dict[str, dict[str, object]]:
    """Return the evidence slot as a run leaves it: held, with the run's own requirements' entries replaced.

    The run's own are the requirements whose files it set out to change: each takes its fresh entry, or none when the
    run reached no verdict on it. Keep extensions only for an unchanged valid result under the same current key.
    """
    owners = {str(item.id): item for item in index.defined.values()}
    files = set(_measured_files(index, levels))
    reached = _mutated(index, files)
    kept = {req: entry for req, entry in held.items() if req not in reached}
    for req, entry in fresh.items():
        previous = held.get(req, {})
        result = entry.get("result")
        current = entry.get("key")
        if (
            result in ("passed", "failed")
            and previous.get("result") == result
            and previous.get("key") == current
            and req in owners
            and _current_key(index, owners[req], current)
        ):
            kept[req] = {**previous, **entry}
        else:
            kept[req] = entry
    return kept


def _killed(code: Sequence[Region], found: Evidence, req: str) -> bool:
    """Return whether linked tests detected a mutation within the requirement's own measured regions."""
    return any(each.code in _KILLED and each.subject == req and _inside(each, code) for each in found.mutants)


def _mutated(index: Index, files: Collection[str]) -> dict[str, tuple[Item, list[Region]]]:
    """Return each `req` with a covered region in one of the files mutmut mutates, with all its covered regions."""
    found: dict[str, tuple[Item, list[Region]]] = {}
    for item, region in _impl_regions(index):
        found.setdefault(str(item.id), (item, []))[1].append(region)
    return {req: (item, code) for req, (item, code) in found.items() if any(region.path in files for region in code)}


def evidenced(
    levels: Mapping[str, str],
    held: Mapping[str, Mapping[str, object]],
    current: Mapping[str, Mapping[str, object]],
    *,
    judged: bool,
) -> dict[str, str]:
    """Return the levels with each requirement raised to evidenced whose entry is `passed` under its current key.

    current gives each requirement's key in the work tree, as `keys` does; an entry under any other key is stale.
    With `judged`, as in `earnest check`, a requirement must be judged; without it, as in `earnest lint`, traced.
    Only a judged requirement gets a `passed` entry.
    """
    floor = "judged" if judged else "traced"

    def counts(req: str) -> bool:
        entry = held.get(req, {})
        return entry.get("result") == "passed" and req in current and entry.get("key") == current[req]

    return {req: "evidenced" if level == floor and counts(req) else level for req, level in levels.items()}


def _surviving(mutants: Iterable[Mutant]) -> list[Mutant]:
    kept = []
    for mutant in mutants:
        if mutant.code in _SURVIVING:
            kept.append(mutant)
        elif mutant.code not in _KILLED | {_UNTRIED}:
            status = _INCOMPLETE.get(mutant.code, f"the exit code {mutant.code}, which mutmut does not list")
            msg = (
                f"evidence: mutmut left {mutant.key} at {mutant.path}:{mutant.line} {status}, so its run is incomplete"
            )
            raise EvidenceError(msg)
    return kept


def counted(index: Index, mutants: Iterable[Mutant]) -> list[Mutant]:
    """Return the survivors that count against their requirement: those within its measured code.

    Raises:
        EvidenceError: a mutant's status says that the campaign is incomplete.
    """
    regions: dict[str, list[Region]] = {}
    for item, region in _impl_regions(index):
        regions.setdefault(str(item.id), []).append(region)
    return [mutant for mutant in _surviving(mutants) if _inside(mutant, regions.get(mutant.subject, ()))]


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
    """Fail each requirement whose run stopped early, whatever becomes of its survivors, and say what is missing."""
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
    """Fail each requirement that rests on the tests of others alone, at the first line where they caught a mutant."""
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
    """Show what a survivor changes, and the exact line that marks it or why its mark does not count."""
    before, after = map(judge.escaped, mutant.edit)
    advice = doubt or (
        "if both always behave the same, put this line with your reason into the requirement's text and the judge checks"
        " it, once for every requirement that measures this code:"
        f" `**Equivalent**: {mutant.subject} at {mutant.fingerprint}, <reason>`"
    )
    return f"; {_short(mutant)} turns `{before}` into `{after}`: {advice}"


def _test_findings(root: Path, index: Index, failing: Collection[str]) -> list[Finding]:
    nearest: dict[tuple[str, tuple[str, int]], Link] = {}  # each failing test and requirement, at its closest tag
    tagged = _test_tags(root, index, _req_keys(index))
    for link, nodes in sorted(tagged, key=lambda pair: (pair[0].path, pair[0].line)):
        for node in set(nodes) & set(failing):
            nearest[node, link.target.key] = link  # a later tag of one id is closer, as its nodes start at the tag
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
