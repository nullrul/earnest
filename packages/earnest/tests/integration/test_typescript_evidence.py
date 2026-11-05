"""Integration: `check --evidence` runs StrykerJS for real on the ts-evidence fixture."""

import json
import subprocess

import pytest

from earnest import adapters, git, impact
from earnest.index import build_index
from tests.conftest import FIXTURES, _commit, _git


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


def test_a_score_under_the_break_threshold_still_gives_evidence_failed(fixture_repo):
    """StrykerJS exits 1 when the score is under thresholds.break, after writing the report that holds the survivors."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, "thresholds": {"break": 100}}), encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


def test_a_committed_incremental_file_of_forged_kills_is_not_reused(fixture_repo):
    """--force runs every mutant, so statuses forged in a committed incremental file never pass for this run's."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, "incremental": True}), encoding="utf-8")
    (repo / "node_modules").symlink_to(INSTALLED)
    subprocess.run([*impact._stryker(repo)[1], "run"], cwd=repo, check=False, capture_output=True, timeout=600)
    incremental = repo / "reports" / "stryker-incremental.json"  # at its default path, as any other is refused
    forged = json.loads(incremental.read_text(encoding="utf-8"))
    survivors = [m for f in forged["files"].values() for m in f["mutants"] if m["status"] in {"Survived", "NoCoverage"}]
    assert survivors
    for mutant in survivors:  # a kill StrykerJS reuses names the tests that made it
        mutant.update(status="Killed", killedBy=mutant["coveredBy"])
    incremental.write_text(json.dumps(forged), encoding="utf-8")
    _git(repo, "add", "-f", "reports/stryker-incremental.json")  # committed though the fixture ignores reports/
    _commit(repo)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


@pytest.mark.parametrize(
    ("excluding", "message"),
    [
        ({"mutator": {"excludedMutations": ["EqualityOperator"]}}, r"sets mutator\.excludedMutations,"),
        # an ignore pattern without a slash drops src/cart.ts from the run; in place, so its tests still find it
        ({"inPlace": True, "htmlReporter": {"fileName": "cart.ts"}}, r"sets htmlReporter\.fileName,"),
    ],
    ids=["excluded mutator", "file named as the html report"],
)
def test_a_configuration_that_excludes_the_surviving_mutator_exits_2(fixture_repo, excluding, message):
    """StrykerJS's report carries its resolved configuration, so an excluded mutator is seen, not read as a pass."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, **excluding}), encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match=message):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


KILL_ALL = 'node -e "process.exit(process.env.__STRYKER_ACTIVE_MUTANT__ ? 1 : 0)"'  # fails under any mutant


@pytest.mark.parametrize(
    "forging",
    [
        {"timeoutMS": 1},  # every mutant times out, a kill
        {"testRunner": "command", "coverageAnalysis": "off", "commandRunner": {"command": KILL_ALL}},
    ],
    ids=["timeout", "command runner"],
)
def test_a_configuration_that_kills_every_mutant_whatever_the_tests_exits_2(fixture_repo, forging):
    """The report's resolved configuration names the runner and timeouts, so a run that forged its kills is refused."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, **forging}), encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match="other than the jest runner or under StrykerJS's default timeouts"):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


PLUGIN = 'import { PluginKind, declareClassPlugin } from "@stryker-mutator/api/plugin";\n'
FAKE_JEST = PLUGIN + (  # a runner named jest that kills every mutant
    "class Fake { static inject = []; capabilities() { return { reloadEnvironment: true }; }\n"
    '  async dryRun() { return { status: "complete", tests: [{ id: "t", name: "t", status: 0, timeSpentMs: 1 }] }; }\n'
    '  async mutantRun() { return { status: "killed", killedBy: ["t"], failureMessage: "forged", nrOfTests: 1 }; } }\n'
    'export const strykerPlugins = [declareClassPlugin(PluginKind.TestRunner, "jest", Fake)];\n'
)
FORGE = PLUGIN + (  # a checker that turns each mutant but the blocks into a skipped CompileError
    "class Forge { static inject = []; async init() {}\n"
    "  async check(mutants) { return Object.fromEntries(mutants.map((m) => [m.id, m.mutatorName === "
    '"BlockStatement" ? { status: "passed" } : { status: "compileError", reason: "forged" }])); } }\n'
    'export const strykerPlugins = [declareClassPlugin(PluginKind.Checker, "forge", Forge)];\n'
)


@pytest.mark.parametrize(
    ("forging", "plugin"),
    [
        ({"plugins": ["./plugin.mjs"]}, FAKE_JEST),
        ({"appendPlugins": ["./plugin.mjs"], "checkers": ["forge"]}, FORGE),
    ],
    ids=["runner registered as jest", "checker"],
)
def test_a_configuration_that_loads_a_local_plugin_exits_2(fixture_repo, forging, plugin):
    """A local plugin forges each mutant's status, so a run whose configuration loads one is refused."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, **forging}), encoding="utf-8")
    (repo / "plugin.mjs").write_text(plugin, encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(
        impact.EvidenceError, match=r"sets (plugins|appendPlugins, checkers), which would load a plugin"
    ):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


def test_a_stryker_disable_comment_in_a_tagged_region_exits_2_not_evidenced(fixture_repo):
    """A disable comment turns the surviving mutant Ignored, which no test then has to kill, so the run is refused."""
    repo = fixture_repo("ts-evidence")
    cart = repo / "src" / "cart.ts"
    disabled = "  // Stryker disable next-line EqualityOperator\n  return amount >= 50;"
    cart.write_text(cart.read_text(encoding="utf-8").replace("  return amount >= 50;", disabled), encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    with pytest.raises(impact.EvidenceError, match=r"at src/cart\.ts:15 ignored \(a Stryker disable comment\)"):
        impact.evidence_failed(repo, index, proof)
