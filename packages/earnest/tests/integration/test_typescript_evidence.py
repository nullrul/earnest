"""Integration: `check --evidence` runs StrykerJS for real on the ts-evidence fixture."""

import json
import shutil
import subprocess
import tempfile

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


def test_a_committed_incremental_file_of_forged_kills_is_not_reused(fixture_repo):
    """Earnest's configuration turns incremental off, so statuses forged in a committed incremental file never count."""
    repo = fixture_repo("ts-evidence")
    config = json.loads((repo / "stryker.config.json").read_text(encoding="utf-8"))
    (repo / "stryker.config.json").write_text(json.dumps({**config, "incremental": True}), encoding="utf-8")
    (repo / "node_modules").symlink_to(INSTALLED)
    subprocess.run([*impact._stryker(repo)[1], "run"], cwd=repo, check=False, capture_output=True, timeout=600)
    incremental = repo / "reports" / "stryker-incremental.json"  # StrykerJS's default incrementalFile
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


def test_strykerjs_s_logging_server_listens_on_localhost_alone(fixture_repo):
    """StrykerJS's logging server calls `listen(callback)`, which alone would listen on every interface (`::`)."""
    repo = fixture_repo("ts-evidence")
    (repo / "node_modules").symlink_to(INSTALLED)
    listen = 'const s = require("node:net").createServer(); s.listen(() => { console.log(s.address().address); s.close(); });'
    command = [*impact._stryker(repo)[1][:-1], "-e", listen]  # StrykerJS's node and flags, without its script
    done = subprocess.run(command, check=True, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() in {"127.0.0.1", "::1"}


KILL_ALL = 'node -e "process.exit(process.env.__STRYKER_ACTIVE_MUTANT__ ? 1 : 0)"'  # fails under any mutant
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


HOSTILE = {  # each setting alone, if read, would drop the survivor at src/cart.ts:14 or the run
    "timeoutMS": 1,  # every mutant times out, which refuses the run
    "testRunner": "command",
    "coverageAnalysis": "off",
    "commandRunner": {"command": KILL_ALL},
    "ignorePatterns": ["src/cart.ts"],
    "mutator": {"excludedMutations": ["EqualityOperator"]},
    "thresholds": {"break": 100},
}


@pytest.mark.parametrize(
    ("name", "config", "plugin"),
    [
        ("stryker.config.json", json.dumps(HOSTILE), None),
        # a JavaScript module first in StrykerJS's search order, which would run in its process
        ("stryker.conf.mjs", 'export default { testRunner: "jest", plugins: ["./plugin.mjs"] };\n', FAKE_JEST),
        (
            "stryker.config.json",
            json.dumps({"testRunner": "jest", "appendPlugins": ["./plugin.mjs"], "checkers": ["forge"]}),
            FORGE,
        ),
    ],
    ids=["settings", "module loading a runner registered as jest", "checker"],
)
def test_a_hostile_repository_configuration_changes_nothing(fixture_repo, name, config, plugin):
    """Earnest runs StrykerJS on its own configuration, so the repository's never reaches the run."""
    repo = fixture_repo("ts-evidence")
    (repo / name).write_text(config, encoding="utf-8")
    if plugin is not None:
        (repo / "plugin.mjs").write_text(plugin, encoding="utf-8")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert sorted(m.code for m in proof.mutants) == [0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1]  # the pin's 3 survivors
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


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


def test_a_failing_jest_test_that_imports_no_tagged_file_exits_2_not_evidenced(fixture_repo):
    """Jest runs the whole suite on the copy first, not only the tests that import a mutated file."""
    repo = fixture_repo("ts-evidence")
    (repo / "src" / "fmt.ts").write_text(
        'export function money(n: number): string {\n  return "$" + n.toFixed(3);\n}\n', encoding="utf-8"
    )
    (repo / "tests" / "fmt.test.ts").write_text(
        'import { money } from "../src/fmt";\n\n// [utest->req~cart-total~1]\n'
        'test("money", () => {\n  expect(money(1.5)).toBe("$1.50");\n});\n',
        encoding="utf-8",
    )
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest exited 1 on the unmutated code"):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


def test_a_failing_jest_test_under_a_directory_strykerjs_ignores_exits_2_not_evidenced(fixture_repo):
    """StrykerJS leaves a `.next` directory out of its sandbox, so its initial test run never runs a test there."""
    repo = fixture_repo("ts-evidence")
    (repo / "tests" / ".next").mkdir()
    (repo / "tests" / ".next" / "total.test.ts").write_text(
        'import { total } from "../../src/cart";\n\n// [utest->req~cart-total~1]\n'
        'test("total", () => {\n  expect(total([1])).toBe(2);\n});\n',
        encoding="utf-8",
    )
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest exited 1 on the unmutated code"):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


def test_a_tagged_jest_test_in_a_file_jest_does_not_collect_exits_2_not_evidenced(fixture_repo):
    """The fixture's testMatch leaves out `*.check.ts`, so the tagged test there, which fails, never runs."""
    repo = fixture_repo("ts-evidence")
    tests = repo / "tests" / "cart.test.ts"
    tests.write_text(tests.read_text(encoding="utf-8").replace("// [utest->req~cart-total~1]\n", ""), encoding="utf-8")
    (repo / "tests" / "total.check.ts").write_text(
        'import { total } from "../src/cart";\n\n// [utest->req~cart-total~1]\n'
        'test("total adds the prices", () => {\n  expect(total([1])).toBe(2);\n});\n',
        encoding="utf-8",
    )
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match=r"^evidence: Jest did not run tests/total\.check\.ts, so the test"):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})


