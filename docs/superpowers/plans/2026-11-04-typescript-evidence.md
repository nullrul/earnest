# M8 `typescript_evidence` Implementation Plan

Status: approved for implementation (2026-11-04). The one gating open question of the M8 section of `docs/design/03-implementation-plan.md`, where the fixture's Node, Jest and StrykerJS come from in `make test` and CI, was answered by the maintainer on 2026-11-04 (answer N1 below), and `02`'s L5 now records it. The scenarios below are copied into the M8 section of `docs/design/04-bdd-test-plan.md` and into the feature by Task 2.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** on a TypeScript fixture tested with Jest, `earnest check --evidence`, against the stub model:

- runs StrykerJS on the TypeScript files that hold an `impl` region of a traced requirement, leaving test selection to StrykerJS (D4);
- raises `earnest/evidence-failed` for a surviving StrykerJS mutant in a tagged region, and nothing for one outside every region;
- gives each requirement its level: evidenced when the run killed a mutant in its region and none survived there, judged otherwise.

The exit command `uv run pytest tests/steps/test_typescript_evidence.py` (from `packages/earnest/`) turns green at Task 5.

**Spec:** `03`, M8; `01`: Evidence rule, D4; `02`: `impact.py` in Module boundaries, L1, L4, L5.

## N1 Where Node, Jest and StrykerJS come from (APPROVED 2026-11-04)

Question (`03`, M8): where the fixture's Node, Jest and StrykerJS come from in `make test` and CI, which L5 of `02` kept out of the package's tests.

Answer, the maintainer's decision of 2026-11-04:

- The fixture commits a `package.json` and a `package-lock.json` with exact versions, installed with `npm ci`.
- `make test` in `packages/earnest/` runs `npm ci` in the fixture before pytest.
- CI's `test-python` job adds `actions/setup-node` before `make test`.
- The feature fails, never skips, when Node or the fixture's packages are missing.
- `node_modules/`, `.stryker-tmp/` and `reports/` are ignored by Git.

Pinned versions, checked on Node 26.12.1 and npm 11.20.0 by the spike of 2026-11-04:

| Package | Version | Engines |
| --- | --- | --- |
| `@stryker-mutator/core` | 10.1.1 | node >=22 |
| `@stryker-mutator/jest-runner` | 10.1.1 | node >=22, peer core 10.1.1 |
| `jest` | 30.5.2 | node ^18.14, ^20, ^22 or >=24 |
| `ts-jest` | 29.4.15 | peer jest ^29 or ^30, typescript >=4.3 <7 |
| `typescript` | 5.9.3 | the newest 5.x; ts-jest rejects 7 |
| `@types/jest` | 30.0.0 | none |

CI pins `node-version: '24'`, an LTS line that every engine range above accepts.

## The StrykerJS run, as the spike ran it

