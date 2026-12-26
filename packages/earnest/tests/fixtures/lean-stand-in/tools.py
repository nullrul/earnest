"""Answer like `lean`, `leanexport` and `lake comparator` of Lean 4.37.0, and like `bwrap`. This checks no proof.

Each program is this file under its own name. The reports copy those that the real comparator gave in the trial of
2026-12-25. A file `mode` beside the programs asks for a fault, and `calls` lists what was started.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path


ME, ARGS = Path(sys.argv[0]).resolve(), sys.argv[1:]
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


ARITY = {"--ro-bind": 2, "--bind": 2, "--dev": 1, "--proc": 1, "--tmpfs": 1, "--chdir": 1}


def box() -> int:
    """Run the command in no real sandbox, end what it leaves running, and tell it which arguments it got."""
    if MODE == "refused":
        print("bwrap: setting up uid map: Permission denied", file=sys.stderr)
        return 1
    if MODE == "library":
        print("lean: error while loading shared libraries: libleanshared.so", file=sys.stderr)
        return 127
    at = 0
    while at < len(ARGS) and ARGS[at].startswith("--"):
        at += 1 + ARITY.get(ARGS[at], 0)
    if at == len(ARGS):
        print(json.dumps(ARGS))
        return 0
    env = os.environ | {"STAND_IN_BOX": json.dumps(ARGS[:at])}
    child = subprocess.Popen(ARGS[at:], cwd=ARGS[ARGS.index("--chdir") + 1], env=env, start_new_session=True)
    code = child.wait()
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    return code


def compiled(text: str) -> int:
    """Do what the commands in the few hostile models of the tests do while they compile."""
    for name, data in re.findall(r'writeFile "([\w.]+)" ("(?:[^"\\]|\\.)*")', text):
        Path(name).write_text(json.loads(data))
    if "IO.Process.spawn" in text:
        quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        subprocess.Popen(["/bin/sleep", "617"], **quiet)
    if "False := trivial" in text:
        print(printed(text, json.loads(os.environ.get("STAND_IN_BOX", "[]"))), "error: Type mismatch", sep="\n")
        return 1
    Path(ARGS[1]).write_text(text)
    return 0


def comparator_box() -> list[str]:
    start = [os.environ["COMPARATOR_BWRAP"], "--ro-bind", "/", "/", "--unshare-all"]
    args = json.loads(subprocess.run(start, env={}, capture_output=True, check=True).stdout)
    assert args[:3] == ["--ro-bind", "/", "/"]
    return args


def printed(source: str, args: list[str]) -> str:
    """Print what the file prints, with each file that it names unless the sandbox covers it."""
    covers = [Path(path) for flag, path in zip(args, args[1:], strict=False) if flag == "--tmpfs"]
    paths = [Path(path) for path in re.findall(r'"(/[^"]+)"', source)]
    seen = [path.read_text() for path in paths if not any(path.is_relative_to(cover) for cover in covers)]
    return "\n".join([*seen, *map(json.loads, re.findall(r'logInfo m!("[^"{]+")', source))])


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
    if "inside ||" in model:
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
    said = {"build_solution": printed(proof, comparator_box()) + "\n"} if at else {}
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
        return box()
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
        return compiled(Path(ARGS[2]).read_text())
    elif Path(os.environ["LEAN_PATH"], "Lean.olean").exists():
        print("object file 'Lean.olean' has invalid header")
        return 1
    elif MODE.startswith("error "):
        print(json.dumps({"error": MODE.removeprefix("error ")}))
    else:
        print(json.dumps(answers(Path(os.environ["LEAN_PATH"], "Model.olean").read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
