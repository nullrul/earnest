# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
gets and loses.

## 1. Scenarios

- [ ] 1.1 Behaviour: make `tests/conftest.py` copy a fixture as a plain folder and an overlay over it, with no Git repository. Check that the scenarios that use no override fail only because earnest still asks Git
- [ ] 1.2 Behaviour: write `earnest-scn-8`, `earnest-scn-9` and `earnest-scn-10` in `judge_check.feature` and `earnest-scn-11` in `trace_check.feature`, with their ID tags, steps and fixtures. Scenario 8 replaces the present drift scenario. See each fail

## 2. Reading the project

- [ ] 2.1 Unit: in `test_adapters.py`, `walk` gives sorted paths, honours what it is told to leave out, and raises on a folder it cannot read; `scan` leaves out what [D9](/openspec/changes/openspec-only-0-design/design/architecture.md#d9) and the trace-check spec name. See them fail
- [ ] 2.2 Add `walk`, have `scan` call it, and fold `_read` and `_World` into `_check`. Check with `test_adapters.py`, `test_cli.py` and `earnest-scn-11`

## 3. Overrides

- [ ] 3.1 Unit: in `test_judge.py`, an edited line, a deleted line, a lost tag and an added region each change the fingerprint; moved code, the order of the regions and Windows line endings do not. In `test_index.py`, an override has to name all 12 digits. See them fail
- [ ] 3.2 Add `fingerprint`, change `Override.commit` to `Override.fingerprint`, print the fingerprint in both findings, and delete `Past`, `drifted`, `_lost_tag` and `_touches`. Put fingerprints in the fixture overrides. Check with `test_judge.py`, `test_index.py` and scenarios 8 to 10

## 4. Evidence copy, report and the end of `git.py`

- [ ] 4.1 Integration: in `test_evidence.py`, the copy holds a hidden folder and a nested `openspec/`, and leaves out what [C2](design.md#c2) names. See it fail
- [ ] 4.2 Have `_copy` call `walk`, and drop the commit and the dirty flag from `Run`, the SARIF log and new evidence entries. Check with `test_evidence.py`, `test_reporter.py` and `earnest-scn-6`
- [ ] 4.3 Move `line_count` and its tests to `index.py` and `test_index.py`, and delete `git.py` and `test_git.py`. Report the deleted tests by the function they covered. Check that `make lint` and `make test` pass

## 5. Guidance

- [ ] 5.1 Update `README.md`, `CLAUDE.md` and the `verify-earnest` skill to overrides with fingerprints and to a project without Git. Check that each command and script the guidance names runs, and that `make lint-file` passes on each changed file

## 6. Definition of done

- [ ] 6.1 All BDD scenarios of this change have been run and are green, the exit scenario included, with the command, output and exit code shown
- [ ] 6.2 All tests, lint and type checks pass
- [ ] 6.3 Every spec scenario has a passing test
- [ ] 6.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [ ] 6.5 The `openspec-verify-change` skill has been run on the final diff, its critical issues and warnings are fixed, and the call paths match "Runtime" in [design.md](design.md)
- [ ] 6.6 Learnings are recorded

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
