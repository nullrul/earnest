"""Impact: the coverage map that `check --stage` takes, the impact of a change, and the evidence of `--evidence`."""

import ast
import configparser
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
import urllib.parse
import warnings
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from earnest import git, judge
from earnest.git import Hunk
from earnest.index import Index, Item, Link, Region
from earnest.reporter import Finding, Impact, evidence_message


COVERAGE = ".earnest/coverage"
# The variables of a test run that is already going, which would steer the map run into that run's data and options.
_INHERITED = ("PYTEST_", "COV_CORE_", "COVERAGE_")

MAP_TIMEOUT = 900  # seconds the map run may take, generous for a slow suite, so a hanging test cannot hang the gate
_INTERRUPTS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)  # what cli turns into KeyboardInterrupt
_NO_MAP = {2: "interrupted", 3: "internal error", 4: "usage error", 5: "no tests collected"}  # pytest's exit codes
_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")  # a commit, so a record that names anything else names no path
CoverageMap = dict[tuple[str, int], tuple[str, ...]]
_TEST_TYPES = frozenset({"utest", "itest", "stest"})
_DEF = re.compile(r"([ \t]*)(?:async[ \t]+)?def[ \t]+(test\w*)[ \t]*\(")
_CLASS = re.compile(r"class[ \t]+(Test\w*)\b")
MUTMUT_MAJOR = "3"  # the major whose result format the reader parses
_CLICK = "\u01c1"  # mutmut's separator of class and method in a mutant's name (U+01C1)
_VERSION = "import importlib.metadata as m; print(m.version('mutmut'))"
# mutmut 3.8's `status_by_exit_code`, read once: no test killed the mutant, or a test or the type check stopped it
_SURVIVING = frozenset({0, 5, 33})  # survived, no tests
_KILLED = frozenset({1, 3, 37})  # killed, caught by type check
_TIMEOUTS = frozenset({36, 24, -24, 152, 255})  # timeout, on the wall clock: read as StrykerJS's Timeout, no kill
_SKIPPED = frozenset({34})  # skipped: neither a survivor nor a kill
_ERRORED = -1  # StrykerJS's RuntimeError, which mutmut has no code for: no test gave the mutant a verdict
_IGNORED = -2  # StrykerJS's Ignored, which mutmut has no code for: a disable comment kept it from the tests
_TIMED_OUT = -3  # StrykerJS's Timeout: no verdict, as a slow machine gives a surviving mutant one too
_INCOMPLETE = {
    -9: "segfault",
    -11: "segfault",
    35: "suspicious",
    2: "interrupted",
    None: "not checked",
    _ERRORED: "errored (RuntimeError)",
    _IGNORED: "ignored (a Stryker disable comment)",
    _TIMED_OUT: "timed out (Timeout), which a slow run gives a survivor too",
}
STRYKER_MAJOR = "10"  # the major whose report the reader parses
_TYPESCRIPT = (".ts", ".tsx", ".mts", ".cts")
_CORE = ("node_modules", "@stryker-mutator", "core")  # StrykerJS's own package, under the repository's root
_MODULES = re.compile(r"(?:[^/]*/)*?node_modules(?=/|$)", re.IGNORECASE)  # a path's first node_modules directory
_GLOB = re.compile(r"[][*?{}()!@+]")  # a glob character, which `_stryker_run` replaces with `?`
# module hooks, as no setting does it: the `@babel/core` StrykerJS's instrumenter imports reads no repository Babel or
# browserslist configuration
# shortcut: only parseAsync and parseSync, the calls StrykerJS 10 makes, are wrapped; wrap another when a release does
_HOOKS = "data:text/javascript," + urllib.parse.quote(
    'const own = "{ ...options, babelrc: false, configFile: false, browserslistConfigFile: false }";'
    ' const wrap = (url) => "data:text/javascript," + encodeURIComponent(`import * as babel from ${JSON.stringify(url)};'
    " export * from ${JSON.stringify(url)}; export const parseAsync = (code, options) => babel.parseAsync(code, ${own});"
    " export const parseSync = (code, options) => babel.parseSync(code, ${own});`);"
    " export function resolve(specifier, context, next) {"
    ' const done = (found) => specifier === "@babel/core"'
    ' && context.parentURL?.includes("/@stryker-mutator/instrumenter/") ? { ...found, url: wrap(found.url) } : found;'
    " const found = next(specifier, context); return found instanceof Promise ? found.then(done) : done(found); }"
)
# a preload for StrykerJS's own process, not its workers, whose Jest runs as Jest alone does: it binds the
# `listen(callback)` of its logging server, which would listen on every interface, to the loopback address its
# workers' `connect(port, "localhost")` reaches, the first `localhost` gives under the ADDRCONFIG hint Node's connect
# adds, and registers `_HOOKS`, synchronously where Node (22.15 on) has registerHooks, else off the main thread
_PRELOAD = "data:text/javascript," + urllib.parse.quote(
    'import dns from "node:dns"; import net from "node:net"; import module from "node:module";'
    " const listen = net.Server.prototype.listen; net.Server.prototype.listen = function (...args) {"
    ' if (typeof args[0] !== "function") return listen.apply(this, args);'
    ' dns.lookup("localhost", { hints: dns.ADDRCONFIG }, (error, address) =>'
    ' error ? this.emit("error", error) : listen.call(this, 0, address, ...args)); return this; };'
    f" const hooks = {json.dumps(_HOOKS)};"
    " module.registerHooks ? module.registerHooks(await import(hooks)) : module.register(hooks);"
)
# Earnest's own StrykerJS configuration, which `_stryker_run` completes; no repository one is read. The Jest runner,
# without findRelatedTests so the initial test run runs the whole suite, is the one plugin, by name, as the default
# `@stryker-mutator/*` imports every package installed there; a 60 s timeoutMS so load seldom times a mutant out
_STRYKER_CONFIG = {
    "testRunner": "jest",
    "jest": {"enableFindRelatedTests": False},
    "plugins": ["@stryker-mutator/jest-runner"],
    "appendPlugins": [],
    "checkers": [],
    "incremental": False,
    "reporters": ["json"],
    "timeoutMS": 60000,
}
# each StrykerJS status as the mutmut code of the same reading, so `_surviving`, `_killed` and `_mutant_findings` serve
# both; a RuntimeError or Timeout mutant got no verdict from the tests, so one on a line of an `impl` region refuses the
# run like Pending (one outside every region hides no survivor that counts), and so does an Ignored one, which under
# Earnest's configuration only a disable comment gives; a CompileError, which only a checker gives, is skipped
_STRYKER_CODES = {
    "Survived": 0,
    "NoCoverage": 33,
    "Killed": 1,
    "Timeout": _TIMED_OUT,
    "CompileError": 34,
    "RuntimeError": _ERRORED,
    "Ignored": _IGNORED,
    "Pending": None,
}


