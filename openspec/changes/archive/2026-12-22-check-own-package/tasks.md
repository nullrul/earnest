# Own package tasks

## 1. Behaviour first

- [x] 1.1 Behaviour: add `own_package.feature` with four scenarios and their steps. Check: all fail before the change.
  Red: 4 failed, with exit 2 because `work.feature` was not found below the package folder.
- [x] 1.2 Unit: measure a copy of Earnest whose tests run nothing. Check: it fails before the change.
  Red: both empty cases had hits in `src/earnest/pytest_runner.py`, with and without `PYTHONPATH`.

## 2. Build

- [x] 2.1 Move the callbacks to `pytest_observer.py` and load a private copy. Check: 1.2 passes.
- [x] 2.2 Add `earnest.toml`, run pytest and mutmut in its folder and name results from the top. Check: 1.1 passes.
- [x] 2.3 Configure this repository. Check: a reduced copy in its real layout reaches the evidence gate.

## 3. Documentation

- [x] 3.1 Describe the setting and its limits in `README.md` and `CLAUDE.md`. Check: `make lint-file` passes on each.

## 4. Definition of done

- [x] 4.1 Run every scenario including the [exit scenario](proposal.md#exit-scenario). See the
  [record](#verification-record).
- [x] 4.2 Pass all tests, lint, type checks and the build.
  CI on commit `3113345` passed in the [push run](https://github.com/nullrul/earnest/actions/runs/51146137318) and the
  [PR run](https://github.com/nullrul/earnest/actions/runs/51146158755): 2186 tests passed, 38 skipped, 95% coverage,
  with lint, type checks and the build.
- [x] 4.3 Match every spec scenario of the change by ID and title to a passing BDD case.
- [x] 4.4 Review the diff for defects and simplify it. Fix every finding.
- [x] 4.5 Run `openspec-verify-change` on the final diff, or its checks by hand if it is unavailable.
  Checked by hand: IDs, titles, runtime path and strict validation.
- [x] 4.6 Record recurring lessons, or record none. The rule to keep the observer free of Earnest is in `CLAUDE.md`.

## Verification record

Run on 2026-12-22 from the repository root, on the uncommitted working tree, with the offline stub judge.

| Check | Summary | Exit |
| --- | --- | --- |
| `tests/steps/test_own_package.py` | 4 passed | 0 |
| `tests/unit/test_own_package.py` | 12 passed | 0 |
| Trial run 1, real layout, tests of commit `fe4d034` | Gaps in 4 requirements, before: feature file not found | 1, before 2 |
| Trial run 2, observer inside the subject, same tests | The same 4 gaps, before: passed the gate to the judge | 1, before 2 |
| Trial run 7, a tagged test that runs nothing | Its gap, before: passed the gate to the judge | 1, before 2 |
| Runs 1 and 2 with today's tests, which run production code | Pass the gate, and the empty stub has no answer | 2 |

## 5. Fixes after the independent review of commit 457f650

The tests are in `tests/unit/test_own_package.py`. Those of the new behaviour failed before the fixes. The first red run
of 5.5 failed on a wrong stub path, so a separate run of commit `457f650` confirmed that it asked the judge.

- [x] 5.1 Refuse a collected case outside the test folder. Check: a namesake with a passing body stops with exit 2.
- [x] 5.2 Leave out `mutants/` in the test folder. Check: an old kill there no longer hides a surviving mutant.
- [x] 5.3 Read the setting before Jest and refuse a linked `earnest.toml`, also a dangling one. Check: both stop.
- [x] 5.4 Refuse pytest settings above the named folder with a clear message. Check: the message names file and folder.
- [x] 5.5 Refuse code outside the folder before the judge is asked. Check: the judge is never called.
- [x] 5.6 State in the requirement, the design and the README that the project's own pytest hooks count. No new mechanism.

Run on 2026-12-22 on the uncommitted working tree:

| Check | Summary | Exit |
| --- | --- | --- |
| `tests/unit/test_own_package.py`, before the fixes | 10 failed, 15 passed | 1 |
| `tests/unit/test_own_package.py` | 25 passed | 0 |
| `tests/steps/test_own_package.py` and `tests/unit/test_bdd_runner.py` | 36 passed | 0 |
| Four related unit files and `tests/integration/test_coverage_regions.py` | 252 passed, 1 skipped | 0 |

## Scope paths

```json
[
  "openspec/changes/check-own-package",
  "openspec/specs/evidence-check",
  "earnest.toml",
  "README.md",
  "CLAUDE.md",
  "packages/earnest/pyproject.toml",
  "packages/earnest/src/earnest",
  "packages/earnest/tests"
]
```
