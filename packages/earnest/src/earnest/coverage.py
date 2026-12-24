"""Measure the production lines that each requirement's linked cases execute, and report those that no case runs."""

import argparse
import inspect
import shlex
import tempfile
import tokenize
import warnings
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import asdict, replace
from fnmatch import fnmatch
from io import BytesIO
from itertools import groupby
from pathlib import Path
from types import CodeType
from uuid import uuid4

import pytest
from _pytest.config.findpaths import locate_config
from coverage import Coverage, CoverageException

from earnest import adapters, evidence, jest_runner, judge, pytest_runner
from earnest.evidence import Source
from earnest.index import BddNode, Id, Index, Link, Region, digest, has_marks
from earnest.judge.change import Part, entry_parts
from earnest.reporter import VERSION, Comparison, ComparisonStatus, Finding, Record, canonical


_JAVASCRIPT = frozenset({".js", ".jsx", ".mjs", ".cjs"})  # code that no adapter reads
_NO_JEST = Source(reason="no tag or feature binding names a Jest test, so Jest did not run")
_LEFT_OUT = "it is now left out, as a test file is, or it has the name of one and no test runs its code"
_UNMEASURED = "a file that the main assessment measured has no measurement now"
_BLOCKED = "mandatory evidence is unmet, so a line can lack a test only until that is fixed"


def _project_options(copy: Path, folder: str) -> list[str]:
    """Keep pytest's project options except coverage settings that conflict with the measurement.

    Settings above a named folder are refused. pytest would find them there but read their `testpaths` from the folder.
    """
    base = copy / folder
    try:
        # Use pytest's own discovery order for pytest.ini, pyproject.toml, setup.cfg, and native TOML.
        _, file, config, *_ = locate_config(base, [])
        options = _arguments(config["addopts"].value) if "addopts" in config else []
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, exit_on_error=False)
        parser.add_argument("--cov", nargs="?")
        for name in ("report", "config", "fail-under", "precision", "context"):
            parser.add_argument(f"--cov-{name}")
        for flag in ("--cov-reset", "--no-cov-on-fail", "--no-cov", "--cov-append", "--cov-branch"):
            parser.add_argument(flag, action="store_true")
        _, remaining = parser.parse_known_args(options)
    except (argparse.ArgumentError, ValueError, pytest.UsageError, pytest.fail.Exception) as error:
        msg = f"coverage: cannot read pytest options: {error}"
        raise evidence.EvidenceError(msg) from error
    if folder != "." and config and file is not None and file.parent != base:
        msg = (
            f"coverage: the pytest settings in {file.name} lie above {folder}, the folder in {adapters.SETTINGS}:"
            " move them into that folder, with paths that hold from there"
        )
        raise evidence.EvidenceError(msg)
    return _enabled_plugins(remaining)


def _arguments(value: object) -> list[str]:
    args = shlex.split(value) if isinstance(value, str) else value
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        msg = "coverage: pytest addopts must contain strings"
        raise evidence.EvidenceError(msg)
    return args


def _enabled_plugins(options: list[str]) -> list[str]:
    """Allow pytest-cov to load even if the project's normal run disables it."""
    args = iter(options)
    kept: list[str] = []
    for word in args:
        pair = [word, next(args, "")] if word == "-p" else [word]
        if "".join(pair) not in {"-pno:cov", "-pno:pytest_cov", "-pno:pytest_cov.plugin"}:  # also `-p NAME`
            kept.extend(pair)
    return kept


def attempt_binding(root: Path, version: str, scope: str = "main") -> str:
    """Bind this measurement to a fresh attempt, the project, active scope and current inputs."""
    key = (uuid4().hex, str(root.resolve()), scope, version)
    return digest(canonical(key).encode())


