"""A project whose weak tests let more mutants survive than a run waits for."""

import json
import re

from tests.own_package_support import FOLDER, small_package
from tests.sarif import read, results, run_earnest, write
from tests.spec_text import SPEC


REQ = "shop-req-1"
CODE = f"{FOLDER}/src/pkg/value.py"
LINES = 15
SOURCE = "def value():\n    x = 1\n" + "".join(f"    x = x + {n}\n" for n in range(1, LINES + 1)) + "    return x\n"
TOTAL = 1 + sum(range(1, LINES + 1))
WEAK = f"assert value() < {TOTAL * 10}"
LAST = LINES + 2  # the last line with a mutant
MARK = re.compile(r"_mutmut_\d+ turns [^;]*?(\*\*Equivalent\*\*: shop-req-1 at ([0-9a-f]{32}), )<reason>")


def weak_project(root, body=WEAK, settings=""):
    """Give both linked cases only body, and `earnest.toml` the settings below the folder's own."""
    small_package(root)
    write(root, CODE, SOURCE)
    for name in ("tests/test_unit.py", "tests/steps/test_work.py"):
        path = f"{FOLDER}/{name}"
        write(root, path, read(root, path).replace("assert value() == 1", body))
    write(root, "earnest.toml", read(root, "earnest.toml") + settings)
    return root


def failures(run):
    """Return the line and the message of each `evidence-failed` error."""
    found = [each for each in results(run) if each["ruleId"] == "earnest/evidence-failed"]
    return [
        (each["locations"][0]["physicalLocation"]["region"]["startLine"], each["message"]["text"]) for each in found
    ]


def untried(run):
    """Return the numbers of measured mutants that the report says were not tried."""
    return [
        int(found[1]) for _, text in failures(run) if (found := re.search(r"(\d+) measured mutants not tried", text))
    ]


def survivors(run):
    """Return the name of each survivor that the report shows."""
    return sorted(name for _, text in failures(run) for name in re.findall(r"(x_value__mutmut_\d+) turns", text))


def mark_last(root):
    """Mark one survivor of the last line, which a run would try late, and let the judge confirm it."""
    text = next(text for line, text in failures(run_earnest(root, "check", "--all-mutants")) if line == LAST)
    mark, fingerprint = MARK.search(text).groups()
    spec = read(root, SPEC)
    write(
        root,
        SPEC,
        spec.replace("\n\n#### Scenario", f"\n\n{mark}the caller only needs a small number\n\n#### Scenario", 1),
    )
    answers = json.loads(read(root, "stub.json"))
    answers[REQ]["equivalent"] = {fingerprint: {"result": "equivalent", "reasoning": "Both stay small."}}
    write(root, "stub.json", json.dumps(answers))
