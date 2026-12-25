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


def shared_limit(files_repo, first=EXACT, second=EXACT, second_only_code=""):
    cases = [
        (name, STATEMENTS[req], text, text) for name, req, text in (("One", FIRST, first), ("Two", SECOND, second))
    ]
    return counts(files_repo, LIMIT + second_only_code, cases, names="*" if second_only_code else "limit")


def mark(root, req, fingerprint=FINGERPRINT):
    line = f"**Equivalent**: {req} at {fingerprint}, {REASONS[req]}"
    write(root, SPEC, read(root, SPEC).replace(STATEMENTS[req], f"{STATEMENTS[req]}\n\n{line}"))


def unmark(root):
    lines = read(root, SPEC).split("\n")
    write(root, SPEC, "\n".join(line for line in lines if not line.startswith("**Equivalent**")))


def answers(root, fingerprint=FINGERPRINT, **given):
    canned = json.loads(read(root, "stub.json"))
    for name, req in (("first", FIRST), ("second", SECOND)):
        canned[req].pop("equivalent", None)
        if name in given:
            canned[req]["equivalent"] = {fingerprint: given[name]}
    write(root, "stub.json", json.dumps(canned))


def rejected_in_first(files_repo):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    one_judge_for_both_marks = {"first": NO, "second": YES}
    answers(root, **one_judge_for_both_marks)
    found = run(root)
    assert (found.returncode, len(found.asked)) == (1, 1), found.stderr
    return root


def rejected_then_moved(files_repo):
    root = rejected_in_first(files_repo)
    unmark(root)
    mark(root, SECOND)
    return root
