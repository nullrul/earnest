"""Offline test double for the Lean process protocol. This fixture cannot check a proof."""

import json
import re
import sys
import time
from pathlib import Path


MODE = "unconfigured"


def challenge(program: str) -> None:
    """Evaluate the three relations from the questions alone, without reading any saved answers."""
    triples: list[tuple[int, int, int]] = []
    for relation in ("weak", "overstrict", "accepts"):
        questions = re.findall(rf"decide \({relation} (\d+) (\d+) (\d+)\)", program)
        row = [(int(c), int(n), int(r)) for c, n, r in questions]
        assert row
        assert not triples or row == triples
        triples = row
    matrix = [
        [r <= c for c, _, r in triples],
        [r > 0 if c == n else r == max(c - n, 0) for c, n, r in triples],
        [r == max(c - n, 0) for c, n, r in triples],
    ]
    print(json.dumps(matrix))


def build(source: Path, output: Path) -> None:
    """Emit deterministic, non-Lean bytes for module freshness checks."""
    if MODE == "timeout":
        time.sleep(30)
    if MODE == "reject" and source.name == "Proof.lean":
        print("Proof.lean:1:1: error: type mismatch")
        sys.exit(1)
    if MODE != "no-module":
        output.write_bytes(b"test module\n" + source.read_bytes())


def witness(program: str) -> None:
    assert "#print axioms remaining_correct" in program
    if MODE == "unrelated":
        print("Witness.lean:1:1: error: type mismatch")
        sys.exit(1)
    if MODE == "admit":
        print("'remaining_correct' depends on axioms: [sorryAx]")
    elif MODE != "no-witness":
        print("'remaining_correct' does not depend on any axioms")


def run(driver: str, capacity: str, occupied: str) -> None:
    assert "import Counter" in Path(driver).read_text()
    assert Path("Counter.olean").is_file()
    c, n = int(capacity), int(occupied)
    if (c, n) == (5, 2):
        if MODE == "call-error":
            sys.exit(1)
        if MODE == "wrong-output":
            print(0)
            return
    print(max(c - n, 0))


def main(args: list[str]) -> None:
    if MODE not in {
        "ok",
        "wrong-version",
        "no-witness",
        "admit",
        "reject",
        "wrong-output",
        "call-error",
        "no-module",
        "unrelated",
        "timeout",
    }:
        sys.exit("Unknown offline checker mode")
    if args == ["--version"]:
        version = "4.19.1" if MODE == "wrong-version" else "4.19.0"
        print(f"Lean (version {version}, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)")
        return
    assert "-j1" in args
    assert "-DwarningAsError=true" in args
    if "--run" in args:
        run(*args[args.index("--run") + 1 :])
    elif "--stdin" in args:
        program = sys.stdin.read()
        if "#eval" in program:
            challenge(program)
        else:
            witness(program)
    else:
        (source,) = (Path(arg) for arg in args if arg.endswith(".lean"))
        if "-o" in args:
            build(source, Path(args[args.index("-o") + 1]))
        else:
            witness(source.read_text())


if __name__ == "__main__":
    main(sys.argv[1:])
