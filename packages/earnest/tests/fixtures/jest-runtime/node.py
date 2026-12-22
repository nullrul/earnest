"""Stand in for `node` in ordinary CI, answering the bridge request only from the script written beside it.

`tests/jest_support.py` installs a copy named `node` first on PATH. The copy logs every launch. It then hands over to
the real executable when the script names one, or else writes the scripted observations. It never reads the project's
TypeScript: an outcome that the script does not state cannot appear in a result.
"""

import json
import os
import sys
import time
from pathlib import Path


HANG = 600  # seconds, far beyond the timeout that a test patches


def matches(when, request):
    """Say whether a fault applies to this launch: any, the original, an owner's cases alone, or a named change."""
    mutation = request["mutation"]
    if when == "any":
        return True
    if mutation is None:
        return when == ("original" if request["selected"] is None else "alone")
    return when in {"mutation", ":".join(str(mutation[key]) for key in ("path", "line", "operator"))}


def feature(case, rows):
    """Join a binding to the request's rendered row. An unknown row stays registered with no title or steps."""
    binding = case["binding"]
    if binding is None:
        return None
    keys = ("path", "id", "example")
    row = next((row for row in rows if all(row[key] == binding[key] for key in keys)), None)
    steps = row["steps"] if row else []
    return {
        **{key: binding[key] for key in keys},
        "line": row["line"] if row else None,
        "title": row["title"] if row else None,
        "steps": steps,
        "completed": [step for step in steps if step not in binding["omit"]],
    }


def observed(case, request):
    """Return the contract's case record, applying the outcome scripted for the requested change."""
    private = {"binding", "kills", "crashes", "dependent"}
    record = {key: value for key, value in case.items() if key not in private}
    record["feature"] = feature(case, request["features"])
    mutation = request["mutation"]
    if request["selected"] is not None and case["dependent"]:
        record.update(status="failed", phase="call", assertion=True, message="expect(received).toEqual(expected)")
    elif mutation is not None and case["status"] == "passed":
        site = [mutation["path"], mutation["line"], mutation["column"]]
        if site in case["kills"]:
            record.update(status="failed", phase="call", assertion=True, message="expect(received).toBe(expected)")
        elif site in case["crashes"]:
            record.update(status="failed", phase="call", assertion=False, message="TypeError: offline failure")
    return record


def result(script, request):
    """Report the scripted cases of the requested files that this launch selects."""
    cases = [
        observed(case, request)
        for case in script["cases"]
        if case["file"] in request["tests"] and (request["selected"] is None or case["node"] in request["selected"])
    ]
    data = {
        "binding": request["binding"],
        "mutation": request["mutation"],
        "versions": script["versions"],
        "failures": [],
        "inventory": script["inventory"],
        "cases": cases,
    }
    if request["selected"] is None and request["mutation"] is None:
        data["sources"] = {path: source(script, path) for path in request["production"]}
    return data


def source(script, path):
    """Return the stated source, or by default one that holds just the lines that the cases ran."""
    ran = script["inventory"].get(path)
    default = {"loaded": None if ran is None else [], "lines": ran or [], "mixed": []}
    return script["sources"].get(path, default)


def spoil(kind, data, request):
    """Apply one bad outcome, ending the process for those that leave no usable result."""
    if kind == "missing":
        sys.exit(0)
    if kind == "exit":
        sys.exit("jest bridge: offline runner error")
    if kind == "timeout":
        time.sleep(HANG)
    if kind == "unreadable":
        return "{"
    if kind == "aggregate":
        totals = {"success": True, "numTotalTests": len(data["cases"]), "numPassedTests": len(data["cases"])}
        return json.dumps({"binding": request["binding"], "mutation": request["mutation"], **totals})
    if kind == "compile":
        message = f"SyntaxError: {request['production'][0]}: Unexpected token"
        data.update(cases=[], inventory={}, failures=[{"file": request["tests"][0], "message": message}])
    elif kind == "binding":
        data["binding"] = "sha256:" + "0" * 64
    elif kind == "versions":
        data["versions"] = {**data["versions"], "jest": "30.99.0"}
    elif kind == "omitted":
        data["cases"] = []
    elif kind in {"skipped", "unrecognized"}:
        for case in data["cases"]:
            case.update(status=kind, phase=None, assertion=False, message="")
    elif kind == "location":
        for case in data["cases"]:
            case["hits"] = {path: [*lines, 9999] for path, lines in case["hits"].items()}
        # The result agrees with itself, so only the original file can show that the line does not exist.
        data["inventory"] = {path: [*lines, 9999] for path, lines in data["inventory"].items()}
    else:
        sys.exit(f"offline node: unknown fault {kind}")
    return json.dumps(data)


def main():
    """Log the launch, then run the real executable or write the scripted result exclusively."""
    folder = Path(__file__).resolve().parent
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    args = sys.argv[1:]
    bridge = len(args) == 2 and args[1].endswith(".json")
    request = json.loads(Path(args[1]).read_text(encoding="utf-8")) if bridge else None
    with (folder / "launches.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": args, "cwd": str(Path.cwd()), "request": request}) + "\n")
    if script["real"]:
        os.execv(script["real"], [script["real"], *args])  # noqa: S606 - the toolchain named by the test
    if request is None:
        sys.exit(f"offline node: expected a bridge and a request, not {args}")
    data = result(script, request)
    text = None
    for fault in script["faults"]:
        if matches(fault["when"], request):
            text = spoil(fault["kind"], data, request)
    with Path(request["output"]).open("x", encoding="utf-8") as output:
        output.write(json.dumps(data) if text is None else text)


if __name__ == "__main__":
    main()
