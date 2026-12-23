"""Run mutmut on chosen mutants, one requirement's tests at a time, and check that these tests pass without a mutant.

`evidence` starts a private copy of this file from outside the project, so the file imports nothing of Earnest.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

_NO_TESTS = 33  # mutmut's own code of a mutant that no test reaches


class _Checked:
    """Run the tests of the mutants also on the unchanged code: right before and right after those with the same tests.

    Else a test that needs another one, or that an earlier run disturbed, would fail for every mutant.
    """

    def __init__(self, mutmut: Any, runner: Any, folder: Path) -> None:  # noqa: ANN401 - mutmut's own, or a stand-in
        """Keep mutmut's module, its runner and the folder of the plugin."""
        self._mutmut, self._runner, self._folder = mutmut, runner, folder
        self._tests: tuple[str, ...] = ()
        self._tried = 0  # mutants since the first check of the current tests

    def attempt(self, name: str, tests: tuple[str, ...]) -> tuple[int, float, bool]:
        """Try a mutant. With other tests than before, first check the earlier ones again, and then these.

        Return the exit code, the seconds and whether the plugin saw a test fail in this very run.
        """
        if tests != self._tests:
            self.finish()
            self._tests, self._tried = tests, 0
            self._require_pass("before their first mutant")
        self._tried += 1
        failures = self._folder / "failures"
        before = failures.stat().st_size if failures.exists() else 0
        result = self._run(name)
        failed = False
        if failures.exists():
            with failures.open("rb") as rows:
                rows.seek(before)
                failed = f"{self._folder.name} {name}".encode() in rows.read().split(b"\n")
        return result.exit_code, result.duration, failed

    def finish(self) -> None:
        """Check the current tests after their last mutant, before anything else can clean up behind them.

        A test that fails every second time fails for a single mutant and passes the next check, so that takes two.
        """
        if self._tests:
            for _ in range(2 if self._tried == 1 else 1):
                self._require_pass("after their last mutant")
            self._tests = ()

    def seconds(self, tests: Sequence[str]) -> float:
        """Return how long these tests took without a mutant. Sorted tests give the same sum each time."""
        durations: Mapping[str, float] = self._mutmut.state().duration_by_test
        return sum(durations[test] for test in tests)

    def _run(self, name: str) -> Any:  # noqa: ANN401 - mutmut's result
        """Run the current tests with mutmut's own limits, and wait: no two runs of one worker overlap."""
        seconds, limits = self.seconds(self._tests), self._mutmut.config()
        cpu = ceil((seconds + limits.timeout_constant) * limits.timeout_multiplier * 2)
        # mutmut sorts by time, and leaves equally fast tests in the order that it gets
        self._runner.submit(name, list(self._tests), cpu, seconds)
        return self._runner.wait_for_result()

    def _require_pass(self, when: str) -> None:
        """Run the tests exactly as for a mutant: forked from the same process, in the same order.

        The plugin says whether all of them passed. The exit code also covers what pytest does after them, which
        detects nothing.
        """
        passes = self._folder / "unchanged"
        before = passes.stat().st_size if passes.exists() else 0
        code = self._run("").exit_code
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


