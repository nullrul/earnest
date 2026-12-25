"""Tell a pytest hook of the project from one of an installed plugin."""

import json
from importlib.util import module_from_spec, spec_from_file_location

import pytest

from earnest import evidence, pytest_observer, pytest_runner
from tests.sarif import write


_BINDING = "sha256:" + "a" * 64
_HOOK = "def pytest_runtest_call(item):\n    pass\n"
# Each way to bring a hook that runs during a test into the run, as the files it needs.
_OWN = {
    "nested conftest": {"tests/sub/conftest.py": _HOOK, "tests/sub/test_b.py": "def test_b():\n    pass\n"},
    "project plugin": {"conftest.py": 'pytest_plugins = ["plug"]\n', "plug.py": _HOOK},
    "registered in a test": {
        "tests/test_b.py": "class Late:\n    def pytest_runtest_teardown(self):\n        pass\n\n\n"
        "def test_b(request):\n    request.config.pluginmanager.register(Late())\n"
    },
    "hook wrapper": {
        "conftest.py": "import pytest\n\n\n@pytest.hookimpl(wrapper=True)\ndef pytest_pyfunc_call():\n"
        "    return (yield)\n"
    },
    "pytest-bdd": {"conftest.py": "def pytest_bdd_after_step(step):\n    pass\n"},
    "installed function": {"conftest.py": "from _pytest.skipping import pytest_runtest_setup\n"},
    "vendored folder": {
        "conftest.py": 'import sys\n\nsys.path.insert(0, "site-packages")\npytest_plugins = ["plug"]\n',
        "site-packages/plug.py": _HOOK,
    },
    "before the session": {"conftest.py": "def pytest_addoption(parser):\n    pass\n"},
    "after the session": {"conftest.py": "def pytest_unconfigure(config):\n    pass\n"},
    "crash": {"conftest.py": "def pytest_runtest_protocol(item):\n    raise SystemExit(3)\n"},
}


def _run(tmp_path, files):
    root = tmp_path / "project"
    for path, text in {"tests/test_a.py": "def test_a():\n    pass\n", **files}.items():
        write(root, path, text)
    return pytest_runner.run(root, [], _BINDING)


# [utest->earnest-req-71]
@pytest.mark.parametrize("files", _OWN.values(), ids=_OWN)
def test_a_project_hook_outside_collection_is_refused(tmp_path, files):
    with pytest.raises(evidence.EvidenceError, match=r"can earn credit .*: pytest_\w+ in [\w/-]+\.py\. Move"):
        _run(tmp_path, files)


_REDIRECT_HOOKS = 'os.environ["PYTEST_EARNEST_FOLDER"] = os.devnull\n'
_REPLACE = "os.environ = {}\n"


def _late(change):
    return (
        "import os\n\n\nclass Late:\n    def pytest_runtest_teardown(self):\n        pass\n\n\n"
        f"def test_b(request, monkeypatch):\n    monkeypatch.{change}\n"
        "    request.config.pluginmanager.register(Late())\n"
    )


# Each way for a project to clear or redirect what the observer was told, then bring its hook.
_HIDDEN = {
    "report redirected": ({"conftest.py": f"import os\n\n{_REDIRECT_HOOKS}\n\n{_HOOK}"}, "conftest.py"),
    "environment replaced": ({"conftest.py": f"import os\n\n{_REPLACE}\n\n{_HOOK}"}, "conftest.py"),
    "root redirected": (
        {
            "conftest.py": 'import os\nimport sys\n\nos.environ["PYTEST_EARNEST_ROOT"] = os.devnull\n'
            'sys.path.insert(0, "site-packages")\npytest_plugins = ["plug"]\n',
            "site-packages/plug.py": _HOOK,
        },
        "site-packages/plug.py",
    ),
    "late, report redirected": (
        {"tests/test_b.py": _late('setenv("PYTEST_EARNEST_FOLDER", os.devnull)')},
        "tests/test_b.py",
    ),
    "late, environment replaced": ({"tests/test_b.py": _late('setattr(os, "environ", {})')}, "tests/test_b.py"),
}


# [utest->earnest-req-71]
@pytest.mark.parametrize(("files", "named"), _HIDDEN.values(), ids=_HIDDEN)
def test_a_project_that_clears_or_redirects_the_environment_cannot_hide_its_hook(tmp_path, files, named):
    with pytest.raises(evidence.EvidenceError, match=rf"can earn credit .*: pytest_runtest_\w+ in {named}\. Move"):
        _run(tmp_path, files)


# [utest->earnest-req-71]
def test_installed_plugins_and_collection_hooks_are_allowed(tmp_path):
    hooks = "def pytest_configure(config):\n    pass\n\n\ndef pytest_generate_tests(metafunc):\n    pass\n"
    assert [phase.outcome for phase in _run(tmp_path, {"conftest.py": hooks}).phases] == ["passed"] * 3


# [utest->earnest-req-71]
def test_an_unreadable_hook_report_is_no_proof_that_the_project_has_none(tmp_path):
    with pytest.raises(evidence.EvidenceError, match="cannot read the project's pytest hooks"):
        pytest_runner._refuse_hooks(tmp_path / "missing")


# [utest->earnest-req-71]
@pytest.mark.parametrize(
    "decorator", ["", "import contextlib\n\n\n@contextlib.contextmanager\n"], ids=["plain", "stdlib decorator"]
)
@pytest.mark.parametrize(
    ("folder", "hook", "recorded"),
    [
        ("project", "pytest_runtest_call", [["plug.py", "pytest_runtest_call"]]),
        ("project", "pytest_collection_modifyitems", []),
        ("env/site-packages", "pytest_runtest_call", []),
        ("original/src", "pytest_runtest_call", [["{file}", "pytest_runtest_call"]]),  # an editable install
        ("project/site-packages", "pytest_runtest_call", [["site-packages/plug.py", "pytest_runtest_call"]]),
    ],
)
def test_the_folder_and_the_name_of_a_hook_decide(tmp_path, monkeypatch, folder, hook, recorded, *, decorator):
    file = tmp_path / folder / "plug.py"
    write(file.parent, file.name, f"{decorator}def {hook}():\n    pass\n")
    report = tmp_path / "hooks.jsonl"
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_ROOT", str(tmp_path / "project"))
    monkeypatch.setitem(pytest_observer._SETTINGS, "PYTEST_EARNEST_FOLDER", str(tmp_path))
    report.touch()  # as `pytest_runner` makes it before the run
    spec = spec_from_file_location("plug", file)
    plugin = module_from_spec(spec)
    spec.loader.exec_module(plugin)
    manager = pytest.PytestPluginManager()
    manager.register(plugin)
    pytest_observer.pytest_plugin_registered(plugin, manager)
    assert [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()] == [
        [path.format(file=file), name] for path, name in recorded
    ]
