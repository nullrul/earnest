"""A project in which several requirements run the same small functions."""

import json

from tests.bdd_support import pair
from tests.judge_support import answer
from tests.spec_text import SPEC, block, spec


SOURCE = "src/pkg/counts.py"
FIRST, SECOND = "shop-req-1", "shop-req-2"


def counts(files_repo, body, cases, *, names="count", lines=(2, 2)):
    """Give each case, a name, a statement and the text of a unit test and a BDD case, a requirement of its own."""
    imports = f"from pkg.counts import {names}"
    requirements, files, answers = [], {}, {}
    for number, ((name, statement, unit, _), line) in enumerate(zip(cases, lines, strict=False), 1):
        requirement = f"shop-req-{number}"
        requirements.append(block(name, requirement, f"shop-scn-{number}", statement=statement))
        path = f"tests/test_counter_{number}.py"
        files[path] = f"{imports}\n\n# [utest->{requirement}]\ndef test_count():\n    {unit}\n"
        answers[requirement] = {"implemented": answer(file=SOURCE, line=line), "tested": answer(file=path, line=5)}
    root = files_repo(
        {
            SPEC: spec(*requirements),
            "src/pkg/__init__.py": "",
            SOURCE: body,
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "stub.json": json.dumps(answers),
            **files,
        }
    )
    for number, (name, _, _, example) in enumerate(cases, 1):
        pair(root, f"shop-scn-{number}", f"{name} works", imports=imports, assertion=example)
    return root