- **Shape:** the mutmut run's. `impact.evidence` copies `git.work_tree_files(root)` into a temporary directory, as now. For the TypeScript files it adds one symlink, `<copy>/node_modules` to the resolved `<root>/node_modules`, since Git ignores `node_modules` and the copy never holds it. It runs `node <root>/node_modules/@stryker-mutator/core/<bin> run <config>` through `impact._run` in the copy, with `MAP_TIMEOUT` and `_environment()`. `<bin>` is the `bin.stryker` entry of that `package.json`, `./bin/stryker.js` in 10.1.1. StrykerJS builds its own sandbox under `<copy>/.stryker-tmp-<hex>`, a random name per run, symlinks the same `node_modules` into it, and writes `<copy>/../mutation.json`, beside the copy. Nothing is written to the work tree, and Earnest's only write stays `.earnest/`.
- **Configuration:** Earnest owns it, as it owns mutmut's. `<config>` is a JSON file written beside the copy, not in it, and passed as the config-file argument of `stryker run` (StrykerJS 10.1.1 has no `--configFile` flag), so StrykerJS reads none of the repository's `stryker.config.*`, `stryker.conf.*` or dotted variants; it never reads a `package.json` key. Its fixed content is `testRunner: "jest"`, `jest: {enableFindRelatedTests: false}`, so the initial test run runs the whole suite and any failing Jest test fails it, `plugins: ["@stryker-mutator/jest-runner"]`, by name, since the default `@stryker-mutator/*` imports every package installed there, `appendPlugins: []`, `checkers: []`, `incremental: false`, `reporters: ["json"]`, `timeoutMS: 60000`, so a loaded machine seldom times a mutant out, and `mutate`, the tagged TypeScript files with each glob character as `?`, plus `jsonReporter.fileName`, the absolute path beside the copy, and `tempDirName`, `.stryker-tmp-<hex>`; `timeoutFactor` and ignore patterns stay at StrykerJS's defaults. No repository setting passes through, so Jest finds its own configuration from the copy's root (`shortcut:` pass `jest.configFile`, `jest.projectType` and `tsconfigFile` when a repository needs them). StrykerJS's own process, not its workers, starts with a preload that binds its logging server to `localhost` and gives its instrumenter a `@babel/core` whose `parseAsync` and `parseSync` pass `babelrc: false`, `configFile: false` and `browserslistConfigFile: false`, so Babel reads no Babel or browserslist configuration of the repository (a `shortcut:`: only those two calls are wrapped). A tagged TypeScript file the report gives no mutant of, such as one under a directory StrykerJS always ignores, exits 2 after the run, and so does one StrykerJS makes no mutant of, such as a file of constants (a `shortcut:`). The trust model is the Evidence rule's in `01-logic-design.md`.
- **Result format:** the `mutation-testing-report-schema` JSON that the M5 reader already parses. File keys are relative to the copy (`src/cart.ts`), and `location.start.line` is 1-based.
- **Status to code:** each StrykerJS mutant becomes an `impact.Mutant` whose `code` is the mutmut code of the same reading, so `_surviving`, `_killed` and `_mutant_findings` serve both tools unchanged:

