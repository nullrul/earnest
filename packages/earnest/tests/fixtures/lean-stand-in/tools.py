"""Answer like `lean`, `leanexport` and `lake comparator` of Lean 4.37.0, and like `bwrap`. This checks no proof.

Each program is this file under its own name. The reports copy those that the real comparator gave in the trial of
2026-12-25. A file `mode` beside the programs asks for a fault, and `calls` lists what was started.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


ME, ARGS = Path(sys.argv[0]), sys.argv[1:]
MODE = ME.with_name("mode").read_text() if ME.with_name("mode").exists() else ""
STEPS = ("resolve_dependencies", "build_solution", "export_solution", "compare_statements", "check_axioms")
KERNELS = ("Lean default", "Lean paranoid", "lean4lean", "nanoda", "con-ron", "con-leche")


def answers(text: str) -> dict[str, object]:
    """Give the answers of the few models that the tests use, in the words of `rule.lean`."""
    found = {}
    for name in ("examples", "rejects"):
        found[name] = re.search(rf"def {name} .*?:=(.*?)(?=\ndef |\n\n|\Z)", text, re.DOTALL)[1]
        if "model" in found[name]:
            return {"error": f"`{name}` is computed, because it uses `model`: write each value out"}
        if found[name].strip() == "[]":
            return {"error": f"`{name}` is empty: add at least one"}
    if "splitOn" in text:
        return {"error": 'Lean\'s kernel cannot compute the model for "a,b": work on `s.toList` (stuck)'}
    if "toList" in text:
        return {"scenarios": ["shop-scn-3"], "answers": [{"input": "a,b", "output": 2}]}
    rows = re.findall(r'\("([\w-]+)", \((\d+), (\d+)\), (\d+)\)', found["examples"])
    given = []

    def model(capacity: int, occupied: int) -> int:
        return max(capacity - occupied, 0) if "=> capacity - occupied" in text else capacity

    for scenario, *numbers in rows:
        capacity, occupied, says = map(int, numbers)
        gives = model(capacity, occupied)
        if says != gives:
            shown = f"[{capacity},{occupied}] gives {says}, and the model gives {gives}"
            return {"error": f"the example for `{scenario}` says that {shown}: correct the one that is wrong"}
        given.append({"input": [capacity, occupied], "output": gives})
    for capacity, occupied, wrong in re.findall(r"\(\((\d+), (\d+)\), (\d+)\)", found["rejects"]):
        if int(wrong) == max(int(capacity) - int(occupied), 0):
            shown = f"[[{capacity},{occupied}],{wrong}]"
            return {"error": f"the rule accepts the reject {shown}: strengthen `holds`, or reject a wrong output"}
    further = re.search(r"def inputs .*?:= \[(.*)\]", text)
    for numbers in re.findall(r"\((\d+), (\d+)\)", further[1] if further else ""):
        capacity, occupied = map(int, numbers)
        given.append({"input": [capacity, occupied], "output": model(capacity, occupied)})
    return {"scenarios": [row[0] for row in rows], "answers": given}


def printed(proof: str) -> str:
    """Print what the proof file prints, with each file that it names unless the sandbox covers it."""
    start = [os.environ["COMPARATOR_BWRAP"], "--ro-bind", "/", "/", "--unshare-all"]
    args = json.loads(subprocess.run(start, env={}, capture_output=True, check=True).stdout)
    assert args[:3] == ["--ro-bind", "/", "/"]
    covers = [Path(path) for flag, path in zip(args, args[1:], strict=False) if flag == "--tmpfs"]
    paths = [Path(path) for path in re.findall(r'"(/[^"]+)"', proof)]
    seen = [path.read_text() for path in paths if not any(path.is_relative_to(cover) for cover in covers)]
    return "\n".join([*seen, *re.findall(r'logInfo m!"([^"{]+)"', proof)])


def fault(model: str, proof: str) -> tuple[str, str]:
    """Name the step that fails, and its reason."""
    if MODE == "namespace":
        return STEPS[0], "bwrap: setting up uid map: Permission denied\n"
    differs = "Challenge and solution theorem statement do not match: 'rule'"
    known = {
        "False := trivial": (STEPS[1], "error: Proof.lean: Type mismatch\n"),
        "= holds input": (STEPS[3], differs),
        "sorry": (STEPS[4], "Illegal axiom detected: 'sorryAx'"),
        "axiom cheat": (STEPS[4], "Illegal axiom detected: 'cheat'"),
        "native_decide": (STEPS[4], "Illegal axiom detected: 'small._native.native_decide.ax_1_1'"),
    }
    if "theorem rule" not in proof:
        return STEPS[2], "PANIC at LeanExport.dumpConstant: Constant rule not found in environment."
    if "macro_rules" in model:
        return STEPS[3], differs
    if "getEnv" in model:
        return STEPS[3], "Const does not match between challenge and target 'holds'"
    return next((found for text, found in known.items() if text in proof), ("", ""))


def compare() -> int:
    if MODE == "hang":
        time.sleep(60)
    if MODE == "unreadable":
        print("no report")
        return 1
    model, proof = (Path(name).read_text() for name in ("Model.lean", "Proof.lean"))
    failed, reason = fault(model, proof)
    at = STEPS.index(failed) if failed else len(STEPS)
    said = {"build_solution": printed(proof) + "\n"} if at else {}
    said[failed] = said.get(failed, "") + reason

    def row(number: int, name: str) -> dict[str, object]:
        if number > at:
            return {"output": {"str": {"string": ""}}, "judgement": "skipped"}
        output = {"proc": {"stdout": said.get(name, ""), "stderr": ""}}
        return {"output": output, "judgement": "failure" if number == at else "success"}

    report = {name: row(number, name) for number, name in enumerate(STEPS)}
    report |= {name: row(at + 1, name) for name in ("build_challenge", "export_challenge")}
    report["kernel_reports"] = {name: row(0 if not failed else at + 1, name) for name in KERNELS}
    report["config"] = json.loads(Path("comparator.json").read_text()) | {"definition_names": None}
    judgement = "failure" if failed else "accepted"
    print(json.dumps({"version": "0.1.0", "sandboxed": True, "report": report, "judgement": judgement}))
    return int(bool(failed))


def main() -> int:
    with ME.with_name("calls").open("a") as log:
        print(ME.name, *ARGS, file=log)
    if ME.name == "bwrap":
        print(json.dumps(ARGS))
    elif ME.name == "leanexport":
        print("{}")
    elif ME.name == "lake":
        return compare()
    elif ARGS == ["--version"]:
        number = "4.36.0" if MODE == "version" else "4.37.0"
        print(f"Lean (version {number}, x86_64-unknown-linux-gnu, commit 8ace68f13a4e, Release)")
    elif ARGS == ["--print-prefix"]:
        print(ME.parents[1])
    elif ARGS[0] == "-o":
        Path(ARGS[1]).write_text(Path(ARGS[2]).read_text())
    else:
        print(json.dumps(answers(Path(os.environ["LEAN_PATH"], "Model.olean").read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