def discover(
    root: Path,
    index: Index,
    required: tuple[evidence.RequiredCase, ...] | None = None,
    *,
    binding: str | None = None,
    version: str | None = None,
) -> evidence.Measurement:
    """Run each applicable runner once on the same inputs and retain each case's hits alongside the grouped regions.

    Jest runs when a tag or a feature binding names a TypeScript test. pytest runs unless such a project has no Python.
    """
    evidence.test_folder(root)  # refuses a wrong setting before any test runs, also when only Jest does
    if version is None:
        version = evidence.input_version(root, index.scope)
    if required is None:
        required = evidence.required_cases(root, index)
    if binding is None:
        binding = attempt_binding(root, version, index.scope)
    nodes: dict[str, set[Id]] = defaultdict(set)
    for case in required:
        if case.node is not None:
            nodes[case.node].add(case.item.id)

    inputs = jest_runner.prepare(root, index, required, version)  # names a missing tool before any test runs
    jest = None if inputs is None else _run_jest(root, inputs, binding)
    result = pytest_runner.RunnerResult((), {}, (), set())
    with tempfile.TemporaryDirectory(prefix="earnest-coverage-") as temporary:
        copy = Path(temporary) / "tree"
        if jest is None or _has_python(root, index.scope):
            evidence._copy(root, copy, index.scope)
            evidence.verify_inputs(copy, version, index.scope)
            folder = evidence.test_folder(copy)
            result = pytest_runner.run(copy, _project_options(copy, folder), binding, folder, root)
            evidence.verify_inputs(copy, version, index.scope)
        # Both runners' executions count before one is matched, so a second claim in either language is ambiguous.
        bdd_nodes, incomplete = _bdd_nodes(required, result, _jest_executions(jest))
        regions, hits = _read_regions(copy, result, nodes, bdd_nodes)
        sources = _python_sources(root, copy, result, {path for lines in hits.values() for path, _ in lines})
    if jest is None:
        measured = _with_regions(index, regions, bdd_nodes)
        sources.update(dict.fromkeys(jest_runner.production(root), _NO_JEST))
        return evidence.Measurement(
            measured, result.phases, hits, result.failing, incomplete, sources=sources, collected=result.collected
        )
    cases = _owned_cases(jest, nodes, bdd_nodes)
    phases = jest_runner.phases(jest)
    return evidence.Measurement(
        _with_regions(index, [*regions, *_jest_regions(cases)], bdd_nodes),
        result.phases + phases,
        {**hits, **{case.node: case.hits for case in jest.cases if case.status in ("passed", "failed")}},
        tuple(sorted({*result.failing, *(evidence.test_name(p.node) for p in phases if p.outcome == "failed")})),
        incomplete,
        jest,
        tuple(_unresolved(cases)),
        {**sources, **jest.sources},
        result.collected,
    )


def _with_regions(index: Index, regions: list[Region], bdd_nodes: tuple[BddNode, ...]) -> Index:
    links = tuple(Link("impl", r.target, r.path, r.first) for r in regions)
    return replace(index, links=index.links + links, regions=index.regions + tuple(regions), bdd_nodes=bdd_nodes)


def _has_python(root: Path, scope: str) -> bool:
    return any(path.endswith(".py") for path in evidence._project_paths(root, inputs_only=True, scope=scope))


def _run_jest(root: Path, inputs: jest_runner.Inputs, binding: str) -> jest_runner.Result:
    """Run the original TypeScript tests in a copy of their own, which pytest cannot have written to."""
    with tempfile.TemporaryDirectory(prefix="earnest-coverage-") as temporary:
        copy = evidence._copy(root, Path(temporary) / "tree", inputs.scope)
        evidence.verify_inputs(copy, inputs.version, inputs.scope)
        result = jest_runner.run(copy, inputs, binding)
        evidence.verify_inputs(copy, inputs.version, inputs.scope)
    return result


def _jest_executions(jest: jest_runner.Result | None) -> tuple[pytest_runner.BddExecution, ...]:
    """Give each `earnestScenario` that names an expected row the shape of a pytest-bdd execution."""
    found = []
    for case in jest.cases if jest else ():
        feature = case.feature
        if feature is None or feature.line is None or feature.title is None:
            continue  # no expected row, so it binds nothing and the row it meant stays unmet
        if scripts := [path for path in case.loaded if Path(path).suffix in _JAVASCRIPT]:
            msg = (
                f"jest: the binding of {feature.id} in {case.file} loads {scripts[0]}, which is no TypeScript file,"
                " so Earnest cannot tell when its code changes"
            )
            raise evidence.EvidenceError(msg)
        found.append(
            pytest_runner.BddExecution(
                case.node,
                feature.path,
                feature.line,
                (feature.id,),
                feature.title,
                feature.steps,
                # Step and helper code, as for pytest-bdd. Data files are bound by neither.
                tuple(sorted({case.file, *(p for p in case.loaded if Path(p).suffix in adapters.TYPESCRIPT)})),
                bool(feature.steps) and feature.completed == feature.steps,
            )
        )
    return tuple(found)


