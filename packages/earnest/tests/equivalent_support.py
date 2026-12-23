"""A disposable project whose tests kill every mutant but one, and that one behaves exactly like the original."""

import io
import json
import re
from contextlib import chdir, redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from earnest import cli, judge
from tests.bdd_support import pair
from tests.judge_support import answer
from tests.sarif import read, results, write
from tests.spec_text import HEAD, SPEC, requirement


REQ = "shop-req-1"
CODE = "src/pkg/limit.py"
LINE = 2  # the comparison: at exactly 10 both branches return 10, so `>=` changes nothing
SOURCE = "def limit(n: int) -> int:\n    if n > 10:\n        return 10\n    return n\n"
UNIT = "tests/test_limit.py"
STATEMENT = "The system SHALL cap a count at ten."
REASON = "at exactly ten both branches return ten"
WHY = "Both versions return 10 for 10 and agree everywhere else."
MARK = re.compile(r"`(\*\*Equivalent\*\*: shop-req-1 at ([0-9a-f]{32}), )<reason>`")
YES = {"result": "equivalent", "reasoning": WHY}


def limited(root):
    """Write the project with satisfied verdicts and no answer about any mutant."""
    write(root, SPEC, HEAD + requirement(statement=STATEMENT))
    write(root, "pytest.ini", "[pytest]\npythonpath = src\nmarkers = shop-scn-1: work\n")
    write(root, CODE, SOURCE)
    write(
        root,
        UNIT,
        "from pkg.limit import limit\n\n\n# [utest->shop-req-1]\ndef test_limit():\n"
        "    assert limit(3) == 3\n    assert limit(11) == 10\n",
    )
    pair(root, "shop-scn-1", "Work works", imports="from pkg.limit import limit", assertion="assert limit(2) == 2")
    answers(root)
    return root


def answers(root, **equivalent):
    """Write the canned file, whose equivalence answers go by fingerprint without its first letter `m`."""
    found = {"implemented": answer(file=CODE, line=2), "tested": answer(file=UNIT, line=5)}
    if equivalent:
        found["equivalent"] = {name.removeprefix("m"): given for name, given in equivalent.items()}
    write(root, "stub.json", json.dumps({REQ: found}))


def run(root, command="check", selector="stub:stub.json"):
    """Run the CLI in this process and keep each equivalence question."""
    asked, out, err = [], io.StringIO(), io.StringIO()
    ask = judge.Stub.equivalent

    def recorded(self, subject, fingerprint, text):
        asked.append(text)
        return ask(self, subject, fingerprint, text)

    environment = {} if selector is None else {"EARNEST_JUDGE": selector}
    with (
        patch.dict("os.environ", environment),
        chdir(root),
        patch.object(judge.Stub, "equivalent", recorded),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        code = cli.main([command])
    return SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue(), asked=asked)


def only(found, rule):
    (row,) = [each for each in results(found) if each["ruleId"] == rule]
    return row


def mark(root, reason=REASON):
    """Copy the printed line into the requirement with a reason, and return its fingerprint."""
    text = only(run(root), "earnest/evidence-failed")["message"]["text"]
    ((line, fingerprint),) = MARK.findall(text)
    write(root, SPEC, read(root, SPEC).replace(STATEMENT, f"{STATEMENT}\n\n{line}{reason}"))
    return fingerprint


MARK_LINE = 15  # below the statement at line 13


def confirmed(root):
    """Return a project whose mark was confirmed by one check, and the fingerprint."""
    fingerprint = mark(limited(root))
    answers(root, **{f"m{fingerprint}": YES})
    first = run(root)
    assert first.returncode == 0, first.stderr
    return fingerprint
