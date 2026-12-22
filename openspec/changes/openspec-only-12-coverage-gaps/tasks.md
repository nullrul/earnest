# Coverage gap tasks

## 1. Behaviour first

- [ ] 1.1 Behaviour — Add the eight [new scenarios](specs/evidence-check/spec.md) to `coverage_gaps.feature` with their
  IDs and titles, and steps on disposable projects with an offline judge. Run them and confirm that each fails because
  the three rules are missing.
- [ ] 1.2 Behaviour — Update `earnest-scn-6` and `earnest-scn-44` in `evidence_check.feature` to expect the
  `earnest/uncovered` note at `src/checkout/auth.py` line 28. Keep the assertions on the notice's regions and mutations.
  Confirm that both fail for the missing note.

## 2. Find the code that no test runs

- [ ] 2.1 Unit — Check Python sources: loaded and unloaded files, folders without `__init__.py`, multiline statements,
  excluded lines, a function body run only on load, test-like names and a file that does not parse. Tag
  `[utest->earnest-req-51]`. Verify red.
- [ ] 2.2 Unit — Check that the runner accepts valid `sources` and rejects foreign paths, lines outside the file and
  missing fields. Extend the scripted Node runtime with this field. Verify red.
- [ ] 2.3 Add `Measurement.sources`, `_python_sources` and `gaps`. Pass 2.1.
- [ ] 2.4 Add `survey` and the reader for `sources`. Pass 2.2.
- [ ] 2.5 Integration — With real Jest, check an unloaded file with a load-time side effect, a types-only file, a JSX
  file, a mixed line and code run only in a hook. Confirm that nothing ran and that mutation runs carry no `sources`.

## 3. Compare with the main assessment

- [ ] 3.1 Unit — Check `compare` for each step of [what is comparable](design.md#what-is-comparable): in place, moved,
  repeated text, edited, deleted file, mixed line, no record, version 3, malformed entry and unmet evidence. Tag
  `[utest->earnest-req-52]`. Verify red.
- [ ] 3.2 Unit — Check the three rules and levels, the `coverageComparison` property and the summary line in
  `test_reporter.py`, and their absence without a gap. Verify red.
- [ ] 3.3 Add `compare` and the reporter changes. Pass 3.1 and 3.2.
- [ ] 3.4 Integration — At the command, check a blocked run, a selected change against main, an unchanged repeat with no
  judge question, and unchanged source and main record bytes. Verify red.
- [ ] 3.5 Connect `_check`. Pass 3.4 and all behaviour scenarios.
- [ ] 3.6 Run the full suite. For each finding list that gained a note, confirm that the fixture's code is untested
  before changing the expectation.

## 4. Documentation

- [ ] 4.1 Describe the three rules, the comparison and its limits in `README.md` and the check help. Update the expected
  output in the `verify-earnest` skill. Run each changed command and lint each changed file.

## 5. Definition of done

- [ ] 5.1 Run every delta scenario including the [exit scenario](proposal.md#exit-scenario), and the TypeScript ones also
  with `EARNEST_TEST_REAL_JEST=1`. Show commands, output and exit codes.
- [ ] 5.2 Pass all tests, lint, type checks and the build.
- [ ] 5.3 Match every spec scenario of the change by ID and title to a passing BDD case.
- [ ] 5.4 Review the diff for defects and simplify it. Add a task for each finding and fix it.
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
