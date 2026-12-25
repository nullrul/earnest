from __future__ import annotations

import importlib
import json
import os
import sys
from collections import Counter
from math import ceil, inf
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

_NO_TESTS = 33  # mutmut's exit code for a mutant that no test reaches
_SEARCH_SECONDS_BELOW_RUN_TIMEOUT = 600


def _size(file: Path) -> int:
    return file.stat().st_size if file.exists() else 0


class _BaselineCheckedRunner:
    def __init__(self, mutmut: Any, runner: Any, folder: Path) -> None:  # noqa: ANN401 - mutmut's own
        self._mutmut, self._runner, self._folder = mutmut, runner, folder
        self._tests: tuple[str, ...] = ()
        self._mutants_since_baseline = 0

    def switch_to(self, tests: tuple[str, ...]) -> str:
        if tests == self._tests:
            return ""
        self.close_batch()
        fault = self._baseline_fault(tests, "before their first mutant")
        if not fault:
            self._tests, self._mutants_since_baseline = tests, 0
        return fault

    def attempt(self, name: str, tests: tuple[str, ...]) -> tuple[int, bool]:
        if fault := self.switch_to(tests):
            sys.exit(fault)
        self._mutants_since_baseline += 1
        result, rows = self._run_and_read_new_rows(name, tests, "failures")
        saw_a_test_fail = f"{self._folder.name} {name}" in rows
        return result.exit_code, saw_a_test_fail

    def search_without_baseline(self, name: str, tests: tuple[str, ...]) -> tuple[int, str]:
        self.close_batch()
        result, rows = self._run_and_read_new_rows(name, tests, "failed_tests", _SEARCH_SECONDS_BELOW_RUN_TIMEOUT)
        progress_marker = self._folder / "finished"
        progress_marker.touch()
        failed = next((test for mutant, test in map(json.loads, filter(None, rows)) if mutant == name), "")
        return result.exit_code, failed

    def attempt_with_one_test(self, names: Sequence[str], test: str) -> dict[str, tuple[int, bool]]:
        if self.switch_to((test,)):
            return {}
        found = {name: self.attempt(name, (test,)) for name in names}
        return {} if self._close_batch_fault() else found

    def close_batch(self) -> None:
        if fault := self._close_batch_fault():
            sys.exit(fault)

    def _close_batch_fault(self) -> str:
        tests, self._tests = self._tests, ()
        checks_to_expose_an_alternating_test = 2 if self._mutants_since_baseline == 1 else 1
        for _ in range(checks_to_expose_an_alternating_test if tests else 0):
            if fault := self._baseline_fault(tests, "after their last mutant"):
                return fault
        return ""

    def baseline_seconds(self, tests: Sequence[str]) -> float:
        durations: Mapping[str, float] = self._mutmut.state().duration_by_test
        return sum(durations[test] for test in tests)

    def _run_and_read_new_rows(
        self, name: str, tests: tuple[str, ...], log_name: str, max_wall_seconds: float = inf
    ) -> tuple[Any, list[str]]:
        file = self._folder / log_name
        size_before = _size(file)
        limits = self._mutmut.config()
        # mutmut allows (estimate + timeout_constant) * timeout_multiplier seconds of wall time
        estimate = min(
            self.baseline_seconds(tests), max_wall_seconds / limits.timeout_multiplier - limits.timeout_constant
        )
        cpu_limit = ceil((estimate + limits.timeout_constant) * limits.timeout_multiplier * 2)
        # mutmut sorts by time, and leaves equally fast tests in the order that it gets
        self._runner.submit(name, list(tests), cpu_limit, estimate)
        result = self._runner.wait_for_result()
        if not file.exists():
            return result, []
        with file.open("rb") as rows:
            rows.seek(size_before)
            return result, rows.read().decode(errors="replace").split("\n")

    def _baseline_fault(self, tests: tuple[str, ...], when: str) -> str:
        passed_log = self._folder / "unchanged"
        size_before = _size(passed_log)
        result, rows = self._run_and_read_new_rows("", tests, "failures")
        if _size(passed_log) > size_before:
            return ""
        failed = next(
            (test for test in (row.partition(" ")[2] for row in rows) if "::" in test), "a run of the linked tests"
        )
        return (
            f"{failed} does not pass on the unchanged code (exit {result.exit_code}) {when}, with the tests and the"
            " order of a mutation run, so a failure there detects nothing. mutmut runs only the tests that reach the"
            " changed function, the fastest first. Let each test pass alone, in any order and after a failed run"
        )