def _owned_cases(
    jest: jest_runner.Result, nodes: dict[str, set[Id]], bdd_nodes: tuple[BddNode, ...]
) -> dict[Id, list[jest_runner.Case]]:
    """Group the measured Jest cases by the requirements whose tags or examples they are."""
    owners = {node: set(targets) for node, targets in nodes.items()}
    for match in bdd_nodes:
        owners.setdefault(match.node, set()).add(match.owner)
    found: dict[Id, list[jest_runner.Case]] = defaultdict(list)
    for case in jest.cases:
        for owner in owners.get(case.node, ()):
            found[owner].append(case)
    return found


def _jest_regions(owned: dict[Id, list[jest_runner.Case]]) -> Iterator[Region]:
    """Merge each owner's hits and their supporting declarations into runs of consecutive original lines."""
    for owner, cases in sorted(owned.items(), key=lambda pair: str(pair[0])):
        lines: dict[str, set[int]] = defaultdict(set)
        for path, line in {place for case in cases for place in case.hits | case.context}:
            lines[path].add(line)
        for path, numbers in sorted(lines.items()):
            for _, group in groupby(enumerate(sorted(numbers)), key=lambda entry: entry[1] - entry[0]):
                run = [line for _, line in group]
                yield Region(owner, path, run[0], run[-1])


def _unresolved(owned: dict[Id, list[jest_runner.Case]]) -> Iterator[str]:
    """Name each line that would show the judge an arm that none of the owner's cases on that line ran."""
    for owner, cases in sorted(owned.items(), key=lambda pair: str(pair[0])):
        for path, arm, line in sorted({entry for case in cases for entry in case.excluded}):
            if all((path, arm, line) in case.excluded for case in cases if (path, line) in case.hits):
                yield (
                    f"jest: {path}:{line} holds a branch that the tests of {owner} run and one that they do not:"
                    " cover both branches or put them on separate lines"
                )


def _bdd_nodes(
    required: tuple[evidence.RequiredCase, ...],
    result: pytest_runner.RunnerResult,
    jest: tuple[pytest_runner.BddExecution, ...] = (),
) -> tuple[tuple[BddNode, ...], dict[tuple[Id, Id, int], str]]:
    """Match rendered examples to unique executions, without inferring rows from test names or run order."""
    # The runners render a row differently, so the text of one must never claim a row in the other.
    observed: dict[tuple[bool, str, int, str, tuple[str, ...]], list[pytest_runner.BddExecution]] = defaultdict(list)
    for in_jest, events in ((False, result.bdd), (True, jest)):
        for event in events:
            # Count incomplete attempts too. One success beside another binding is still ambiguous.
            observed[in_jest, event.path, event.line, event.title, event.steps].append(event)

    matches = []
    unfinished = set()
    for case in required:
        pair, row = case.pair, case.example
        if pair is None or row is None:  # only a matched BDD case has both, and its pair is its own item's
            continue
        at = pair.case.path, pair.case.line
        candidates = [
            *observed.get((False, *at, row.title, row.steps), ()),
            *observed.get((True, *at, *row.jest_text), ()),
        ]
        if len(candidates) != 1:
            continue
        event = candidates[0]
        tags = [tag for tag in event.tags if has_marks(tag.lower())]
        if tags == [str(pair.scenario.id)]:
            matches.append(BddNode(case.item.id, pair.scenario.id, row.line, event.node, event.paths))
            if not event.complete:
                unfinished.add(event.node)

    # A full node can supply only one obligation, even if two rows rendered identically.
    counts = Counter(match.node for match in matches)
    unique = [match for match in matches if counts[match.node] == 1]
    incomplete = {(m.owner, m.scenario, m.example): m.node for m in unique if m.node in unfinished}
    return tuple(m for m in unique if m.node not in unfinished), incomplete


