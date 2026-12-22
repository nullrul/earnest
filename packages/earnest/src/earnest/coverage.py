"""Measure the production lines executed by each requirement's linked pytest and Jest cases."""

import argparse
import inspect
import shlex
import tempfile
import tokenize
import warnings
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import replace
from io import BytesIO
from itertools import groupby
from pathlib import Path
from types import CodeType
from uuid import uuid4

import pytest
from _pytest.config.findpaths import locate_config

from earnest import adapters, evidence, jest_runner, pytest_runner
from earnest.index import BddNode, Id, Index, Link, Region, digest, has_marks
from earnest.reporter import canonical


_JAVASCRIPT = frozenset({".js", ".jsx", ".mjs", ".cjs"})  # code that no adapter reads


def _project_options(copy: Path) -> list[str]:
    """Keep pytest's project options except coverage settings that conflict with the measurement."""
    try:
        # Use pytest's own discovery order for pytest.ini, pyproject.toml, setup.cfg, and native TOML.
        config = locate_config(copy, [copy])[2]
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
    for option in args:
        if option == "-p":
            plugin = next(args, "")
            if plugin not in {"no:cov", "no:pytest_cov", "no:pytest_cov.plugin"}:
                kept.extend([option, plugin])
        elif option not in {"-pno:cov", "-pno:pytest_cov", "-pno:pytest_cov.plugin"}:
            kept.append(option)
    return kept


def attempt_binding(root: Path, version: str, scope: str = "main") -> str:
    """Bind this measurement to a fresh attempt, the project, active scope and current inputs."""
    key = (uuid4().hex, str(root.resolve()), scope, version)
    return digest(canonical(key).encode("ascii"))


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
            result = pytest_runner.run(copy, _project_options(copy), binding)
            evidence.verify_inputs(copy, version, index.scope)
        # Both runners' executions count before one is matched, so a second claim in either language is ambiguous.
        bdd_nodes, incomplete = _bdd_nodes(required, replace(result, bdd=result.bdd + _jest_executions(jest)))
        regions, hits = _read_regions(copy, result, nodes, bdd_nodes)
    if jest is None:
        measured = _with_regions(index, regions, bdd_nodes)
        return evidence.Measurement(measured, result.phases, hits, result.failing, incomplete)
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
    required: tuple[evidence.RequiredCase, ...], result: pytest_runner.RunnerResult
) -> tuple[tuple[BddNode, ...], dict[tuple[Id, Id, int], str]]:
    """Match rendered examples to unique executions, without inferring rows from test names or run order."""
    observed: dict[tuple[str, int, str, tuple[str, ...]], list[pytest_runner.BddExecution]] = defaultdict(list)
    for event in result.bdd:
        # Count incomplete attempts too. One success beside another binding is still ambiguous.
        observed[event.path, event.line, event.title, event.steps].append(event)

    matches = []
    unfinished = set()
    for case in required:
        pair, row = case.pair, case.example
        if case.kind != "bdd" or pair is None or row is None or pair.parent != case.item:
            continue
        candidates = observed.get((pair.case.path, pair.case.line, row.title, row.steps))
        if not candidates or len(candidates) != 1:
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
            if (
                not cases
                or not evidence._input(project_path)
                or relative in result.tests
                or path.name == "conftest.py"
                or {"test", "tests"}.intersection(project_path.parts[:-1])
            ):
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
                targets = nodes.get(node, set()) | nodes.get(evidence.test_name(node), set())
                for target in targets | bdd_owners.get(node, set()):
                    grouped[target].update(executed[line] for line in valid)
            if grouped:
                imports = _import_statements(source, relative, data.contexts, executed)
                regions.extend(_regions(relative, data.statements, ends, grouped, imports))
    except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
        msg = f"coverage: cannot read measured source: {error}"
        raise evidence.EvidenceError(msg) from error
    return regions, {node: frozenset(lines) for node, lines in observed.items()}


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
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        module = compile(source, path, "exec", dont_inherit=True)
    declarations = set(_import_lines(module))
    loads: dict[str, set[int]] = defaultdict(set)
    for number, names in contexts.items():
        line = int(number)
        if line in declarations and line in executed:
            for name in names:
                loads[name].add(executed[line])
    # A lazy import may have just one loader. Separate loads can take different branches.
    return set.intersection(*loads.values()) if loads else set()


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
                end = ends.get(last, last)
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
        if physical <= ends.get(start, start):
            return start
    return physical


def _import_lines(code: CodeType) -> Iterator[int]:
    """Yield statement lines of the module and its class bodies, including method definitions but excluding calls."""
    yield from (line for _, _, line in code.co_lines() if line is not None)
    for constant in code.co_consts:
        if isinstance(constant, CodeType) and not constant.co_flags & inspect.CO_NEWLOCALS:
            yield from _import_lines(constant)
