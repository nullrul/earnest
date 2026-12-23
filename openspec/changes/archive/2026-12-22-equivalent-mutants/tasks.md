# Equivalent mutants tasks

## 1. Behaviour first

- [x] 1.1 Behaviour: add `equivalent_mutants.feature` with six scenarios and their steps. Check: all fail before the change.
  Red: 6 failed. The error printed no change and no line to copy, and lint accepted the wrong marks.
- [x] 1.2 Unit: marks in specs, fingerprints, answers, reuse and TypeScript survivors. Check: they fail when the
  behaviour is broken. They were written with the build, so five deliberate breaks stand in for a first red run.

## 2. Build

- [x] 2.1 Read `Equivalent:` lines. Check: the spec tests pass.
- [x] 2.2 Keep both versions of each mutant and print the line to copy. Check: the fingerprint tests pass.
- [x] 2.3 Ask the judge, save the answers and drop only confirmed mutants. Check: 1.1 passes.
- [x] 2.4 Bind evidence to the marks and show them in lint. Check: the lint scenario passes.
- [x] 2.5 Name confirmed marks in the receipt of a supervised attempt. Check: the observation tests pass.

## 3. Documentation

- [x] 3.1 Describe the mark and its limits in `README.md`, `CLAUDE.md` and the `verify-earnest` skill. Check:
  `make lint-file` passes on each.

## 4. Definition of done

- [x] 4.1 Run every scenario including the [exit scenario](proposal.md#exit-scenario). See the
  [record](#verification-record).
- [x] 4.2 Pass the focused tests, lint, type checks and strict validation. The whole suite was not run here and is left
  to CI.
- [x] 4.3 Match every spec scenario of the change by ID and title to a passing BDD case.
- [x] 4.4 Review the diff for defects and simplify it. Fix every finding.
- [x] 4.5 Run `openspec-verify-change` on the final diff, or its checks by hand if it is unavailable.
  Checked by hand: IDs, titles, runtime path and strict validation.
- [x] 4.6 Record recurring lessons, or record none. The rule about marks is in `CLAUDE.md`.

## 5. Independent review

- [x] 5.1 Stop a supervised attempt whose worker changed the assessment. Check: `earnest-scn-179` and the supervisor
  tests failed before the fix and pass after it.
- [x] 5.2 Use 32 hex digits and confirm no mark that two survivors share. Check: the test of one mark and two survivors.
- [x] 5.3 Count a default in a `def` line again, even without a seen call. Check: `test_evidence_check.py` with a
  subprocess, `inspect.signature`, a coroutine that is never awaited and an unused function.
- [x] 5.4 Bind lint's credit to the prompt, schema, judge and path. Check: the lint tests with one of them changed.
- [x] 5.5 Keep a rejection when its mark goes. Check: a mark that is removed and restored asks nothing.
- [x] 5.6 Require a letter or digit in the reason and ignore marks in HTML comments. Check: the spec tests.
- [x] 5.7 Restore a changed assessment after every worker exit. Check: `earnest-scn-179` with a failing worker and a
  following honest attempt.
- [x] 5.8 Let a code span show `<!--`, and ignore overrides in comments too. Check: the spec tests.
- [x] 5.9 Let one mark cover survivors with the identical change. Check: the tests of one mark and two survivors.
- [x] 5.10 Accept and print `**Equivalent**:`, which OpenSpec's strict length limit leaves out, beside the plain form.
  Accept `**Override**:` too. Check: the spec tests and `openspec validate --all --strict`.

Task 5.3 makes defaults count again for every requirement whose tests only load the module. By a static count for
`earnest-req-48`, made with its unit tests alone, 37 mutants in 12 files are such defaults. No mutation campaign was run
to confirm it.

## Verification record

The table shows the state before the review. It is kept as it was.

Run on 2026-12-22 on the uncommitted working tree, with the offline stub judge and an isolated fake Claude Code. No live
request was made. TypeScript was checked with a scripted `node`, not with real Jest packages.

| Check | Summary | Exit |
| --- | --- | --- |
| `tests/steps/test_equivalent_mutants.py`, before the change | 6 failed | 1 |
| `tests/steps/test_equivalent_mutants.py` | 6 passed | 0 |
| `tests/unit/test_equivalent.py` | 29 passed | 0 |
| The same with each of five deliberate breaks | At least 1 failed each time | 1 |
| Unit tests of specs, Jest evidence, reporter, supervisor and observation, with the 29 above | 329 passed | 0 |
| Unit tests of evidence, judge, Claude Code, CLI and Jest runner, with the steps of `evidence_check` and this change | 501 passed, 1 failed | 1 |
| `tests/steps/test_local_completion.py` | 13 passed | 0 |

The one failure is `test_judge.py`'s case of an unreadable file. It fails on commit `55a78fc` too, because this run was root
and root can read every file.

## Scope paths

```json
[
  "openspec/changes/equivalent-mutants",
  "openspec/specs/judge-check",
  "openspec/specs/local-completion",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest",
  "packages/earnest/src/earnest",
  "packages/earnest/tests"
]
```