def _read_regions(
    root: Path, result: pytest_runner.RunnerResult, nodes: dict[str, set[Id]], bdd_nodes: tuple[BddNode, ...] = ()
) -> tuple[list[Region], dict[str, frozenset[tuple[str, int]]]]:
    root = root.resolve()
    bdd_owners = {binding.node: {binding.owner} for binding in bdd_nodes}
    regions: list[Region] = []
    observed: dict[str, set[tuple[str, int]]] = {}
    try:
        for name, data in sorted(result.files.items()):
            path = (root / name).resolve()
            if not path.is_relative_to(root):
                continue
            project_path = path.relative_to(root)
            relative = project_path.as_posix()
            cases = _hits(data.contexts)
            # A context can measure a case without showing that it executed any production code.
            for node in cases:
                observed.setdefault(node, set())
            # The copy can contain generated files that the input version does not bind.
            if not cases or not _is_production(project_path, result.tests):
                continue
            # Contexts name physical lines. A multiline statement can execute on a continuation line.
            source = path.read_bytes()
            ends = _logical_ends(source, relative, data.statements)
            executed = {
                physical: statement
                for physical in map(int, data.contexts)
                if (statement := _statement_line(physical, data.statements, ends)) in data.executed
            }
            grouped: dict[Id, set[int]] = defaultdict(set)
            for node, lines in cases.items():
                valid = lines.intersection(executed)
                if not valid:
                    continue
                observed[node].update((relative, line) for line in valid)
                # Ordinary tags cover a parametrized function. A BDD match owns only the exact example node.
                targets = nodes.get(evidence.test_name(node), set())
                for target in targets | bdd_owners.get(node, set()):
                    grouped[target].update(executed[line] for line in valid)
            if grouped:
                imports = _import_statements(source, relative, data.contexts, executed)
                regions.extend(_regions(relative, data.statements, ends, grouped, imports))
    except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
        msg = f"coverage: cannot read measured source: {error}"
        raise evidence.EvidenceError(msg) from error
    return regions, {node: frozenset(lines) for node, lines in observed.items()}


def _is_production(path: Path, tests: set[str]) -> bool:
    return (
        evidence._input(path)
        and path.as_posix() not in tests
        and path.name != "conftest.py"
        and not {"test", "tests"}.intersection(path.parts[:-1])
    )


def _python_sources(
    root: Path, copy: Path, result: pytest_runner.RunnerResult, hit: Collection[str]
) -> dict[str, Source]:
    """Read the statements of each production file, from the pytest report or, for a file outside it, by parsing.

    A file that has the name of a test is production only when a case ran code of it.
    """
    copy = copy.resolve()
    reported = {(copy / name).resolve(): data for name, data in result.files.items()}
    parser = Coverage(data_file=None, config_file=False)
    sources = {}
    for name in adapters.source_paths(root):
        path, file = Path(name), copy / name
        test = fnmatch(path.name, "test_*.py") or path.name.endswith("_test.py")
        test = test and name not in hit
        if path.suffix != ".py" or test or not _is_production(path, result.tests) or not file.is_file():
            continue
        source = _parsed_source(parser, file, name)  # its lines honour every exclusion, also `no cover`
        data = reported.get(file)
        sources[name] = source if data is None else _measured_source(file, name, data, source.lines)
    return sources


def _parsed_source(parser: Coverage, file: Path, name: str) -> Source:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return Source(frozenset(parser.analysis2(str(file))[1]))
    except (CoverageException, SyntaxError, ValueError) as error:
        return Source(reason=f"no test loads it, and Python refuses it: {str(error).replace(str(file), name)}")
    except (RecursionError, MemoryError) as error:
        return Source(reason=f"no test loads it, and it is too large to parse: {type(error).__name__}")


