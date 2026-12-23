"""Record which mutants a test failed for, as a plugin inside each pytest run of mutmut. PYTEST_DONT_REWRITE.

`evidence` loads a private copy of this file under a random name from outside the project, so the file imports nothing of
Earnest. mutmut runs pytest in its own process first, then forks a process with a new pytest run for each mutant.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    import pytest


_RUN = {"mutant": ""}


def pytest_addoption() -> None:
    """Note the current mutant as pytest loads the plugin: before any conftest.py, and a test may replace os.environ."""
    _RUN["mutant"] = os.environ.get("MUTANT_UNDER_TEST", "")


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record a failed setup, call or teardown. A strict xfail that passes is a failure too, as pytest reports it."""
    if report.failed:
        with Path(__file__).with_name("failures").open("a", encoding="utf-8") as output:
            output.write(f"{__name__} {_RUN['mutant']}\n")  # the random name marks the line as this plugin's own
