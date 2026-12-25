"""Run Jest through the packaged Node bridge, and believe only a result that fits the request and the original files."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NoReturn
from uuid import uuid4

from earnest import adapters, evidence  # evidence imports this module too, so neither may use the other on import
from earnest.adapters import typescript
from earnest.index import digest
from earnest.reporter import unique


if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping, Sequence

    from earnest.index import Index


# The project's own packages, each with the major whose behavior the bridge relies on.
PACKAGES = {
    "jest": 30,
    "jest-circus": 30,
    "jest-environment-node": 30,
    "babel-jest": 30,
    "@babel/core": 7,
    "@babel/parser": 7,
    "@babel/preset-typescript": 7,
    "@babel/plugin-transform-modules-commonjs": 7,
}
RULE = "executed-operators-v3"  # part of each detection key: raise it when a change below alters what a pass proves
# Each eligible operator and what a change turns it into.
_REPLACEMENTS = {
    "+": "-",
    "-": "+",
    "<": ">=",
    ">": "<=",
    "<=": "<",
    ">=": ">",
    "==": "!=",
    "!=": "==",
    "===": "!==",
    "!==": "===",
}
_PUNCTUATOR = re.compile(r">>>=?|<<=?|>>=?|[!=]==?|[<>]=|=>|\+[+=]|-[-=]|[-+<>]")
_BRIDGE = Path(__file__).resolve().with_name("jest_bridge.cjs")
_VERSION = re.compile(r"([0-9]+)\.[0-9]+\.[0-9]+[\w.+-]*")
# Settings that would steer the controlled run, and the judge's own settings, which no test needs.
_WITHHELD = ("EARNEST_", "ANTHROPIC_", "CLAUDE_", "JEST_", "NODE_OPTIONS", "NODE_PATH", "BABEL_ENV")
_TEST_FILE = re.compile(r"(?:.+\.)?(?:test|spec)\.[cm]?tsx?")
_TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "__mocks__"})


@dataclass(frozen=True, order=True)
class Site:
    """One operator token at its original place, with the operator that replaces it."""

    path: str
    line: int
    column: int
    operator: str
    replacement: str

    @property
    def key(self) -> str:
        """Name the change. Two on one line differ in their columns, and no dot cuts the name in a finding."""
        return f"{self.operator} to {self.replacement} (column {self.column})"


@dataclass(frozen=True)
class Feature:
    """One `earnestScenario` execution. Its line and title are None when no expected row has its ID and example."""

    path: str
    line: int | None
    id: str
    example: int
    title: str | None
    steps: tuple[str, ...]
    completed: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    """One registered test with the original lines, arms and operators that its body alone executed."""

    node: str
    file: str
    status: str
    phase: str | None
    assertion: bool
    message: str
    hits: frozenset[tuple[str, int]]
    context: frozenset[tuple[str, int]]
    excluded: frozenset[tuple[str, int, int]]  # path, untaken arm and the line it shares with a hit
    sites: tuple[Site, ...]
    feature: Feature | None
    loaded: tuple[str, ...]


@dataclass(frozen=True)
class Inputs:
    """What every run of one check shares: the original project, its files, and what the sources declare."""

    project: Path
    version: str
    scope: str
    tests: tuple[str, ...]
    production: tuple[str, ...]
    features: tuple[dict[str, object], ...]
    required: frozenset[str]  # the nodes of the tagged tests
    tagged: Mapping[str, tuple[tuple[int, int], ...]]  # each test file's lines below a tag, as first and last
    declared: Mapping[str, frozenset[tuple[int, int]]]  # each scanned file's calls
    own_fit: frozenset[str]  # the test files whose `fit` is not Jest's


@dataclass(frozen=True)
class Result:
    """The cases of one run, with the package versions that ran them."""

    inputs: Inputs
    versions: dict[str, str]
    cases: tuple[Case, ...]
    sources: Mapping[str, evidence.Source]  # every production file, from the original run alone


def _stop(message: str) -> NoReturn:
    msg = f"jest: {message}"
    raise evidence.EvidenceError(msg)


def identity(project: Path) -> dict[str, str]:
    """Read the installed version of each package from its manifest, starting no process.

    Raises:
        EvidenceError: a package is missing, unreadable, or of a major the bridge does not support.
    """
    versions = {}
    for name, major in PACKAGES.items():
        manifest = project / "node_modules" / name / "package.json"
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except FileNotFoundError:
            _stop(f"{name} is not installed in the project's node_modules")
        except (OSError, ValueError, RecursionError) as error:
            _stop(f"cannot read {name}'s package.json: {error}")
        found = data.get("version") if isinstance(data, dict) and data.get("name") == name else None
        match = _VERSION.fullmatch(found) if isinstance(found, str) else None
        if match is None:
            _stop(f"cannot read the name and version in {name}'s package.json")
        if int(match[1]) != major:
            _stop(f"{name} {match[0]} is not {name} {major}, which Earnest supports")
        versions[name] = match[0]
    return versions


def _node() -> str:
    found = shutil.which("node")
    if found is None:
        _stop("node is not installed, and the TypeScript tests need it")
    return found


def case_file(name: str) -> str:
    """Return the file in the case name of either runner, whose path can hold "::" for Jest.

    A Jest name is cut at its last "::", as its place holds none. A pytest parameter can hold any text, also a whole
    Jest name, so a name with a bracket after ".py::" is cut at its first "::".
    """
    path = name.rpartition("::")[0]
    if PurePosixPath(path).suffix in adapters.TYPESCRIPT and "[" not in path.partition(".py::")[2]:
        return path
    return name.partition("::")[0]


def is_node(name: str) -> bool:
    """Return whether a node name is that of a Jest case, by its file."""
    return PurePosixPath(case_file(name)).suffix in adapters.TYPESCRIPT


def prepare(root: Path, index: Index, required: Sequence[evidence.RequiredCase], version: str) -> Inputs | None:
    """List what a run needs, or None when no tag or feature binding names a Jest test.

    Raises:
        EvidenceError: Node or a package is missing, before any test runs.
    """
    nodes = evidence.jest_nodes(index)
    if not nodes and not any(call.form == "scenario" for call in index.declarations):
        return None
    _node()
    identity(root)
    declared: dict[str, set[tuple[int, int]]] = {}
    for call in index.declarations:
        declared.setdefault(call.path, set()).add((call.line, call.column))
    bound = {case_file(node) for node in nodes}
    bound.update(call.path for call in index.declarations if call.form == "scenario")
    tests, production = _files(root, bound)
    tagged: dict[str, list[tuple[int, int]]] = {}
    for link, last in evidence._tag_regions(index, evidence._req_keys(index)):
        tagged.setdefault(link.path, []).append((link.line, last))
    return Inputs(
        root.resolve(),
        version,
        index.scope,
        tests,
        production,
        tuple(_rows(required)),
        frozenset(nodes),
        {path: tuple(spans) for path, spans in tagged.items()},
        {path: frozenset(places) for path, places in declared.items()},
        frozenset(path for path in tests if _owns_fit(root / path)),
    )


def _owns_fit(file: Path) -> bool:
    return typescript.owns_fit(file.read_text(encoding="utf-8-sig", errors="replace"))


def production(root: Path) -> tuple[str, ...]:
    """List the TypeScript that a test could load, for a project in which nothing makes Jest run."""
    return _files(root, ())[1]


def _files(root: Path, bound: Collection[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Part the project's TypeScript into Jest's own test files and production. Helpers and typings are neither."""
    tests, production = [], []
    for name in adapters.source_paths(root):
        path = PurePosixPath(name)
        if path.suffix not in adapters.TYPESCRIPT or path.stem.endswith(".d") or not evidence._input(Path(name)):
            continue
        if name in bound or _TEST_FILE.fullmatch(path.name) or "__tests__" in path.parts[:-1]:
            tests.append(name)
        elif not _TEST_FOLDERS.intersection(path.parts[:-1]):
            production.append(name)
    return tuple(tests), tuple(production)


