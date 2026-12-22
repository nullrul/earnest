# Coverage gap tasks

## 1. Behaviour first

- [x] 1.1 Behaviour — Add the eight [new scenarios](specs/evidence-check/spec.md) to `coverage_gaps.feature` with their
  IDs and titles, and steps on disposable projects with an offline judge. Run them and confirm that each fails because
  the three rules are missing.
  Red: 8 failed, for the missing findings, or for `sources` in the scripted Jest result. Green: 8 passed, scripted and
  with real Jest.
- [x] 1.2 Behaviour — Update `earnest-scn-6` and `earnest-scn-44` in `evidence_check.feature` to expect the
  `earnest/uncovered` note at `src/checkout/auth.py` line 28. Keep the assertions on the notice's regions and mutations.
  Confirm that both fail for the missing note.
  Red: both failed for the missing note at line 28. Green: all 7 scenarios of the file pass.

## 2. Find the code that no test runs

- [x] 2.1 Unit — Check Python sources: loaded and unloaded files, folders without `__init__.py`, multiline statements,
  excluded lines, a function body run only on load, test-like names and a file that does not parse. Tag
  `[utest->earnest-req-51]`. Verify red.
  Red: the test module stops at import on the source of `e14b180`, which has no `Source`.
  The tests were written after the code of 2.3. Green: 2 passed.
- [x] 2.2 Unit — Check that the runner accepts valid `sources` and rejects foreign paths, lines outside the file and
  missing fields. Extend the scripted Node runtime with this field. Verify red.
  Red: as in 2.1, and before 2.4 the runner refused `sources` as an unknown key. Green: `test_jest_runner.py` passes.
- [x] 2.3 Add `Measurement.sources`, `_python_sources` and `gaps`. Pass 2.1.
  `Source` also has `ran`, so that code that ran on load ends a region. See the updated [data table](design.md#data).
- [x] 2.4 Add `survey` and the reader for `sources`. Pass 2.2.
  The bridge gives the lines that ran on load instead of a plain load state.
- [x] 2.5 Integration — With real Jest, check an unloaded file with a load-time side effect, a types-only file, a JSX
  file, a mixed line and code run only in a hook. Confirm that nothing ran and that mutation runs carry no `sources`.
  Green with Jest 30 and Babel 7: `test_the_real_packages_tell_executable_lines_from_declarations`.

## 3. Compare with the main assessment

- [x] 3.1 Unit — Check `compare` for each step of [what is comparable](design.md#what-is-comparable): in place, moved,
  repeated text, edited, deleted file, mixed line, no record, version 3, malformed entry and unmet evidence. Tag
  `[utest->earnest-req-52]`. Verify red.
  Red: the test module stops at import on the source of `e14b180`, which has no `Comparison`.
  The tests were written after the code of 3.3. Green: 19 passed.
- [x] 3.2 Unit — Check the three rules and levels, the `coverageComparison` property and the summary line in
  `test_reporter.py`, and their absence without a gap. Verify red.
  Red: as in 3.1. Green: `test_reporter.py` passes.
- [x] 3.3 Add `compare` and the reporter changes. Pass 3.1 and 3.2.
  Pass, with 3.1 and 3.2.
- [x] 3.4 Integration — At the command, check a blocked run, a selected change against main, an unchanged repeat with no
  judge question, and unchanged source and main record bytes. Verify red.
  The behaviour scenarios of 1.1 gave the red run at the command. These tests came after 3.5. Green: 3 passed.
- [x] 3.5 Connect `_check`. Pass 3.4 and all behaviour scenarios.
  Green: `test_coverage_gaps.py` in `integration` and `steps`.
- [ ] 3.6 Run the full suite. For each finding list that gained a note, confirm that the fixture's code is untested
  before changing the expectation.
  Open: the full suite runs in CI. Of the focused files, three existing lists gained the note for `clear_failures` at
  `src/checkout/auth.py` line 28, which no test calls: `earnest-scn-6`, `earnest-scn-35` and one test in `test_cli.py`.

## 4. Documentation

- [x] 4.1 Describe the three rules, the comparison and its limits in `README.md` and the check help. Update the expected
  output in the `verify-earnest` skill. Run each changed command and lint each changed file.
  The skill's evidence and missing-binding commands gave the documented results, on a copy made by `cp` because
  `rsync` is missing here. `make lint-file` exits 0 on each changed file.

## 5. Definition of done

- [x] 5.1 Run every delta scenario including the [exit scenario](proposal.md#exit-scenario), and the TypeScript ones also
  with `EARNEST_TEST_REAL_JEST=1`. Show commands, output and exit codes.
  Exit 0 each: the exit scenario (1 passed), all delta scenarios scripted, and `test_coverage_gaps.py` and
  `test_jest_coverage.py` with real Jest.
- [ ] 5.2 Pass all tests, lint, type checks and the build.
  `make lint` and `uv build` exit 0. Open: all tests, in CI.
- [x] 5.3 Match every spec scenario of the change by ID and title to a passing BDD case.
  `earnest lint --change openspec-only-12-coverage-gaps` exits 0 with no findings, and the cases pass under 5.1.
- [ ] 5.4 Review the diff for defects and simplify it. Add a task for each finding and fix it.
  - [x] 5.4.1 An untested twin of edited code is no loss: require the saved order and saved enclosing code.
  - [x] 5.4.2 Include a production file with a test-like name once a case ran it, and call a file gone only if it is.
  - [x] 5.4.3 Report a Python file that is too large to parse as unmeasured.
  - [x] 5.4.4 Name the requirements of a saved file that has no measurement now, and make the comparison `partial`.
  - [x] 5.4.5 Report module-level TypeScript branches that no load took.
  - [x] 5.4.6 Keep the regions of a requirement that a main check left unjudged.
  - [x] 5.4.7 Count a Python definition as run when a case ran its body, though it loaded before the measurement.
  Red: 14 tests failed without real Jest, and the test with the real packages failed too. Green: all pass.
  - [x] 5.4.8 Call a moved TypeScript region below a line that ran on load a loss, and keep a Python twin unknown.
    Red: the TypeScript case failed and the Python twin case passed. Green: both pass.
- [ ] 5.5 Run `openspec-verify-change` on the final diff, or its checks by hand if it is unavailable, and show the report.
  Compare the code with the linked design files and the [runtime paths](design.md#runtime).
- [ ] 5.6 Record recurring lessons, or record none.

## Scope paths

```json
[
  "openspec/changes/openspec-only-12-coverage-gaps",
  "openspec/changes/openspec-only-0-design/design/architecture.md",
  "README.md",
  ".claude/skills/verify-earnest",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/reporter.py",
  "packages/earnest/src/earnest/jest_runner.py",
  "packages/earnest/src/earnest/jest_bridge.cjs",
  "packages/earnest/src/earnest/jest_environment.cjs",
  "packages/earnest/src/earnest/jest_source.cjs",
  "packages/earnest/tests"
]
```
