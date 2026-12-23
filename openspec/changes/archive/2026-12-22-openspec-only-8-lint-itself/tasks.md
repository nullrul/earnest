# Self-lint tasks

## 1. Behaviour first

- [x] 1.1 Behaviour — Add the five [scenarios](specs/self-lint/spec.md) to `self_lint.feature` with their IDs and titles,
  and steps on copies of this repository. Confirm that each fails for the missing command.
  Red: 5 failed: no Make target, no CI step, a commit that went through and no script to borrow. Green: 5 passed.
- [x] 1.2 Integration — Check that `make lint-specs` prints what `earnest lint` prints and fails when it fails or cannot
  run, that `make lint` includes it, and that each open change is linted in turn. Tag `[itest->earnest-req-53]` and
  `[itest->earnest-req-54]`. Verify red.
  Red: 1 failed and 8 errors, because there was no script. Green: 9 passed.

## 2. Run the lint

- [x] 2.1 Add `scripts/lint-specs.sh` and the target `lint-specs`, and make `lint` depend on it. Pass 1.2.
- [x] 2.2 Add the hook `earnest-lint`, which always runs. Pass `earnest-scn-154`.
- [x] 2.3 Add the step to the CI job `lint-python`. Pass `earnest-scn-155`.

## 3. Documentation

- [x] 3.1 Describe the command in `README.md` and add its recipe to the `verify-earnest` skill. Run the recipe and lint
  each changed file.
  The recipe gave exit 0 on this repository and exit 2 with line 12 of the spec on the broken copy.
- [x] 3.2 Describe the command in `CLAUDE.md` (the approved roadmap row asks for aligned agent guidance).

## 4. Definition of done

- [x] 4.1 Run every scenario including the [exit scenario](proposal.md#exit-scenario). Show commands, output and exit
  codes. See the [record](#verification-record).
- [x] 4.2 Pass all tests, lint, type checks and the build.
  CI on commit `3113345` passed in the [push run](https://github.com/nullrul/earnest/actions/runs/51146137318) and the
  [PR run](https://github.com/nullrul/earnest/actions/runs/51146158755): 2186 tests passed, 38 skipped, 95% coverage,
  with lint, type checks, the build and the new step on GitHub's runner.
- [x] 4.3 Match every spec scenario of the change by ID and title to a passing BDD case.
- [x] 4.4 Review the diff for defects and simplify it. Add a task for each finding and fix it.
  - [x] 4.4.1 Apply open changes. Linting main alone gave 11 errors for this change's own tests.
  - [x] 4.4.2 Expect a repeated ID at its second place, where lint reports it.
  - [x] 4.4.3 Correct the number of fixture files in the skill's feature index from five to six.
- [x] 4.5 Run `openspec-verify-change` on the final diff, or its checks by hand if it is unavailable, and show the report.
  Checked by hand. See the [record](#openspec-verification).
- [x] 4.6 Record recurring lessons, or record none. See [lessons](#lessons).

## Verification record

Run on 2026-12-22 from the repository root, on the working tree of this change.

```bash
T=packages/earnest/tests
uv run --project packages/earnest pytest $T/steps/test_self_lint.py -k passes_on_this_repository_and_fails_on_a_copy_with_a_broken_id
uv run --project packages/earnest pytest $T/steps/test_self_lint.py $T/integration/test_self_lint.py
make lint-specs
```

| Check | Summary | Exit |
| --- | --- | --- |
| Exit scenario | 1 passed, 4 deselected | 0 |
| All scenarios and integration tests | 14 passed | 0 |
| `make lint-specs` on this repository | `findings: 0, errors: 0` | 0 |
| The same on a copy with `earnest-req-09` for `earnest-req-9` | `openspec/specs/spec-lint/spec.md:12: error earnest/near-miss` | 2 |

Each of these edits to the wiring made at least one test fail: a file filter on the hook in place of `always_run`,
`|| true` on the CI step, no `lint-specs` in `make lint`, a script that ignores a failure, one that lets a later change
hide an earlier failure, and one that also lints main while a change is open.

### OpenSpec verification

The `openspec-verify-change` skill is not available in this environment, so its checks were done by hand.

- Each of the 5 scenarios matches one BDD case by ID and title, and all pass. Both requirements have integration tests.
- `earnest lint --change openspec-only-8-lint-itself` exits 0 with no finding.
- `openspec validate --all --strict` with OpenSpec 2.2.0 exits 0 with 10 of 10 items.
- The code follows the [runtime path](design.md#runtime), and the callers share one target.

### Lessons

- The tests of an open change name IDs that main does not have yet. Any gate on this repository has to lint with the
  change applied.

## Scope paths

```json
[
  "openspec/changes/openspec-only-8-lint-itself",
  "openspec/changes/openspec-only-0-design",
  "Makefile",
  "scripts/lint-specs.sh",
  ".pre-commit-config.yaml",
  ".github/workflows/ci.yml",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest",
  "packages/earnest/tests"
]
```
