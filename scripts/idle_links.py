# ruff: noqa: INP001 - a script, not a package
"""List the linked pytest tests that run no implementation code, which `earnest check` reports as untraced.

    uv run --project packages/earnest python scripts/idle_links.py packages/earnest/.coverage

It reads what a run of the whole suite with `--cov --cov-context=test` left in the data file, so it costs one collection
of the linked test files. CI runs it after the suite. It runs no judge and is no evidence for `earnest check`.
It looks at the pytest tests tagged for main alone, not at BDD cases or open changes. It also lists a linked test that
was skipped or that pytest does not collect, which the check refuses too. `make test` leaves it out, since a test that
only Linux runs is skipped elsewhere.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from coverage import CoverageData
from coverage.exceptions import CoverageException

from earnest import cli, evidence, reporter, specs


def idle(root: Path, data: Path) -> list[str]:
    """Return each case of a linked pytest test under which data holds no line of a measured file.

    A linked test of which pytest collects no case is returned too.

    The data must come from a run that measured implementation files alone, as `[tool.coverage.run] source` does here.
    """
    folder = evidence.test_folder(root)
    required = evidence.required_cases(root, cli._read(root)[0])
    linked = {evidence.within(folder, case.node) for case in required if case.node and ".py::" in case.node}
    if not linked:
        return []

    measured = CoverageData(str(data))
    measured.read()
    ran = {
        name.rpartition("|")[0]
        for file in measured.measured_files()
        for names in measured.contexts_by_lineno(file).values()
        for name in names
    } - {""}  # a line that ran on import, under no test
    if not ran:
        message = f"{data} holds no test contexts: run the whole suite with --cov --cov-context=test first"
        raise evidence.EvidenceError(message)

    files = sorted({node.partition("::")[0] for node in linked})
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *files]
    collected = subprocess.run(  # noqa: S603
        command,
        cwd=root / folder,
        env=evidence._environment(),  # PYTEST_ADDOPTS could change what the collection prints
        capture_output=True,
        text=True,
        check=False,
    )
    if collected.returncode != 0:
        message = f"pytest could not collect the linked tests:\n{collected.stdout}{collected.stderr}"
        raise evidence.EvidenceError(message)
    cases = [line for line in collected.stdout.splitlines() if ".py::" in line]
    idle_cases = [node for node in cases if evidence.test_name(node) in linked and node not in ran]
    return idle_cases + sorted(linked - {evidence.test_name(node) for node in cases})


def main() -> int:
    """Print each linked test that ran no implementation code."""
    parser = argparse.ArgumentParser(description="List the linked tests that run no implementation code.")
    parser.add_argument("data", type=Path, help="the coverage data file of a whole run with --cov-context=test")
    data = parser.parse_args().data
    try:
        found = idle(Path.cwd(), data.resolve())
    except (CoverageException, evidence.EvidenceError, reporter.RecordError, specs.SpecsError, OSError) as error:
        print(f"idle links: {error}", file=sys.stderr)
        return 2
    for node in found:
        print(f"{node}: this linked test ran no implementation code, or did not run")
    if found:
        print(
            "idle links: `earnest check` leaves such a requirement untraced. Make the test exercise the"
            " implementation, or take it out of the tag.",
            file=sys.stderr,
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
