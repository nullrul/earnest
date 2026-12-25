import json
import sys


# APFS refuses a file name that is not UTF-8.
ODD, ODD_URI = ("caf\u00e9", "caf%C3%A9") if sys.platform == "darwin" else ("caf\udce9", "caf%E9")
EMPTY_SUMMARY = "traced 0%, judged 0%, evidenced 0%; requirements: 0\nfindings: 0, errors: 0\n"


def finding(rule, path, line, subject, message):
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
    canonical = json.dumps(json.loads(stdout), sort_keys=True, separators=(",", ":"))
    assert stdout == canonical + "\n"
