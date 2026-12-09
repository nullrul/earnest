"""Shared setup of the judge tests: a spec of two requirements, their code, and the stub model."""

import json
from dataclasses import replace

from earnest import adapters, judge, specs
from earnest.index import Id, Item, Line, Link, Override, Region, Source, build_index
from earnest.reporter import Record
from earnest.specs import Specs
from tests.sarif import write


SPEC = "openspec/specs/greet/spec.md"
STATEMENT = "The system SHALL greet a member who logs in."
REQS = f"""# greet Specification

## Purpose

Greet members.

## Requirements

### Requirement: Greet

`shop-req-1`

{STATEMENT}

#### Scenario: A member logs in

`shop-scn-1`

The member sees a greeting.

### Requirement: Prose

`shop-req-2`

Members get greeted.

#### Scenario: Members are greeted

`shop-scn-2`

The member sees a greeting.
"""
REQ_ID, PROSE_ID = Id("shop", "req", 1), Id("shop", "req", 2)
GREET_ITEM = Item(REQ_ID, SPEC, 9, None, STATEMENT, (), True)
PROSE_ITEM = Item(PROSE_ID, SPEC, 21, None, "Members get greeted.", (), False)
FIRST_OVERRIDE_LINE = 14  # the line below the statement in REQS


def code(path, tag, lines):
    return Source(path, (Line(1, f"# [{tag}]"),), code_lines=frozenset(range(2, lines + 1)), line_count=lines)


def measured(found, regions):
    """Supply the measured lines directly for unit tests that exercise the consumer of coverage."""
    links = tuple(Link("impl", r.target, r.path, r.first) for r in regions)
    return replace(found, links=(*found.links, *links), regions=(*found.regions, *regions))


def index(*extra, items=(GREET_ITEM, PROSE_ITEM)):
    found = build_index(Specs(items=items, project="shop"), [code("tests/a.py", "utest->shop-req-1", 4), *extra])
    return measured(found, [Region(REQ_ID, "src/a.py", 1, 5), Region(PROSE_ID, "src/b.py", 1, 3)])


LEVELS = {"shop-req-1": "traced", "shop-req-2": "traced"}


def answer(result="satisfied", file="src/a.py", line=3, reasoning="it does"):
    return {"result": result, "reasoning": reasoning, "location": {"file": file, "line": line}}


def write_code(root):
    for path, lines in (("src/a.py", 5), ("tests/a.py", 4), ("src/b.py", 3)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("".join(f"line {number}\n" for number in range(1, lines + 1)))


def at(root, path="src/a.py", last=5):
    """Write the tagged files, unless they are there, and return the fingerprint of the region of path."""
    if not (root / path).exists():
        write_code(root)
    return judge.fingerprint(root, [Region(REQ_ID, path, 1, last)])


def one(result, rule):
    """Return the one finding of a rule in a judge run."""
    (found,) = [each for each in result.findings if each.rule == rule]
    return found


def ask(found, model, root, slot=None):
    if not (root / "src").exists():
        write_code(root)
    return judge.judge(found, LEVELS, model, root, Record(judge=slot or {"requirements": {}}))


def stub(tmp_path, data):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(data))
    return judge.load_model(f"stub:{path}", tmp_path)


def files_index(root, files, covered=None):
    """Write files under root, and return the index of the specs and the code that the tool reads from them."""
    for path, text in files.items():
        write(root, path, text)
    if covered is None:
        covered = [("src/a.py", 4, 5), ("src/b.py", 1, 2)]
    return measured(build_index(specs.read(root), adapters.scan(root)), [Region(REQ_ID, *span) for span in covered])


def over(kind, fingerprint, reason, number=FIRST_OVERRIDE_LINE):
    return Override(REQ_ID, kind, fingerprint, reason, SPEC, number)


def overridden(*written):
    """Return the index of the requirement with the overrides written under its statement."""
    return index(items=(replace(GREET_ITEM, overrides=written), PROSE_ITEM))


GREET_CODE = "def greet():\n    return 1\n"
OTHER = "def other():\n    return 2\n"
TAGGED = {
    SPEC: REQS,
    "src/a.py": f"import os\n\n\n{GREET_CODE}\n\n{OTHER}",
    "src/b.py": "x = 1\ny = 2\n",
    "src/c.py": "z = 3\n",
    "tests/a.py": "# [utest->shop-req-1]\nt = 1\n",
}


GREET = {"implemented": answer(), "tested": answer(file="tests/a.py")}


class Counting:
    """A model that counts the questions put to it, and answers the change question with `says`."""

    def __init__(self, model, says=False):
        """Wrap model, keeping its id."""
        self.id, self.model, self.says = model.id, model, says
        self.asked, self.questions, self.changes = [], [], []

    def ask(self, question):
        self.asked.append((question.subject, question.kind))
        self.questions.append(question)
        return self.model.ask(question)

    def change(self, old, new):
        self.changes.append((old, new))
        return self.says


def first_model_id(tmp_path):
    return "stub:" + judge.digest((tmp_path / "verdicts.json").read_bytes())


def rules(result):
    return [each.rule for each in result.findings]
