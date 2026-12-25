"""The passing check that a stand-in for the check child reports to the supervisor."""


def passing_report(correlation, bound):
    """Return a passing check of the bound plan.

    A stand-in child gets this function's source, so it uses nothing but its arguments.
    """
    return {
        "correlation": correlation,
        "plan": bound,
        "exit": 0,
        "binding": "sha256:" + "a" * 64,
        "pending": False,
        "outcomes": [
            {"case": i, "node": case["node"] or "tests/test_bdd.py::test_bdd", "status": "passed", "hits": 1}
            for i, case in enumerate(bound["cases"])
        ],
        "verdicts": [
            {"subject": name, "question": question, "result": "satisfied", "author": "judge"}
            for name in bound["requirements"]
            for question in ("implemented", "tested")
        ],
        "mutations": dict.fromkeys(bound["requirements"], "passed"),
        "equivalents": [],
        "unchecked": [],
    }