def map_file(root: Path, commit: str) -> Path:
    """Return the coverage data file of the map taken at commit."""
    return root / COVERAGE / commit


def _report(root: Path, commit: str) -> Path:
    return root / COVERAGE / f"{commit}.json"


def is_commit(text: object) -> bool:
    """Return whether text is a full commit sha, the only name a coverage map is kept under."""
    return isinstance(text, str) and _SHA.fullmatch(text) is not None


def take_map(root: Path, commit: str, python: str = sys.executable) -> str | None:
    """Take the coverage map at commit: run the repository's tests under pytest-cov with per-test contexts.

    The run uses the interpreter that runs Earnest, reads no stdin and stops after `MAP_TIMEOUT` seconds. Its data
    file is `.earnest/coverage/<commit>` and its JSON report, with the contexts, `.earnest/coverage/<commit>.json`.
    Earnest's own options write nothing outside `.earnest/`: no cache, bytecode, log file or `.coverage`, with the
    repository's `addopts` and coverage configuration left out; the repository's tests themselves run under the
    test-suite trust model. A failing test still gives a map. A run that times out, that pytest ends with exit code 2
    to 5, or that gives no coverage data gives none, and leaves an earlier map at the commit as it was.

    Returns:
        None when the map was taken, else the reason it was not, for the summary.

    Raises:
        OSError: `.earnest/coverage/` cannot be written.
        ValueError: commit is not a full commit sha.
    """
    if not is_commit(commit):
        msg = f"{commit!r} is not a commit"
        raise ValueError(msg)
    directory = root / COVERAGE
    directory.mkdir(parents=True, exist_ok=True)
    data, report = directory / f"{commit}.tmp", directory / f"{commit}.json.tmp"  # moved into place once whole
    try:
        reason = _map_run(root, python, data, report)
        if reason is None:
            report.replace(_report(root, commit))
            data.replace(map_file(root, commit))
    finally:
        data.unlink(missing_ok=True)
        report.unlink(missing_ok=True)
    return reason


def _map_run(root: Path, python: str, data: Path, report: Path) -> str | None:
    env = _environment() | {"COVERAGE_FILE": str(data), "PYTHONDONTWRITEBYTECODE": "1"}
    tests = ["--cov=.", "--cov-context=test", "--cov-report=", f"--cov-config={os.devnull}"]
    # ponytail: `cache_dir` is the cache provider's own option, so with the provider off `-o cache_dir=` is an unknown
    # option that fails a repository with `filterwarnings = error`; turning the provider off already writes no cache
    options = ["-p", "no:cacheprovider", "-o", "addopts=", "-o", "log_file=", "-q"]
    code = _run([python, "-m", "pytest", *tests, *options], root, env)
    if code is None:
        return f"the test run timed out after {MAP_TIMEOUT} s"
    if code in _NO_MAP:
        return f"pytest exited {code} ({_NO_MAP[code]})"
    if not data.is_file() or data.stat().st_size == 0:
        return "the test run gave no coverage data"
    reported = _run(
        [python, "-m", "coverage", "json", "--show-contexts", f"--rcfile={os.devnull}", "-o", str(report)], root, env
    )
    if reported is None:
        return f"the coverage report timed out after {MAP_TIMEOUT} s"
    if reported != 0 or not report.is_file():
        return "coverage could not report the test contexts"
    return None


def _environment() -> dict[str, str]:
    """Return Earnest's environment less the variables of a test run already going, for the runs Earnest starts."""
    return {name: value for name, value in os.environ.items() if not name.startswith(_INHERITED)}


def _run(command: list[str], root: Path, env: Mapping[str, str]) -> int | None:
    """Run the repository's own tests or report, as `check --stage` promises; None when it timed out."""
    done = _process(command, root, env)
    return None if done is None else done.returncode


