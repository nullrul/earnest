"""Measure the production statements executed by each requirement's tagged tests."""

import argparse
import glob
import inspect
import json
import os
import shlex
import sys
import tempfile
import tokenize
import warnings
import xml.etree.ElementTree as ET
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from itertools import groupby
from pathlib import Path
from types import CodeType

import pytest
from _pytest.config.findpaths import locate_config

from earnest import evidence
from earnest.index import Id, Index, Link, Region


_NO_TESTS = 5  # pytest's exit status for an empty collection
_TEST_FOLDERS = {"acceptance", "checks", "qa", "spec", "specs", "test", "testing", "tests"}


def _project_config(copy: Path) -> tuple[list[str], list[str]]:
    """Keep pytest's project options except coverage settings that conflict with the measurement."""
    try:
        # Use pytest's own discovery order for pytest.ini, pyproject.toml, setup.cfg, and native TOML.
        config = locate_config(copy, [copy])[2]
        options = _arguments(config["addopts"].value) if "addopts" in config else []
        testpaths = _arguments(config["testpaths"].value) if "testpaths" in config else []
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
    return _enabled_plugins(remaining), testpaths


def _arguments(value: object) -> list[str]:
    args = shlex.split(value) if isinstance(value, str) else value
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        msg = "coverage: pytest addopts and testpaths must contain strings"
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


def discover(root: Path, index: Index) -> tuple[Index, tuple[str, ...]]:
    """Run pytest once in a temporary copy and return its coverage-derived index and failures."""
    with tempfile.TemporaryDirectory(prefix="earnest-coverage-") as temporary:
        directory = Path(temporary)
        copy = evidence._copy(root, directory / "tree")
        junit = directory / "junit.xml"
        report = directory / "coverage.json"
        env = evidence._environment() | {"COVERAGE_FILE": str(directory / "coverage.db")}
        options, testpaths = _project_config(copy)
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_cov",
            "--cov=.",
            "--cov-context=test",
            "--cov-report=",
            f"--cov-config={os.devnull}",
            f"--junitxml={junit}",
            "-o",
            "junit_family=xunit1",
            "-p",
            "no:cacheprovider",
            "-o",
            f"addopts={shlex.join(options)}",
            "-q",
        ]
        run = evidence._process(command, copy, env)
        if run is None:
            msg = f"coverage: pytest timed out after {evidence.RUN_TIMEOUT} s"
            raise evidence.EvidenceError(msg)
        if run.returncode == _NO_TESTS:  # pytest collected no tests
            return index, ()
        if run.returncode not in (0, 1):
            msg = f"coverage: pytest exited {run.returncode}: {(run.stdout + run.stderr).decode(errors='replace')[-1000:]}"
            raise evidence.EvidenceError(msg)
        failing = tuple(evidence.failures(junit))
        command = [
            sys.executable,
            "-m",
            "coverage",
            "json",
            "--show-contexts",
            f"--rcfile={os.devnull}",
            "-o",
            str(report),
        ]
        if evidence._run(command, copy, env) != 0:
            msg = "coverage: could not read test coverage contexts"
            raise evidence.EvidenceError(msg)
        tests = _collected_files(junit)
        nodes: dict[str, set[Id]] = defaultdict(set)
        for tag, ids in evidence._test_tags(root, index, index.defined.keys()):
            for node in ids:
                nodes[node].add(tag.target)
        regions = _read_regions(copy, report, nodes, tests, testpaths)
    links = tuple(Link("impl", r.target, r.path, r.first) for r in regions)
    return replace(index, links=index.links + links, regions=index.regions + tuple(regions)), failing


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


def _test_folders(root: Path, tests: set[str], testpaths: list[str]) -> set[Path]:
    """Find test-only subtrees without excluding source beside a collected test in a mixed directory."""
    collected = [(root / test).resolve() for test in tests if test]
    # A configured root or source container can hold both roles. Exclude individual test files there.
    folders = {
        folder
        for pattern in testpaths
        for match in glob.iglob(pattern, root_dir=root, recursive=True)  # noqa: PTH207 - matches pytest testpaths semantics
        if (folder := (root / match).resolve()).is_dir()
        and folder.is_relative_to(root)
        and folder != root
        and folder.relative_to(root).parts[0] not in {"src", "lib"}
        and (not (folder / "__init__.py").is_file() or _test_folder_name(folder))
        and any(test.is_relative_to(folder) for test in collected)
    }
    for test in collected:
        for folder in test.parents:
            if folder == root or not folder.is_relative_to(root):
                break
            if _test_folder_name(folder):
                folders.add(folder)
    return folders


