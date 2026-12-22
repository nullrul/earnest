# Jest coverage tasks

## 1. Behaviour first

- [ ] 1.1 Behaviour — Add the twelve [new cases](specs/evidence-check/spec.md) to the feature.
  Verify their titles and direct IDs and preserve the nineteen inherited links.
- [ ] 1.2 Behaviour — Run the steps against disposable projects through `earnest lint` and
  `earnest check` with a recording offline judge. Exercise each outcome before implementation.
  Keep the protocol fixture distinct from the [required real exit](proposal.md#exit-scenario).
  Confirm failures for missing Jest support and a failing exit when real tooling is unavailable.

## 2. Original cases, coverage and mutations

- [ ] 2.1 Unit — Exercise TypeScript and TSX comments, nested templates, regular expressions,
  division, long files, mixed endings, same-line and multiline declarations in the adapter tests.
  Verify static positions, ignored text and initial failures.
- [ ] 2.2 Unit — Check individual body events, file and case identity, stale or aggregate reports,
  absent tooling, ambiguous maps, skips, hook errors, retries and interruption during launch.
  Verify failures at the missing runner.
- [ ] 2.3 Unit — Check measured and unmeasured cases, duplicate feature claims across runners,
  binding edits, owner-specific tool versions and mixed evidence. Exercise current and stale
  entries with a missing campaign, an empty inventory and a survivor before an error. Verify red.
- [ ] 2.4 Integration — At the CLI and runner boundary check cold and warm outcomes, both orders,
  a shared declaration, unloaded code, shifted multiline spans, nested and short-circuit arms,
  setup and helper exclusions, same titles across files, omitted steps and changed versions.
  Check the real tool switch and confirm the missing support.
- [ ] 2.5 Integration — Exercise the [cart controls](specs/evidence-check/spec.md#scenario-only-the-owning-jest-cases-can-detect-a-typescript-mutation)
  and opposite mixed-language misses. Include zero eligible changes, missing results, excluded
  targets, malformed inputs, assertion versus runtime errors, and the supervisor’s observed
  outcomes. Verify red with the current runner.
- [ ] 2.6 Read comments and declarations without running project tools. Retain the locations
  in the index. Pass the adapter checks including the earlier TypeScript controls.
- [ ] 2.7 Resolve original spans, body hits and mutation sites from case counters. Check
  line endings and multiline arms against the independent original-line exercise.
- [ ] 2.8 Implement the event observer, awaited feature binding and serial bridge. Reconcile
  hook, body and Jest results including failed calls. Check the real raw records in both orders.
- [ ] 2.9 Validate the current input and response binding in the Python runner. Verify versions,
  clean failures, one process group per invocation and interruption handling with the unit checks.
- [ ] 2.10 Combine measured hits, declaration context, mandatory cases and rendered examples.
  Prove each unmet case blocks the command before judgement, reuse and mutation in cold and warm runs.
- [ ] 2.11 Run the independently planned TypeScript mutations on disposable copies with the exact
  linked cases. Check the expected operator inventory, triggered assertions, surviving sites
  and inconclusive results in the cart and failure controls.
- [ ] 2.12 Reconcile campaigns per owner, retaining only complete current credit and checking
  manifest and binding changes during lint. Verify mixed-language outcomes, absent mutmut in
  a Jest-only lint and unchanged Python-only records.
- [ ] 2.13 Update the CLI help and README with prerequisites, supported cases, the real command
  and limitations. Verify the documented command, real failure cases and warm call counts.
- [ ] 2.14 Compare the checkout and unpacked wheel against all tracked package files and the
  real Jest controls, including mixed evidence and the earlier cart test. Record matching
  commands and outcomes separately from ordinary protocol checks.

## 3. Definition of done

- [ ] 3.1 Run all thirty-one delta scenarios including the [real exit](proposal.md#exit-scenario).
  Show commands, output, exit codes and distinct observations for the final inputs.
- [ ] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [ ] 3.3 Match each effective scenario by ID and title to one passing BDD case and check
  every requirement and implementation location.
- [ ] 3.4 Review independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification checks on the corrected diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [ ] 3.6 Record recurring lessons and their controls or record none. Verify all tasks are checked.

## Verification record

Keep the fixture, actual project toolchain, registered cases, hits, judge calls, observations
and owner-specific mutations distinguishable in the checks below.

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