class _Campaign:
    """Try each mutant with the tests of one requirement after the other, until one of them catches it.

    So a requirement's tests never run beside those of another one, and each catch is that requirement's own.
    """

    def __init__(self, mutmut: Any, runner: Any, order: Mapping[str, Any], wanted: Sequence[tuple[Any, str]]) -> None:  # noqa: ANN401
        """Take over the order and the mutants, each with the object that holds the results of its file."""
        self._mutmut, self._order = mutmut, order
        self._folder, self._shared = Path(order["folder"]), Path(order["shared"])
        self._checked = _Checked(mutmut, runner, self._folder)
        self._wanted = wanted
        self._owners: dict[str, list[str]] = {}  # the requirements of each test
        self._done: set[tuple[str, str]] = set()  # the mutants that a requirement's tests have tried

    def run(self) -> None:
        """Try all mutants, then look for what each requirement's own tests catch, and check the last tests again."""
        families: dict[tuple[str, ...], list[tuple[Any, str]]] = {}
        for file, name in self._wanted:
            families.setdefault(self._reaching(name), []).append((file, name))
        for tests in sorted(families, key=lambda each: (self._checked.seconds(each), each)):
            self._family(self._groups(tests), families[tests])
        for req in self._order["tests"]:
            self._own(req)
        self._checked.finish()

    def _family(self, groups: Sequence[tuple[tuple[str, ...], list[str]]], waiting: Sequence[tuple[Any, str]]) -> None:
        """Try the mutants that the same tests reach. The fastest requirement goes first, on all of them."""
        if not groups:
            for file, name in waiting:
                self._save(file, name, _NO_TESTS, 0.0)
        for at, (tests, reqs) in enumerate(groups, 1):
            left = []
            for file, name in waiting:
                if self._needless(name):
                    self._note(self._folder / "stopped", [name])
                    continue
                code, seconds = self._try(name, tests, reqs)
                if code in self._order["surviving"] and at < len(groups):
                    left.append((file, name))
                else:
                    self._save(file, name, code, seconds)
            waiting = left

    def _own(self, req: str) -> None:
        """Try caught mutants of a requirement's own lines with its own tests, until they catch one.

        A survivor has failed the requirement already, so this then says nothing new.
        """
        places = []
        for file, name in self._wanted:
            caught = file.exit_code_by_key[name] in self._order["killed"]
            if caught and req in self._order["lines"][name] and (name, req) not in self._done:
                groups = self._groups(self._reaching(name))
                tests, reqs = next(((tests, reqs) for tests, reqs in groups if req in reqs), ((), [req]))
                places.append((self._checked.seconds(tests), tests, name, reqs))
        for _, tests, name, reqs in sorted(places):
            if self._count("caught")[req] or self._count("survivors")[req]:
                return
            if tests:
                self._try(name, tests, reqs)
            else:
                self._log(name, reqs, _NO_TESTS)

    def _try(self, name: str, tests: tuple[str, ...], reqs: Sequence[str]) -> tuple[int, float]:
        """Run the tests of these requirements on a mutant. Exit 1 without a failed test proves nothing."""
        code, seconds, failed = self._checked.attempt(name, tests)
        if code in self._order["killed"]:
            code = code if failed else self._order["unproven"]
        self._done.update((name, req) for req in reqs)
        self._log(name, reqs, code)
        if code in self._order["killed"]:
            self._note(self._shared / "caught", [req for req in reqs if req in self._order["lines"][name]])
        return code, seconds

    def _save(self, file: Any, name: str, code: int, seconds: float) -> None:  # noqa: ANN401 - mutmut's own
        """Give mutmut the final result of a mutant, which it writes at once, and count a survivor for all workers."""
        result = SimpleNamespace(mutant_name=name, exit_code=code, duration=seconds)
        self._mutmut._register_mutant_result(result, {name: file})
        if code in self._order["surviving"]:
            self._note(self._shared / "survivors", self._order["counts"][name])

    def _needless(self, name: str) -> bool:
        """Return whether enough survivors have failed each requirement whose lines hold this mutant.

        A marked mutant is always tried, since the judge needs its result.
        """
        lines, limit = self._order["lines"][name], self._order["limit"]
        if not limit or lines != self._order["counts"][name]:
            return False
        survivors = self._count("survivors")
        return all(survivors[req] >= limit for req in lines)

    def _reaching(self, name: str) -> tuple[str, ...]:
        # mutmut looks them up by this name
        return tuple(sorted(self._mutmut.tests_for_mutant_names([name.replace("__init__.", "")])))

    def _groups(self, tests: Sequence[str]) -> list[tuple[tuple[str, ...], list[str]]]:
        """Split tests by requirement, the fastest first. Requirements with the same tests share one group."""
        own: dict[str, list[str]] = {}
        for test in tests:
            for req in self._requirements(test):
                own.setdefault(req, []).append(test)
        groups: dict[tuple[str, ...], list[str]] = {}
        for req, each in own.items():
            groups.setdefault(tuple(each), []).append(req)
        return sorted(groups.items(), key=lambda group: (self._checked.seconds(group[0]), group[0]))

    def _requirements(self, test: str) -> list[str]:
        """Name the requirements that a test is linked to: by its function, or as an exact example of a scenario."""
        if test not in self._owners:
            path, separator, case = test.partition("::")
            function = path + separator + (case.partition("[")[0] if case.endswith("]") else case)
            self._owners[test] = [
                req
                for req, linked in self._order["tests"].items()
                if test in linked["exact"] or function in linked["functions"]
            ]
        return self._owners[test]

    def _log(self, name: str, reqs: Sequence[str], code: int) -> None:
        self._note(self._folder / "tries", [json.dumps([name, reqs, code])])

    def _note(self, file: Path, rows: Sequence[str]) -> None:
        """Append rows with a single write, so that those of parallel workers never mix."""
        with file.open("ab", buffering=0) as output:
            output.write("".join(f"{row}\n" for row in rows).encode())

    def _count(self, name: str) -> Counter[str]:
        """Count the rows of each requirement in a file that all workers share."""
        file = self._shared / name
        return Counter(file.read_text(encoding="utf-8").splitlines() if file.exists() else ())