| StrykerJS status | Reading | `code` |
| --- | --- | --- |
| `Survived` | survived | `0` |
| `NoCoverage` | no tests | `33` |
| `Killed` | killed | `1` |
| `Timeout` | timed out: no verdict, since a slow machine times out a mutant the tests let survive; like `RuntimeError`, one that changes a line of a tagged region exits 2 naming the mutant and its `file:line`, so does one that loops forever there (a `shortcut:`), and one outside every tagged region is passed over | `-3` |
| `CompileError` | invalid, neither a survivor nor a kill (StrykerJS leaves it out of its score); a type-invalid mutant is routine in TypeScript | `34` |
| `Ignored` | kept from the tests by a `// Stryker disable` comment (Earnest's configuration sets no ignorer), so the run is incomplete and exits 2 naming the mutant and its `file:line` | `-2` |
| `RuntimeError` | errored: no test gave a verdict, so one that changes a line of a tagged region makes the run incomplete and exits 2 naming the mutant and its `file:line`; one outside every tagged region is passed over | `-1` |
| `Pending` | not checked: the run is incomplete | `None` |
| any other | the reader raises `EvidenceError` | none |

- **Key:** a StrykerJS mutant's `key` is `<mutatorName>#<id>`, such as `EqualityOperator#9`, which the `evidence-failed` message names.

- **Tool and key:** the tool of a requirement's evidence key is that of the files its `impl` regions sit in: `mutmut <version>` for `.py`, `StrykerJS <version>` for `.ts`, `.tsx`, `.mts` and `.cts`, the version read from `<root>/node_modules/@stryker-mutator/core/package.json`; both, joined by ` + ` in sorted order, for a requirement with regions in both. `Evidence.tool` stays a `str`, the mutmut tool, `""` when mutmut had nothing to run; a new `Evidence.stryker: str | None = None` names StrykerJS when it ran. `keys` reads the same per requirement, so a held TypeScript entry is current exactly while the installed StrykerJS and the regions are unchanged.
- **Preconditions, each an `EvidenceError` (exit 2), checked in this order only when there are TypeScript files to mutate:** `node` not on the PATH (`evidence: node is not on the PATH, so StrykerJS cannot run`); no `<root>/node_modules/@stryker-mutator/core/package.json` (`evidence: StrykerJS is not installed in <root>: run npm ci`); a path Git lists under a `node_modules` directory, in any case and at any depth, an installed but unignored one too (`evidence: Git lists <dirs>, which StrykerJS would take for installed packages`, a `shortcut:`), checked after `node` and before the package; a major other than `STRYKER_MAJOR = "10"`; a run that times out; a non-zero exit or a report that cannot be read.
- **The Python side unchanged:** the mutmut version check, the pytest suite and mutmut run exactly as in M5 whenever there are Python files to mutate or no TypeScript ones. So a repository with no TypeScript `impl` region needs no Node, and a TypeScript-only repository needs neither mutmut nor pytest.
- **Failing Jest tests:** `tagged_tests` reads Python test files only, so the run does not tell a tagged failing Jest test from an untagged one. Earnest runs Jest on the copy before StrykerJS, and any failing Jest test exits it non-zero, so the check exits 2; StrykerJS's own initial test run would miss a test under a directory its sandbox leaves out, such as `.next`. `shortcut:` a failing tagged Jest test is not reported as `evidence-failed` at its tag; add a Jest JUnit read when a repository needs it.
- **Timing:** about 15 s per run on the fixture, 11 mutants.

## Fixture: `tests/fixtures/ts-evidence/`

Plain files, committed into `tmp_path` by `fixture_repo("ts-evidence")` as the other fixtures are. `node_modules` would be copied per scenario at several hundred megabytes, so `_OVERLAYS` in `tests/conftest.py` gains `node_modules`, and the step that builds the repository symlinks `<repo>/node_modules` to the fixture's installed one. The fixture's own `.gitignore` lists `node_modules` with no trailing slash, since a pattern ending in `/` matches only a directory and Git would list the symlink as untracked; with the symlink ignored, `git status` stays clean, as the spike confirmed.

| Path under `tests/fixtures/ts-evidence/` | Content |
| --- | --- |
| `package.json`, `package-lock.json` | the six pinned devDependencies; the lock from `npm install` |
| `.gitignore` | `node_modules`, `.stryker-tmp`, `reports` |
| `jest.config.js` | `preset: "ts-jest"`, `testEnvironment: "node"`, `roots: ["<rootDir>/tests"]` |
| `stryker.config.json` | `testRunner: "jest"`, `coverageAnalysis: "perTest"`, for a hand run; Earnest's run never reads it |
| `requirements.md` | `tenet~honest-checkout~1`, `goal~fair-cart~1`, `feat~cart~1` (`Needs: req`), `req~cart-total~1`, `req~free-shipping~1`; a full chain, so no structural finding |
| `src/cart.ts` | 15 lines below |
| `tests/cart.test.ts` | one tagged test per requirement, and an untagged test that calls `label` |
| `judge-verdicts.json` | `satisfied` for both questions of both requirements; already in `_OVERLAYS` |

`src/cart.ts`:

```ts
// Checkout cart totals.

export function label(name: string): string {
  return name.trim().toUpperCase();
}

// [impl->req~cart-total~1]
export function total(prices: number[]): number {
  return prices.reduce((sum, price) => sum + price, 0);
}

// [impl->req~free-shipping~1]
export function freeShipping(amount: number): boolean {
  return amount >= 50;
}
```

The spike's results (StrykerJS 10.1.1, 11 mutants, 8 killed, 3 survived):

| Line | Mutants | Result | Region | Reading |
| --- | --- | --- | --- | --- |
| 3 | `BlockStatement` | killed | none | none |
| 4 | `MethodExpression` (two) | survived | none, above the first tag | raises nothing: the region filter |
| 8 | `BlockStatement` | killed | `req~cart-total~1` | none |
| 9 | `ArrowFunction`, `ArithmeticOperator` | killed | `req~cart-total~1` | evidences it |
| 13 | `BlockStatement` | killed | `req~free-shipping~1` | none |
| 14 | `ConditionalExpression` (two), `EqualityOperator` | killed | `req~free-shipping~1` | none |
| 14 | `EqualityOperator` (`>=` to `>`) | survived | `req~free-shipping~1` | `evidence-failed`, an error |

Without an intent every finding is at position current, so the check exits 1. With `--judge` alone the only finding is `judge-uncalibrated`, at `.earnest/assessment.json` line 1.

## Scenarios

Task 2 copies these verbatim into `04` and `tests/features/typescript_evidence.feature`.

```gherkin
Feature: TypeScript evidence
  Against the stub model, on a TypeScript repository tested with Jest, the
  coding agent learns from the check which tagged regions hold a surviving
  StrykerJS mutant and which level each requirement reaches (SC3 for
  TypeScript).

  Scenario: Against the stub model the evidence check reports a surviving StrykerJS mutant in a tagged region (SC3)
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    When the coding agent runs earnest check --evidence
    Then the SARIF log holds exactly these findings:
      | rule                       | file                     | line | level   |
      | earnest/judge-uncalibrated | .earnest/assessment.json | 1    | warning |
      | earnest/evidence-failed    | src/cart.ts              | 14   | error   |
    And the SARIF log holds no finding at "src/cart.ts" line 4
    And the check exits non-zero

  Scenario: Each TypeScript requirement lands at exactly one trace level (SC3)
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    When the coding agent runs earnest check --evidence
    Then the SARIF log gives each requirement one trace level:
      | requirement         | level     |
      | req~cart-total~1    | evidenced |
      | req~free-shipping~1 | judged    |
    And the summary leads with "traced 100%, judged 100%, evidenced 50%; requirements: 2"

  Scenario: Without Node on the PATH the evidence check cannot run
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    And Node is not on the PATH
    When the coding agent runs earnest check --evidence
    Then the check exits with code 2, with empty stdout
    And the check says "node is not on the PATH"
```

The Given step fails, never skips, when `node` is not on the PATH or `tests/fixtures/ts-evidence/node_modules/@stryker-mutator/core/package.json` is missing, and says to run `npm ci` there (`make test` does). "Node is not on the PATH" sets `PATH` to a new directory under `tmp_path` that holds only a symlink to `shutil.which("git")`, since Homebrew puts `git` and `node` in one directory, and asserts that `node` is not found there.

## Tasks

| Task | Content | Depends on | Owns |
| --- | --- | --- | --- |
| 1 | The fixture, installed with `npm install` | none | `tests/fixtures/ts-evidence/**` |
| 2 | `04`'s M8 section, the feature, the step module, `_OVERLAYS` | none | `docs/design/04-bdd-test-plan.md`, `tests/features/typescript_evidence.feature`, `tests/steps/test_typescript_evidence.py`, `tests/conftest.py` |
| 3 | The StrykerJS run, the reader's `Mutant`s, the per-requirement tool, unit tests | none | `src/earnest/impact.py`, `src/earnest/cli.py` (help text), `tests/unit/test_impact.py`, `tests/unit/stryker-report.json` |
| 4 | `npm ci` in `make test`, `setup-node` in CI, the build notes | none | `packages/earnest/Makefile`, `.github/workflows/ci.yml`, `README.md`, `CLAUDE.md` |
| 5 | The integration test pinning the 11 results; the exit command and `make test` green | 1 to 4 | `tests/integration/test_typescript_evidence.py` |

Paths are under `packages/earnest/` unless they start at the repository root. Tasks 1 to 4 run concurrently; the exit command is red until Task 5. The demo and the review loop are separate phases.

**Regression:** after every task, `uv run pytest --ignore=tests/steps/test_typescript_evidence.py` in `packages/earnest/` stays green, and `make -C packages/earnest lint` passes (ruff, `ruff format`, `mypy --strict`, vulture at 80).
