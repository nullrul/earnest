"""Call the hooks of `pytest_observer` in this process and read what they record, as `pytest_runner` does."""

import io
import json
import sys
import threading
from dataclasses import dataclass
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_bdd import scenario as pytest_bdd_scenario

from earnest import evidence, pytest_observer, pytest_runner
from tests.sarif import write


BINDING_ID = "sha256:" + "a" * 64
FEATURE, PLAIN = "tests/count.feature", "tests/plain.feature"
BINDING, GENERATED = "tests/test_count.py", "tests/test_all.py"
STEPS, DECORATORS = "tests/count_steps.py", "tests/decorators.py"
_DECORATORS = """import functools


def plain(function):
    def wrapper():
        return function()

    return wrapper


def named(function):
    log = print

    @functools.wraps(function)
    def wrapper():
        log("step")
        return function()

    return wrapper


def two(first, second):
    def wrapper():
        return first() or second()

    return wrapper


def broken(function):
    def wrapper():
        return function()

    wrapper.__wrapped__ = "no function"
    return wrapper
"""


def _load(monkeypatch, file, name=None, **names):
    """Import a file under a name of its own, which is forgotten after the test."""
    name = name or f"observed_{file.stem}"
    spec = spec_from_file_location(name, file)
    module = module_from_spec(spec)
    module.__dict__.update(names)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def _refuse_default(encoding, *_):
    if encoding is None:
        msg = "'encoding' argument not specified"
        raise EncodingWarning(msg)
    return encoding


def _strictly(monkeypatch, call, *args):
    """Call a hook as under PYTHONWARNDEFAULTENCODING with warnings as errors, and only the hook."""
    with monkeypatch.context() as strict:
        strict.setattr(io, "text_encoding", _refuse_default)
        call(*args)


@dataclass
class Case:
    """One BDD case of a disposable project, whose callbacks this process calls."""

    root: Path
    report: Path
    request: SimpleNamespace
    feature: SimpleNamespace
    scenario: SimpleNamespace
    binding: object
    steps: object
    decorators: object

    def execute(self, step=None):
        """Report the whole case, with step in place of the second step function, and read it back."""
        functions = [self.steps.counter, step or self.steps.reading]
        pytest_observer.pytest_bdd_before_scenario(self.request, self.feature, self.scenario)
        for item, function in zip(self.scenario.steps, functions, strict=True):
            for hook in (pytest_observer.pytest_bdd_before_step, pytest_observer.pytest_bdd_after_step):
                hook(self.request, self.feature, self.scenario, item, function)
        pytest_observer.pytest_bdd_after_scenario(self.request, self.feature, self.scenario)
        (execution,) = pytest_runner.read_bdd(self.report, BINDING_ID)
        return execution


@pytest.fixture
def case(tmp_path, monkeypatch):
    root = tmp_path / "counter"
    write(root, FEATURE, "Feature: Counters\n")
    write(root, PLAIN, "Feature: Plain\n  Scenario: Read left\n    Given a counter\n")
    write(
        root,
        BINDING,
        "from pytest_bdd import scenario\n\n"
        "@scenario('plain.feature', 'Read left', features_base_dir=HERE)\ndef test_count():\n    pass\n",
    )
    write(root, GENERATED, "from pytest_bdd import scenarios\n\nscenarios('plain.feature', features_base_dir=HERE)\n")
    write(
        root,
        STEPS,
        "def counter():\n    return 1\n\n\ndef reading():\n    return 1\n\n\n"
        "class Page:\n    def reading(self):\n        return 1\n",
    )
    write(root, DECORATORS, _DECORATORS)
    report = tmp_path / "bdd.jsonl"
    report.touch()
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BINDING", BINDING_ID)
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BDD", str(report))
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_ROOT", str(root))
    binding = _load(monkeypatch, root / BINDING, HERE=str(root / "tests"))
    node = SimpleNamespace(nodeid=f"{BINDING}::test_count", path=root / BINDING)
    scenario = SimpleNamespace(
        line_number=7,
        name="Read left",
        tags={"shop-scn-2", "shop-scn-1"},
        steps=[
            SimpleNamespace(name="a counter", line_number=4),
            SimpleNamespace(name="left returns 1", line_number=8),
        ],
    )
    return Case(
        root,
        report,
        SimpleNamespace(node=node, function=binding.test_count),
        SimpleNamespace(filename=str(root / FEATURE)),
        scenario,
        binding,
        _load(monkeypatch, root / STEPS),
        _load(monkeypatch, root / DECORATORS),
    )


