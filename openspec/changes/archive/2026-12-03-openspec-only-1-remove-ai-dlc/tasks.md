# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
keeps and loses.

## 1. Scenarios

- [x] 1.1 Behaviour: move `seeded-change` to `docs/` with its parent chain, delete its AI-DLC records and the `units/` and `task/` variants, and check that its own tests pass
- [x] 1.2 Behaviour: add the `pytest_bdd_apply_tag` hook, and give the seven spec scenarios in `trace_check`, `judge_check` and `evidence_check` their ID tags, titles and new expectations. Run them and record which fail, each because earnest still gives positions, stages or the uncalibrated warning
- [x] 1.3 Behaviour: update the paths in the other scenarios that stay, delete the uncalibrated-judge scenario, and delete `stage_status`, `unit_status`, `task_change` and `calibration_gate` with their steps, integration tests and the `calibration-dev` fixture. Check that pytest collects without an error

## 2. Command, plan and calibration

- [x] 2.1 Unit: sort the tests in `test_cli.py` and `test_judge.py` by the function they call, keep those of code that stays, and delete `test_plan.py`. Report the names of the deleted tests, grouped by the removed function they covered
- [x] 2.2 Delete `plan.py`, the removed commands and options, and the calibration code in `judge/`. Fold `_analyse` into `_check`. Check with `test_cli.py` and `test_judge.py`

## 3. Report and record

- [x] 3.1 Unit: in `test_reporter.py`, a finding has the level and message of its rule alone, and a version 1 record is read without its removed parts, keeps its answers, evidence and extra keys, and is written as version 2. See both fail
- [x] 3.2 Cut `reporter.py` to match. Check with `test_reporter.py`

## 4. Evidence

- [x] 4.1 Unit: rename `test_impact.py` to `test_evidence.py` and keep the tests of the evidence half
- [x] 4.2 Rename `impact.py` to `evidence.py`, cut the impact half and rename its `evidence` function to `gather`. Check with `test_evidence.py`

## 5. Leftovers in the shared modules

- [x] 5.1 Unit: cut the tests of the removed parameters and functions in `test_structural.py`, `test_adapters.py`, `test_git.py`, `test_index.py` and `test_conftest.py`
- [x] 5.2 Remove those parameters and functions. Check that `make lint` passes and that no function in `src/` is called only by tests, `stryker_survivors` aside, which was so before

## 6. Guidance

- [x] 6.1 Update the root `README.md`, `CLAUDE.md` and the `verify-earnest` skill to the one command, and delete the skill's plan and stage pages and the two `docs/demo/m6-calibrate` files. Check that each command the guidance names runs, and that `make lint-file` passes on each changed file
- [x] 6.2 Add to the spec rules in `openspec/config.yaml`: the ID line under each requirement and scenario heading, the same ID as a tag in the `.feature` file, and a `## Purpose` in the spec of a new capability. Check with `make lint-file` and `openspec validate`

## 7. Definition of done

- [x] 7.1 All BDD scenarios of this change have been run and are green, the exit scenario included, with the command, output and exit code shown
- [x] 7.2 All tests, lint and type checks pass
- [x] 7.3 Every spec scenario has a passing test
- [x] 7.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [x] 7.5 The `openspec-verify-change` skill has been run on the final diff, its critical issues and warnings are fixed, and the call paths match "Runtime" in [design.md](design.md)
- [x] 7.6 Learnings are recorded

## 8. Review fixes

- [x] 8.1 Unit: restore a test for each kept behaviour whose only test was deleted: a check with only warnings exits 0, a record that cannot be written exits 2 with empty stdout, only an edited file that earnest reads makes the tree dirty, and a failing test with an unknown ID stops `--evidence`. See each fail when its behaviour is broken
- [x] 8.2 Remove `Cache.id`, `Hunk.old_start` and the `None` case of `reporter.layers`, which nothing uses any more, and correct the docstring of `reporter.canonical`

## Scope paths

```json
[
  "packages/earnest/src/",
  "packages/earnest/tests/",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/",
  "docs/demo/",
  "openspec/config.yaml",
  "openspec/changes/",
  "openspec/specs/"
]
```