def _rows(required: Sequence[evidence.RequiredCase]) -> Iterator[dict[str, object]]:
    for case in required:
        if case.pair is not None and case.example is not None:
            title, steps = case.example.jest_text
            yield {
                "path": case.pair.case.path,
                "line": case.pair.case.line,
                "id": str(case.pair.scenario.id),
                "example": case.example.line,
                "title": title,
                "steps": list(steps),
            }


def _environment() -> dict[str, str]:
    return {name: value for name, value in evidence._environment().items() if not name.startswith(_WITHHELD)}


def run(
    copy: Path, inputs: Inputs, binding: str, *, selected: Sequence[str] | None = None, mutation: Site | None = None
) -> Result:
    """Run Jest once in the provided copy and check every field that the bridge reports.

    Without `selected` every test file runs. With `mutation` the bridge changes that operator as it loads the file.

    Raises:
        EvidenceError: a tool is missing, the run gives no complete result, or the result does not fit the request.
    """
    program, versions = _node(), identity(inputs.project)
    tests = inputs.tests if selected is None else sorted({case_file(node) for node in selected})
    request: dict[str, object] = {
        "binding": binding,
        "root": str(copy.resolve()),
        "modules": str(inputs.project / "node_modules"),
        "tests": list(tests),
        "production": list(inputs.production),
        "ownFit": sorted(inputs.own_fit),
        "features": list(inputs.features),
        "packages": PACKAGES,
        "operators": _REPLACEMENTS,
        "selected": None if selected is None else list(selected),
        "mutation": None if mutation is None else asdict(mutation),
    }
    reader = _Reader(copy, inputs, request, versions)  # before the run, which could write to the copy
    with tempfile.TemporaryDirectory() as temporary:
        scratch = Path(temporary).resolve()
        output = scratch / "result.json"
        file = scratch / "request.json"
        file.write_text(json.dumps({**request, "output": str(output)}), encoding="utf-8")
        _launch([program, str(_BRIDGE), str(file)], copy.resolve())
        cases = reader.read(output)
    if identity(inputs.project) != versions:
        _stop("the installed packages changed during the run")
    return Result(inputs, versions, cases, reader.sources)