def _measured_source(file: Path, name: str, data: pytest_runner.FileCoverage, lines: frozenset[int]) -> Source:
    """Take a statement as run if a case ran any of its lines, or if it is a module or class statement that loaded.

    A definition whose body a case ran has run too, also when that was before the measurement began.
    """
    if not data.executed:
        return Source(lines)
    try:
        source = file.read_bytes()
        ends, code = _logical_ends(source, name, data.statements), _compiled(source, name)
    except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
        msg = f"coverage: cannot read measured source: {error}"
        raise evidence.EvidenceError(msg) from error
    declarations = set(_import_lines(code))
    hit = {int(number) for number, names in data.contexts.items() if any(names)}
    loaded = {int(number) for number in data.contexts}.intersection(declarations)
    ran = {_statement_line(line, data.statements, ends) for line in hit | loaded}
    defined = {_statement_line(line, data.statements, ends) for line in _defined_lines(code, hit)}
    return Source(lines, (data.executed & ran) | (lines & defined))


def _defined_lines(code: CodeType, hit: set[int]) -> Iterator[int]:
    """Yield the lines from the first decorator to the body of each function or class in which a hit line lies."""
    for constant in code.co_consts:
        if isinstance(constant, CodeType) and not hit.isdisjoint(_all_lines(constant)):
            first = constant.co_firstlineno
            body = min((line for _, _, line in constant.co_lines() if line and line > first), default=first)
            yield from range(first, max(body, first + 1))
            yield from _defined_lines(constant, hit)


def _all_lines(code: CodeType) -> Iterator[int]:
    yield from (line for _, _, line in code.co_lines() if line is not None)
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            yield from _all_lines(constant)


def gaps(measured: evidence.Measurement) -> dict[str, frozenset[int]]:
    """Return the executable lines of each file that no case ran and that did not run on load."""
    hits = frozenset[tuple[str, int]]().union(*measured.hits.values())
    found = {
        path: frozenset(line for line in source.lines - source.ran if (path, line) not in hits)
        for path, source in measured.sources.items()
    }
    return {path: lines for path, lines in found.items() if lines}


def compare(
    root: Path, measured: evidence.Measurement, main: Record, *, blocked: bool
) -> tuple[list[Finding], Comparison | None]:
    """Report each gap, and tell the code that lost its last test since the main assessment from the other gaps.

    Without a gap or a measured file that now lacks a measurement there is no comparison.
    """
    parts, unavailable = ([], _BLOCKED) if blocked else _saved_parts(main)
    owners: dict[str, set[str]] = defaultdict(set)
    for owner, part in parts:
        owners[part.path].add(owner)
    absent = [path for path in sorted(owners) if path not in measured.sources]
    present = [path for path in absent if (root / path).is_file()]
    unmeasured = {path: source.reason for path, source in measured.sources.items() if source.reason}
    unmeasured.update(dict.fromkeys(present, _LEFT_OUT))
    findings = [
        Finding(path, 1, "earnest/unmeasured", path, _unmeasured(reason, owners.get(path)))
        for path, reason in unmeasured.items()
    ]
    uncovered = gaps(measured)
    lost = not owners.keys().isdisjoint(unmeasured)
    if not uncovered and not lost:
        return findings, None
    places = _places(root, parts, measured.sources)
    gone = next((path for path in absent if path not in present), None)
    reasons = {unavailable, _UNMEASURED if lost else ""}
    for path, lines in sorted(uncovered.items()):
        source = measured.sources[path]
        outcomes = {
            line: ((), unavailable) if unavailable else _history(line, places.get(path, []), source.mixed, gone)
            for line in lines
        }
        for outcome, group in groupby(sorted(source.lines), key=outcomes.get):
            if outcome is not None:
                region = list(group)
                findings.append(_gap(path, region[0], region[-1], *outcome))
                reasons.add(outcome[1])
    reasons.discard("")
    status: ComparisonStatus = "unavailable" if unavailable else "partial" if reasons else "available"
    return findings, Comparison(status, tuple(sorted(reasons)))


def keep_unjudged(root: Path, index: Index, main: Record) -> None:
    """Save the regions of each measured requirement that main left unjudged, so that the next comparison knows them.

    Such an entry has no verdicts and names no judge, so it answers no question.
    """
    entries = main.judge["requirements"]
    if not isinstance(entries, dict):
        return
    for item in index.defined.values():
        if item.id.kind == "req" and str(item.id) not in entries and (parts := judge._parts(root, index, item)):
            entries[str(item.id)] = {"regions": [asdict(part) for part in parts], "verdicts": {}}


