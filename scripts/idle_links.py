# ruff: noqa: INP001 - a script, not a package
import argparse
import subprocess
import sys
from pathlib import Path

from coverage import CoverageData
from coverage.exceptions import CoverageException

from earnest import cli, evidence, reporter, specs


def idle(root: Path, implementation_coverage: Path) -> list[str]:
    folder = evidence.test_folder(root)
    required = evidence.required_cases(root, cli._read(root)[0])
    linked = {evidence.within(folder, case.node) for case in required if case.node and ".py::" in case.node}
    if not linked:
        return []

    measured = CoverageData(str(implementation_coverage))
    measured.read()
    ran = {
        name.rpartition("|")[0]
        for file in measured.measured_files()
        for names in measured.contexts_by_lineno(file).values()
        for name in names
    } - {""}  # a line that ran on import, under no test
    if not ran:
        raise evidence.EvidenceError(f"{implementation_coverage} holds no test contexts: run the whole suite with --cov --cov-context=test first")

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
        raise evidence.EvidenceError(f"pytest could not collect the linked tests:\n{collected.stdout}{collected.stderr}")
    cases = [line for line in collected.stdout.splitlines() if ".py::" in line]
    idle_cases = [node for node in cases if evidence.test_name(node) in linked and node not in ran]
    return idle_cases + sorted(linked - {evidence.test_name(node) for node in cases})


def main() -> int:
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
