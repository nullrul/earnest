# ruff: noqa: INP001 - a script, not a package
import argparse
import sys
from pathlib import Path

from earnest import cli, coverage, evidence, reporter, specs, structural


def uncaught(root: Path, path: str) -> tuple[int, list[evidence.Mutant]]:
    index, _, _, _ = cli._read(root)
    measured = coverage.discover(root, index)
    if measured.failing:
        raise evidence.EvidenceError(f"these tests fail without a mutant: {', '.join(measured.failing)}")
    index = measured.index
    source = evidence._KeyInputs(root, index, evidence._tool())
    measured_regions = evidence.measured_code(index, structural.traced(index), {Path(path).suffix})
    selected = {
        req: (item, here)
        for req, (item, code) in measured_regions.items()
        if (here := [region for region in code if region.path == path])
    }
    if not selected:
        raise evidence.EvidenceError(f"no linked test runs {path}")
    inputs = {req: source.key(item) for req, (item, _) in selected.items()}
    found = evidence._python_campaign(source, selected, inputs, every=True).mutants
    left = {mutant.key: mutant for mutant in evidence._conclusive_survivors(found)}
    return len({mutant.key for mutant in found}), list(left.values())


def main() -> int:
    parser = argparse.ArgumentParser(description="List the mutants of one Python file that no linked test catches.")
    parser.add_argument("file", help="the file, as a path from the project root, where this must run")
    path = Path(parser.parse_args().file).as_posix()
    try:
        total, left = uncaught(Path.cwd(), path)
    except (evidence.EvidenceError, reporter.RecordError, specs.SpecsError, OSError) as error:
        print(f"uncaught: {error}", file=sys.stderr)
        return 2
    for mutant in left:
        before, after = mutant.edit
        print(f"{path}:{mutant.line}: {evidence._short(mutant)} turns `{before}` into `{after}`")
    print(f"{len(left)} of {total} measured mutants in {path} are uncaught. This is no evidence.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
