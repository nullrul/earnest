"""Disposable projects whose Python package lies below the folder that holds `openspec/`."""

import json
import shutil
from pathlib import Path

import earnest
from tests.judge_support import answer
from tests.sarif import run_earnest, write
from tests.spec_text import HEAD, SPEC, requirement


FOLDER = "packages/tool"
UNIT = "tests/test_unit.py::test_unit"
CASE = "tests/steps/test_work.py::test_work_works"
OBSERVER = "src/earnest/pytest_observer.py"
EMPTY = "assert 1 + 1 == 2"
CALL = "from earnest import pytest_observer\n    assert pytest_observer._relative(None) is None"
# As in this repository: settings that hold only from the package's own folder.
SETTINGS = """[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
bdd_features_base_dir = "tests/features"
markers = ["shop-scn-1: work"]
filterwarnings = ["error"]
"""


def package(root: Path, body: str, folder: str = FOLDER) -> Path:
    """Write the specs at the top, and in folder one tagged unit test and one linked BDD case that both run body."""
    base = root / folder
    write(root, SPEC, HEAD + requirement())
    if folder != ".":
        write(root, "earnest.toml", f'[pytest]\nfolder = "{folder}"\n')
    write(base, "pyproject.toml", SETTINGS)
    write(base, "tests/test_unit.py", f"# [utest->shop-req-1]\ndef test_unit():\n    {body}\n")
    write(
        base,
        "tests/features/work.feature",
        "Feature: Work\n\n  @shop-scn-1\n  Scenario: Work works\n    Then it works\n",
    )
    write(
        base,
        "tests/steps/test_work.py",
        "from pytest_bdd import scenarios, then\n\n\n"
        f'scenarios("work.feature")\n\n\n@then("it works")\ndef works():\n    {body}\n',
    )
    write(root, "stub.json", "{}")
    return root


def own_package(root: Path, body: str, folder: str = FOLDER) -> Path:
    """Give the project a copy of Earnest's own package as its production code."""
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(Path(earnest.__file__).parent, root / folder / "src/earnest", ignore=ignore)
    return package(root, body, folder)


def small_package(root: Path) -> Path:
    """Give the project one function that both cases check, and satisfying answers."""
    package(root, "from pkg.value import value\n    assert value() == 1")
    write(root, f"{FOLDER}/src/pkg/__init__.py", "")
    write(root, f"{FOLDER}/src/pkg/value.py", "def value():\n    return 1\n")
    answers = {
        "implemented": answer(file=f"{FOLDER}/src/pkg/value.py", line=2),
        "tested": answer(file=f"{FOLDER}/tests/test_unit.py", line=4),
    }
    write(root, "stub.json", json.dumps({"shop-req-1": answers}))
    return root


def checked_with_each(repo, monkeypatch, settings):
    """Run `check` once with each text as earnest.toml, and return each run with the fault that it should name."""
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    runs = []
    for text, fault in settings.items():
        write(repo, "earnest.toml", text)
        runs.append((run_earnest(repo, "check"), fault))
    return runs
