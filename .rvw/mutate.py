"""Apply one mutation at a time to impact.py, run the suite in stages, restore. Prints one line per mutation."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "packages" / "earnest"
SRC = PKG / "src" / "earnest" / "impact.py"
OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)

REPO_CFG = '(json.loads((copy / "stryker.config.json").read_text()) if (copy / "stryker.config.json").is_file() else {})'
OVERLAP = "return region.path == mutant.path and mutant.line <= region.last and mutant.end >= region.first"
KILLED = "mutant.code in _KILLED and region.path == mutant.path and region.first <= mutant.line <= region.last"
ERR = "elif mutant.code == _ERRORED and not any(_overlaps(mutant, region) for region in regions):"

MUTATIONS = {
    # owned configuration / config-file argument
    "A1 no config argument": [
        (
            'code = _run([*command, "run", str(config)], copy',
            'code = _run([*command, "run"], copy',
        )
    ],
    "A2 config inside copy": [
        (
            'config = copy.parent / "stryker.config.json"',
            'config = copy / "stryker.config.json"',
        )
    ],
    "A3 repo config wins merge": [
        (
            'json.dumps({**_STRYKER_CONFIG, "mutate": mutate})',
            f'json.dumps({{**_STRYKER_CONFIG, **{REPO_CFG}, "mutate": mutate}})',
        )
    ],
    "A3b owned wins merge": [
        (
            'json.dumps({**_STRYKER_CONFIG, "mutate": mutate})',
            f'json.dumps({{**{REPO_CFG}, **_STRYKER_CONFIG, "mutate": mutate}})',
        )
    ],
    "A4 drop incremental": [('    "incremental": False,\n', "")],
    "A5 drop checkers": [('    "checkers": [],\n', "")],
    "A6 drop appendPlugins": [('    "appendPlugins": [],\n', "")],
    "A7 drop testRunner": [('    "testRunner": "jest",\n', "")],
    # missing-file refusal
    "B1 no missing refusal": [
        (
            '    if missing:\n        msg = f"evidence: StrykerJS reported',
            '    if False:\n        msg = f"evidence: StrykerJS reported',
        )
    ],
    "B3 refuse only when no file": [
        (
            '    if missing:\n        msg = f"evidence: StrykerJS reported',
            '    if not found:\n        msg = f"evidence: StrykerJS reported',
        )
    ],
    # RuntimeError / Ignored refusal
    "C1 RuntimeError skipped": [('"RuntimeError": _ERRORED,', '"RuntimeError": 34,')],
    "C2 Ignored skipped": [('"Ignored": _IGNORED,', '"Ignored": 34,')],
    "C3 Ignored as RuntimeError": [('"Ignored": _IGNORED,', '"Ignored": _ERRORED,')],
    "C5 errored first-line only": [
        (
            ERR,
            "elif mutant.code == _ERRORED and not any(region.path == mutant.path and region.first <= mutant.line <= region.last for region in regions):",
        )
    ],
    "C6 errored always passed over": [(ERR, "elif mutant.code == _ERRORED:")],
    "C7 Pending skipped": [('"Pending": None,', '"Pending": 34,')],
    "C8 CompileError killed": [('"CompileError": 34,', '"CompileError": 1,')],
    "C10 NoCoverage skipped": [('"NoCoverage": 33,', '"NoCoverage": 34,')],
    "C11 RuntimeError killed": [('"RuntimeError": _ERRORED,', '"RuntimeError": 1,')],
    "C12 Ignored killed": [('"Ignored": _IGNORED,', '"Ignored": 1,')],
    # region filter
    "D1 no path filter": [
        (
            "found = [mutant for mutant in stryker_mutants(report) if mutant.path in files]",
            "found = stryker_mutants(report)",
        )
    ],
    "D2 overlap first line only": [
        (
            OVERLAP,
            "return region.path == mutant.path and mutant.line <= region.last and mutant.line >= region.first",
        )
    ],
    "D3 overlap last line exclusive": [
        (
            OVERLAP,
            "return region.path == mutant.path and mutant.line < region.last and mutant.end >= region.first",
        )
    ],
    "D4 overlap first line exclusive": [
        (
            OVERLAP,
            "return region.path == mutant.path and mutant.line <= region.last and mutant.end > region.first",
        )
    ],
    "D5 overlap ignores path": [
        (OVERLAP, "return mutant.line <= region.last and mutant.end >= region.first")
    ],
    "D6 kill counts by overlap": [
        (KILLED, "mutant.code in _KILLED and _overlaps(mutant, region)")
    ],
    "D7 kill ignores path": [
        (
            KILLED,
            "mutant.code in _KILLED and region.first <= mutant.line <= region.last",
        )
    ],
    "D8 kill counts on last line": [
        (
            KILLED,
            "mutant.code in _KILLED and region.path == mutant.path and region.first <= mutant.end <= region.last",
        )
    ],
    # stale-report protection
    "E1 no unlink": [
        (
            "    report.unlink(missing_ok=True)  # a committed report",
            "    pass  # a committed report",
        )
    ],
    "E2 accept exit 2 with report": [
        (
            "    if code != 0 and not report.is_file():",
            "    if code not in (0, 2) and not report.is_file():",
        )
    ],
}

STAGES = [
    ["tests/unit"],
    [
        "tests/integration/test_typescript_evidence.py",
        "tests/steps/test_typescript_evidence.py",
        "tests/steps/test_evidence_check.py",
    ],
]
if os.environ.get("FULL"):
    STAGES.append([])  # the whole suite


def run(paths: list[str], log: Path) -> tuple[int, list[str]]:
    with log.open("w") as handle:
        code = subprocess.run(
            ["uv", "run", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *paths],
            cwd=PKG,
            stdout=handle,
            stderr=subprocess.STDOUT,
        ).returncode
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", log.read_text(), re.MULTILINE)
    return code, failed


def main(names: list[str]) -> None:
    original = SRC.read_text(encoding="utf-8")
    try:
        for name in names or list(MUTATIONS):
            text = original
            for old, new in MUTATIONS[name]:
                assert text.count(old) == 1, (name, old, text.count(old))
                text = text.replace(old, new)
            SRC.write_text(text, encoding="utf-8")
            verdict = "MISSED"
            failed: list[str] = []
            started = time.time()
            for stage, paths in enumerate(STAGES):
                code, failed = run(paths, OUT / f"{name.split()[0]}-stage{stage}.txt")
                if code != 0:
                    verdict = f"CAUGHT@stage{stage} (exit {code})"
                    break
            line = {
                "mutation": name,
                "verdict": verdict,
                "failed": failed[:8],
                "seconds": round(time.time() - started),
            }
            print(json.dumps(line), flush=True)
            with (OUT / "summary.jsonl").open("a") as handle:
                handle.write(json.dumps(line) + "\n")
            SRC.write_text(original, encoding="utf-8")
    finally:
        SRC.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