def _saved_parts(main: Record) -> tuple[list[tuple[str, Part]], str]:
    """Return the measured code of each requirement in the main assessment, or the reason why it is of no use."""
    if main.version < VERSION:
        return [], f"the main assessment has version {main.version}, and a comparison needs version {VERSION}"
    entries = main.judge.get("requirements")
    if not isinstance(entries, dict) or not entries:
        return [], "there is no main assessment"
    found: list[tuple[str, Part]] = []
    for owner, entry in sorted(entries.items()):
        parts = entry_parts(entry.get("regions"))
        if parts is None or not all(judge._valid_part(part) for part in parts):
            return [], f"the main assessment holds malformed regions of `{owner}`"
        found.extend((owner, part) for part in parts if part.type == "impl")
    return found, ""


# Where the saved regions of one file stand now, each with its owner, or None for one whose text has no single place.
type _Places = list[tuple[str, range] | None]


def _places(root: Path, parts: Iterable[tuple[str, Part]], sources: Mapping[str, Source]) -> dict[str, _Places]:
    """Find each saved region at its saved lines, or else at the only other place in its file that holds its text.

    Such a text can also be an untested twin of code that was edited. So a region that moved must keep its order among
    the other regions of the file, and the code that it is nested in must be saved too, or, outside Python, have run on load.
    """
    files: dict[str, list[tuple[str, Part]]] = defaultdict(list)
    for owner, part in parts:
        if part.path in sources:
            files[part.path].append((owner, part))
    places: dict[str, _Places] = {}
    for path, held in files.items():
        text = (root / path).read_bytes().decode(errors="replace").split("\n")
        standing = {part: place for _, part in held if (place := _standing(text, part))}
        kept = {
            part
            for part, place in standing.items()
            if part.first == place.start
            or (
                all(_same_order(part, place, *other) for other in standing.items())
                and _nested_in_saved(text, place.start, sources[path], path.endswith(".py"), standing.values())
            )
        }
        places[path] = [(owner, standing[part]) if part in kept else None for owner, part in held]
    return places


def _standing(text: list[str], part: Part) -> range | None:
    wanted = part.text.split("\n")
    firsts = [part.first]
    if text[part.first - 1 : part.last] != wanted:
        firsts = [at + 1 for at in range(len(text)) if text[at : at + len(wanted)] == wanted]
    return range(firsts[0], firsts[0] + len(wanted)) if len(firsts) == 1 else None


def _same_order(part: Part, place: range, other: Part, beside: range) -> bool:
    """Return whether two regions still follow each other, or overlap by the same lines, as they were saved."""
    if part.last < other.first:
        return place.stop <= beside.start
    if other.last < part.first:
        return beside.stop <= place.start
    return place.start - part.first == beside.start - other.first


def _nested_in_saved(text: list[str], first: int, source: Source, python: bool, saved: Collection[range]) -> bool:
    """Return whether the nearest code above a line that is indented less is saved, or whether there is none.

    Outside Python such a line can also have run on load, because no region ever saves it. A Python `def` that ran on
    load says nothing about its body, which may be an untested twin.
    """
    indent = _indent(text[first - 1])
    for at in range(first - 1, 0, -1):
        if text[at - 1].strip() and _indent(text[at - 1]) < indent:
            if any(at in place for place in saved):
                return True
            if at in source.lines:
                return at in source.ran and not python
    return True


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _history(line: int, places: _Places, mixed: Collection[int], gone: str | None) -> tuple[tuple[str, ...], str]:
    """Return the requirements whose tests ran an uncovered line, or why nobody can tell, or neither for an old gap."""
    owners = tuple(sorted({place[0] for place in places if place and line in place[1]}))
    if owners and line in mixed:
        return (), "the line also holds a declaration, and the main assessment does not tell the two apart"
    if owners:
        return owners, ""
    if None in places:
        return (), "the code that the main assessment measured in this file has changed"
    if not places and gone:
        return (), f"{gone} of the main assessment is gone, and this file may be its new name"
    return (), ""


def _names(owners: Iterable[str]) -> str:
    return ", ".join(f"`{owner}`" for owner in sorted(owners))