def _test_folder_name(folder: Path) -> bool:
    name = folder.name.lower()
    return name in _TEST_FOLDERS or name.endswith("_tests")


def _line_numbers(value: object) -> set[int]:
    if not isinstance(value, list) or not all(type(number) is int and number > 0 for number in value):
        msg = "invalid statement line numbers"
        raise ValueError(msg)
    return set(value)


def _contexts(value: object) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        msg = "missing per-line test contexts"
        raise TypeError(msg)
    for number, names in value.items():
        if not number.isdecimal() or not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            msg = "invalid per-line test contexts"
            raise ValueError(msg)
    return value


def _read_regions(
    root: Path, report: Path, nodes: dict[str, set[Id]], tests: set[str], testpaths: list[str]
) -> list[Region]:
    root = root.resolve()
    folders = _test_folders(root, tests, testpaths)
    regions: list[Region] = []
    try:
        files = json.loads(report.read_text(encoding="utf-8"))["files"]
        for name, data in sorted(files.items()):
            path = (root / name).resolve()
            if not path.is_relative_to(root):
                continue
            relative = path.relative_to(root).as_posix()
            if (
                relative in tests
                or path.name == "conftest.py"
                or path.name.startswith("test_")
                or path.name.endswith("_test.py")
                or "tests" in Path(relative).parts
                or any(folder in folders for folder in path.parents)
            ):
                continue
            statements = sorted(_line_numbers(data["executed_lines"]) | _line_numbers(data["missing_lines"]))
            regions.extend(_regions(root, relative, statements, _contexts(data["contexts"]), nodes))
    except (OSError, ValueError, KeyError, AttributeError, TypeError, SyntaxError, tokenize.TokenError) as error:
        msg = f"coverage: cannot read measured source or coverage report: {error}"
        raise evidence.EvidenceError(msg) from error
    return regions


def _logical_ends(path: Path) -> dict[int, int]:
    """Map physical lines to the end of their Python statement or compound header, never to the end of its suite."""
    ends: dict[int, int] = {}
    first = 1
    with path.open("rb") as source:
        for token in tokenize.tokenize(source.readline):
            if token.type == tokenize.NEWLINE:
                last = token.start[0]
                ends.update((line, last) for line in range(first, last + 1))
                first = last + 1
    return ends


def _regions(
    root: Path, path: str, statements: list[int], contexts: dict[str, list[str]], nodes: dict[str, set[Id]]
) -> list[Region]:
    """Merge consecutive covered statements, including import-only lines of a file exercised by that test."""
    hits, imports = _hits(contexts, nodes)
    if not hits:
        return []
    ends = _logical_ends(root / path)
    if imports:
        # D17 includes module-level import statements when a tagged test executes another line in that file.
        # Collection can call functions too. Exclude their bodies from import-only attribution.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = compile((root / path).read_bytes(), path, "exec", dont_inherit=True)
        imports.intersection_update(_import_lines(module))

    regions: list[Region] = []
    for target, lines in sorted(hits.items(), key=lambda hit: str(hit[0])):
        covered = {_statement_line(line, statements, ends) for line in lines | imports}
        for executed, group in groupby(enumerate(statements), key=lambda entry: entry[1] in covered):
            if executed:
                run = list(group)
                index, last = run[-1]
                end = ends.get(last, last)
                if index + 1 < len(statements):
                    end = min(end, statements[index + 1] - 1)
                regions.append(Region(target, path, run[0][1], end))
    return regions


def _hits(contexts: dict[str, list[str]], nodes: dict[str, set[Id]]) -> tuple[dict[Id, set[int]], set[int]]:
    """Group physical lines by the tagged tests that reached them, keeping collection-only lines separately."""
    hits: dict[Id, set[int]] = defaultdict(set)
    imports: set[int] = set()
    for number, names in contexts.items():
        physical = int(number)
        if not physical:  # coverage can record line zero for an empty module
            continue
        if names == [""]:
            imports.add(physical)
        for name in names:
            node = name.rpartition("|")[0].partition("[")[0]
            for target in nodes.get(node, set()):
                hits[target].add(physical)
    return hits, imports


def _statement_line(physical: int, statements: list[int], ends: dict[int, int]) -> int:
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
