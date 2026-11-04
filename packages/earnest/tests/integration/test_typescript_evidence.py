"""Integration: `check --evidence` runs StrykerJS for real on the ts-evidence fixture."""

import pytest

from earnest import adapters, git, impact
from earnest.index import build_index
from tests.conftest import FIXTURES


INSTALLED = FIXTURES / "ts-evidence" / "node_modules"


def test_pin_the_stryker_run_on_ts_evidence(fixture_repo):
    """A pin: all 11 mutants are pinned, since a build that skips StrykerJS on a region would still pass the feature."""
    if not (INSTALLED / "@stryker-mutator" / "core" / "package.json").exists():
        pytest.fail("StrykerJS is not installed in tests/fixtures/ts-evidence: run `npm ci` there")
    repo = fixture_repo("ts-evidence")
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert proof.stryker == "StrykerJS 10.1.1"
    assert proof.tool == ""
    assert proof.failing == ()
    assert sorted((m.path, m.line, m.key.partition("#")[0], m.code) for m in proof.mutants) == sorted(
        [
            ("src/cart.ts", 3, "BlockStatement", 1),
            ("src/cart.ts", 4, "MethodExpression", 0),
            ("src/cart.ts", 4, "MethodExpression", 0),
            ("src/cart.ts", 8, "BlockStatement", 1),
            ("src/cart.ts", 9, "ArrowFunction", 1),
            ("src/cart.ts", 9, "ArithmeticOperator", 1),
            ("src/cart.ts", 13, "BlockStatement", 1),
            ("src/cart.ts", 14, "ConditionalExpression", 1),
            ("src/cart.ts", 14, "ConditionalExpression", 1),
            ("src/cart.ts", 14, "EqualityOperator", 1),
            ("src/cart.ts", 14, "EqualityOperator", 0),
        ]
    )
    assert [(f.path, f.line, f.rule) for f in impact.evidence_failed(repo, index, proof)] == [
        ("src/cart.ts", 14, "earnest/evidence-failed")
    ]
