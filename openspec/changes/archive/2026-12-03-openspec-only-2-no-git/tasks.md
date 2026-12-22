# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
gets and loses.

## 1. Scenarios

- [x] 1.1 Behaviour: make `tests/conftest.py` copy a fixture as a plain folder and an overlay over it, with no Git repository. Check that the scenarios that use no override fail only because earnest still asks Git
- [x] 1.2 Behaviour: write `earnest-scn-8`, `earnest-scn-9` and `earnest-scn-10` in `judge_check.feature` and `earnest-scn-11` in `trace_check.feature`, with their ID tags, steps and fixtures. Scenario 8 replaces the present drift scenario. See each fail

## 2. Reading the project

- [x] 2.1 Unit: in `test_adapters.py`, `walk` gives sorted paths, honours what it is told to leave out, and raises on a folder it cannot read; `scan` leaves out what [D9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d9) and the trace-check spec name. See them fail
- [x] 2.2 Add `walk`, have `scan` call it, and fold `_read` and `_World` into `_check`. Check with `test_adapters.py`, `test_cli.py` and `earnest-scn-11`

## 3. Overrides

- [x] 3.1 Unit: in `test_judge.py`, an edited line, a deleted line, a lost tag and an added region each change the fingerprint; moved code, the order of the regions and Windows line endings do not. In `test_index.py`, an override has to name all 12 digits. See them fail
- [x] 3.2 Add `fingerprint`, change `Override.commit` to `Override.fingerprint`, print the fingerprint in both findings, and delete `Past`, `drifted`, `_lost_tag` and `_touches`. Put fingerprints in the fixture overrides. Check with `test_judge.py`, `test_index.py` and scenarios 8 to 10

## 4. Evidence copy, report and the end of `git.py`

- [x] 4.1 Integration: in `test_evidence.py`, the copy holds a hidden folder and a nested `openspec/`, and leaves out what [C2](design.md#c2) names. See it fail
- [x] 4.2 Have `_copy` call `walk`, and drop the commit and the dirty flag from `Run`, the SARIF log and new evidence entries. Check with `test_evidence.py`, `test_reporter.py` and `earnest-scn-6`
- [x] 4.3 Move `line_count` and its tests to `index.py` and `test_index.py`, and delete `git.py` and `test_git.py`. Report the deleted tests by the function they covered. Check that `make lint` and `make test` pass

## 5. Guidance

- [x] 5.1 Update `README.md`, `CLAUDE.md` and the `verify-earnest` skill to overrides with fingerprints and to a project without Git. Check that each command and script the guidance names runs, and that `make lint-file` passes on each changed file

## 6. Definition of done

- [x] 6.1 All BDD scenarios of this change have been run and are green, the exit scenario included, with the command, output and exit code shown
- [x] 6.2 All tests, lint and type checks pass
- [x] 6.3 Every spec scenario has a passing test
- [x] 6.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [x] 6.5 The `openspec-verify-change` skill has been run on the final diff, its critical issues and warnings are fixed, and the call paths match "Runtime" in [design.md](design.md)
- [x] 6.6 Learnings are recorded

## 7. Review fixes

- [x] 7.1 Unit: blank lines at the end of a region do not change its fingerprint, so an override holds when its function moves or the function below it goes, as [earnest-req-6](specs/judge-check/spec.md#requirement-an-override-holds-while-its-code-or-tests-are-unchanged) asks. See it fail, then fix `fingerprint`
- [x] 7.2 Unit: restore a test for each kept behaviour that lost its only one: a FIFO with a suffix an adapter reads is skipped, and an override drifts when the second of its two files loses its tag. See each fail when its behaviour is broken
- [x] 7.3 Remove `adapters.reads` and look the adapter up once, because `scan` is its only caller left

## 8. What the scan and the copy leave out (approved by the user, 2026-12-03)

- [x] 8.1 Integration: in `test_evidence.py`, the copy leaves out what [C2](design.md#c2) names, and keeps `.github` and a fixture's hidden folder. See it fail, then change `_copy`. Check that the test fails when any one condition is removed
- [x] 8.2 Behaviour: give `earnest-scn-11` a top-level `mutants` folder. See it fail, then have `scan` leave that folder out and keep a nested one
- [x] 8.3 Correct four statements in `design.md` and `proposal.md` that the final review found to differ from the code: what happens to a test that reads something left out, tagged code in a folder the copy leaves out, linked folders, and overrides that name a commit

## Scope paths

```json
[
  "packages/earnest/src/",
  "packages/earnest/tests/",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/",
  "openspec/config.yaml",
  "openspec/changes/",
  "openspec/specs/"
]
```