def _launch(command: list[str], root: Path) -> None:
    try:
        done = evidence._process(command, root, _environment())
    except OSError as error:
        _stop(f"cannot start node: {error}")
    if done is None:
        _stop(f"the run timed out after {evidence.RUN_TIMEOUT} s")
    if done.returncode != 0:
        reason = done.stderr.decode(errors="replace").strip()[-1000:]
        _stop(f"the bridge exited {done.returncode}: {reason or 'it gave no reason'}")


_RESULT = frozenset({"binding", "mutation", "versions", "failures", "inventory", "cases"})
_SOURCE = frozenset({"loaded", "lines", "mixed"})
_CASE = frozenset(
    {"node", "file", "line", "column", "origin", "title", "status", "phase", "assertion", "message"}
    | {"hits", "context", "excluded", "sites", "feature", "loaded"}
)
_FEATURE = frozenset({"path", "line", "id", "example", "title", "steps", "completed"})
_STATUSES = frozenset({"passed", "failed", "skipped", "todo"})
_PHASES = frozenset({"setup", "call", "teardown"})
_UNMEASURED = "the result has no individual measurements, and suite totals cannot replace them"


def _object(value: object, keys: frozenset[str], what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        msg = f"the {what} is no object"
        raise ValueError(msg)  # noqa: TRY004 - read() reports every malformed value alike
    if value.keys() != keys:
        msg = f"the {what} has missing or unknown keys: {', '.join(sorted(value.keys() ^ keys))}"
        raise ValueError(msg)
    return value


def _list(value: object, what: str) -> list[object]:
    if not isinstance(value, list):
        msg = f"the {what} is no list"
        raise ValueError(msg)  # noqa: TRY004
    return value


def _text(value: object, what: str) -> str:
    if not isinstance(value, str) or "\0" in value:
        msg = f"the {what} is no text"
        raise ValueError(msg)
    return value


def _texts(value: object, what: str) -> tuple[str, ...]:
    return tuple(_text(each, what) for each in _list(value, what))


def _number(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        msg = f"the {what} is no number: {value!r:.40}"
        raise ValueError(msg)
    return value


def _choice(value: object, choices: frozenset[str], what: str) -> str:
    if not isinstance(value, str) or value not in choices:
        msg = f"unknown {what} {value!r:.80}"
        raise ValueError(msg)
    return value


def _source_lines(file: Path) -> tuple[bytes, ...]:
    """Split as the locations count: no byte order mark, one newline per CRLF, and two bytes per column."""
    text = file.read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    return tuple(line.encode("utf-16-le") for line in text.removesuffix("\n").split("\n"))


class _Reader:
    """Check one result against its request and the original sources, as they were before the run."""

    def __init__(self, copy: Path, inputs: Inputs, request: Mapping[str, object], versions: dict[str, str]) -> None:
        self.copy, self.inputs, self.request, self.versions = copy.resolve(), inputs, request, versions
        self.lines = {path: _source_lines(copy / path) for path in (*inputs.tests, *inputs.production)}
        self.inventory: dict[str, frozenset[int]]  # result() sets it before it reads a case or a source
        self.sources: dict[str, evidence.Source] = {}

    def read(self, output: Path) -> tuple[Case, ...]:
        try:
            text = output.read_text(encoding="utf-8")
            data = json.loads(text, object_pairs_hook=unique)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
            _stop(f"the bridge wrote no readable result: {type(error).__name__}")
        except ValueError as error:
            _stop(f"cannot read the result: {error}")
        try:
            return self.result(data)
        except ValueError as error:
            _stop(f"cannot use the result: {error}")

    def result(self, data: object) -> tuple[Case, ...]:
        """Check whose result it is before what it says, so that a stale one is named as such."""
        if isinstance(data, dict):
            if data.get("binding") != self.request["binding"]:
                _stop("the result belongs to another run")
            rows = data.get("cases")
            if not isinstance(rows, list) or any(
                isinstance(row, dict) and not isinstance(row.get("hits"), dict) for row in rows
            ):
                _stop(_UNMEASURED)
        original = self.request["selected"] is None and self.request["mutation"] is None
        found = _object(data, _RESULT | {"sources"} if original else _RESULT, "result")
        if found["mutation"] != self.request["mutation"]:
            _stop("the result belongs to another change")
        self.tools(found["versions"])
        for failure in _list(found["failures"], "failures"):
            row = _object(failure, frozenset({"file", "message"}), "failure")
            _stop(f"{_text(row['file'], 'file')} did not run: {_text(row['message'], 'message')[:1000]}")
        self.inventory = self.measured(found["inventory"], "inventory")
        cases = tuple(self.case(row) for row in _list(found["cases"], "cases"))
        self.registrations(cases)
        if original:
            rows = _object(found["sources"], frozenset(self.inputs.production), "sources")
            self.sources = {path: self.source(path, row) for path, row in rows.items()}
        return cases

    def tools(self, value: object) -> None:
        reported = _object(value, frozenset(PACKAGES), "versions")
        for name, version in self.versions.items():
            if reported[name] != version:
                _stop(f"the run used {name} {reported[name]!s:.40}, not the installed {version}")

    def registrations(self, cases: Sequence[Case]) -> None:
        """A loop may repeat an optional test, but one tagged location or one example names one execution."""
        names = Counter(case.node for case in cases)
        for name, count in names.items():
            base = re.sub(r"\[#\d+\]\Z", "", name)  # only the last suffix, for a path can hold "[#" too
            if count > 1 or (base != name and base in self.inputs.required):
                _stop(f"{base} is registered more than once, so its evidence is ambiguous")
        selected = self.request["selected"]
        if isinstance(selected, list) and (extra := names.keys() - set(selected)):
            _stop(f"the result has the test {min(extra)}, which this run did not select")

    def place(self, path: str, line: int, column: int) -> str:
        """Return the original text from a position to the end of its line, which must exist."""
        lines = self.lines[path]
        text = lines[line - 1][2 * (column - 1) :] if 0 < line <= len(lines) and column > 0 else b""
        if not text:
            msg = f"{path}:{line}:{column} lies outside the original file"
            raise ValueError(msg)
        return text.decode("utf-16-le", errors="replace")

    def measured(self, value: object, what: str) -> dict[str, frozenset[int]]:
        """Read original production lines by file."""
        if not isinstance(value, dict):
            msg = f"the {what} is no object"
            raise ValueError(msg)  # noqa: TRY004
        found = {}
        for path, numbers in value.items():
            if path not in self.inputs.production:
                msg = f"the {what} names {path}, which is no production file"
                raise ValueError(msg)
            lines = frozenset(_number(number, f"{what} line") for number in _list(numbers, what))
            if lines and not (min(lines) > 0 and max(lines) <= len(self.lines[path])):
                msg = f"the {what} has a line outside {path}: {min(lines)} to {max(lines)}"
                raise ValueError(msg)
            found[path] = lines
        return found

    def source(self, path: str, value: object) -> evidence.Source:
        """Read the executable lines of one production file, which must fit the inventory if a test loaded it.

        A line that is neither in the inventory nor loaded is one that no load reached.
        """
        measured = self.inventory.get(path)
        if isinstance(value, dict) and value.keys() == {"error"} and measured is None:
            return evidence.Source(
                reason=f"no test loads it, and Babel refuses it: {_text(value['error'], 'error')[:300]}"
            )
        row = _object(value, _SOURCE, "source")
        ran = None if row["loaded"] is None else self.measured({path: row["loaded"]}, "source")[path]
        lines, mixed = (self.measured({path: row[key]}, "source")[path] for key in ("lines", "mixed"))
        known = (ran or frozenset()) | (measured or frozenset()) | mixed
        if (ran is None) != (measured is None) or not known <= lines:
            msg = f"the source {path} does not fit the inventory"
            raise ValueError(msg)
        return evidence.Source(lines, ran or frozenset(), mixed)

    def case(self, value: object) -> Case:
        row = _object(value, _CASE, "case")
        file = _text(row["file"], "file")
        if file not in _list(self.request["tests"], "tests"):
            msg = f"{file} is no test file of this run"
            raise ValueError(msg)
        feature = self.feature(row["feature"])
        node = self.name(row, file, feature)
        status, phase = self.outcome(row)
        hits = self.measured(row["hits"], "hits")
        context = self.measured(row["context"], "context")
        for path, lines in hits.items():
            if not lines <= self.inventory.get(path, frozenset()):
                msg = f"a hit of {node} in {path} is not in the inventory"
                raise ValueError(msg)
        if any(lines and not hits.get(path) for path, lines in context.items()):
            msg = f"the context of {node} is in a file that it did not run"
            raise ValueError(msg)
        return Case(
            node,
            file,
            status,
            phase,
            row["assertion"] is True,
            _text(row["message"], "message")[:300],
            _pairs(hits),
            _pairs(context),
            self.excluded(row["excluded"], hits),
            self.sites(row["sites"], hits),
            feature,
            tuple(self.loaded(path) for path in _texts(row["loaded"], "loaded files")),
        )

    def name(self, row: Mapping[str, object], file: str, feature: Feature | None) -> str:
        """Rebuild the node name from the location, which must be that of a call in the original file."""
        node = _text(row["node"], "node")
        _text(row["title"], "title")
        origin = [_number(line, "origin") for line in _list(row["origin"], "origin")]
        base, suffix = f"{file}::unlocated", r"\[#[1-9][0-9]*\]"
        if row["line"] is not None or row["column"] is not None:
            line, column = _number(row["line"], "location line"), _number(row["column"], "location column")
            base = f"{file}::{line}:{column}"
            calls = "earnestScenario" if feature else "test|it|xtest|xit"
            if not feature and file not in self.inputs.own_fit:
                calls += "|fit"
            declared = self.inputs.declared.get(file)
            if not re.match(rf"(?:{calls})\b", self.place(file, line, column)) or (
                declared is not None and (line, column) not in declared
            ):
                msg = f"{base} is no test location in the original file"
                raise ValueError(msg)
            suffix = rf"\[{feature.example}\]" if feature else rf"(?:{suffix})?"
            # A test at its own place below a tag is bound to it, wherever a helper was called from.
            if not feature and not any(first <= line <= last for first, last in self.inputs.tagged.get(file, ())):
                self.unlocated(file, origin)
        elif feature is not None:
            msg = f"{file} registers {feature.id} through another name, so its binding has no location"
            raise ValueError(msg)
        else:
            self.unlocated(file, origin)
        if not re.fullmatch(re.escape(base) + suffix, node):
            msg = f"the node {node:.200} does not name the location {base}"
            raise ValueError(msg)
        return node

    def unlocated(self, file: str, origin: Sequence[int]) -> None:
        """Refuse a test registered below a tag at a place that the scan cannot bind, since it could be skipped there.

        `origin` is every line of the file that the registration went through, and nothing is known when it is empty.
        """
        spans = self.inputs.tagged.get(file, ())
        line = next((each for each in origin if any(first <= each <= last for first, last in spans)), None)
        if spans and (line is not None or not origin):
            _stop(
                f"{file}:{line or '?'} registers a test below a tag through another name or a helper: call `test` or"
                " `it` there, or move it above the first tag or to a file without tags"
            )

    def outcome(self, row: Mapping[str, object]) -> tuple[str, str | None]:
        """Only a failure has a phase, and only a failure of the body can be an assertion."""
        status = _choice(row["status"], _STATUSES, "status")
        phase = None if row["phase"] is None else _choice(row["phase"], _PHASES, "phase")
        assertion = row["assertion"]
        if (
            type(assertion) is not bool
            or (status == "failed") != (phase is not None)
            or (assertion and phase != "call")
        ):
            msg = f"the status {status} does not fit its phase and assertion"
            raise ValueError(msg)
        return status, phase

    def excluded(self, value: object, hits: Mapping[str, frozenset[int]]) -> frozenset[tuple[str, int, int]]:
        if not isinstance(value, dict):
            msg = "the excluded arms are no object"
            raise ValueError(msg)  # noqa: TRY004
        found = set()
        for path, arms in value.items():
            for arm in _list(arms, "excluded arms"):
                pair = [_number(part, "excluded arm") for part in _list(arm, "excluded arm")]
                if len(pair) != 2 or pair[1] not in hits.get(path, ()):  # noqa: PLR2004 - the arm and its line
                    msg = f"an excluded arm in {path} shares no line with a hit"
                    raise ValueError(msg)
                found.add((path, pair[0], pair[1]))
        return frozenset(found)

    def sites(self, value: object, hits: Mapping[str, frozenset[int]]) -> tuple[Site, ...]:
        """Take an operator only at its own token on a line that the body executed."""
        found = []
        for each in _list(value, "sites"):
            row = _object(each, frozenset(Site.__dataclass_fields__), "site")
            path, line, column = (
                _text(row["path"], "path"),
                _number(row["line"], "line"),
                _number(row["column"], "column"),
            )
            operator = _choice(row["operator"], frozenset(_REPLACEMENTS), "operator")
            if (
                line not in hits.get(path, ())
                or _operator(self.place(path, line, column)) != operator
                or row["replacement"] != _REPLACEMENTS[operator]
            ):
                msg = f"{path}:{line}:{column} is no executed operator {operator}"
                raise ValueError(msg)
            found.append(Site(path, line, column, operator, _REPLACEMENTS[operator]))
        if len(set(found)) != len(found):
            msg = "a case names one operator more than once"
            raise ValueError(msg)
        return tuple(sorted(found))

    def feature(self, value: object) -> Feature | None:
        """Accept an expected row exactly as requested, or an execution that matches none."""
        if value is None:
            return None
        row = _object(value, _FEATURE, "feature")
        path, name = _text(row["path"], "feature path"), _text(row["id"], "feature ID")
        example = _number(row["example"], "feature example")
        steps, completed = _texts(row["steps"], "feature steps"), _texts(row["completed"], "completed steps")
        expected = next(
            (
                each
                for each in self.inputs.features
                if (each["path"], each["id"], each["example"]) == (path, name, example)
            ),
            None,
        )
        line, title = (expected["line"], expected["title"]) if expected else (None, None)
        if (row["line"], row["title"]) != (line, title) or row["steps"] != (expected["steps"] if expected else []):
            msg = f"the feature row of {name} at {path}:{example} is not the expected one"
            raise ValueError(msg)
        return Feature(
            path,
            line if isinstance(line, int) else None,
            name,
            example,
            title if isinstance(title, str) else None,
            steps,
            completed,
        )

    def loaded(self, name: str) -> str:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or str(path) != name or not (self.copy / name).is_file():
            msg = f"the loaded file {name:.200} is not in the project"
            raise ValueError(msg)
        return name


def _operator(text: str) -> str:
    """Return the whole punctuator that text starts with, so that `<` is not found in `<=` or `<<`."""
    match = _PUNCTUATOR.match(text)
    return match[0] if match else ""


def _pairs(lines: Mapping[str, frozenset[int]]) -> frozenset[tuple[str, int]]:
    return frozenset((path, number) for path, numbers in lines.items() for number in numbers)


def phases(result: Result) -> tuple[evidence.Phase, ...]:
    """Give each case the phases that pytest reports for the same outcome, for the one gate that reads both."""
    return tuple(
        evidence.Phase(case.node, when, outcome, case.file)
        for case in result.cases
        for when, outcome in _phases(case.status, case.phase)
    )


def _phases(status: str, failed: str | None) -> list[tuple[str, str]]:
    if status in ("skipped", "todo"):
        return [("setup", "skipped"), ("teardown", "passed")]
    if failed == "setup":
        return [("setup", "failed"), ("teardown", "passed")]
    return [(when, "failed" if when == failed else "passed") for when in ("setup", "call", "teardown")]


def sites(result: Result, nodes: Collection[str]) -> tuple[Site, ...]:
    """Return the operators that the bodies of these cases executed in the original run, once each."""
    return tuple(sorted({site for case in result.cases if case.node in nodes for site in case.sites}))


def campaign(
    original: Result, owner: str, nodes: Sequence[str], changes: Sequence[Site] | None = None, *, first: bool = False
) -> list[evidence.Mutant]:
    """Change each operator that the owner's cases executed, in a fresh copy, and run those cases alone.

    They first run alone without a change. A case that then fails would fail under any change too. changes names some
    of these operators, or all without it. With first, the campaign ends at the first detection.

    Raises:
        EvidenceError: the cases do not all pass alone, or a change gives no complete result. No other detection
            makes up for either.
    """
    selected = sorted(set(nodes))
    found: list[evidence.Mutant] = []
    changes = sites(original, selected) if changes is None else changes
    if not changes:
        return found
    try:
        unchanged = _alone(original, selected)
    except evidence.EvidenceError as error:
        reason = str(error).removeprefix("jest: ")
        _stop(f"the tests of {owner} did not finish on their own, before any change: {reason}")
    for case in unchanged:
        if case.status != "passed":
            _stop(
                f"the tests of {owner} pass only together with other tests: {case.node} {case.status} without them"
                f" ({case.message or 'no message'}), so give it all that it needs"
            )
    for site in changes:
        try:
            detected = _challenge(original, selected, site)
        except evidence.EvidenceError as error:
            reason = str(error).removeprefix("jest: ")
            _stop(f"the change {site.key} at {site.path}:{site.line} for {owner} is incomplete: {reason}")
        change = _change(original.inputs.project, site)
        found.append(evidence.Mutant(site.path, site.line, site.key, int(detected), owner, change=change))
        if first and detected:
            break
    return found


def _change(project: Path, site: Site) -> evidence.Change:
    """Return the whole file before and after one replacement. No reader here knows where a TypeScript function ends."""
    lines = _source_lines(project / site.path)
    start = 2 * (site.column - 1)
    line = lines[site.line - 1]
    changed = line[:start] + site.replacement.encode("utf-16-le") + line[start + 2 * len(site.operator) :]
    before, after = (
        "\n".join(each.decode("utf-16-le", errors="replace") for each in rows)
        for rows in (lines, (*lines[: site.line - 1], changed, *lines[site.line :]))
    )
    return evidence.Change("", 1, before, after)


def in_copy(
    inputs: Inputs, binding: str, *, selected: Sequence[str] | None = None, mutation: Site | None = None
) -> Result:
    """Run in a fresh copy of the original inputs, which pytest cannot have written to; verify a full run twice."""
    with tempfile.TemporaryDirectory(prefix="earnest-coverage-") as temporary:
        copy = evidence._copy(inputs.project, Path(temporary) / "tree", inputs.scope)
        evidence.verify_inputs(copy, inputs.version, inputs.scope)
        result = run(copy, inputs, binding, selected=selected, mutation=mutation)
        if selected is None:
            evidence.verify_inputs(copy, inputs.version, inputs.scope)
    return result


def _alone(original: Result, selected: Sequence[str], mutation: Site | None = None) -> list[Case]:
    """Run exactly these cases in a fresh copy of the original inputs, and require a result for each."""
    result = in_copy(original.inputs, digest(uuid4().bytes), selected=selected, mutation=mutation)
    if result.versions != original.versions:
        _stop("the installed packages changed after the original run")
    cases = {case.node: case for case in result.cases}
    for node in selected:
        if node not in cases:
            _stop(f"{node} gave no result")
    return [cases[node] for node in selected]


def _challenge(original: Result, selected: Sequence[str], site: Site) -> bool:
    cases = _alone(original, selected, site)
    # Settle every case before counting a detection: one unfinished case leaves the whole change open.
    for case in cases:
        if case.status != "passed" and not case.assertion:
            _stop(f"{case.node} {case.status} in {case.phase or 'setup'}: {case.message or 'no assertion ran'}")
    return any(case.assertion and site in case.sites for case in cases)
