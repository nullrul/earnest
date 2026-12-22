# Jest coverage tasks

## 1. Behaviour first

- [x] 1.1 Behaviour — Add the twelve [new cases](specs/evidence-check/spec.md) to the feature.
  Verify their titles and direct IDs and preserve the nineteen inherited links.
- [x] 1.2 Behaviour — Run the steps against disposable projects through `earnest lint` and
  `earnest check` with a recording offline judge. Exercise each outcome before implementation.
  Keep the protocol fixture distinct from the [required real exit](proposal.md#exit-scenario).
  Confirm failures for missing Jest support and a failing exit when real tooling is unavailable.

## 2. Original cases, coverage and mutations

- [x] 2.1 Unit — Exercise TypeScript and TSX comments, nested templates, regular expressions,
  division, long files, mixed endings, same-line and multiline declarations in the adapter tests.
  Verify static positions, ignored text and initial failures.
- [x] 2.2 Unit — Check individual body events, file and case identity, stale or aggregate reports,
  absent tooling, ambiguous maps, skips, hook errors, retries and interruption during launch.
  Verify failures at the missing runner.
- [x] 2.3 Unit — Check measured and unmeasured cases, duplicate feature claims across runners,
  binding edits, owner-specific tool versions and mixed evidence. Exercise current and stale
  entries with a missing campaign, an empty inventory and a survivor before an error. Verify red.
- [x] 2.4 Integration — At the CLI and runner boundary check cold and warm outcomes, both orders,
  a shared declaration, unloaded code, shifted multiline spans, nested and short-circuit arms,
  setup and helper exclusions, same titles across files, omitted steps and changed versions.
  Check the real tool switch and confirm the missing support.
- [x] 2.5 Integration — Exercise the [cart controls](specs/evidence-check/spec.md#scenario-only-the-owning-jest-cases-can-detect-a-typescript-mutation)
  and opposite mixed-language misses. Include zero eligible changes, missing results, excluded
  targets, malformed inputs, assertion versus runtime errors, and the supervisor’s observed
  outcomes. Verify red with the current runner.
- [x] 2.6 Read comments and declarations without running project tools. Retain the locations
  in the index. Pass the adapter checks including the earlier TypeScript controls.
- [x] 2.7 Resolve original spans, body hits and mutation sites from case counters. Check
  line endings and multiline arms against the independent original-line exercise.
- [x] 2.8 Implement the event observer, awaited feature binding and serial bridge. Reconcile
  hook, body and Jest results including failed calls. Check the real raw records in both orders.
- [x] 2.9 Validate the current input and response binding in the Python runner. Verify versions,
  clean failures, one process group per invocation and interruption handling with the unit checks.
- [x] 2.10 Combine measured hits, declaration context, mandatory cases and rendered examples.
  Prove each unmet case blocks the command before judgement, reuse and mutation in cold and warm runs.
- [x] 2.11 Run the independently planned TypeScript mutations on disposable copies with the exact
  linked cases. Check the expected operator inventory, triggered assertions, surviving sites
  and inconclusive results in the cart and failure controls.
- [x] 2.12 Reconcile campaigns per owner, retaining only complete current credit and checking
  manifest and binding changes during lint. Verify mixed-language outcomes, absent mutmut in
  a Jest-only lint and unchanged Python-only records.
- [x] 2.13 Update the CLI help and README with prerequisites, supported cases, the real command
  and limitations. Verify the documented command, real failure cases and warm call counts.
- [x] 2.14 Compare the checkout and unpacked wheel against all tracked package files and the
  real Jest controls, including mixed evidence and the earlier cart test. Record matching
  commands and outcomes separately from ordinary protocol checks.

- [x] 2.15 Integration — Run an owner's cases alone and unchanged before the first change, so a case that
  depends on another test cannot count as a detection.
- [x] 2.16 Integration — Stop on retries, overlapping bodies, `test.concurrent` and `test.failing`. Keep a hook's
  snapshot mismatch apart from the body and measure code after a module that throws while it loads.
- [x] 2.17 Integration — Refuse a test below a tag that is registered through another name or a helper, also when
  the helper's own `test.skip` call stands above the tag.
- [x] 2.18 Integration — Count an assertion only from a test file or a test helper folder. Treat one from
  production TypeScript or JavaScript, or one without a project frame, as a runtime error.
- [x] 2.19 Unit and integration — Read `fit` as the code's own function in a file that declares or imports it.

## 3. Definition of done

- [x] 3.1 Run all thirty-one delta scenarios including the [real exit](proposal.md#exit-scenario).
  Show commands, output, exit codes and distinct observations for the final inputs.
- [x] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [x] 3.3 Match each effective scenario by ID and title to one passing BDD case and check
  every requirement and implementation location.
- [x] 3.4 Review independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification checks on the corrected diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [x] 3.6 Record recurring lessons and their controls or record none. Verify all tasks are checked.

## Verification record

Every result below is for [`9807dbc`](https://github.com/nullrul/earnest/commit/9807dbc89dfc574c660062954ea6864dd89c9ccd) on 2026-12-22 unless a row says
otherwise. The scripted `node` checks the protocol. Only runs with `EARNEST_TEST_REAL_JEST=1` start the real Jest
packages, which were the versions in the [proposal](proposal.md#exit-scenario) under Node 22.24.0. The judge was an
offline stub in every run.

### Checks that fail without the implementation

The record of the original red runs was not kept, so they were repeated afterwards. The tests of `9807dbc` were laid over
the tree of the planning commit `46d7d2d`, which has no Jest runner, in a separate folder.

| Test module, with the scripted `node` | Result | Exit |
| --- | --- | --- |
| `tests/steps/test_jest_coverage.py` | 12 failed: the requirements stay traced | 1 |
| `tests/integration/test_jest_coverage.py` | import error: no `jest_runner` | 2 |
| `tests/unit/test_jest_runner.py` | import error: no `jest_runner` | 2 |
| `tests/unit/test_jest_evidence.py` | import error: no `jest_runner` | 2 |
| `tests/unit/adapters/test_typescript.py` | 109 failed, 42 passed, 1 deselected | 1 |

The deselected case is `test_a_long_line_of_unclosed_slashes_is_read_in_linear_time`. A run that included it did not end
within ten minutes on the old reader and was stopped. With the real switch set and an empty toolchain folder, the exit
scenario at `9807dbc` fails with exit 1 and names the eight missing packages. It does not skip.

### Focused checks

Run from the repository root. `/tmp/ts` holds the example's toolchain.

```bash
export EARNEST_TEST_JEST_ROOT=/tmp/ts
T=packages/earnest/tests
EARNEST_TEST_REAL_JEST=1 uv run --project packages/earnest pytest $T/steps/test_jest_coverage.py -k two_jest_cases_share_one_original_typescript_line_and_each_owns_only_its_branch
EARNEST_TEST_REAL_JEST=1 uv run --project packages/earnest pytest $T/steps/test_jest_coverage.py
EARNEST_TEST_REAL_JEST=1 uv run --project packages/earnest pytest $T/integration/test_jest_coverage.py
uv run --project packages/earnest pytest $T/steps/test_jest_coverage.py
uv run --project packages/earnest pytest $T/integration/test_jest_coverage.py
uv run --project packages/earnest pytest $T/unit/test_jest_runner.py $T/unit/test_jest_evidence.py $T/unit/adapters/test_typescript.py
uv run --project packages/earnest pytest $T/steps/test_evidence_check.py $T/steps/test_bdd_evidence.py $T/steps/test_bdd_mutations.py $T/steps/test_current_evidence.py
make lint
```

| Check | Summary | Exit |
| --- | --- | --- |
| Exit scenario, real Jest | 1 passed, 11 deselected in 11.37s | 0 |
| All 12 new scenarios, real Jest | 12 passed in 84.43s | 0 |
| Integration, real Jest | 91 passed in 176.54s | 0 |
| All 12 new scenarios, scripted | 12 passed in 32.98s | 0 |
| Integration, scripted | 54 passed, 37 skipped in 9.82s | 0 |
| Runner, evidence and reader units | 280 passed in 23.55s | 0 |
| Step modules with the 19 inherited scenarios | 24 passed in 147.26s | 0 |
| `make lint`: ruff, format, mypy and vulture | no issues | 0 |

The 37 skipped cases are those that need the real packages. All of them pass in the real run.

The exit scenario asserts lines 4 and 5 of `src/sign.ts` for both tests, 6 for one and 8 for the other, in either order. It also
asserts the two judged regions, four questions and then none, and four observations in each report.

### Full suite

The full suite ran in normal CI and not locally. The [branch run](https://github.com/nullrul/earnest/actions/runs/51064510212)
and the [pull request run](https://github.com/nullrul/earnest/actions/runs/51064522522) of `9807dbc` both succeeded. Each
passed 2057 tests with 37 skipped and 95% reported coverage, Python lint with type checks, documentation lint and the
package build. CI has no Jest packages, so it runs the scripted protocol only.

### Checkout, wheel and documented commands

`uv build` gave a wheel and a source distribution. All 26 tracked package files, the three Node files among them, are byte for byte
the same in both. With the unpacked wheel first on `PYTHONPATH`, the real runs gave the same outcomes as the checkout: 12
scenarios and 91 integration cases passed, exit 0 each. These include the cart controls and the mixed Python and TypeScript evidence.

The TypeScript example of the [README](/README.md#check-typescript-with-jest) was written to a new project folder with real Jest.

| Command there | Result | Exit |
| --- | --- | --- |
| `uv run --project … earnest check`, twice | evidenced both times | 0, 0 |
| `uv tool install …`, then `earnest check` | evidenced | 0 |
| `earnest check` without `node` on the path | names the missing `node` | 2 |
| `earnest lint` | evidenced, from files alone | 0 |
| `earnest check` with the branch broken | names the failed test and scenario, traced | 1 |

The scenarios and `test_cold_and_warm_checks_measure_and_challenge_the_same_code` count the warm judge calls: four, then none.

### Review

Two reviews found the defects of tasks 2.15 to 2.19. Commits `8c3d3dc` and `9807dbc` fix them, with a test for each. A
third review read the diff between those commits and ran 27 disposable projects with real Jest. It found no
further defect that blocks. Three limits remain:

- An assertion that production code raises with no frame of its own counts when the test awaits it. Runs confirmed the
  [README's wording](/README.md#check-typescript-with-jest): an awaited `promise.then(assert.ok)` counts, a returned one
  is a runtime error, and a production `return assert.rejects(...)` counts both ways. Jest's stack shows the test's `await`
  as an ordinary frame, so the two cannot be told apart.
- Jest keeps 100 stack frames. A skipped test that a helper registers below a tag through more calls than that goes
  unnoticed. 40 nested calls were refused and 150 were not.
- The detection rule name stayed `executed-operators-v2` when `9807dbc` tightened what counts as an assertion. Only a
  record saved with the unreleased `8c3d3dc` could keep an older pass.

### OpenSpec verification

The `openspec-verify-change` skill is not available in this environment. Its three dimensions were checked by hand.
`openspec validate --all --strict` with OpenSpec 2.2.0 passed 10 of 10 items with exit 0.

| Dimension | Evidence |
| --- | --- |
| Completeness | 3 modified requirements, 31 delta scenarios, all 27 tasks checked at close |
| Correctness | 3 of 3 requirements mapped, 31 of 31 scenarios match one BDD case by ID and title, all passing |
| Coherence | The three runtime paths, the layers and the scope match the design |

| Requirement | Implementation | Passing scenarios |
| --- | --- | --- |
| [`earnest-req-4`](specs/evidence-check/spec.md#requirement-surviving-mutants-are-findings) | [`campaign`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L646-L678), [`_alone`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L681-L694), [`_challenge`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L697-L703), [`isAssertion`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_environment.cjs#L44-L50), [`BinaryExpression`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_source.cjs#L430-L457), [`gather`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L532-L587), [`_jest_campaign`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L604-L617), [`evidence_failed`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L1011-L1020) | 8 |
| [`earnest-req-5`](specs/evidence-check/spec.md#requirement-evidence-holds-until-the-code-or-its-tests-change) | [`identity`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L137-L159), [`_KeyInputs`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L1155-L1234), [`keys`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L1260-L1288), [`_current_tool`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L1315-L1331), [`entries`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L1023-L1051), [`_lint`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/cli.py#L225-L231) | 6 |
| [`earnest-req-33`](specs/evidence-check/spec.md#requirement-every-required-case-passes-with-current-evidence) | [`declarations`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/adapters/typescript.py#L467-L497), [`required_cases`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L290-L310), [`_declared_ids`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L149-L162), [`discover`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/coverage.py#L77-L126), [`_jest_executions`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/coverage.py#L148-L174), [`_jest_regions`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/coverage.py#L191-L200), [`_unresolved`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/coverage.py#L203-L211), [`run`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L243-L278), [`_Reader`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_runner.py#L361-L611), [`reconcile`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_bridge.cjs#L71-L93), [`EarnestEnvironment`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_environment.cjs#L62-L264), [`attribute`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/jest_source.cjs#L561-L582), [`validate`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/evidence.py#L424-L469), [`_check`](https://github.com/nullrul/earnest/blob/9807dbc89dfc574c660062954ea6864dd89c9ccd/packages/earnest/src/earnest/cli.py#L291-L337) | 17 |

The 12 new scenarios are in `jest_coverage.feature`. The 19 inherited ones are in `evidence_check.feature` (7),
`current_evidence.feature` (7), `bdd_evidence.feature` (3) and `bdd_mutations.feature` (2). `earnest lint --change
openspec-only-11-jest-coverage` returned 0 with 41 traced requirements and no finding.

The code was compared with the [runtime paths](design.md#runtime). Lint computes keys from files and starts no process.
Check binds the obligations, runs each applicable runner once, validates, and only then judges and changes code. Tool versions
are checked again before judgement, before the campaign and before the record is written. Each crossing in the
[layer review](design.md#layer-review) still makes a decision or a conversion, and no pass-through layer was added. The design and
the [architecture](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md) name the two-way call between
evidence and the Jest runner. Every path changed since the plan is in the list below.

No critical issue or warning remains.

### Lessons

None.

## Scope paths

```json
[
  "openspec/changes/openspec-only-11-jest-coverage/.openspec.yaml",
  "openspec/changes/openspec-only-11-jest-coverage/proposal.md",
  "openspec/changes/openspec-only-11-jest-coverage/specs/evidence-check/spec.md",
  "openspec/changes/openspec-only-11-jest-coverage/design.md",
  "openspec/changes/openspec-only-11-jest-coverage/tasks.md",
  "openspec/changes/openspec-only-0-design/design/structure.md",
  "README.md",
  "packages/earnest/src/earnest/adapters/__init__.py",
  "packages/earnest/src/earnest/adapters/typescript.py",
  "packages/earnest/src/earnest/index.py",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/jest_runner.py",
  "packages/earnest/src/earnest/jest_bridge.cjs",
  "packages/earnest/src/earnest/jest_environment.cjs",
  "packages/earnest/src/earnest/jest_source.cjs",
  "packages/earnest/tests/features/jest_coverage.feature",
  "packages/earnest/tests/steps/test_jest_coverage.py",
  "packages/earnest/tests/jest_support.py",
  "packages/earnest/tests/fixtures/jest-runtime/node.py",
  "packages/earnest/tests/unit/adapters/test_typescript.py",
  "packages/earnest/tests/unit/test_jest_runner.py",
  "packages/earnest/tests/unit/test_jest_evidence.py",
  "packages/earnest/tests/integration/test_jest_coverage.py",
  "packages/earnest/pyproject.toml",
  "packages/earnest/uv.lock",
  "packages/earnest/tests/steps/test_evidence_check.py",
  "openspec/changes/openspec-only-0-design/design/architecture.md"
]
```
