"""Record for which mutants which test failed, and which runs without a mutant pass. PYTEST_DONT_REWRITE.

This is a plugin inside each pytest run of mutmut. `evidence` loads a private copy of this file under a random name from
outside the project, so the file imports nothing of Earnest. mutmut runs pytest in its own process first, then forks a
process with a new pytest run for each mutant.
"""

from __future__ import annotations

import contextlib
import os
from json import dumps  # bound here, since a test may replace `json.dumps`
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
            # the random name marks the line as this plugin's own
            output.write(f"{__name__} {_RUN['mutant'] or report.nodeid}\n")
        if _RUN["mutant"]:  # a search then runs this test alone
            with Path(__file__).with_name("failed_tests").open("a", encoding="utf-8") as output:
                output.write(f"{dumps([_RUN['mutant'], report.nodeid])}\n")


def pytest_runtest_logfinish() -> None:
    """Show Earnest, which stops a run in which nothing finishes, that one more test has finished."""
    with contextlib.suppress(OSError):  # this says nothing about the tests, so it never changes their result
        Path(__file__).with_name("finished").touch()


def pytest_sessionfinish(exitstatus: int) -> None:
    """Record a run without a mutant whose tests all passed, before pytest deletes its temporary folders."""
    if not _RUN["mutant"] and exitstatus == 0:
        with Path(__file__).with_name("unchanged").open("a", encoding="utf-8") as output:
            output.write(".")
