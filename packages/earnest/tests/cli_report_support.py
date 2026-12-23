"""The shape of a lint run's SARIF log and of its findings, to write expected reports by hand."""

import json
import sys


# A file name with a byte that is not UTF-8, and its artifact uri. APFS refuses one, so macOS gets a plain non-ASCII
# name: the tests still run there, because a skipped tagged test would leave its requirement without evidence.
ODD, ODD_URI = ("caf\u00e9", "caf%C3%A9") if sys.platform == "darwin" else ("caf\udce9", "caf%E9")
EMPTY_SUMMARY = "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n"


def finding(rule, path, line, subject, message):
    """Return the SARIF result of an error: `rule` without its `earnest/`, and `path` as its artifact uri."""
    where = {"artifactLocation": {"uri": path}, "region": {"startLine": line}}
    observation = {"method": "trace", "subject": subject, "result": rule, "reasoning": message, "location": where}
    return {
        "ruleId": f"earnest/{rule}",
        "level": "error",
        "message": {"text": message},
        "locations": [{"physicalLocation": where}],
        "properties": {"observations": [observation]},
    }


def assert_log(stdout, levels, traced, results, **selected):
    """Check the whole log of a run that reached no judge; `selected` holds what a named change adds to it."""
    properties = {"traceLevels": levels, "percentages": {"traced": traced, "judged": 0, "evidenced": 0}, **selected}
    run = {
        "tool": {"driver": {"name": "earnest"}},
        "invocations": [{"executionSuccessful": True, "properties": {"layers": ["trace"]}}],
        "results": results,
        "properties": properties,
    }
    assert json.loads(stdout) == {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [run],
    }
    # one line, keys in order and no padding: equal logs are then equal bytes
    assert stdout == json.dumps(json.loads(stdout), sort_keys=True, separators=(",", ":")) + "\n"