# [utest->earnest-req-33]
def test_a_case_bound_by_pytest_bdd_is_reported_with_its_row_and_its_files(case):
    execution = case.execute()
    assert execution == pytest_runner.BddExecution(
        node=f"{BINDING}::test_count",
        path=FEATURE,
        line=7,
        tags=("shop-scn-1", "shop-scn-2"),
        title="Read left",
        steps=("a counter", "left returns 1"),
        paths=(STEPS, BINDING),
        complete=True,
    )


# [utest->earnest-req-33]
def test_a_case_that_pytest_bdd_generates_needs_no_callback_of_its_own(case, monkeypatch):
    generated = _load(monkeypatch, case.root / GENERATED, HERE=str(case.root / "tests"))
    case.request.function = generated.test_read_left
    case.request.node = SimpleNamespace(nodeid=f"{GENERATED}::test_read_left", path=case.root / GENERATED)
    execution = case.execute()
    assert execution.complete
    assert execution.paths == (STEPS, GENERATED)


_DECORATED = {
    "closure": (lambda case: case.decorators.plain(case.steps.reading), (DECORATORS,)),
    "named wrapper": (lambda case: case.decorators.named(case.steps.reading), (DECORATORS,)),
    "method": (lambda case: case.steps.Page().reading, ()),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize(("step", "extra"), _DECORATED.values(), ids=_DECORATED)
def test_a_wrapped_step_names_the_file_of_each_layer(case, step, extra):
    execution = case.execute(step(case))
    assert execution.complete
    assert execution.paths == tuple(sorted({BINDING, STEPS, *extra}))


def _request_without_function(case):
    del case.request.function


def _function(function):
    def change(case):
        case.request.function = function

    return change


def _feature(name):
    def change(case):
        write(case.root, "tests/folder.feature/inside", "")
        case.feature.filename = str(case.root / name)

    return change


_FRAMEWORK = sys.modules[pytest_bdd_scenario.__module__]
# Each change makes one source of the case unknown, and may return the step function to report.
_UNKNOWN = {
    "two callbacks": lambda case: case.decorators.two(case.steps.counter, case.steps.reading),
    "a wrapped value that is no function": lambda case: case.decorators.broken(case.steps.reading),
    "a step made by pytest-bdd": lambda case: case.binding.test_count,
    "pytest-bdd's own function": _function(_FRAMEWORK.make_python_name),
    "no binding function": _request_without_function,
    "a folder as the feature": _feature("tests/folder.feature"),
    "a feature name that opens no file": _feature(f"gone/../{FEATURE}"),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize("change", _UNKNOWN.values(), ids=_UNKNOWN)
def test_a_case_with_an_unknown_source_is_no_evidence(case, change):
    step = change(case)
    with pytest.raises(evidence.EvidenceError, match="missing or external"):
        case.execute(step)


# [utest->earnest-req-33]
def test_a_step_that_wraps_itself_ends_with_no_source(case, monkeypatch):
    looked = []
    look = pytest_observer._wrapped_callback

    def bounded(function):
        looked.append(function)
        assert len(looked) < 20, "the cycle was not stopped"
        return look(function)

    monkeypatch.setattr(pytest_observer, "_wrapped_callback", bounded)
    case.steps.reading.__wrapped__ = case.steps.reading
    with pytest.raises(evidence.EvidenceError, match="missing or external"):
        case.execute()


# [utest->earnest-req-33]
def test_each_phase_of_a_case_is_recorded_for_this_attempt(tmp_path, monkeypatch):
    report = tmp_path / "outcomes.jsonl"
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BINDING", BINDING_ID)
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_OUTCOMES", str(report))
    for when, outcome in (("setup", "passed"), ("call", "failed")):
        pytest_observer.pytest_runtest_logreport(
            SimpleNamespace(nodeid="a.py::test_a", location=("b.py", 3, "test_a"), when=when, outcome=outcome)
        )
    assert pytest_runner.read_outcomes(report, BINDING_ID) == (
        evidence.Phase("a.py::test_a", "setup", "passed", "b.py"),
        evidence.Phase("a.py::test_a", "call", "failed", "b.py"),
    )


# [utest->earnest-req-33]
def test_a_phase_is_recorded_when_a_default_encoding_is_an_error(tmp_path, monkeypatch):
    report = tmp_path / "outcomes.jsonl"
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_BINDING", BINDING_ID)
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_OUTCOMES", str(report))
    phase = SimpleNamespace(nodeid="a.py::test_a", location=("a.py", 0, "test_a"), when="call", outcome="passed")
    _strictly(monkeypatch, pytest_observer.pytest_runtest_logreport, phase)
    assert pytest_runner.read_outcomes(report, BINDING_ID) == (
        evidence.Phase("a.py::test_a", "call", "passed", "a.py"),
    )


# [utest->earnest-req-33]
def test_a_bdd_event_is_recorded_when_a_default_encoding_is_an_error(case, monkeypatch):
    _strictly(monkeypatch, pytest_observer.pytest_bdd_before_scenario, case.request, case.feature, case.scenario)
    assert json.loads(case.report.read_text(encoding="utf-8"))["event"] == "start"


# [utest->earnest-req-60]
def test_only_a_case_inside_the_folder_of_the_tests_is_collected(tmp_path, monkeypatch):
    root = tmp_path / "project"
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_ROOT", str(root))
    config = SimpleNamespace(rootpath=root / "package")
    pytest_observer.pytest_itemcollected(SimpleNamespace(path=root / "package/test_a.py", config=config))
    with pytest.raises(pytest.UsageError) as refused:
        pytest_observer.pytest_itemcollected(SimpleNamespace(path=root / "tests/test_a.py", config=config))
    assert str(refused.value) == "tests/test_a.py lies outside the folder in which pytest runs"


@dataclass
class Plugins:
    """A project, installed files beside it, and a plugin manager whose plugins the observer records."""

    root: Path
    report: Path
    monkeypatch: pytest.MonkeyPatch
    manager: pytest.PytestPluginManager

    def module(self, path, text, **names):
        write(self.root.parent, path, text)
        file = self.root.parent / path
        return _load(self.monkeypatch, file, f"observed_{file.parent.name}_{file.stem}".replace("-", "_"), **names)

    def recorded(self, plugin):
        self.report.write_text("", encoding="utf-8")
        self.manager.register(plugin)
        pytest_observer.pytest_plugin_registered(plugin, self.manager)
        return [json.loads(line) for line in self.report.read_text(encoding="utf-8").splitlines()]


_HOOK = "def pytest_runtest_call():\n    pass\n"


@pytest.fixture
def plugins(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.chdir(root)  # pytest runs in the copy
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_ROOT", str(root))
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_HOOKS", str(tmp_path / "hooks.jsonl"))
    return Plugins(root, tmp_path / "hooks.jsonl", monkeypatch, pytest.PytestPluginManager())


def _imported(plugins):
    own = plugins.module("project/helpers.py", _HOOK)
    return plugins.module("project/conftest.py", "", pytest_runtest_call=own.pytest_runtest_call)


def _wrapped_by_a_library(plugins):
    own = plugins.module("project/helpers.py", _HOOK)
    library = plugins.module(
        "site-packages/library.py",
        "import functools\n\n\ndef decorate(function):\n"
        "    @functools.wraps(function)\n    def wrapper():\n        return function()\n\n    return wrapper\n",
    )
    return plugins.module("project/conftest.py", "", pytest_runtest_call=library.decorate(own.pytest_runtest_call))


def _held_by_an_installed_plugin(plugins):
    own = plugins.module("project/helpers.py", _HOOK)
    return plugins.module("site-packages/plugin.py", "", pytest_runtest_call=own.pytest_runtest_call)


def _a_builtin(plugins):
    return plugins.module("project/conftest.py", "pytest_runtest_call = print\n")


def _an_installed_function(plugins):
    library = plugins.module("site-packages/library.py", _HOOK)
    return plugins.module("project/conftest.py", "", pytest_runtest_call=library.pytest_runtest_call)


def _a_conftest_whose_name_another_took(plugins):
    conftest = _an_installed_function(plugins)
    # pytest imports each conftest.py outside a package under the one name `conftest`
    plugins.monkeypatch.setitem(sys.modules, conftest.__name__, plugins.module("project/sub/other.py", ""))
    return conftest


def _an_object_of_a_project_class(plugins):
    base = plugins.module("site-packages/base.py", "class Base:\n    def pytest_runtest_call(self):\n        pass\n")
    return plugins.module("project/holder.py", "class Holder(Base):\n    pass\n", Base=base.Base).Holder()


def _object(plugins, holder):
    holder.pytest_runtest_call = plugins.module("site-packages/library.py", _HOOK).pytest_runtest_call
    return holder


def _an_object_of_a_module_that_is_gone(plugins):
    return _object(plugins, type("Holder", (), {"__module__": "gone"})())


_PROJECT_HOOKS = {
    "imported into a conftest": (_imported, "helpers.py"),
    "wrapped by a library": (_wrapped_by_a_library, "helpers.py"),
    "held by an installed plugin": (_held_by_an_installed_plugin, "helpers.py"),
    "a built-in function": (_a_builtin, "conftest.py"),
    "an installed function": (_an_installed_function, "conftest.py"),
    "a conftest whose name another took": (_a_conftest_whose_name_another_took, "conftest.py"),
    "an object of a project class": (_an_object_of_a_project_class, "holder.py"),
    "an object of an unknown module": (_an_object_of_a_module_that_is_gone, "<gone>"),
}


# [utest->earnest-req-71]
@pytest.mark.parametrize(("plugin", "file"), _PROJECT_HOOKS.values(), ids=_PROJECT_HOOKS)
def test_a_hook_of_the_project_is_recorded_with_the_file_that_brings_it(plugins, plugin, file):
    assert plugins.recorded(plugin(plugins)) == [[file, "pytest_runtest_call"]]


# [utest->earnest-req-71]
def test_a_hook_is_recorded_when_a_default_encoding_is_an_error(plugins):
    plugin = _a_builtin(plugins)
    plugins.manager.register(plugin)
    _strictly(plugins.monkeypatch, pytest_observer.pytest_plugin_registered, plugin, plugins.manager)
    assert json.loads(plugins.report.read_text(encoding="utf-8")) == ["conftest.py", "pytest_runtest_call"]


_STANDARD_HOLDERS = {"a built-in module": threading.local, "a submodule": type("Holder", (), {"__module__": "xml.a.b"})}


# [utest->earnest-req-71]
@pytest.mark.parametrize("holder", _STANDARD_HOLDERS.values(), ids=_STANDARD_HOLDERS)
def test_an_installed_hook_on_a_standard_library_object_is_not_the_projects(plugins, holder):
    assert plugins.recorded(_object(plugins, holder())) == []


# [utest->earnest-req-71]
def test_neither_an_allowed_hook_nor_another_plugin_ends_the_search(plugins):
    plugins.manager.register(plugins.module("site-packages/first.py", _HOOK))
    own = plugins.module("project/conftest.py", f"def pytest_collection_modifyitems():\n    pass\n\n\n{_HOOK}")
    assert plugins.recorded(own) == [["conftest.py", "pytest_runtest_call"]]


# [utest->earnest-req-71]
def test_a_link_from_an_installed_folder_into_the_project_is_the_projects(plugins):
    write(plugins.root, "plug.py", _HOOK)
    link = plugins.root.parent / "site-packages/plug.py"
    link.parent.mkdir()
    link.symlink_to(plugins.root / "plug.py")
    assert plugins.recorded(_load(plugins.monkeypatch, link)) == [["plug.py", "pytest_runtest_call"]]


# [utest->earnest-req-71]
@pytest.mark.parametrize(
    ("path", "installed"),
    [("system/dist-packages/plug.py", True), ("tools/lib/plug.py", True), ("tools/plug.py", False)],
    ids=["dist-packages", "beside pytest", "above pytest's folder"],
)
def test_the_folder_that_pytest_is_installed_in_holds_installed_hooks(plugins, path, installed):
    # pytest installed with `pip install --target`, whose folder is not called site-packages
    target = plugins.root.parent / "tools/lib/pytest/__init__.py"
    plugins.monkeypatch.setattr(pytest_observer, "pytest", SimpleNamespace(__file__=str(target)))
    hooks = plugins.recorded(plugins.module(path, _HOOK))
    assert hooks == ([] if installed else [[str(plugins.root.parent / path), "pytest_runtest_call"]])