def _unmeasured(reason: str, owners: Collection[str] | None) -> str:
    message = f"this file has no coverage measurement: {reason}"
    if owners:
        message += f"; tests of {_names(owners)} ran it in the main assessment, and nobody can tell what was lost"
    return message


def _gap(path: str, first: int, last: int, owners: tuple[str, ...], reason: str) -> Finding:
    lines = f"line {first}" if first == last else f"lines {first} to {last}"
    if owners:
        message = (
            f"no measured test runs {lines} of this file any more:"
            f" in the main assessment, tests of {_names(owners)} did"
        )
        return Finding(path, first, "earnest/newly-uncovered", path, message)
    message = f"no measured test runs {lines} of this file"
    if reason:
        message += f"; its comparison is unavailable: {reason}"
    return Finding(path, first, "earnest/uncovered", path, message)


def _logical_ends(source: bytes, path: str, statements: tuple[int, ...]) -> dict[int, int]:
    """Map physical lines to the end of their Python statement or compound header, never to the end of its suite."""
    ends: dict[int, int] = {}
    first = 1
    for token in tokenize.tokenize(BytesIO(source).readline):
        if token.type == tokenize.NEWLINE:
            last = token.start[0]
            ends.update((line, last) for line in range(first, last + 1))
            first = last + 1
    # Statement lines are sorted and the map spans every line through the final statement.
    if statements and statements[-1] not in ends:
        msg = f"{path}: reported statement line {statements[-1]} lies beyond the last source statement"
        raise ValueError(msg)
    return ends


def _import_statements(source: bytes, path: str, contexts: dict[str, list[str]], executed: dict[int, int]) -> set[int]:
    """Share only module and class statements common to every observed load context."""
    declarations = set(_import_lines(_compiled(source, path)))
    loads: dict[str, set[int]] = defaultdict(set)
    for number, names in contexts.items():
        line = int(number)
        if line in declarations and line in executed:
            for name in names:
                loads[name].add(executed[line])
    # A lazy import may have just one loader. Separate loads can take different branches.
    return set.intersection(*loads.values()) if loads else set()


def _compiled(source: bytes, path: str) -> CodeType:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return compile(source, path, "exec")


def _regions(
    path: str, statements: tuple[int, ...], ends: dict[int, int], hits: dict[Id, set[int]], imports: set[int]
) -> list[Region]:
    """Merge consecutive covered statements, including import-only lines of a file exercised by that test."""
    regions: list[Region] = []
    for target, lines in sorted(hits.items(), key=lambda hit: str(hit[0])):
        covered = lines | imports
        for executed, group in groupby(enumerate(statements), key=lambda entry: entry[1] in covered):
            if executed:
                run = list(group)
                index, last = run[-1]
                end = ends[last]
                if index + 1 < len(statements):
                    end = min(end, statements[index + 1] - 1)
                regions.append(Region(target, path, run[0][1], end))
    return regions


def _hits(contexts: dict[str, list[str]]) -> dict[str, set[int]]:
    """Keep raw physical lines by full pytest node."""
    hits: dict[str, set[int]] = defaultdict(set)
    for number, names in contexts.items():
        physical = int(number)
        if not physical:  # coverage can record line zero for an empty module
            continue
        for name in names:
            if name:
                hits[name.rpartition("|")[0]].add(physical)
    return hits


def _statement_line(physical: int, statements: tuple[int, ...], ends: dict[int, int]) -> int:
    """Map physical context lines back to canonical statement lines reported by coverage."""
    position = bisect_right(statements, physical) - 1
    if position >= 0:
        start = statements[position]
        if physical <= ends[start]:
            return start
    return physical


def _import_lines(code: CodeType) -> Iterator[int]:
    """Yield statement lines of the module and its class bodies, including method definitions but excluding calls."""
    yield from (line for _, _, line in code.co_lines() if line is not None)
    for constant in code.co_consts:
        # The body of `class A[T]` lies in the scope of its parameters, which runs on load too.
        if isinstance(constant, CodeType) and (
            not constant.co_flags & inspect.CO_NEWLOCALS or constant.co_name.startswith("<generic parameters")
        ):
            yield from _import_lines(constant)
