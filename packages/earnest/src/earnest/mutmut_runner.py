"""Run mutmut on named mutants, and stop it once enough of them survive.

`evidence` starts a private copy of this file from outside the project, so the file imports nothing of Earnest.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping


def run(mutmut: Any, order: Mapping[str, Any]) -> None:  # noqa: ANN401 - mutmut's own module, or a test's stand-in
    """Try each mutant that order names, or stop as soon as `limit` survivors without a mark are known.

    All parallel runs of one requirement add their survivors to one `tally`. A run stops only after its own marked
    mutants, and leaves `stopped` as the one proof that the missing results are its doing. Without a `limit`, or
    without the private function of mutmut that this needs, every mutant is tried.
    """
    names, marked, surviving = order["names"], set(order["marked"]), set(order["surviving"])
    tally = Path(order["tally"])
    register: Any = getattr(mutmut, "_register_mutant_result", None)
    known = 0

    def marks_tried() -> bool:
        # From mutmut's files: it never registers a mutant without a test, whose file may have no other mutant here.
        codes: dict[str, int | None] = {}
        for path in order["marked_files"]:
            codes.update(json.loads(Path("mutants", f"{path}.meta").read_text(encoding="utf-8"))["exit_code_by_key"])
        return all(codes.get(name) is not None for name in marked)

    def registered(result: object, submitted: Mapping[str, Any]) -> None:
        nonlocal known
        register(result, submitted)  # saves the result, so stopping never loses it
        codes: dict[str, int | None] = {}
        for file in {id(each): each for each in submitted.values()}.values():
            codes.update(file.exit_code_by_key)  # also the mutants without a test, which mutmut never registers
        found = sum(codes.get(name) in surviving for name in names if name not in marked)
        with tally.open("a", encoding="utf-8") as output:
            output.write("." * (found - known))
        known = found
        if tally.stat().st_size >= order["limit"] and marks_tried():
            Path(order["stopped"]).touch()
            raise KeyboardInterrupt  # mutmut's own way to stop: it ends its workers and exits with 0

    if order["limit"] and register is not None:
        mutmut._register_mutant_result = registered
        if marked and (estimate := getattr(mutmut, "estimated_worst_case_time", None)):
            # mutmut starts with the fastest mutants, and a marked one that comes last would hold up the stop
            mutmut.estimated_worst_case_time = lambda name: -1.0 if name in marked else estimate(name)
    # Given names, mutmut would run the unmutated tests in the random order of a set. Without any it runs the whole
    # selection in the configured order, which tests that depend on each other need.
    mutmut.tests_for_mutant_names = lambda _names: set()
    mutmut._run(names, 1)


if __name__ == "__main__":
    run(importlib.import_module("mutmut.__main__"), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