class _Campaign:
    def __init__(self, mutmut: Any, runner: Any, order: Mapping[str, Any], wanted: Sequence[tuple[Any, str]]) -> None:  # noqa: ANN401
        self._mutmut, self._order = mutmut, order
        self._folder, self._shared = Path(order["folder"]), Path(order["shared"])
        self._checked = _BaselineCheckedRunner(mutmut, runner, self._folder)
        self._wanted = wanted
        self._linked_by_test: dict[str, list[str]] = {}
        self._done: set[tuple[str, str]] = set()

    def run(self) -> None:
        mutants_by_tests: dict[tuple[str, ...], list[tuple[Any, str]]] = {}
        for file, name in self._wanted:
            mutants_by_tests.setdefault(self._reaching(name), []).append((file, name))
        for tests in sorted(mutants_by_tests, key=lambda each: (self._checked.baseline_seconds(each), each)):
            self._try_mutants_with_same_tests(self._groups(tests), mutants_by_tests[tests])
        for req in self._order["tests"]:
            self._find_own_catch(req)
        self._checked.close_batch()

    def _try_mutants_with_same_tests(
        self, groups: Sequence[tuple[tuple[str, ...], list[str]]], waiting: Sequence[tuple[Any, str]]
    ) -> None:
        if not groups:
            for file, name in waiting:
                self._save(file, name, _NO_TESTS)
        everything = tuple(sorted({test for each, _ in groups for test in each}))
        searched_without_result = len(everything) > 1
        if searched_without_result:
            waiting = self._search_then_confirm(everything, groups, waiting)
        for at, (tests, reqs) in enumerate(groups, 1):
            left = []
            for file, name in waiting:
                if not searched_without_result and self._leaves_out(name):
                    continue
                code = self._attempt(name, tests, reqs)
                if code in self._order["surviving"] and at < len(groups):
                    left.append((file, name))
                else:
                    self._save(file, name, code)
            waiting = left

    def _search_then_confirm(
        self,
        tests: tuple[str, ...],
        groups: Sequence[tuple[tuple[str, ...], list[str]]],
        waiting: Sequence[tuple[Any, str]],
    ) -> list[tuple[Any, str]]:
        reqs = [req for _, each in groups for req in each]
        files_by_name_by_failed_test: dict[str, dict[str, Any]] = {}
        for file, name in waiting:
            if self._leaves_out(name):
                continue
            code, failed_test = self._search_for_failed_test(name, tests, reqs)
            if code in self._order["surviving"]:
                self._save(file, name, code)
            else:
                files_by_name_by_failed_test.setdefault(failed_test, {})[name] = file
        left = []
        for failed_test, files_by_name in files_by_name_by_failed_test.items():
            caught = self._confirm_alone(list(files_by_name), failed_test)
            for name, code in caught.items():
                self._save(files_by_name[name], name, code)
            left += [(file, name) for name, file in files_by_name.items() if name not in caught]
        return left

    def _search_for_failed_test(self, name: str, tests: tuple[str, ...], reqs: Sequence[str]) -> tuple[int, str]:
        code, failed_test = self._checked.search_without_baseline(name, tests)
        if code in self._order["surviving"]:
            self._record(name, reqs, code)
        return code, failed_test if code in self._order["killed"] and failed_test in tests else ""

    def _confirm_alone(self, names: Sequence[str], test: str) -> dict[str, int]:
        caught = {}
        for name, (code, failed) in (self._checked.attempt_with_one_test(names, test) if test else {}).items():
            if failed and code in self._order["killed"]:
                self._record(name, self._linked_requirements(test), code)
                caught[name] = code
        return caught

    def _find_own_catch(self, req: str) -> None:
        candidates = []
        for file, name in self._wanted:
            caught = file.exit_code_by_key[name] in self._order["killed"]
            if caught and req in self._order["lines"][name] and (name, req) not in self._done:
                groups = self._groups(self._reaching(name))
                tests, reqs = next(((tests, reqs) for tests, reqs in groups if req in reqs), ((), [req]))
                candidates.append((self._checked.baseline_seconds(tests), tests, name, reqs))
        for _, tests, name, reqs in sorted(candidates):
            if self._count("caught")[req] or self._count("survivors")[req]:
                return
            if not tests:
                self._log(name, reqs, _NO_TESTS)
                continue
            if len(tests) > 1:
                code, failed_test = self._search_for_failed_test(name, tests, reqs)
                if code in self._order["surviving"] or self._confirm_alone([name], failed_test):
                    continue
            self._attempt(name, tests, reqs)

    def _attempt(self, name: str, tests: tuple[str, ...], reqs: Sequence[str]) -> int:
        code, saw_a_test_fail = self._checked.attempt(name, tests)
        if code in self._order["killed"] and not saw_a_test_fail:
            code = self._order["unproven"]
        self._record(name, reqs, code)
        return code

    def _record(self, name: str, reqs: Sequence[str], code: int) -> None:
        self._done.update((name, req) for req in reqs)
        self._log(name, reqs, code)
        if code in self._order["killed"]:
            self._note(self._shared / "caught", [req for req in reqs if req in self._order["lines"][name]])

    def _save(self, file: Any, name: str, code: int) -> None:  # noqa: ANN401 - mutmut's own
        result = SimpleNamespace(mutant_name=name, exit_code=code, duration=0)  # mutmut requires a duration
        self._mutmut._register_mutant_result(result, {name: file})
        if code in self._order["surviving"]:
            self._note(self._shared / "survivors", self._order["counts"][name])

    def _leaves_out(self, name: str) -> bool:
        holding, limit = self._order["lines"][name], self._order["limit"]
        has_a_mark = holding != self._order["counts"][name]
        if not limit or has_a_mark:
            return False
        survivors = self._count("survivors")
        if any(survivors[req] < limit for req in holding):
            return False
        self._note(self._folder / "stopped", [name])
        return True

    def _reaching(self, name: str) -> tuple[str, ...]:
        return tuple(sorted(self._mutmut.tests_for_mutant_names([name])))

    def _groups(self, tests: Sequence[str]) -> list[tuple[tuple[str, ...], list[str]]]:
        own: dict[str, list[str]] = {}
        for test in tests:
            for req in self._linked_requirements(test):
                own.setdefault(req, []).append(test)
        groups: dict[tuple[str, ...], list[str]] = {}
        for req, each in own.items():
            groups.setdefault(tuple(each), []).append(req)
        return sorted(groups.items(), key=lambda group: (self._checked.baseline_seconds(group[0]), group[0]))

    def _linked_requirements(self, test: str) -> list[str]:
        if test not in self._linked_by_test:
            path, separator, case = test.partition("::")
            function = path + separator + (case.partition("[")[0] if case.endswith("]") else case)
            self._linked_by_test[test] = [
                req
                for req, linked in self._order["tests"].items()
                if test in linked["exact"] or function in linked["functions"]
            ]
        return self._linked_by_test[test]

    def _log(self, name: str, reqs: Sequence[str], code: int) -> None:
        self._note(self._folder / "tries", [json.dumps([name, reqs, code])])

    def _note(self, file: Path, rows: Sequence[str]) -> None:
        """Append the rows with one unbuffered write, so that those of parallel workers never mix."""
        with file.open("ab", buffering=0) as output:
            output.write("".join(f"{row}\n" for row in rows).encode())

    def _count(self, name: str) -> Counter[str]:
        file = self._shared / name
        return Counter(file.read_text(encoding="utf-8").splitlines() if file.exists() else ())


