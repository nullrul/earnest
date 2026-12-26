# Python answers tasks

Tests that reach Lean's stand-in or the real Lean skip as root, as in
[change 1](/openspec/changes/lean-proofs-1-checked-model/tasks.md#where-each-scenario-runs). GitHub CI runs them as an ordinary
user.

## 1. Before the build

- [ ] 1.1 Confirm that `lean-proofs-1-checked-model` is archived. Its [live
  trial](/openspec/changes/lean-proofs-1-checked-model/tasks.md#4-definition-of-done) needs the owner. Check: its folder is
  below `openspec/changes/archive/`, and `openspec/specs/model-proof/spec.md` exists. Without both, stop.
- [ ] 1.2 Rename `delta.md` in `specs/model-proof/` to `spec.md`, change the links to it, and compare its modified
  requirement with the one in main, for [this reason](design.md#d7). Check: `make lint-specs` exits 0 and counts pending
  notes, no errors.
- [ ] 1.3 Behaviour: add the ten new scenarios to `model_proof.feature` and change
  [earnest-scn-533](specs/model-proof/delta.md#scenario-a-confirmed-model-without-a-comparison-still-fails) to a project with
  Jest tests, on the Jest stand-in of `tests/jest_support.py`. Put
  [earnest-scn-545](specs/model-proof/delta.md#scenario-values-that-json-cannot-keep-apart-are-refused) and
  [earnest-scn-547](specs/model-proof/delta.md#scenario-a-planted-bug-fails-the-python-comparison-while-the-rule-stays-proved)
  into `REAL`. Check: run as an ordinary user, each fails because nothing is saved or compared yet.

## 2. Build

- [ ] 2.1 Unit: the exact bytes, each input once, whole numbers at and beyond the limit with both signs, one output for all
  inputs, a linked answers file, and a write for each of two models. Check: they fail.
- [ ] 2.2 Add `_rendered`, `_stale` and `_whole` to `proof.py`, their calls, and the refused `Option` to `rule.lean`. Check:
  2.1 passes.
- [ ] 2.3 Unit: what the observer says of a failed `assert`, `pytest.fail`, `pytest.raises`, a `unittest.TestCase`, a
  pytest-bdd step, a helper, an assertion in production code, another exception, an expected failure and a failed fixture.
  Check: they fail.
- [ ] 2.4 Add the hook, and the field `asserted` of `Phase`. Check: 2.3 passes, and the existing tests of the runner stay
  green.
- [ ] 2.5 Unit: which cases run, in a named test folder too, the changed output, the order of the runs, the text of each
  error, a requirement with pytest and Jest cases, and two models. Check: they fail.
- [ ] 2.6 Add `compare` and `_ran`, let `uncompared` take the index, and call both from `cli.py`. The error for a failed run
  with the saved answers says only which tests failed, not how. Check: 2.5 passes.
- [ ] 2.7 Unit: the key with and without an answers file, after an edit of it, and with an unusable `earnest.toml`. Check:
  they fail, except that the key without a file equals the one on main.
- [ ] 2.8 Add the digest to `_KeyInputs.key`. Check: 2.7 passes, and the tests of the guard stay green.
- [ ] 2.9 Give `proved-counter` its answers file and a test that compares with it. Correct the scenarios of change 1 that
  expect one `earnest/proof` note in a finished check, or a finished check after the model's answers changed. Change no
  approved text except that of
  [earnest-scn-533](specs/model-proof/delta.md#scenario-a-confirmed-model-without-a-comparison-still-fails). Check: 1.3 and
  the whole of `test_model_proof.py` pass as an ordinary user.
- [ ] 2.10 Describe in `README.md` the answers file, the test, both notes, the refused answers, the rule for formatters and
  what a Jest project sees. Remove that a requirement with a model always fails. Correct the same sentence in `CLAUDE.md`,
  and add there that a changed answer counts only through an assertion in a test file. Check: `make lint-file` passes on each.
- [ ] 2.11 Correct the [design change](/openspec/changes/lean-proofs-0-design/design.md) where [this
  comparison](design.md#maps-to) found it incomplete. Check: `make lint-file` passes on each file.
- [ ] 2.12 Count the production lines. Check: at most the [budget](design.md#structure) of 160, or the reason is written
  down before the work goes on.
- [ ] 2.13 Take the time of the changed-answer runs from the CI log. Check: the README says how long an answer takes and how
  many inputs are sensible.

## 3. Definition of done

- [ ] 3.1 Run every scenario of the change, the [exit scenario](proposal.md#exit-scenario) with the real Lean. Check: command,
  output and exit code of the CI run are recorded here, with no skipped scenario.
- [ ] 3.2 Pass all tests, lint and type checks. Check: every job of the CI run passed.
- [ ] 3.3 Match every spec scenario of the change by ID and title to a passing test. Check: the list is complete.
- [ ] 3.4 Review the diff for defects and simplify it. Check: every finding is fixed.
- [ ] 3.5 Run `openspec-verify-change` on the final diff, and compare the call paths with [Runtime](design.md#runtime) and the
  linked design files. Check: no critical issue, warning or gap is left.
- [ ] 3.6 Record recurring lessons, or record none. Check: they stand here.
