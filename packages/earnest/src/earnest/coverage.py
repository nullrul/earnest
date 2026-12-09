"""Measure the production statements executed by each requirement's tagged tests."""

import argparse
import inspect
import json
import os
import shlex
import sys
import tempfile
import warnings
import xml.etree.ElementTree as ET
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


def _project_options(copy: Path) -> list[str]:
    """Keep pytest's project options except coverage settings that conflict with the measurement."""
    try:
        # Use pytest's own discovery order for pytest.ini, pyproject.toml, setup.cfg, and native TOML.
        config = locate_config(copy, [copy])[2]
        if "addopts" not in config:
            return []
        value = config["addopts"].value
        options = shlex.split(value) if isinstance(value, str) else value
        if not isinstance(options, list) or not all(isinstance(option, str) for option in options):
            msg = "coverage: pytest addopts must contain command-line arguments"
            raise evidence.EvidenceError(msg)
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
            f"addopts={shlex.join(_project_options(copy))}",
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
        tests = {case.get("file", "") for case in ET.parse(junit).iter("testcase")}  # noqa: S314
        nodes: dict[str, set[Id]] = defaultdict(set)
        for tag, ids in evidence._test_tags(root, index, index.defined.keys()):
            for node in ids:
                nodes[node].add(tag.target)
        files = json.loads(report.read_text(encoding="utf-8"))["files"]
        regions: list[Region] = []
        for name, data in sorted(files.items()):
            path = (copy / name).resolve()
            if not path.is_relative_to(copy.resolve()):
                continue
            relative = path.relative_to(copy.resolve()).as_posix()
            if (
                relative in tests
                or path.name == "conftest.py"
                or path.name.startswith("test_")
                or path.name.endswith("_test.py")
                or "tests" in Path(relative).parts
            ):
                continue
            statements = sorted(set(data["executed_lines"]) | set(data["missing_lines"]))
            regions.extend(_regions(copy, relative, statements, data["contexts"], nodes))
    links = tuple(Link("impl", r.target, r.path, r.first) for r in regions)
    return replace(index, links=index.links + links, regions=index.regions + tuple(regions)), failing


def _regions(
    root: Path, path: str, statements: list[int], contexts: dict[str, list[str]], nodes: dict[str, set[Id]]
) -> list[Region]:
    """Merge consecutive covered statements, including import-only lines of a file exercised by that test."""
    hits: dict[Id, set[int]] = defaultdict(set)
    imports: set[int] = set()
    for number, names in contexts.items():
        if names == [""]:
            imports.add(int(number))
        for name in names:
            node = name.rpartition("|")[0].partition("[")[0]
            for target in nodes.get(node, set()):
                hits[target].add(int(number))
    if hits and imports:
        # Collection can call functions too. Only statements executed by the module itself count as import lines.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = compile((root / path).read_bytes(), path, "exec", dont_inherit=True)
        imports.intersection_update(_import_lines(module))
    regions: list[Region] = []
    for target, lines in sorted(hits.items(), key=lambda hit: str(hit[0])):
        covered = lines | imports
        for executed, group in groupby(statements, key=covered.__contains__):
            if executed:
                run = list(group)
                regions.append(Region(target, path, run[0], run[-1]))
    return regions


def _import_lines(code: CodeType) -> Iterator[int]:
    """Yield statement lines of the module and its class bodies, including method definitions but excluding calls."""
    yield from (line for _, _, line in code.co_lines() if line is not None)
    for constant in code.co_consts:
        if isinstance(constant, CodeType) and not constant.co_flags & inspect.CO_NEWLOCALS:
            yield from _import_lines(constant)
