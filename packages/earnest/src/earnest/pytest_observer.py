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


# The hooks that a project may define. pytest calls them at the start of the session and during collection, where no case
# has a coverage context. One that ends a mutation run detects nothing: `mutmut_observer` must see a failed test.
_ALLOWED_HOOKS = frozenset(
    {
        "pytest_bdd_apply_tag",
        "pytest_collect_directory",
        "pytest_collect_file",
        "pytest_collection",
        "pytest_collection_finish",
        "pytest_collection_modifyitems",
        "pytest_collectreport",
        "pytest_collectstart",
        "pytest_configure",
        "pytest_deselected",
        "pytest_generate_tests",
        "pytest_ignore_collect",
        "pytest_itemcollected",
        "pytest_make_collect_report",
        "pytest_make_parametrize_id",
        "pytest_pycollect_makeitem",
        "pytest_pycollect_makemodule",
        "pytest_report_collectionfinish",
        "pytest_report_header",
        "pytest_sessionstart",
    }
)

# Read once, when the plugin loads: a test may replace or clear os.environ.
_SETTINGS = {name: value for name, value in os.environ.items() if name.startswith("PYTEST_EARNEST_")}
_COLLECTED: list[pytest.Item] = []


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


def _installed(source: str) -> bool:
    """Tell installed and standard library files from the project, whose editable install lies outside the copy too."""
    path = Path(os.path.abspath(source))  # noqa: PTH100 - an installer can link the files from a cache elsewhere
    root = Path(_SETTINGS["PYTEST_EARNEST_ROOT"])
    if path.is_relative_to(root) or path.resolve().is_relative_to(root):
        return False
    libraries = (Path(pytest.__file__).parents[1], Path(inspect.__file__).parent)  # the second is the standard library
    return not {"site-packages", "dist-packages"}.isdisjoint(path.parts) or any(map(path.is_relative_to, libraries))


def _hook_sources(plugin: object, function: Callable[..., object]) -> list[str]:
    """Name the files of a hook, of what it wraps and of the plugin that holds it, which a decorator cannot hide."""
    codes = [getattr(part, "__code__", None) for part in (function, inspect.unwrap(function))]
    sources = [code.co_filename for code in codes if code is not None]
    name = plugin.__name__ if inspect.ismodule(plugin) else type(plugin).__module__
    if name.partition(".")[0] not in sys.stdlib_module_names:
        module = plugin if inspect.ismodule(plugin) else sys.modules.get(name)
        sources.append(getattr(module, "__file__", None) or f"<{name}>")
    return sources


def pytest_plugin_registered(plugin: object, manager: pytest.PytestPluginManager) -> None:
    """Record each hook of the project that runs outside collection. pytest calls this for every plugin, early or late."""
    if plugin is sys.modules[__name__]:
        return
    with Path(_SETTINGS["PYTEST_EARNEST_HOOKS"]).open("a", encoding="utf-8") as output:
        for caller in manager.get_hookcallers(plugin) or ():
            if caller.name in _ALLOWED_HOOKS:
                continue
            for implementation in caller.get_hookimpls():
                if implementation.plugin is not plugin:
                    continue
                own = [s for s in _hook_sources(plugin, implementation.function) if not _installed(s)]
                if own:
                    output.write(json.dumps([_relative(own[0]) or own[0], caller.name]) + "\n")


def pytest_itemcollected(item: pytest.Item) -> None:
    """Refuse a case outside the test folder, which pytest can name as if it lay inside."""
    if not item.path.is_relative_to(item.config.rootpath):
        file = os.path.relpath(item.path, _SETTINGS["PYTEST_EARNEST_ROOT"])
        msg = f"{file} lies outside the folder in which pytest runs"
        raise pytest.UsageError(msg)
    _COLLECTED.append(item)


def _collected(item: pytest.Item) -> dict[str, object]:
    """Describe a case by its classes and function, and by where its code starts, for `collection.Collected`."""
    row: dict[str, object] = {"binding": _SETTINGS["PYTEST_EARNEST_BINDING"], "node": item.nodeid}
    function = getattr(item, "function", None)
    if not isinstance(item, pytest.Function) or function is None:
        file, line, _ = item.location
        places = [] if line is None else [(_relative(item.config.rootpath / file), line + 1)]
        return row | {
            "names": [],
            "places": [place for place in places if place[0]],
            "inherited": False,
            "feature": None,
        }
    codes = [getattr(part, "__code__", None) for part in (function, inspect.unwrap(function))]
    places = [(_relative(code.co_filename), code.co_firstlineno) for code in codes if code is not None]
    name = item.originalname
    feature = getattr(getattr(function, "__scenario__", None), "feature", None)  # pytest-bdd leaves it there
    return row | {
        "names": [*(node.name for node in item.listchain() if isinstance(node, pytest.Class)), name],
        "places": sorted({place for place in places if place[0]}),
        "inherited": item.cls is not None and name not in vars(item.cls),
        "feature": None if feature is None else _relative(feature.filename),
    }


@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    """Record every collected case under its final node ID, also one that was then deselected or added by a hook."""
    known = set(map(id, _COLLECTED))
    items = [*_COLLECTED, *(item for item in session.items if id(item) not in known)]
    _COLLECTED.clear()
    with Path(_SETTINGS["PYTEST_EARNEST_COLLECTED"]).open("a", encoding="utf-8") as output:
        output.writelines(json.dumps(_collected(item)) + "\n" for item in items)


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
