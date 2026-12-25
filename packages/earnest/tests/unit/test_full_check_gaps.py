"""Behaviour that a full `earnest check` of this repository found no test to hold."""

from dataclasses import replace

import pytest

from earnest import adapters, evidence, specs
from earnest.index import Id, Region, build_index
from earnest.judge import Stub, equivalent
from tests.equivalent_support import CODE, LINE, REQ, SOURCE, WHY, YES
from tests.judge_support import measured
from tests.open_changes_support import MAIN, delta, item, main, rename_section, section
from tests.sarif import located, results, run_earnest, write
from tests.spec_text import HEAD, SPEC, requirement


def line_of(text, start):
    """Return the number of the one line of text that starts with start."""
    (found,) = [number for number, line in enumerate(text.splitlines(), 1) if line.startswith(start)]
    return found


# [utest->earnest-req-39]
@pytest.mark.parametrize(
    ("kind", "heading", "edits"),
    [
        ("scn", "#### Scenario: ", section("MODIFIED", item(1, title="One order"))),
        ("req", "### Requirement: ", rename_section("Count 1", "Accepted") + section("MODIFIED", item(1, "Accepted"))),
    ],
    ids=["retitled scenario", "renamed requirement"],
)
def test_a_retitled_block_keeps_its_id_from_an_addition_that_claims_it(tmp_path, kind, heading, edits):
    claim = section("ADDED", item(2).replace(f"shop-{kind}-2", f"shop-{kind}-1"))
    added = delta("revise", "audit")  # this capability sorts before the one that holds the ID
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, delta("revise"), edits)
    write(tmp_path, added, claim)

    found = run_earnest(tmp_path, "lint", "--change", "revise")

    (duplicate,) = [each for each in results(found) if each["ruleId"] == "earnest/duplicate"]
    assert located(duplicate) == (added, line_of(claim, heading))
    assert f"already defined at {delta('revise')}:{line_of(edits, heading)}:" in duplicate["message"]["text"]


# [utest->earnest-req-62]
def test_the_note_of_a_change_that_three_requirements_mark_gives_each_reason_apart(tmp_path):
    change = evidence.Change("limit", 1, SOURCE, SOURCE.replace("> 10", ">= 10"))
    survivor = evidence.Mutant(CODE, LINE, "pkg.limit.x_limit__mutmut_1", 0, REQ, change=change)
    reqs = [f"shop-req-{n}" for n in (1, 2, 3)]
    reasons = [f"reason {n}" for n in (1, 2, 3)]
    blocks = [
        requirement(
            req,
            f"shop-scn-{n}",
            f"The system SHALL work.\n\n**Equivalent**: {req} at {survivor.fingerprint}, {reason}",
            f"Work {n}",
        )
        for n, (req, reason) in enumerate(zip(reqs, reasons, strict=True), 1)
    ]
    text = HEAD + "".join(blocks)
    write(tmp_path, SPEC, text)
    write(tmp_path, CODE, SOURCE)
    model = Stub("stub:sha256:1", {REQ: {"equivalent": {survivor.fingerprint: YES}}})
    survivors = [replace(survivor, subject=req) for req in reqs]

    found = equivalent.settle(tmp_path, build_index(specs.read(tmp_path), []), survivors, model, {})

    (note,) = found.findings
    second, third = (line_of(text, f"**Equivalent**: {req}") for req in reqs[1:])
    assert (
        f"marked here because: reason 1; `shop-req-2` marks it too at {SPEC}:{second} because: reason 2;"
        f" `shop-req-3` marks it too at {SPEC}:{third} because: reason 3; confirmed by the judge stub:sha256:1: {WHY}"
    ) in note.message


# [utest->earnest-req-128]
@pytest.mark.parametrize(
    ("path", "subject", "code"),
    [
        ("src/pkg/other.py", "shop-req-2", 1),
        ("src/pkg/other.py", "shop-req-1", 1),
        ("src/pkg/core.py", "shop-req-2", 0),
    ],
    ids=["a catch in another's code", "a catch outside its code", "a survivor only"],
)
def test_no_pass_without_a_caught_mutant_in_its_measured_code(tmp_path, path, subject, code):
    """The hand-built evidence is deliberately inconsistent, with `own` always true, to hold this second guard."""
    blocks = [requirement(f"shop-req-{n}", f"shop-scn-{n}", name=f"Work {n}") for n in (1, 2)]
    write(tmp_path, SPEC, HEAD + "".join(blocks))
    write(tmp_path, "src/pkg/core.py", "def one():\n    return 1\n")
    write(tmp_path, "src/pkg/other.py", "def two():\n    return 2\n")
    write(tmp_path, "tests/test_core.py", "# [utest->shop-req-1]\ndef test_one():\n    pass\n")
    regions = [
        Region(Id("shop", "req", 1), "src/pkg/core.py", 2, 2),
        Region(Id("shop", "req", 2), "src/pkg/other.py", 2, 2),
    ]
    index = measured(build_index(specs.read(tmp_path), adapters.scan(tmp_path)), regions)

    def result(mutant_path, mutant_subject, exit_code):
        mutant = evidence.Mutant(mutant_path, 2, "pkg.x_f__mutmut_1", exit_code, mutant_subject)
        proof = evidence.Evidence("mutmut 3.8.0", (), (mutant,), own={"shop-req-1": True})
        entries = evidence.entries(tmp_path, index, {"shop-req-1": "judged"}, proof, [])
        return {req: entry["result"] for req, entry in entries.items()}

    assert result("src/pkg/core.py", "shop-req-1", 1) == {"shop-req-1": "passed"}
    assert result(path, subject, code) == {}


# [utest->earnest-req-165]
def test_a_binary_feature_file_is_scanned_under_its_own_path(tmp_path):
    (tmp_path / "binary.feature").write_bytes(b"Feature: F\n\0")

    (source,) = adapters.scan(tmp_path)

    assert source.path == "binary.feature"
    assert source.scenarios == ()
    assert [(problem.rule, problem.path, problem.line) for problem in source.problems] == [
        ("binary-feature", "binary.feature", 2)
    ]