def _process(
    command: list[str], root: Path | None, env: Mapping[str, str]
) -> subprocess.CompletedProcess[bytes] | None:
    """Run command with no stdin, its output captured, for at most `MAP_TIMEOUT` seconds; None when it timed out.

    The command runs in its own session, so a timeout or an interrupt kills its whole process group, such as the
    workers mutmut forks, not the direct child alone. An interrupt while the child starts waits until it can.
    """
    pending: list[int] = []
    # held, not blocked: a blocked signal mask would pass on to the command, and a caught handler does not
    handlers = {number: signal.signal(number, lambda number, _: pending.append(number)) for number in _INTERRUPTS}
    try:
        child = subprocess.Popen(  # noqa: S603
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException:
        _resume(handlers, pending)
        raise
    with child:
        try:
            _resume(handlers, pending)
            out, err = child.communicate(timeout=MAP_TIMEOUT)
        except BaseException as error:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            if isinstance(error, subprocess.TimeoutExpired):
                return None
            raise
    return subprocess.CompletedProcess(command, child.returncode, out, err)


def _resume(handlers: Mapping[signal.Signals, Any], pending: list[int]) -> None:
    """Put the caller's handlers back, then raise each interrupt held meanwhile, so the caller's handler decides."""
    for number, handler in handlers.items():
        signal.signal(number, handler)
    for held in pending:
        signal.raise_signal(held)


def read_map(root: Path, commit: str) -> CoverageMap | None:
    """Return the coverage map taken at commit: each file and line, with the sorted node ids of the tests that ran it.

    A context is a pytest node id with its phase suffix, such as `|run`, dropped; the empty context of collection is
    no test. None means no map exists for the commit, or it cannot be read.
    """
    if not is_commit(commit):
        return None
    try:
        data = json.loads(_report(root, commit).read_text(encoding="utf-8"))
        files = data["files"]
        found: dict[tuple[str, int], set[str]] = {}
        for name, entry in files.items():
            path = _relative(root, name)
            for line, contexts in entry.get("contexts", {}).items():
                tests = {context.rpartition("|")[0] or context for context in contexts if context}
                if tests:
                    found.setdefault((path, int(line)), set()).update(tests)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return {place: tuple(sorted(tests)) for place, tests in sorted(found.items())}


def _relative(root: Path, name: str) -> str:
    path = Path(name)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()
    return path.as_posix()


@dataclass(frozen=True)
class Selection:
    """What impact selects for a change: the impact section, and each line that selected the full suite.

    `degraded` holds each changed line, as its file and line; `deleted` each deleted line, as its file, the line of the
    work tree it was deleted at, and its line in the baseline commit.
    """

    impact: Impact
    degraded: tuple[tuple[str, int], ...]
    deleted: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class Change:
    """A change since the change baseline: its hunks, deletions kept, and the baseline, whose map impact reads."""

    hunks: Mapping[str, Sequence[Hunk]]
    base: str


def select(root: Path, index: Index, change: Change, coverage: CoverageMap | None) -> Selection:
    """Select the tests a change impacts, by the Impact rule.

    The map is the baseline's, so a changed line is seen through the baseline line its hunk pairs it with, and selects
    the tests whose contexts covered it. A line the map never saw selects every
    test whose tag names, on type and name, what a tag region holding the line names. A line in no tag region selects
    the full suite, every test the map holds, and is degraded. A line deleted since the baseline selects the tests that
    covered it in the map; with no such data it selects the full suite and is degraded, at the line
    of the work tree it was deleted at. The requirements are those the changed tag regions
    name, and what they cover up to the requirements, at their current revision; the features are the `feat` items
    above them.
    """
    tests: set[str] = set()
    named: set[tuple[str, str]] = set()
    degraded: list[tuple[str, int]] = []
    deleted: list[tuple[str, int, int]] = []
    for path, hunks in sorted(change.hunks.items()):
        for hunk in hunks:
            for old in hunk.deleted_lines:
                covered = coverage.get((path, old), ()) if coverage is not None else ()
                tests.update(covered)
                if not covered:
                    deleted.append((path, max(hunk.new_start + max(hunk.new_count - 1, 0), 1), old))
        for line in sorted({line for hunk in hunks for line in hunk.new_lines}):
            keys = {region.target.key for region in index.regions_at(path, line)}
            named |= keys
            seen = _seen(coverage, hunks, path, line)
            if seen:
                tests.update(seen)
            elif keys:
                tests.update(tagged_tests(root, index, keys))
            else:
                degraded.append((path, line))
    if (degraded or deleted) and coverage:
        tests.update(test for found in coverage.values() for test in found)
    above = _covered(index, named)
    selected = Impact(
        requirements=_current(index, above, "req"),
        features=_current(index, above, "feat"),
        tests=tuple(sorted(tests)),
        degraded=bool(degraded or deleted),
        base=change.base,
        mapped=coverage is not None,
    )
    return Selection(selected, tuple(degraded), tuple(deleted))


def _seen(coverage: CoverageMap | None, hunks: Sequence[Hunk], path: str, line: int) -> tuple[str, ...]:
    if coverage is None:
        return ()
    old = git.old_line(hunks, line)
    return () if old is None else coverage.get((path, old), ())


def tagged_tests(root: Path, index: Index, keys: Collection[tuple[str, str]]) -> list[str]:
    """Return the pytest node ids of the test functions in the regions of the test tags that name one of keys.

    Only Python test files give node ids: a `def test…` at the top of the file, or in a `class Test…`.
    """
    return sorted({node for _, nodes in _test_tags(root, index, keys) for node in nodes})


def _test_links(index: Index, keys: Collection[tuple[str, str]]) -> Iterator[Link]:
    """Yield each test tag, in any language, that names one of keys."""
    return (link for link in index.links if link.owner is None and link.type in _TEST_TYPES and link.target.key in keys)


def _test_tags(root: Path, index: Index, keys: Collection[tuple[str, str]]) -> Iterator[tuple[Link, list[str]]]:
    """Yield each Python test tag that names one of keys, with the node ids of the tests in its region."""
    for link in _test_links(index, keys):
        if not link.path.endswith(".py"):
            continue
        for region in index.regions_at(link.path, link.line):
            if region.target == link.target:
                yield link, _node_ids(root, link.path, link.line, region.last)  # from the tag: regions of one id merge


def _node_ids(root: Path, path: str, first: int, last: int) -> list[str]:
    try:
        text = (root / path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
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
            found += [f"{path}::{node.name}::{name}" for name in _tests(node.body, first, last)]
        found += [f"{path}::{name}" for name in _tests([node], first, last)]
    return found


def _tests(body: Iterable[ast.stmt], first: int, last: int) -> list[str]:
    """Return the names of the `test…` functions of body whose `def` line is in [first, last]."""
    return [
        node.name
        for node in body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test")
        and first <= node.lineno <= last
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


def _covered(index: Index, start: Iterable[tuple[str, str]]) -> set[tuple[str, str]]:
    """Return start and everything its items cover, through `Covers:` lines, transitively."""
    edges: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for link in index.links:
        if link.key == "Covers" and link.owner is not None:
            edges.setdefault(link.owner.key, set()).add(link.target.key)
    seen = set(start)
    queue = deque(seen)
    while queue:
        for target in edges.get(queue.popleft(), ()):
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def _current(index: Index, keys: Iterable[tuple[str, str]], kind: str) -> tuple[str, ...]:
    return tuple(sorted(str(index.defined[key].id) for key in keys if key[0] == kind and key in index.defined))


class EvidenceError(Exception):
    """The evidence layer cannot run: mutmut or StrykerJS is missing or of another version, or a run gives no result."""


@dataclass(frozen=True)
class Mutant:
    """One mutant a mutation run ran: the file and line it changes, its key, and mutmut's code for it, None if unchecked.

    `end` is the last line it changes: its line for mutmut, and later for a StrykerJS mutant of a block. A StrykerJS
    mutant's code is the mutmut code of the same reading, as `_STRYKER_CODES` gives it.
    """

    path: str
    line: int
    key: str
    code: int | None
    end: int


@dataclass(frozen=True)
class Evidence:
    """What `--evidence` found: the tools that ran, the failing tagged tests, and every mutant mutmut and StrykerJS ran.

    `tool` is the mutmut tool, "" when mutmut had nothing to run, and `stryker` the StrykerJS one when StrykerJS ran.
    With a failing tagged test neither runs, so `mutants` is empty.
    """

    tool: str
    failing: tuple[str, ...]
    mutants: tuple[Mutant, ...]
    stryker: str | None = None


def tool() -> str | None:
    """Return the `tool` of an evidence key: `mutmut <version>` in Earnest's own interpreter, or None without one."""
    try:
        return f"mutmut {version('mutmut')}"
    except PackageNotFoundError:
        return None


def mutation_files(index: Index, levels: Mapping[str, str]) -> list[str]:
    """Return the files the run mutates: the Python and TypeScript files holding an `impl` region of a traced requirement."""
    paths = {region.path for item, region in _impl_regions(index) if levels.get(str(item.id), "untraced") != "untraced"}
    return sorted(path for path in paths if path.endswith((".py", *_TYPESCRIPT)))


def stryker_tool(root: Path) -> str | None:
    """Return the `tool` of a TypeScript evidence key: `StrykerJS <version>` installed in root, or None without one."""
    try:
        return f"StrykerJS {_package(root)['version']}"
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def _package(root: Path) -> Any:  # noqa: ANN401 - a package.json, read as JSON
    return json.loads(root.joinpath(*_CORE, "package.json").read_text(encoding="utf-8"))


def _tool_name(code: Sequence[Region], mutmut: str | None, stryker: str | None) -> str | None:
    """Return the tool of a key over the `impl` regions code: that of each language they are in, None if one is missing.

    StrykerJS's for a TypeScript file, mutmut's for any other; both, joined by ` + ` in sorted order.
    """
    found = {stryker if region.path.endswith(_TYPESCRIPT) else mutmut for region in code}
    return " + ".join(sorted(name for name in found if name)) if all(found) else None


def _impl_regions(index: Index) -> Iterator[tuple[Item, Region]]:
    """Yield each `req` item the index defines with each of its `impl` regions."""
    for item in index.defined.values():
        if item.id.type == "req":
            for region in judge.regions(index, item, judge.KINDS["implemented"]):
                yield item, region


def _req_keys(index: Index) -> list[tuple[str, str]]:
    return [key for key in index.defined if key[0] == "req"]


def evidence(root: Path, index: Index, levels: Mapping[str, str], python: str = sys.executable) -> Evidence:
    r"""Run the evidence layer on a temporary copy of the work tree: the suite and mutmut, then StrykerJS.

    The whole suite runs when `mutation_files` holds a Python file or a test outside TypeScript is tagged, a Gherkin
    scenario among them, so a failing tagged test counts though only TypeScript files are mutated; mutmut then runs on
    the Python files, as `take_map` runs pytest, under python, and only when the suite passes on the unmutated copy,
    since mutmut's own stats run aborts on any failing test. A failing tagged test gives the result without mutmut or
    StrykerJS, once Jest and the checks before StrykerJS pass. StrykerJS runs on the TypeScript files, with Earnest's own configuration and Jest, under the node on
    the PATH; with none to mutate, Jest alone runs when a TypeScript test is tagged. The tools run the copy's source
    and tests, trusted as running the suite is (the Evidence rule of the logic design), so only static content and
    honest failures are guarded against.

    Raises:
        EvidenceError: a Python file is to be mutated and mutmut is missing, of another major, or of another version
            under python; the copy's `pyproject.toml` has its own `[tool.mutmut]` or its `setup.cfg` its own
            `[mutmut]`; Git lists a link to a directory; the work tree holds a `mutants/` and a Python file is to be
            mutated; a Python file to mutate holds a lone CR or a `# pragma: no mutate`; an untagged test fails; node
            is not on the PATH, Git lists a path under a node_modules directory, or StrykerJS is not installed in root
            or of another major; a TypeScript file holds a lone CR, U+2028 or U+2029, or a file's name, its `\` read
            as `/`, is one; Jest exits non-zero on the copy, or does not run a file of tagged TypeScript tests; a
            StrykerJS run exits non-zero, or its report gives no mutant of a TypeScript file; or a run times out or
            gives no result.
        OSError: the copy cannot be written.
    """
    mutated = mutation_files(index, levels)
    files = [path for path in mutated if not path.endswith(_TYPESCRIPT)]
    typescript = [path for path in mutated if path.endswith(_TYPESCRIPT)]
    tagged = {link.path for link in _test_links(index, _req_keys(index))}
    # a tag of a test outside TypeScript, such as a Gherkin scenario's, not the node ids `tagged_tests` names, so a
    # tagged test it cannot name still runs
    suite = bool(files) or any(not path.endswith(_TYPESCRIPT) for path in tagged)
    name = _tool(python) if files else ""
    stryker = _stryker(root) if typescript else None
    # Jest runs whenever a TypeScript test is tagged, as the suite does for a Python one: before StrykerJS, else alone
    tests = {path for path in tagged if path.endswith(_TYPESCRIPT)}
    node = stryker[1][0] if stryker is not None else _node(root, "Jest") if tests else None
    with tempfile.TemporaryDirectory(prefix="earnest-evidence-") as temporary:
        copy = _copy(root, Path(temporary) / "tree")
        failing, mutants = _mutmut(root, index, copy, files, python) if suite else ([], [])
        # a failing tagged test skips StrykerJS alone: its checks and Jest still refuse the run
        if stryker is not None:
            _stryker_files(copy, typescript)
        if node is not None:  # after mutmut, whose `also_copy` would take the node_modules link
            _jest(root, copy, node, tests)
        if failing or stryker is None:
            return Evidence(name, tuple(failing), tuple(mutants))
        mutants += _stryker_run(copy, typescript, stryker[1])
        return Evidence(name, (), tuple(mutants), stryker=stryker[0])


def _mutmut(root: Path, index: Index, copy: Path, files: Sequence[str], python: str) -> tuple[list[str], list[Mutant]]:
    """Run the suite on the copy, then mutmut on files: the failing tagged tests, else every mutant mutmut ran."""
    if files:  # with none mutmut never runs, so its configuration is neither needed nor checked
        _configure(copy, files)
    failing = _suite(copy, copy.parent / "junit.xml", python)  # the report sits beside the copy, not in it
    untagged = sorted(set(failing) - set(tagged_tests(root, index, _req_keys(index))))
    if untagged:
        msg = f"evidence: the untagged test {', '.join(untagged)} fails on the unmutated code, so mutmut cannot run"
        raise EvidenceError(msg)
    if failing or not files:
        return failing, []
    if _run([python, "-m", "mutmut", "run"], copy, _environment()) is None:  # its exit code is no verdict
        msg = f"evidence: the mutmut run timed out after {MAP_TIMEOUT} s"
        raise EvidenceError(msg)
    return [], [mutant for path in files for mutant in _mutants(copy, path)]


def _stryker(root: Path) -> tuple[str, list[str]]:
    """Return the StrykerJS tool installed in root and the command that runs it under the node on the PATH."""
    node = _node(root, "StrykerJS")
    # shortcut: only root's own node_modules is looked in, so a workspace that installs StrykerJS elsewhere is not
    # supported; look up the package as node does when a repository needs it
    name = stryker_tool(root)
    if name is None:
        msg = f"evidence: StrykerJS is not installed in {root}: run npm ci"
        raise EvidenceError(msg)
    if name.removeprefix("StrykerJS ").split(".")[0] != STRYKER_MAJOR:
        msg = f"evidence: {name} is not StrykerJS {STRYKER_MAJOR}, whose report Earnest reads"
        raise EvidenceError(msg)
    try:
        script = root.joinpath(*_CORE, _package(root)["bin"]["stryker"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        msg = f"evidence: {name} names no stryker command in its package.json"
        raise EvidenceError(msg) from error
    # shortcut: StrykerJS 10 require()s Babel 8, which is ESM, and Node before 22.12 does so only behind this flag,
    # though Babel 8 declares ^22.18 || >=24.11; drop the flag when Node 22.12 becomes the supported floor
    return name, [node, "--experimental-require-module", "--import", _PRELOAD, str(script)]


def _node(root: Path, tool: str) -> str:
    """Return the node on the PATH, which tool needs, for a work tree root whose node_modules Git does not list."""
    node = shutil.which("node")
    if node is None:
        msg = f"evidence: node is not on the PATH, so {tool} cannot run"
        raise EvidenceError(msg)
    # a node_modules Git lists, in any case as macOS ignores it, would pass for the installed packages StrykerJS loads
    # its plugin and Babel from and links into its sandbox, where the tests alone may not, and would stand in the copy
    # where the Jest run links root's
    # shortcut: such a repository is refused, even one whose installed node_modules Git does not ignore; tell committed
    # files from installed ones when a repository needs that
    if listed := sorted({m[0] for path in git.work_tree_files(root) if (m := _MODULES.match(path))}):
        msg = f"evidence: Git lists {', '.join(listed)}, which {tool} would take for installed packages"
        raise EvidenceError(msg)
    return node


def _jest(root: Path, copy: Path, node: str, tests: Collection[str]) -> None:
    """Run Jest on the copy under node, its node_modules linked to root's, and refuse the run if any test fails.

    Jest runs every test it finds, where StrykerJS's initial test run misses those its sandbox leaves out, such as
    under a `.next` directory, so a failing one refuses the run here rather than StrykerJS's going ahead without it.
    A file of tests that Jest's JSON report, written beside the copy, shows it did not run, such as one its `testMatch`
    leaves out, refuses the run too, as the test tagged there is not shown to pass.
    """
    # root is absolute, so no resolve(), which raises RuntimeError on a symlink loop before Python 3.13
    (copy / "node_modules").symlink_to(root / "node_modules", target_is_directory=True)
    report = copy.parent / "jest.json"
    # shortcut: a failing Jest test refuses the run (exit 2) rather than raising evidence-failed at its tag; read each
    # test's result from the JSON report here when a repository needs it
    jest = str(root.joinpath(_CORE[0], "jest", "bin", "jest.js"))
    code = _run([node, jest, "--ci", "--json", f"--outputFile={report}"], copy, _environment())
    if code is None:
        msg = f"evidence: the Jest run timed out after {MAP_TIMEOUT} s"
        raise EvidenceError(msg)
    if code != 0:
        msg = f"evidence: Jest exited {code} on the unmutated code, so a test fails or the suite cannot run"
        raise EvidenceError(msg)
    try:
        results = json.loads(report.read_text(encoding="utf-8"))["testResults"]
        ran = {Path(result["name"]) for result in results}  # each by its real path, as Jest names it
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = "evidence: Jest wrote no readable report of the test files it ran"
        raise EvidenceError(msg) from error
    unrun = sorted(path for path in tests if copy.resolve() / path not in ran)
    if unrun:
        msg = f"evidence: Jest did not run {', '.join(unrun)}, so the test tagged there is not shown to pass"
        raise EvidenceError(msg)


def _stryker_files(copy: Path, files: Sequence[str]) -> None:
    """Refuse the run if a TypeScript file to mutate holds a line end only StrykerJS counts, or another passes for it."""
    for path in files:
        # Babel counts a lone CR, U+2028 and U+2029 as line ends and Earnest counts `\n` alone, so a mutant's line
        # would shift against the regions, whose lines the adapters number by `\n` alone; refused, not remapped
        text = (copy / path).read_bytes().decode("utf-8-sig", errors="replace")  # as the adapters decode it
        if terminator := re.search(r"\r(?!\n)|[\u2028\u2029]", text):
            line = text.count("\n", 0, terminator.start()) + 1
            msg = f"evidence: {path}:{line} holds a line terminator that StrykerJS counts and Earnest does not"
            raise EvidenceError(msg)
    # StrykerJS reads each `\` in a path as `/`, so a file named such as `src\x.ts` reports its mutants as src/x.ts's
    for name in sorted(path.relative_to(copy).as_posix() for path in copy.rglob("*")):
        if "\\" in name and (alias := name.replace("\\", "/")) in files:
            msg = f"evidence: StrykerJS reads the file {name} as {alias}, so its mutants would pass for that file's"
            raise EvidenceError(msg)


def _stryker_run(copy: Path, files: Sequence[str], command: Sequence[str]) -> list[Mutant]:
    """Run StrykerJS on files in the copy, its node_modules linked to root's by the Jest run, under Earnest's configuration.

    The configuration file and the report sit beside the copy, the configuration file as `run`'s argument, so StrykerJS
    looks for no repository one and no repository file blocks or passes for the report; the report counts only when
    StrykerJS exits 0.
    """
    report = copy.parent / "mutation.json"
    # mutate takes globs, resolved against StrykerJS's cwd, the copy's real path: each glob character of the absolute
    # path, the temporary directory's among them, matches as any one character
    mutate = [_GLOB.sub("?", str(copy.resolve() / path)) for path in files]
    # disableTypeChecks parses each file it matches, so a .js, .html or .vue one, which may need the repository's Babel
    # configuration to parse, is left out
    checks = _GLOB.sub("?", str(copy.resolve())) + "/**/*.{ts,tsx,mts,cts}"
    config = copy.parent / "stryker.config.json"
    # a temporary directory named for the run, which no repository file holds; one outside the copy finds no jest
    temporary = f".stryker-tmp-{os.urandom(8).hex()}"
    # shortcut: no repository setting passes through, so Jest finds its own configuration from the copy's root and
    # jest.projectType stays custom; pass jest.configFile, jest.projectType and tsconfigFile when a repository needs them
    owned = {
        **_STRYKER_CONFIG,
        "mutate": mutate,
        "disableTypeChecks": checks,
        "jsonReporter": {"fileName": str(report)},
        "tempDirName": temporary,
    }
    config.write_text(json.dumps(owned), encoding="utf-8")
    code = _run([*command, "run", str(config)], copy, _environment())
    if code is None:
        msg = f"evidence: the StrykerJS run timed out after {MAP_TIMEOUT} s"
        raise EvidenceError(msg)
    # Earnest's configuration sets no thresholds.break, so a run that finishes exits 0; any other exit is no verdict
    if code != 0:
        msg = f"evidence: StrykerJS exited {code}, so its run did not finish, such as when its initial test run failed"
        raise EvidenceError(msg)
    found = [mutant for mutant in stryker_mutants(report) if mutant.path in files]  # not a file a `?` also matched
    # a file StrykerJS left out, such as one under a directory it always ignores, would otherwise pass untested
    # shortcut: a file it makes no mutant of, such as one of constants, is refused too, as neither gives a mutant to
    # read; tell them apart by the directories StrykerJS ignores when a repository needs such a file tagged
    missing = sorted(set(files) - {mutant.path for mutant in found})
    if missing:
        msg = f"evidence: StrykerJS reported no mutant of {', '.join(missing)}, so no test is shown to kill one"
        raise EvidenceError(msg)
    return found


def _tool(python: str) -> str:
    try:
        own = version("mutmut")
    except PackageNotFoundError:
        msg = "evidence: mutmut is not installed"
        raise EvidenceError(msg) from None
    if own.split(".")[0] != MUTMUT_MAJOR:
        msg = f"evidence: mutmut {own} is not mutmut {MUTMUT_MAJOR}, whose results Earnest reads"
        raise EvidenceError(msg)
    if python != sys.executable:  # Earnest's own interpreter has the version just read
        try:
            done = _process([python, "-c", _VERSION], None, _environment())
        except OSError:
            done = None
        there = done.stdout.decode(errors="replace").strip() if done is not None and done.returncode == 0 else "missing"
        if there != own:
            msg = f"evidence: mutmut under {python} is {there}, not the {own} that Earnest reads"
            raise EvidenceError(msg)
    return f"mutmut {own}"


def _copy(root: Path, copy: Path) -> Path:
    copy.mkdir()
    # every listed file: a node_modules, which pytest may read, refuses a Jest run in `_node`, and a `mutants/`, whose
    # tests the runners must see, refuses a mutmut run in `_preflight`
    for path in git.work_tree_files(root):
        link = (root / path).is_symlink() and (root / path).is_dir()  # Git lists a link to a directory as one path
        # a tracked file deleted from the work tree is listed, but is not there
        if not (link or (root / path).is_file()):
            continue
        # shortcut: a link to a directory is refused, as StrykerJS's sandbox cannot copy one and mutmut's also_copy
        # copies the files it links to; hold it in the copy, StrykerJS run inPlace, and keep it from mutmut when a
        # repository needs one
        if link:
            msg = f"evidence: {path} is a link to a directory, which StrykerJS's sandbox cannot copy and mutmut follows"
            raise EvidenceError(msg)
        (copy / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / path, copy / path)
    return copy


class _CaseConfig(configparser.ConfigParser):
    """A parser that keeps each option name's case, so a case-sensitive key such as a package name survives."""

    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _preflight(copy: Path, files: Sequence[str]) -> None:
    """Refuse the run before mutmut starts on a copy whose result Earnest would misread.

    A `mutants/` in the copy refuses the run: mutmut would reuse the results it holds, such as a hand-run's, and
    leaving it out of the copy would hide its tests from the suite and Jest. So does a file that holds a lone CR, which
    Python counts as a line end and Earnest does not, so a mutant's line would shift out of its region; refused, not
    remapped, as the adapter reads a comment on through it where Python ends the comment. So does a file that holds
    mutmut's `# pragma: no mutate`: mutmut makes no mutant of the code it names and reports none, so unlike
    StrykerJS's Ignored no result shows it. The test is mutmut's own: `# pragma:` and `no mutate` in one comment.
    """
    if (copy / "mutants").exists():
        msg = "evidence: the work tree holds mutants/, where mutmut writes its results: delete it or have Git ignore it"
        raise EvidenceError(msg)
    for path in files:
        data = (copy / path).read_bytes()
        if terminator := re.search(rb"\r(?!\n)", data):
            line = data.count(b"\n", 0, terminator.start()) + 1
            msg = f"evidence: {path}:{line} holds a lone CR, which Python counts as a line end and Earnest does not"
            raise EvidenceError(msg)
        # shortcut: the test reads the whole line, so a string that holds both refuses the run too; read the COMMENT
        # tokens with tokenize when a repository needs such a string
        for line, text in enumerate(data.split(b"\n"), 1):
            if b"# pragma:" in text and b"no mutate" in text:
                msg = f"evidence: {path}:{line} holds a `# pragma: no mutate`, which keeps code from mutmut's mutants"
                raise EvidenceError(msg)


def _configure(copy: Path, files: Sequence[str]) -> None:
    """Merge mutmut's section into the copy's `setup.cfg`, which mutmut reads only without a `[tool.mutmut]`."""
    _preflight(copy, files)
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
    # every top-level entry, so the tests find what they need beside `src/` and `tests/`, such as a `pytest.ini`
    entries = sorted({path.name for path in copy.iterdir()} | {"setup.cfg"})
    config["mutmut"] = {"source_paths": "\n" + "\n".join(files), "also_copy": "\n" + "\n".join(entries)}
    with (copy / "setup.cfg").open("w", encoding="utf-8") as out:
        config.write(out)


def _suite(copy: Path, report: Path, python: str) -> list[str]:
    command = [python, "-m", "pytest", f"--junitxml={report}", "-o", "junit_family=xunit1", "-p", "no:cacheprovider"]
    if _run([*command, "-q"], copy, _environment()) is None:
        msg = f"evidence: the test run timed out after {MAP_TIMEOUT} s"
        raise EvidenceError(msg)
    return failures(report)


def failures(report: Path) -> list[str]:
    """Return the node ids of the tests an xunit1 JUnit report gives as failed or in error, a case's `[...]` dropped.

    Raises:
        EvidenceError: the report is missing or cannot be parsed, so the run gave no result.
    """
    try:
        cases = list(ET.parse(report).getroot().iter("testcase"))  # noqa: S314 - Earnest's own temporary output
    except (OSError, ET.ParseError) as error:
        msg = f"evidence: the test run gave no JUnit report ({error})"
        raise EvidenceError(msg) from error
    return sorted(
        {_node_id(case) for case in cases if case.find("failure") is not None or case.find("error") is not None}
    )


def _node_id(case: ET.Element) -> str:
    path, name = case.get("file", ""), case.get("name", "").partition("[")[0]
    if not path:  # a collection error names its module alone
        return case.get("classname") or name
    owner = case.get("classname", "").removeprefix(path.removesuffix(".py").replace("/", "."))
    return "::".join([path, *(part for part in owner.split(".") if part), name])


def _mutants(copy: Path, path: str) -> list[Mutant]:
    """Read mutmut's result for path: each mutant's exit code, from `.meta`, and its line, from `mutants/<path>`."""
    try:
        codes = json.loads((copy / "mutants" / f"{path}.meta").read_text(encoding="utf-8"))["exit_code_by_key"]
        text = (copy / "mutants" / path).read_text(encoding="utf-8")
        variants, lines = _functions(text), text.split("\n")
        original = _functions((copy / path).read_text(encoding="utf-8"))
        at = {key: _line(original, variants, lines, key) for key in codes}
        found = [Mutant(path, at[key], key, _code(code), at[key]) for key, code in codes.items()]  # one line each
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError) as error:
        msg = f"evidence: mutmut gave no readable result for {path}"
        raise EvidenceError(msg) from error
    return sorted(found, key=lambda mutant: (mutant.line, mutant.key))


def _code(code: object) -> int | None:
    if code is not None and (not isinstance(code, int) or isinstance(code, bool)):
        raise TypeError(code)
    return _TIMED_OUT if code in _TIMEOUTS else code  # a stalled or loaded machine times out a survivor too


def _functions(text: str) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return the functions of a module, and the methods of its classes as `Class.method`, by name."""
    found: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for inner in node.body:
                if isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{inner.name}"] = inner
    return found


def _line(
    original: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    variants: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
    lines: Sequence[str],
    key: str,
) -> int:
    """Return the line a mutant changes, from the `def` line of its function in the unmutated file.

    The offset is that of the first line where its variant differs from `__mutmut_orig`, so comments above a `def`
    never shift it.
    """
    name = key.rpartition(".")[2]
    base = name.rpartition("__mutmut_")[0]
    if base.startswith(f"x{_CLICK}"):  # a method, `x<click>Class<click>method`
        owner, _, method = base[2:].partition(_CLICK)
        qualified, prefix = f"{owner}.{method}", f"{owner}."
    else:
        qualified, prefix = base.removeprefix("x_"), ""
    variant, orig = variants[prefix + name], variants[f"{prefix}{base}__mutmut_orig"]
    changed = list(lines[variant.lineno - 1 : variant.end_lineno or variant.lineno])
    unchanged = lines[orig.lineno - 1 : orig.end_lineno or orig.lineno]
    changed[0] = changed[0].replace(variant.name, orig.name, 1)
    pairs = zip(changed, unchanged, strict=False)
    offset = next((at for at, (one, other) in enumerate(pairs) if one != other), min(len(changed), len(unchanged)))
    return original[qualified].lineno + offset


def evidence_failed(root: Path, index: Index, found: Evidence) -> list[Finding]:
    """Return the `evidence-failed` findings of an evidence result, by the Region rule and mutmut's statuses.

    A surviving mutant counts only when the lines it changes, `line` to `end`, overlap an `impl` region of a
    requirement, and raises one finding per first line against each requirement whose region it overlaps. A failing
    tagged test raises one at its tag, against the requirement the tag names.

    Raises:
        EvidenceError: a mutant's status says the mutation run is incomplete, or mutmut gave a code it does not list;
            a RuntimeError or Timeout mutant does so only when it overlaps an `impl` region.
    """
    survivors = _surviving(index, found.mutants)
    return [*_mutant_findings(index, survivors), *_test_findings(root, index, found.failing)]


def entries(
    root: Path, index: Index, levels: Mapping[str, str], found: Evidence, failed: Iterable[Finding]
) -> dict[str, dict[str, object]]:
    """Return the evidence entry of each requirement with an `impl` region in a mutated file, keyed as E1 gives.

    An entry's key hashes the requirement's `impl` regions and its test regions as the judge cache does, and names
    the tool of each language its `impl` regions are in. Its result is `failed` when failed, the run's
    `evidence_failed` findings, hold one against it, and `passed` when the run judged it and mutmut killed a mutant on
    a line of its `impl` regions; a requirement the run reached no verdict on, such as one not judged, gets no entry.

    Raises:
        OSError: a tagged file cannot be read.
    """
    files = set(mutation_files(index, levels))
    against = {each.subject for each in failed}
    kept: dict[str, dict[str, object]] = {}
    for req, (item, code) in _mutated(index, files).items():
        if req in against:
            result = "failed"
        elif levels.get(req) == "judged" and _killed(code, found.mutants):  # none with a failing test
            result = "passed"
        else:
            continue
        name = _tool_name(code, found.tool or None, found.stryker)
        if name is not None:  # a tool that did not run reached no verdict
            kept[req] = {"key": key(root, index, item, name), "result": result}
    return kept


def key(root: Path, index: Index, item: Item, name: str) -> dict[str, object]:
    """Return item's evidence key in root's work tree: its `impl` and test regions hashed as the judge cache does.

    Raises:
        OSError: a tagged file cannot be read.
    """
    code = judge.region_hash(root, judge.regions(index, item, judge.KINDS["implemented"]))
    tests = judge.region_hash(root, judge.regions(index, item, judge.KINDS["tested"]))
    return {"regions": code, "tests": tests, "tool": name}


def keys(root: Path, index: Index, held: Collection[str]) -> dict[str, dict[str, object]]:
    """Return the current key of each held requirement the index defines, under the installed mutmut and StrykerJS.

    A requirement whose `impl` regions are in a language whose tool is not installed has none, so its entry is stale.

    Raises:
        OSError: a tagged file cannot be read.
    """
    if not held:
        return {}
    mutmut, stryker = tool(), stryker_tool(root)
    current: dict[str, dict[str, object]] = {}
    for item in index.defined.values():
        if str(item.id) not in held:
            continue
        name = _tool_name(judge.regions(index, item, judge.KINDS["implemented"]), mutmut, stryker)
        if name is not None:
            current[str(item.id)] = key(root, index, item, name)
    return current


def merged(
    held: Mapping[str, dict[str, object]],
    fresh: Mapping[str, dict[str, object]],
    index: Index,
    levels: Mapping[str, str],
) -> dict[str, dict[str, object]]:
    """Return the evidence slot as a run leaves it: held, with the run's own requirements' entries replaced.

    The run's own are the requirements whose files it set out to mutate: each takes its fresh entry, or none when the
    run reached no verdict on it; the entries of every other requirement are kept.
    """
    files = set(mutation_files(index, levels))
    reached = _mutated(index, files)
    return {**{req: entry for req, entry in held.items() if req not in reached}, **fresh}


def _killed(code: Sequence[Region], mutants: Iterable[Mutant]) -> bool:
    """Return whether a mutant mutmut killed starts on a line of one of the `impl` regions code.

    Its first line only, so the kill of a mutant that encloses a region, such as a function's block, evidences none.
    """
    return any(
        mutant.code in _KILLED and region.path == mutant.path and region.first <= mutant.line <= region.last
        for mutant in mutants
        for region in code
    )


def _mutated(index: Index, files: Collection[str]) -> dict[str, tuple[Item, list[Region]]]:
    """Return each `req` with an `impl` region in one of the files mutmut mutates, with all its `impl` regions."""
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
    With a model a requirement must be judged; with none, traced, as only a judged requirement gets a `passed` entry.
    """
    floor = "judged" if judged else "traced"

    def counts(req: str) -> bool:
        entry = held.get(req, {})
        return entry.get("result") == "passed" and req in current and entry.get("key") == current[req]

    return {req: "evidenced" if level == floor and counts(req) else level for req, level in levels.items()}


def _surviving(index: Index, mutants: Iterable[Mutant]) -> list[Mutant]:
    regions = [region for _, region in _impl_regions(index)]
    kept = []
    for mutant in mutants:
        if mutant.code in _SURVIVING:
            kept.append(mutant)
        # shortcut: a mutant that loops forever in a tagged region refuses the run, as its Timeout cannot be told from a
        # slow survivor; rerun timed-out mutants alone at a longer timeout when a repository needs it
        elif mutant.code in (_ERRORED, _TIMED_OUT) and not any(_overlaps(mutant, region) for region in regions):
            continue  # such as an untagged `new URL(...)` that throws on load: a survivor there counts for nothing
        elif mutant.code not in _KILLED | _SKIPPED:
            status = _INCOMPLETE.get(mutant.code, f"the exit code {mutant.code}, which mutmut does not list")
            msg = f"evidence: the mutation run left {mutant.key} at {mutant.path}:{mutant.line} {status}, so it is incomplete"
            raise EvidenceError(msg)
    return kept


def _mutant_findings(index: Index, mutants: Iterable[Mutant]) -> list[Finding]:
    regions = [(region, str(item.id)) for item, region in _impl_regions(index)]
    lines: dict[tuple[str, int, str], list[str]] = {}
    for mutant in mutants:
        for req in {req for region, req in regions if _overlaps(mutant, region)}:
            lines.setdefault((mutant.path, mutant.line, req), []).append(mutant.key.rpartition(".")[2])
    return [
        _failed(path, line, req, f"the mutant {', '.join(names)} survives the tests: add a test that kills it")
        for (path, line, req), names in sorted(lines.items())
    ]


def _overlaps(mutant: Mutant, region: Region) -> bool:
    """Return whether mutant changes a line of region, so a block that deletes the region's code counts in it."""
    return region.path == mutant.path and mutant.line <= region.last and mutant.end >= region.first


def _test_findings(root: Path, index: Index, failing: Collection[str]) -> list[Finding]:
    nearest: dict[tuple[str, tuple[str, str]], Link] = {}  # each failing test and requirement, at its closest tag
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


def stryker_mutants(report: Path) -> list[Mutant]:
    """Return each mutant of a StrykerJS report, its status as the mutmut code of the same reading, sorted.

    A mutant's key is `<mutatorName>#<id>`, such as `EqualityOperator#9`.

    Raises:
        EvidenceError: the report cannot be read, is not of the mutation-testing-report schema, or gives a status
            StrykerJS does not list.
    """
    try:
        files = json.loads(report.read_text(encoding="utf-8"))["files"]
        found = [
            Mutant(
                path,
                int(mutant["location"]["start"]["line"]),
                f"{mutant['mutatorName']}#{mutant['id']}",
                _STRYKER_CODES[mutant["status"]],
                int(mutant["location"]["end"]["line"]),
            )
            for path, entry in files.items()
            for mutant in entry["mutants"]
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        msg = f"evidence: the StrykerJS report {report} cannot be read"
        raise EvidenceError(msg) from error
    return sorted(found, key=lambda mutant: (mutant.path, mutant.line, mutant.key))
