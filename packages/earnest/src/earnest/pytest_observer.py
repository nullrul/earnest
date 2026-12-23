"""Record the phases and BDD steps of a pytest run, as a plugin inside that run.

`pytest_runner` loads a private copy of this file under a name of its own, so the file imports nothing of Earnest. The
run can then test Earnest itself: a line that the plugin executes belongs to no file of the project, and a test that calls
this module reaches the project's own file.
"""

from __future__ import annotations

import inspect
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest


if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FunctionType

    from pytest_bdd.parser import Feature, Scenario, Step


# Read once, when the plugin loads: a test may replace or clear os.environ.
_SETTINGS = {name: value for name, value in os.environ.items() if name.startswith("PYTEST_EARNEST_")}


def _relative(source: str | Path | None) -> str | None:
    """Record only files in this attempt's copy, even when a step changes directory."""
    if source is None:
        return None
    try:
        root = Path(_SETTINGS.get("PYTEST_EARNEST_ROOT", ".")).resolve()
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
        "binding": _SETTINGS["PYTEST_EARNEST_BINDING"],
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
    with Path(_SETTINGS["PYTEST_EARNEST_BDD"]).open("a", encoding="utf-8") as output:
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


def pytest_itemcollected(item: pytest.Item) -> None:
    """Refuse a case outside the test folder, which pytest can name as if it lay inside."""
    if not item.path.is_relative_to(item.config.rootpath):
        file = os.path.relpath(item.path, _SETTINGS["PYTEST_EARNEST_ROOT"])
        msg = f"{file} lies outside the folder in which pytest runs"
        raise pytest.UsageError(msg)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record each phase in the pytest process, including skips and failed teardowns."""
    record = {
        "binding": _SETTINGS["PYTEST_EARNEST_BINDING"],
        "node": report.nodeid,
        "location": report.location[0],
        "when": report.when,
        "outcome": report.outcome,
    }
    with Path(_SETTINGS["PYTEST_EARNEST_OUTCOMES"]).open("a", encoding="utf-8") as output:
        output.write(json.dumps(record) + "\n")
