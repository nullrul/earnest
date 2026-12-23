"""Run mutmut on chosen mutants, and stop it once enough of them survive.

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
    mutants, and leaves `stopped` as the one proof that the missing results are its doing. Without a `limit` every
    mutant is tried.

    This replaces private functions of mutmut 3.8. One that is missing raises an error before mutmut runs.
    """
    names, marked, surviving = set(order["names"]), set(order["marked"]), set(order["surviving"])
    tally, limit = Path(order["tally"]), order["limit"]
    collect, register = mutmut.collect_source_file_mutation_data, mutmut._register_mutant_result
    estimate, _ = mutmut.estimated_worst_case_time, mutmut.print_stats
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

    # Not by giving mutmut the names: it would compare each with every mutant, and run the unmutated tests in the
    # random order of a set instead of the configured one, which tests that depend on each other need.
    mutmut.collect_source_file_mutation_data = collected
    mutmut._register_mutant_result = registered
    # mutmut starts with the fastest mutants, and a marked one that comes last would hold up the stop
    mutmut.estimated_worst_case_time = lambda name: -1.0 if name in marked else estimate(name)
    mutmut.print_stats = lambda *_, **_options: None  # nobody reads it, and it counts all mutants for each result
    mutmut._run((), 1)


if __name__ == "__main__":
    run(importlib.import_module("mutmut.__main__"), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
