"""Two requirements for one limit function, whose one survivor behaves exactly like the original."""

import json

from earnest.evidence import Change, Mutant
from tests.counts_support import FIRST, SECOND, counts
from tests.counts_support import SOURCE as CODE
from tests.equivalent_support import run
from tests.sarif import read, write
from tests.spec_text import SPEC


LIMIT = "def limit(n: int) -> int:\n    if n > 10:\n        return 10\n    return n\n"
EXACT = "assert (limit(3), limit(11)) == (3, 10)"
NOTHING = "assert limit(3) is not None"
STATEMENTS = {FIRST: "The first count SHALL stop at ten.", SECOND: "The second count SHALL stop at ten."}
REASONS = {FIRST: "at exactly ten both branches return ten", SECOND: "ten stays ten either way"}
ORIGINAL = LIMIT.rstrip("\n")
FINGERPRINT = Mutant(
    CODE, 2, "", 0, "", Change("limit", 1, ORIGINAL, ORIGINAL.replace("n > 10", "n >= 10"))
).fingerprint
YES = {"result": "equivalent", "reasoning": "Both return 10 for 10."}
NO = {"result": "not-equivalent", "reasoning": "It differs at 10."}


def shared_limit(files_repo, first=EXACT, second=EXACT, more=""):
    """Give both requirements the limit function. more is production code that only the second one's tests may run."""
    cases = [
        (name, STATEMENTS[req], text, text) for name, req, text in (("One", FIRST, first), ("Two", SECOND, second))
    ]
    return counts(files_repo, LIMIT + more, cases, names="*" if more else "limit")


def mark(root, req, fingerprint=FINGERPRINT):
    """Write a mark of the survivor into the text of one requirement."""
    line = f"**Equivalent**: {req} at {fingerprint}, {REASONS[req]}"
    write(root, SPEC, read(root, SPEC).replace(STATEMENTS[req], f"{STATEMENTS[req]}\n\n{line}"))


def unmark(root):
    """Remove every mark."""
    lines = read(root, SPEC).split("\n")
    write(root, SPEC, "\n".join(line for line in lines if not line.startswith("**Equivalent**")))


def answers(root, fingerprint=FINGERPRINT, **given):
    """Let the stub judge answer about the mark of `first`, `second` or both, and about no other one."""
    canned = json.loads(read(root, "stub.json"))
    for name, req in (("first", FIRST), ("second", SECOND)):
        canned[req].pop("equivalent", None)
        if name in given:
            canned[req]["equivalent"] = {fingerprint: given[name]}
    write(root, "stub.json", json.dumps(canned))


def rejected_in_first(files_repo):
    """Return a project whose judge rejected the mark in the first requirement, and would confirm it in the second."""
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=NO, second=YES)  # another file of answers would be another judge
    found = run(root)
    assert (found.returncode, len(found.asked)) == (1, 1), found.stderr
    return root


def rejected_then_moved(files_repo):
    """Return `rejected_in_first` with the mark moved into the second requirement."""
    root = rejected_in_first(files_repo)
    unmark(root)
    mark(root, SECOND)
    return root
