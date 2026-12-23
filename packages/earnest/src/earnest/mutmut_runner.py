"""Run mutmut on chosen mutants, check that their tests pass without them, and stop once enough of them survive.

`evidence` starts a private copy of this file from outside the project, so the file imports nothing of Earnest.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping


class _Checked:
    """Run the tests of the mutants also on the unchanged code: right before and right after those with the same tests.

    Else a test that needs another one, or that an earlier run disturbed, would fail for every mutant.
    """

    def __init__(self, runner: Any, folder: Path) -> None:  # noqa: ANN401 - mutmut's own, or a test's stand-in
        """Take over the runner's submit."""
        self._runner, self._submit, self._folder = runner, runner.submit, folder
        self._tests: list[str] = []
        self._limits = (0, 0.0)
        self._tried = 0  # mutants since the first check of the current tests
        runner.submit = self.submit

    def submit(self, name: str, tests: list[str], cpu_limit: int, estimated: float) -> None:
        """Start a mutant. With other tests than before, first check the earlier ones again, and then these."""
        tests = sorted(tests)  # mutmut sorts by time, and leaves equally fast tests in the random order of a set
        if tests != self._tests:
            self.finish()
            self._tests, self._limits, self._tried = tests, (cpu_limit, estimated), 0
            self._require_pass("before their first mutant")
        self._tried += 1
        self._submit(name, tests, cpu_limit, estimated)

    def finish(self) -> None:
        """Check the current tests after their last mutant, before anything else can clean up behind them.

        A test that fails every second time fails for a single mutant and passes the next check, so that takes two.
        """
        if self._tests:
            for _ in range(2 if self._tried == 1 else 1):
                self._require_pass("after their last mutant")

    def _require_pass(self, when: str) -> None:
        """Run the tests exactly as for a mutant: forked from the same process, in the same order.

        The plugin says whether all of them passed. The exit code also covers what pytest does after them, which
        detects nothing.
        """
        passes = self._folder / "unchanged"
        before = passes.stat().st_size if passes.exists() else 0
        self._submit("", self._tests, *self._limits)
        # mutmut runs one mutant at a time, so this is the only open result
        code = self._runner.wait_for_result().exit_code
        if passes.exists() and passes.stat().st_size > before:
            return
        try:
            rows = (self._folder / "failures").read_text(encoding="utf-8").splitlines()
        except OSError:
            rows = []
        # Only a run without a mutant leaves the name of a test, and each one before this passed.
        failed = next(
            (test for test in (row.partition(" ")[2] for row in rows) if "::" in test), "a run of the linked tests"
        )
        sys.exit(
            f"{failed} does not pass on the unchanged code (exit {code}) {when}, with the tests and the order of a"
            " mutation run, so a failure there detects nothing. mutmut runs only the tests that reach the changed"
            " function, the fastest first. Let each test pass alone, in any order and after a failed run"
        )


def run(mutmut: Any, order: Mapping[str, Any]) -> None:  # noqa: ANN401 - mutmut's own module, or a test's stand-in
    """Try each mutant that order names, or stop as soon as `limit` survivors without a mark are known.

    All parallel runs of one requirement add their survivors to one `tally`. A run stops only after its own marked
    mutants, and leaves `stopped` as the one proof that the missing results are its doing. Without a `limit` every
    mutant is tried.

    The mutants with the same tests run one after another. Just before the first and just after the last of them, these
    tests must also pass on the unchanged code, twice after a single mutant: in between, no other test can clean up what makes them fail. Otherwise
    the run ends with an error, since none of their failures proves a detection.

    This replaces private functions of mutmut 3.8. One that is missing raises an error before mutmut runs.
    """
    names, marked, surviving = set(order["names"]), set(order["marked"]), set(order["surviving"])
    tally, limit = Path(order["tally"]), order["limit"]
    collect, register = mutmut.collect_source_file_mutation_data, mutmut._register_mutant_result
    estimate, _ = mutmut.estimated_worst_case_time, mutmut.print_stats
    create, select = mutmut.get_mutant_runner, mutmut.tests_for_mutant_names
    folder = Path(order["stopped"]).parent
    runners: list[_Checked] = []
    times: dict[tuple[str, ...], float] = {}
    wanted: list[tuple[Any, str, int | None]] = []  # each with the object that holds the results of its file
    known = 0

    def collected(*, mutant_names: object) -> tuple[list[tuple[Any, str, int | None]], object]:
        found, files = collect(mutant_names=mutant_names)
        wanted[:] = [each for each in found if each[1] in names]
        return wanted, files

    def registered(result: object, submitted: object) -> None:
        nonlocal known
        register(result, submitted)  # saves the result, so stopping never loses it
        codes = {name: file.exit_code_by_key[name] for file, name, _ in wanted}  # also those without a test
        found = sum(code in surviving for name, code in codes.items() if name not in marked)
        with tally.open("a", encoding="utf-8") as output:
            output.write("." * (found - known))
        known = found
        if 0 < limit <= tally.stat().st_size and all(codes[name] is not None for name in marked):
            Path(order["stopped"]).touch()
            raise KeyboardInterrupt  # mutmut's own way to stop: it ends its workers and exits with 0

    def created(workers: int) -> object:
        runner = create(workers)
        runners.append(_Checked(runner, folder))
        return runner

    def place(name: str) -> tuple[bool, float, tuple[str, ...]]:
        tests = tuple(sorted(select([name.replace("__init__.", "")])))  # mutmut looks them up by this name
        # A sum depends on the order of its parts: use one for all mutants with these tests, to keep them together.
        return name not in marked, times.setdefault(tests, estimate(name)), tests

    # Not by giving mutmut the names: it would compare each with every mutant, and run the unmutated tests in the
    # random order of a set instead of the configured one, which tests that depend on each other need.
    mutmut.collect_source_file_mutation_data = collected
    mutmut._register_mutant_result = registered
    mutmut.get_mutant_runner = created
    # mutmut starts with the fastest mutants, and a marked one that comes last would hold up the stop
    mutmut.estimated_worst_case_time = place
    mutmut.print_stats = lambda *_, **_options: None  # nobody reads it, and it counts all mutants for each result
    process = os.getpid()
    mutmut._run((), 1)
    if os.getpid() != process:  # the fork of a mutant, whose interrupt mutmut took for its own
        os._exit(2)  # pytest's code for an interrupted run
    if not Path(order["stopped"]).exists():  # a stopped run fails anyway
        for runner in runners:
            runner.finish()


if __name__ == "__main__":
    run(importlib.import_module("mutmut.__main__"), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