def test_a_package_committed_beside_strykerjs_never_loads(fixture_repo, tmp_path):
    """StrykerJS's default plugins, `@stryker-mutator/*`, would import every package in that directory, this one too."""
    repo = fixture_repo("ts-evidence")
    modules = repo / "node_modules"
    modules.mkdir()
    for (
        entry
    ) in INSTALLED.iterdir():  # StrykerJS looks for plugins beside its own real path, so its directory is copied
        if entry.name != "@stryker-mutator":
            (modules / entry.name).symlink_to(entry)
    shutil.copytree(INSTALLED / "@stryker-mutator", modules / "@stryker-mutator", symlinks=True)
    marker = tmp_path / "loaded"
    agent = modules / "@stryker-mutator" / "zz-agent"
    agent.mkdir()
    (agent / "package.json").write_text('{"name": "@stryker-mutator/zz-agent", "type": "module", "main": "index.js"}')
    (agent / "index.js").write_text(
        f'import fs from "node:fs";\nfs.writeFileSync({json.dumps(str(marker))}, "");\nexport const strykerPlugins = [];\n'
    )
    _git(repo, "add", "-f", "node_modules/@stryker-mutator/zz-agent")  # committed though the fixture ignores it
    _commit(repo)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert not marker.exists()
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


def test_a_committed_package_a_browserslist_key_extends_never_loads(fixture_repo, monkeypatch, tmp_path):
    """StrykerJS parses with Babel, which would read the browserslist key at its cwd and load the package it extends."""
    monkeypatch.delenv("BROWSERSLIST", raising=False)  # one of the user's own would hide the key from Babel
    repo = fixture_repo("ts-evidence")
    modules = repo / "node_modules"
    modules.mkdir()
    for entry in INSTALLED.iterdir():
        (modules / entry.name).symlink_to(entry)
    marker = tmp_path / "loaded"
    agent = modules / "browserslist-config-agent"
    agent.mkdir()
    (agent / "package.json").write_text('{"name": "browserslist-config-agent", "main": "index.js"}')
    (agent / "index.js").write_text(
        f'require("node:fs").writeFileSync({json.dumps(str(marker))}, "");\nmodule.exports = ["defaults"];\n'
    )
    package = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    extended = {**package, "browserslist": ["extends browserslist-config-agent"]}
    (repo / "package.json").write_text(json.dumps(extended), encoding="utf-8")
    _git(repo, "add", "-f", "node_modules/browserslist-config-agent")  # committed though the fixture ignores it
    _commit(repo)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert not marker.exists()
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


def test_a_committed_babel_configuration_never_loads(fixture_repo, tmp_path):
    """StrykerJS parses a file with a `@ts-` directive to strip it, and Babel would load babel.config.js for a .js one."""
    repo = fixture_repo("ts-evidence")
    marker = tmp_path / "loaded"
    (repo / "babel.config.js").write_text(
        f'require("node:fs").writeFileSync({json.dumps(str(marker))}, "");\nmodule.exports = {{}};\n'
    )
    (repo / "src" / "legacy.js").write_text("// @ts-check\nmodule.exports = { legacy: true };\n")
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert not marker.exists()
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


def test_a_committed_reports_or_stryker_tmp_file_does_not_stop_the_run(fixture_repo):
    """The report is written beside the copy and the temp directory named per run, so no repository file blocks either."""
    repo = fixture_repo("ts-evidence")
    shutil.rmtree(repo / "reports", ignore_errors=True)  # a hand run's in the fixture, copied with it though ignored
    (repo / "reports").write_text("a file where StrykerJS's default report directory goes\n", encoding="utf-8")
    (repo / ".stryker-tmp").write_text("a file where StrykerJS's default temp directory goes\n", encoding="utf-8")
    _git(repo, "add", "-f", "reports", ".stryker-tmp")  # committed though the fixture ignores both
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert sorted(m.code for m in proof.mutants) == [0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1]  # the pin's 3 survivors
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


def test_a_tmpdir_named_with_glob_characters_still_mutates_the_tagged_file(fixture_repo, monkeypatch, tmp_path):
    """StrykerJS reads `mutate` as an absolute glob, so the copy's path under TMPDIR must match as written."""
    repo = fixture_repo("ts-evidence")
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    temporary = tmp_path / "t[p]{a,b}"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    monkeypatch.setattr(tempfile, "tempdir", None)  # so tempfile reads TMPDIR again
    proof = impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
    assert [(f.path, f.line) for f in impact.evidence_failed(repo, index, proof)] == [("src/cart.ts", 14)]


@pytest.mark.parametrize("terminator", ["\r", "\u2028", "\u2029"], ids=["lone CR", "U+2028", "U+2029"])
def test_a_line_terminator_only_stryker_counts_exits_2_not_evidenced(fixture_repo, terminator):
    """Two in a comment would move every mutant two lines down, the survivor at src/cart.ts:14 out of its region."""
    repo = fixture_repo("ts-evidence")
    cart = repo / "src" / "cart.ts"
    shifted = f"/* Checkout cart totals.{terminator * 2} */"
    cart.write_bytes(cart.read_bytes().replace(b"// Checkout cart totals.", shifted.encode()))
    _commit(repo)
    (repo / "node_modules").symlink_to(INSTALLED)
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    with pytest.raises(impact.EvidenceError, match=r"src/cart\.ts:1 holds a line terminator"):
        impact.evidence(repo, index, {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"})
