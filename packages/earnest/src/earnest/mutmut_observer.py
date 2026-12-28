"""PYTEST_DONT_REWRITE."""

from __future__ import annotations

import contextlib
import os
from json import dumps as unpatched_dumps
from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    import pytest


_RUN = {"mutant": ""}


def pytest_addoption() -> None:
    """Read the current mutant before any conftest.py or test can replace os.environ."""
    _RUN["mutant"] = os.environ.get("MUTANT_UNDER_TEST", "")
    if _RUN["mutant"] == "stats":
        # mutmut keeps stats mode in this process. A fresh interpreter cannot add to its counts.
        del os.environ["MUTANT_UNDER_TEST"]


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record a failed setup, call or teardown, also a strict xfail that passes, which pytest reports as failed."""
    if report.failed:
        with Path(__file__).with_name("failures").open("a", encoding="utf-8") as output:
            output.write(f"{__name__} {_RUN['mutant'] or report.nodeid}\n")
        if _RUN["mutant"]:
            with Path(__file__).with_name("failed_tests").open("a", encoding="utf-8") as output:
                output.write(f"{unpatched_dumps([_RUN['mutant'], report.nodeid])}\n")


def pytest_runtest_logfinish() -> None:
    """Touch the file that shows that one more test has finished."""
    with contextlib.suppress(OSError):
        Path(__file__).with_name("finished").touch()


def pytest_sessionfinish(exitstatus: int) -> None:
    """Record a run without a mutant whose tests all passed, before pytest deletes its temporary folders."""
    if not _RUN["mutant"] and exitstatus == 0:
        with Path(__file__).with_name("unchanged").open("a", encoding="utf-8") as output:
            output.write(".")
