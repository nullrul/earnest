# Checked model tasks

Building and the download in CI are [approved](proposal.md#exit-scenario). Tests marked "non-root" skip as root, so a cloud
container cannot show them green. GitHub CI runs them as an ordinary user: with the stand-in in `test-python`, and with the
real Lean in `test-real-tools`.

## 1. Trial with the real Lean, before any other code

- [x] 1.1 Run Lean 4.37.0 in CI and answer each open question: the rule and the kernel's answers for each permitted type,
  hostile model files, the report of an accepted and a rejected proof, the refused sandbox, what a proof can reach, and root.
  Checked: the [results](design.md#results-of-the-trial) hold each answer with the link to its CI run.
- [x] 1.2 Compute the sha256 of the release file from the official download. Checked: `sha256sum -c` passed in every run after
  the first, on [the recorded file](design.md#d8).
- [x] 1.3 Correct the design where the trial proved it wrong, here and in `lean-proofs-0-design`. Checked: no point of the
  trial is open. Claude judged that the condition for stopping is not met: every permitted type confirms, and a model on
  which the kernel gets stuck is refused, a cost that [the design
  accepts](/openspec/changes/lean-proofs-0-design/design/architecture.md#d7).

## 2. Behaviour first

- [x] 2.1 Behaviour: add `model_proof.feature` with its 32 scenarios, their steps, `proved-counter` and `lean-stand-in`.
  Check: run as an ordinary user, each fails because no proof is checked yet, except
  [earnest-scn-524](specs/model-proof/spec.md#scenario-a-project-without-a-model-needs-no-lean), which passes today.
- [x] 2.2 Behaviour: say in the test module which run each scenario needs, as in the [table](#where-each-scenario-runs).
  Check: as root pytest names the skipped ones and the reason, and the others run.

## 3. Build

- [x] 3.1 Unit: proof folders, summaries, links, unknown IDs, IDs of open and archived changes. Check: they fail.
- [x] 3.2 Give `Specs.declared` and add `proof.folder_findings`, called by `cli._read`. Check: 3.1 passes, and the unit tests
  of the guard stay green.
- [x] 3.3 Unit: the pinned tools, root, the environment of each process, examples, rejects, timeouts, the wrapper's command line
  and each kind of report from 1.1, with the two skipped steps and the order of the steps. Check: they fail.
- [x] 3.4 Add `rule.lean` from the trial's `trial/lean/Earnest.lean` at commit `0067c34`, cut to what the [layout
  decision](/openspec/changes/lean-proofs-0-design/design/structure.md#l2) keeps. Check: the built wheel holds it. Only 3.10
  runs it.
- [x] 3.5 Add `proof.prove` and stop `cli._check` on its errors. Check: 3.3 passes.
- [x] 3.6 Unit: the question's text and its digest, reuse, refusals, a wrong citation, the failed request that ends later
  questions, and the stub's `model` key. Check: they fail.
- [x] 3.7 Add `model.txt`, `confirm` and `settle_models`, and let `settle` and `cli._settled` take an earlier failure.
  Check: 3.6 passes, and the tests of marks and of the guard stay green.
- [x] 3.8 Unit: the note with each state of the judge, an escaped summary, the warning and the error of a missing
  comparison. Check: they fail.
- [x] 3.9 Add both rules to `reporter.py`, and `proof.notes` and `proof.uncompared`. Check: 3.8 and 2.1 pass.
- [x] 3.10 Download Lean 4.37.0 in `test-real-tools` from the [recorded URL and digest](design.md#d8) and run
  `test_model_proof.py` there with `EARNEST_TEST_REAL_LEAN=1`. Keep the project and `HOME` of
  [earnest-scn-534](specs/model-proof/spec.md#scenario-a-proof-file-cannot-read-the-project-or-the-home-folder) in a folder
  below `/opt`, because the comparator hides `/tmp` and `/home` by itself. Check: the log shows the real scenarios as passed,
  not skipped, that scenario fails without the wrapper, and the capacity step still finds Lean 4.19.0.
- [x] 3.11 Describe in `README.md` the model file, what the note does and does not say and the missing comparison. Give Linux
  without root, the [profile for Ubuntu 24.04](design.md#d10) as a one-time step for root, the [functions on which the kernel
  gets stuck](/openspec/changes/lean-proofs-0-design/design/architecture.md#d7) with the advice to work on `s.toList`, the
  rights of a model file and [what a proof file can still
  read](/openspec/changes/lean-proofs-0-design/design/architecture.md#d12). Put the rules for builders in `CLAUDE.md`. Check:
  `make lint-file` passes on each.
- [x] 3.12 Count the production lines against the [budget](design.md#structure). Check: at most 470, 190 of them in
  `rule.lean`, or the reason is written down before the work goes on. Checked: 659 lines, and [the reason](design.md#lines-as-built)
  is written down.
- [x] 3.13 Compile the model in [a sandbox](design.md#d11), and escape and mark what Lean prints. Check: with the stand-in,
  [earnest-scn-537](specs/model-proof/spec.md#scenario-a-model-file-that-rewrites-itself-changes-nothing-that-is-shown) to [earnest-scn-541](specs/model-proof/spec.md#scenario-leans-output-cannot-pass-for-earnests-own-words)
  fail on the code before, and pass now. With the real Lean the same five failed on a temporary commit with the code before,
  in [CI run 51850796642](https://github.com/nullrul/earnest/actions/runs/51850796642), which is red for that reason.
- [x] 3.14 Keep a refusal whatever outputs a model computes, try Lean in the sandbox before any model, refuse a cover inside
  the folder of Lean and leave out a compiled model over 256 MiB. Check: the unit tests of these fail on the code before, and
  pass now.
- [x] 3.15 Give each refusal of `rule.lean` that a model file can reach a case with the real Lean, in
  [earnest-scn-542](specs/model-proof/spec.md#scenario-a-model-of-a-wrong-shape-is-refused) and
  [earnest-scn-543](specs/model-proof/spec.md#scenario-a-wrong-element-in-a-list-of-the-model-is-refused). Checked: in [CI run 51875857946](https://github.com/nullrul/earnest/actions/runs/51875857946) on commit `8c5ed91` all 19
  cases passed with Lean 4.37.0 at the first run, none skipped, so no code of Earnest changed. [Four
  lines](design.md#risks) that no model file can reach have no case.

## 4. Definition of done

- [x] 4.1 Run every scenario of the change, the [exit scenario](proposal.md#exit-scenario) with the real Lean. Check: command,
  output and exit code of the CI run are recorded here. Checked: in the job `test-real-tools` of [CI run 51875857946](https://github.com/nullrul/earnest/actions/runs/51875857946)
  on commit `8c5ed91`, `uv run pytest -v --durations=0 tests/steps/test_model_proof.py` with `EARNEST_TEST_REAL_LEAN=1`
  ended with "51 passed in 238.01s" and exit code 0, none skipped. The 14 scenarios of the [table](#where-each-scenario-runs)
  that need the real Lean ran with Lean 4.37.0, `sound_proof_is_accepted` among them. The other 20 use the stand-in or no
  Lean.
- [x] 4.2 Pass all tests, lint and type checks. Checked: every job of [CI run 51875857946](https://github.com/nullrul/earnest/actions/runs/51875857946) passed on
  commit `8c5ed91`.
- [x] 4.3 Match every spec scenario of the change by ID and title to a passing test. Checked: all 37 scenario IDs of the two
  spec files stand in a feature file with the same title, and their tests passed in that run.
- [x] 4.4 Review the diff for defects and simplify it. Fix every finding. Checked: two independent reviews of the branch
  (correctness and security; over-engineering), then two more of the sandbox fixes. All findings are fixed except one, which
  was declined: a refusal saved by an earlier commit of this unmerged branch is not matched any more, because no release, no
  `main` and no project holds such a record.
- [x] 4.5 Run `openspec-verify-change` on the final diff, and compare the call paths with [Runtime](design.md#runtime).
  Checked: done by hand on `git diff origin/main...HEAD` at `9429f28`, because the session had neither that skill nor the
  `openspec` command, so strict validation did not run here. Every requirement and scenario of both spec files was compared
  with the code and tests, and the decisions, tables, call paths and linked design files with the real calls. No code or spec
  changed. The documents that did not match were corrected.
- [x] 4.6 Record recurring lessons, or record none. Checked: [the lessons](#lessons).
- [x] 4.7 Record the time of the Lean commands from the CI log, beside the [trial's times](design.md#results-of-the-trial).
  Check: the numbers stand here for the README of the next change. Checked: [the times](design.md#times-of-the-built-commands).
- [ ] 4.8 (needs user approval) Try the judge with live requests on planted wrong models: too narrow, repeating a bug of the
  code, with a false summary, and with a rule that says nothing. A person has to start them. Check: it refuses each one,
  or the limit is written into the README. This change is not archived before.

## Where each scenario runs

"Real" scenarios also run with the stand-in. Only their run with the real Lean is evidence about Lean.

| Scenario | As root, also in a cloud container | Non-root with the stand-in | Non-root with the real Lean |
| --- | --- | --- | --- |
| [earnest-scn-510](specs/model-proof/spec.md#scenario-a-proof-folder-without-its-model-proof-or-summary-is-an-error) to [earnest-scn-513](specs/model-proof/spec.md#scenario-a-proof-folder-of-an-open-change-waits-for-that-change) | yes, no Lean is started | yes | not needed |
| [earnest-scn-523](specs/model-proof/spec.md#scenario-root-cannot-check-a-proof) and [earnest-scn-524](specs/model-proof/spec.md#scenario-a-project-without-a-model-needs-no-lean) | yes, no Lean is started | yes, with the user ID of root put in its place | not needed |
| [earnest-scn-514](specs/model-proof/spec.md#scenario-a-model-that-contradicts-a-scenario-example-fails-its-requirement), [earnest-scn-515](specs/model-proof/spec.md#scenario-examples-and-rejects-that-test-nothing-fail-the-requirement), [earnest-scn-516](specs/model-proof/spec.md#scenario-a-compiled-replacement-changes-no-answer-of-the-model), [earnest-scn-518](specs/model-proof/spec.md#scenario-a-sound-proof-is-accepted-and-a-skipped-one-is-rejected), [earnest-scn-519](specs/model-proof/spec.md#scenario-a-proof-that-adds-an-assumption-or-proves-another-rule-is-rejected) and [earnest-scn-534](specs/model-proof/spec.md#scenario-a-proof-file-cannot-read-the-project-or-the-home-folder) to [earnest-scn-536](specs/model-proof/spec.md#scenario-a-model-that-leans-kernel-cannot-evaluate-is-refused), [earnest-scn-537](specs/model-proof/spec.md#scenario-a-model-file-that-rewrites-itself-changes-nothing-that-is-shown) to [earnest-scn-539](specs/model-proof/spec.md#scenario-a-model-file-cannot-read-the-project-or-the-home-folder) [earnest-scn-541](specs/model-proof/spec.md#scenario-leans-output-cannot-pass-for-earnests-own-words), [earnest-scn-542](specs/model-proof/spec.md#scenario-a-model-of-a-wrong-shape-is-refused) and [earnest-scn-543](specs/model-proof/spec.md#scenario-a-wrong-element-in-a-list-of-the-model-is-refused) | skipped | yes | yes, only in `test-real-tools` |
| [earnest-scn-517](specs/model-proof/spec.md#scenario-a-scenario-that-no-example-names-is-listed), [earnest-scn-520](specs/model-proof/spec.md#scenario-one-report-names-every-failed-model) to [earnest-scn-522](specs/model-proof/spec.md#scenario-a-sandbox-that-does-not-start-is-no-verdict-on-the-proof) and [earnest-scn-525](specs/model-proof/spec.md#scenario-a-failed-test-leaves-the-proof-in-the-report) to [earnest-scn-533](specs/model-proof/spec.md#scenario-a-confirmed-model-without-a-comparison-still-fails), and [earnest-scn-540](specs/model-proof/spec.md#scenario-a-model-that-no-sandbox-can-hold-is-not-compiled) | skipped | yes | not needed |

## Lessons

- Earnest reads a user's file once and hands the same bytes to everything that uses them. It never reads the file again after a
  program that could write it has run.
- Every program that reads a user's model runs in `proof._boxed`, the compile included. The comparator is the one exception,
  because it compiles the model again in its own sandbox, which Earnest [covers further](design.md#d9).
- A remembered refusal depends on nothing that the refused file computes.

Adding the second lesson to `CLAUDE.md` is proposed to the owner and not done.
