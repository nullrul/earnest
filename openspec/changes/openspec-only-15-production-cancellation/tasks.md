# Remote cancellation tasks

## 1. Behaviour first

- [x] 1.1 Behaviour: add `remote_cancellation.feature`, its steps, a `gh` stand-in and a supervisor process that dies by
  SIGKILL at a chosen point. Check: all 11 scenarios fail because `earnest.remote` is absent.

## 2. Remote supervision

- [x] 2.1 Unit: add `test_remote.py` for one launch, the durable intent, the deadline and unrelated endings.
  Check: it passes with 2.2. It was written after `remote.py`, so section 5 breaks the code to prove it.
- [x] 2.2 Add `remote.py`: record before launch, search after a restart, keep the deadline, save the intent before the
  request and write the receipt from a matching status. Check: `test_remote.py` passes.
- [x] 2.3 Unit: add `test_github_actions.py` with answers in GitHub's shapes.
  The field names match a finished run of this repository, read once with GET requests. Check: it passes with 2.4.
- [x] 2.4 Add `github_actions.py`: dispatch, find by title, read the first attempt, and accept 202 and 409.
  Check: `test_github_actions.py` and the 11 scenarios pass. Task 5.4.4 replaces the answer to 409.

## 3. Documents

- [x] 3.1 Describe the API and its limits in `README.md` and name both modules in the design's structure file.
  Check: `make lint-file` passes on each.
- [x] 3.2 Draft the [live exercise](live-exercise/README.md) outside `.github/workflows/`.
  Check: the script reaches Cancelled against the `gh` stand-in after a SIGKILL.

## 4. Live exit

- [ ] 4.1 Run the [live exercise](live-exercise/README.md) on an authorized throwaway worker and record its evidence.
  (needs user approval)
  Open: it needs a real remote worker, and the owner has not authorized one. This change is not archived before it passes.

## 5. Definition of done

- [ ] 5.1 Run every scenario including the [exit scenario](proposal.md#exit-scenario). Show commands, output and exit
  codes. The offline part is in the [record](#verification-record). The live exit waits for 4.1.
- [ ] 5.2 Pass all tests, lint, type checks and the build.
  Lint, type checks and the focused tests pass. The full suite and the build wait for CI on the pushed commit.
- [x] 5.3 Match every spec scenario by ID and title to a passing BDD case. `make lint-specs` exits 0.
- [x] 5.4 Review the diff for defects and simplify it. Fix every finding.
  - [x] 5.4.1 Take the job's conclusion when the run only failed, so that a timed-out job still gives an ending.
  - [x] 5.4.2 Count an ending in the deadline's own second as late, because GitHub cuts times to whole seconds.
  - [x] 5.4.3 Add tests for three behaviours that no test noticed when broken: a worker bound after queueing, an
    ending that names no worker, and a second request that must keep the first intent.
  - [x] 5.4.4 Fix an independent review: cancel on the run's own identity, retry after 409 and after a failed save, refuse
    unusable limits, decide after the read, keep the start error, call `gh` without colors and name an early ending.
    Bound the live exercise and kill it by process ID. Check: each new unit test fails without its fix.
  - [x] 5.4.5 Run every surviving supervisor in the test process, so that each scenario measures the code that it
    verifies. Only a supervisor that must die by SIGKILL is a child. Check: every scenario has production hits.
- [ ] 5.5 Run `openspec-verify-change` on the final diff, or its checks by hand, once 4.1 is done.
- [x] 5.6 Record recurring lessons, or record none. None.

## Verification record

Run on 2026-12-22 from the repository root, on the uncommitted working tree. Nothing was dispatched or cancelled on
GitHub, and no judge ran.

```bash
T=packages/earnest/tests
uv run --project packages/earnest pytest $T/steps/test_remote_cancellation.py -k a_restarted_supervisor_enforces_the_original_deadline_and_confirms_one_cancellation
uv run --project packages/earnest pytest $T/steps/test_remote_cancellation.py
uv run --project packages/earnest pytest $T/unit/test_remote.py $T/unit/test_github_actions.py
make lint
npx -y @fission-ai/openspec@2.2.0 validate --all --strict
```

| Check | Summary | Exit |
| --- | --- | --- |
| Scenarios before the implementation | 11 failed, no `earnest.remote` | 1 |
| Exit scenario | 1 passed, 11 deselected | 0 |
| All scenarios, also three copies at once | 12 passed each | 0 |
| Unit tests | 92 passed | 0 |
| `make lint`, which includes `make lint-specs` | no findings | 0 |
| Strict OpenSpec validation | 11 items passed | 0 |

Fifteen deliberate faults in the two modules were tried one at a time. The tests caught 12: 4 only in the
scenarios against real processes, and 1 by a test that no longer ended. Task 5.4.3 added tests that catch the other 3.

The draft exercise script also ran against the `gh` stand-in: killed with SIGKILL, resumed to Cancelled with exit 0, and
repeated with the same receipt and no further request.

After the review fixes in 5.4.4, 17 faults that each undo one fix were tried against the unit tests, and all were caught.
The commands in the live exercise ran against the stand-in with shorter times: both supervisors exited 137, all three
resumes exited 0 with Cancelled, and each of the two runs was cancelled once.

After 5.4.5, `earnest check --change` ran on an exported copy with a stub judge that holds no answers. Every one of the 12
scenarios had production hits and no `earnest/gap` was left. The check stopped with exit 2 at the missing answers, so no
verdict and no mutation check exists yet.

## Scope paths

```json
[
  "openspec/changes/openspec-only-15-production-cancellation/.openspec.yaml",
  "openspec/changes/openspec-only-15-production-cancellation/proposal.md",
  "openspec/changes/openspec-only-15-production-cancellation/design.md",
  "openspec/changes/openspec-only-15-production-cancellation/tasks.md",
  "openspec/changes/openspec-only-15-production-cancellation/specs/remote-cancellation/spec.md",
  "openspec/changes/openspec-only-15-production-cancellation/live-exercise/README.md",
  "openspec/changes/openspec-only-15-production-cancellation/live-exercise/exercise.py",
  "openspec/changes/openspec-only-15-production-cancellation/live-exercise/throwaway-worker.yml",
  "openspec/changes/openspec-only-0-design/design/structure.md",
  "README.md",
  "packages/earnest/src/earnest/remote.py",
  "packages/earnest/src/earnest/github_actions.py",
  "packages/earnest/tests/features/remote_cancellation.feature",
  "packages/earnest/tests/fixtures/remote-controller/gh.py",
  "packages/earnest/tests/fixtures/remote-controller/supervise.py",
  "packages/earnest/tests/steps/test_remote_cancellation.py",
  "packages/earnest/tests/unit/test_remote.py",
  "packages/earnest/tests/unit/test_github_actions.py"
]
```