def run(mutmut: Any, order: Mapping[str, Any]) -> None:  # noqa: ANN401 - mutmut's own module, or a test's stand-in
    """Try each mutant that order names, or leave out those that can only fail requirements that failed already.

    A requirement has failed once `limit` survivors without a mark lie in its lines. All parallel runs count them in one
    `shared` folder. `stopped` names each mutant left out, as the one proof that its missing result is the run's doing.
    Without a `limit` every mutant is tried. `tries` holds each attempt with its requirements and exit code.

    A mutant runs with the tests of one requirement at a time, the fastest first, and the mutants with the same tests run
    one after another. Just before the first and just after the last of them, these tests must also pass on the unchanged
    code, twice after a single mutant: in between, no other test can clean up what makes them fail. Otherwise the run
    ends with an error, since none of their failures proves a detection.

    This replaces private functions of mutmut 3.8. One that is missing raises an error before mutmut runs.
    """
    collect, create = mutmut.collect_source_file_mutation_data, mutmut.get_mutant_runner
    _ = mutmut.print_stats, mutmut._register_mutant_result, mutmut.tests_for_mutant_names, mutmut.state, mutmut.config
    wanted: list[tuple[Any, str]] = []

    def collected(*, mutant_names: object) -> tuple[list[object], object]:
        found, files = collect(mutant_names=mutant_names)
        wanted[:] = [(file, name) for file, name, _ in found if name in order["lines"]]
        return [], files  # mutmut has nothing left to try

    def created(workers: int) -> object:
        runner = create(workers)
        complete = runner.signal_work_complete  # mutmut calls it after its last mutant, before it ends the runner

        def work() -> None:
            _Campaign(mutmut, runner, order, wanted).run()
            complete()

        runner.signal_work_complete = work
        return runner

    # Not by giving mutmut the names: it would compare each with every mutant, and run the unmutated tests in the
    # random order of a set instead of the configured one, which tests that depend on each other need.
    mutmut.collect_source_file_mutation_data = collected
    mutmut.get_mutant_runner = created
    mutmut.print_stats = lambda *_, **_options: None  # nobody reads it
    process = os.getpid()
    mutmut._run((), 1)
    if os.getpid() != process:  # the fork of a mutant, whose interrupt mutmut took for its own
        os._exit(2)  # pytest's code for an interrupted run


if __name__ == "__main__":
    run(importlib.import_module("mutmut.__main__"), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