def run(mutmut: Any, order: Mapping[str, Any]) -> None:  # noqa: ANN401 - mutmut's own module
    """Try each mutant that order names, or leave out those that can only fail requirements that failed already.

    This replaces private functions of mutmut 3.8.
    """
    collect, create = mutmut.collect_source_file_mutation_data, mutmut.get_mutant_runner
    _fail_now_if_missing = (
        mutmut.print_stats,
        mutmut._register_mutant_result,
        mutmut.tests_for_mutant_names,
        mutmut.state,
        mutmut.config,
    )
    wanted: list[tuple[Any, str]] = []

    def take_over_mutants(*, mutant_names: object) -> tuple[list[object], object]:
        found, files = collect(mutant_names=mutant_names)
        wanted[:] = [(file, name) for file, name, _ in found if name in order["lines"]]
        return [], files

    def created(workers: int) -> object:
        runner = create(workers)
        complete = runner.signal_work_complete  # mutmut calls it after its last mutant, before it ends the runner

        def work() -> None:
            _Campaign(mutmut, runner, order, wanted).run()
            complete()

        runner.signal_work_complete = work
        return runner

    # Given mutant names, mutmut compares each with every mutant and runs the unmutated tests in a set's random order
    mutmut.collect_source_file_mutation_data = take_over_mutants
    mutmut.get_mutant_runner = created
    mutmut.print_stats = lambda *_, **_options: None
    parent = os.getpid()
    mutmut._run((), 1)
    if os.getpid() != parent:  # mutmut took the interrupt of a mutant's fork for its own
        os._exit(2)  # pytest's code for an interrupted run


if __name__ == "__main__":
    run(importlib.import_module("mutmut.__main__"), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
