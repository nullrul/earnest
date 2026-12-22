# Decide local completion independently

## Maps to

Use the approved [completion order](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#independent-completion)
and [layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers). The Python API implements the planned
[supervisor and output validator](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries).
Keep both [commands](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#command-line) intact.
The milestone workflow still reports a candidate for review. It cannot certify completion.

## Structure

Run from the project root. Call `earnest.supervisor.supervise` (new) with the project,
an `Attempt` (new), a separate records directory and optionally one change name.
The trusted check runs `earnest check` or `earnest check --change NAME` through the same
entry point and judge selector. Use an offline judge for verification.

Paths below are relative to `packages/earnest/src/earnest/`.

| Operation | Home | Input | Output | Boundary |
| --- | --- | --- | --- | --- |
| Plan the check | `cli.py` | Root, change | Scope, version, requirements and case identities | Read the project and resolve current obligations |
| Bind and run | `supervisor.py` (new) | Plan, attempt, records path | Exclusive attempt directory and phase outcomes | Write the plan before starting any worker and own each child process |
| Verify files | `outputs.py` (new) | Fresh directory and named validators | Status and version per file | Read regular files and invoke independent checks |
| Observe required cases | `evidence.py` | Existing required cases, phases and individual hits | Pass, failure or incomplete observation per obligation | Use the same validation decision that gates judgement |
| Retain each validated pair | `judge/__init__.py` | Current answers after overrides | Effective verdicts for one requirement | Signal a complete, validated pair before a later request can fail |
| Match observed nodes | `cli.py` | Bound case and full node | Correspondence for one result | Interpret the case kind, parameterized name or bound BDD example |
| Observe check | `cli.py` | Supervisor observation request | Current check facts | Capture the existing check in a private child. Keep normal SARIF and assessments unchanged |
| Decide | `supervisor.py` | Plan, terminal status, file and check results | `Completion` (new) with status, reasons and receipt path | Recheck inputs and file versions and write the decision once |

The attempt holds run, attempt and worker IDs, an absolute UTC deadline in Unix seconds,
worker arguments, declared file inputs and one or more `Output` declarations (new).
Each declaration pairs a
relative path with validator arguments. The trusted caller supplies both commands as
argument sequences with absolute executable paths. Use no shell. Run the worker in a new
empty output directory. Give the validator the artifact path as its last argument.
A validator exits 0 with one word, `accepted` or `rejected`. A crash, nonzero exit
or unreadable answer supplies no decision. Run each validator on its own file even
if another is missing. Bind the manifest and validator source by absolute path in both the check inputs and
the validator arguments. Fingerprint them separately from the checked project. Reject
redirects, hard links and nonregular files. Require distinct file names even on volumes
that fold case or normalize Unicode. Compare versions before checking and after the
final project scan.

Reserve `<records>/<run>/<attempt>/` outside the project. Reject unsafe identifiers,
duplicate attempts and ambiguous output paths before worker launch. Record `plan.json`
with identities, deadline, resolved project, scope, input fingerprint, required IDs and
cases, output paths and command fingerprints. Give each attempt a fresh correlation value.
Keep output files under `out/`. Store `result.json` with that correlation, terminal result,
file versions, validation outcomes, check evidence, status and reasons. Use exclusive
reservation and atomic JSON publication. A plan alone proves no terminal result.
Keep command arguments and raw worker, judge and test output out of these records.

Use a private child running `earnest.cli:main` in the project root. Compare its correlation,
project, scope, version and obligations with the plan. Case identities carry the owner,
kind and test link or scenario and example. Record actual nodes with outcomes and hit
counts, both effective answers per requirement and current mutation outcomes. Preserve
pending and error state. A missing link retains its scenario ID. Require one node per BDD example, and separate
observations for the individual parameters of a required test. Missing, duplicate or
unmatched facts cannot establish a pass.
Completion requires exit 0 as well as all of these checks. In tests use a recording
offline CLI double with separate logs for test executions and judge requests.

Use `tests/features/local_completion.feature`, `tests/steps/test_local_completion.py`,
`tests/integration/test_local_completion.py`, `tests/unit/test_supervisor.py`,
`tests/unit/test_outputs.py` and `tests/unit/test_check_observation.py` (all new under
`packages/earnest/`). Document the API in the root `README.md`.

## Runtime

All paths begin with [the recorded plan](specs/local-completion/spec.md#scenario-the-worker-starts-with-a-recorded-plan-and-fresh-output-paths). This path also handles
[a stalled or interrupted worker](specs/local-completion/spec.md#scenario-a-stalled-worker-cannot-complete-by-leaving-a-file-behind), [attempt reuse](specs/local-completion/spec.md#scenario-an-earlier-attempt-cannot-answer-for-a-new-worker)
and [a failed worker with another missing file](specs/local-completion/spec.md#scenario-a-conclusive-failure-takes-precedence-over-another-missing-file).

```mermaid
sequenceDiagram
  participant A as Coding agent
  participant S as supervisor
  participant C as cli
  participant W as Local worker
  A->>S: supervise(project, attempt, records, change)
  S->>S: _reserve
  S->>C: plan_check(project, change)
  C->>C: _read and evidence.required_cases
  C-->>S: scope, input version and expected obligations
  alt duplicate attempt
    S-->>A: refuse reuse, no launch or write
  else new attempt
    S->>S: _publish(plan)
    alt deadline already expired
      S->>S: _decide Incomplete without launch
    else time remaining
      S->>W: _run in fresh output directory
      W-->>S: terminal status or timeout
      alt no timely terminal result
        S->>S: _decide Incomplete
      else ordinary nonzero worker exit
        S->>S: _decide Failed
      else successful worker
        S->>S: _inspect
      end
    end
    S->>S: _publish(result)
  end
```

A successful worker follows the same path for [the four atlas attempts](specs/local-completion/spec.md#scenario-an-unfinished-atlas-stays-incomplete-a-wrong-one-fails-and-a-fresh-correct-one-completes),
[the missing frame](specs/local-completion/spec.md#scenario-a-present-atlas-missing-its-required-frame-fails-validation), [partial output](specs/local-completion/spec.md#scenario-a-conclusive-failure-takes-precedence-over-another-missing-file),
[changed versions](specs/local-completion/spec.md#scenario-changed-inputs-or-validated-files-invalidate-the-planned-check) and [unavailable validation](specs/local-completion/spec.md#scenario-a-previous-pass-cannot-replace-missing-evidence-or-validation).

```mermaid
sequenceDiagram
  participant S as supervisor
  participant O as outputs
  participant V as Independent validator
  participant C as Trusted check child
  participant L as In-process cli
  S->>O: verify expected outputs
  loop each artifact
    O->>O: fingerprint
    opt fresh regular file
      O->>V: run validator through bounded launcher
      V-->>O: match, rejection or unavailable
    end
  end
  O-->>S: versions and validation results
  S->>S: verify planned inputs and output versions
  S->>C: _run observed check for this attempt
  C-->>S: current evidence or unavailable
  S->>S: compare plan and current project
  S->>O: fingerprint again
  opt stable inputs and a matching observation
    S->>L: matches_case_node for each reported case
    L-->>S: whether the node matches the bound case
    S->>S: _cases checks cardinality, outcomes and hits
  end
  S->>S: _decide using all observations and remaining time
```

The check child handles [failed assertions](specs/local-completion/spec.md#scenario-a-failed-mandatory-test-takes-precedence-over-missing-output), [empty or pending scopes](specs/local-completion/spec.md#scenario-an-empty-or-pending-selection-cannot-finish-a-run),
[unsatisfied answers](specs/local-completion/spec.md#scenario-an-unsatisfied-verdict-fails-the-attempt-even-when-check-exits-zero), [an override and optional skip](specs/local-completion/spec.md#scenario-a-matching-override-and-an-optional-skip-preserve-completion),
[surviving mutations](specs/local-completion/spec.md#scenario-a-surviving-mutation-prevents-completion) and [inconclusive evidence](specs/local-completion/spec.md#scenario-a-previous-pass-cannot-replace-missing-evidence-or-validation).

```mermaid
sequenceDiagram
  participant S as supervisor
  participant C as cli
  participant E as evidence
  participant J as judge
  S->>C: observe_check with correlation and selection
  C->>C: main to _main to _check
  C->>C: _read and bind planned scope
  opt valid nonempty scope
    C->>E: required_cases, then coverage.discover and validate
    E-->>C: mandatory results and binding
    C->>C: retain outcomes before any early return
    opt all required cases passed with hits
      C->>J: judge current obligations
      loop each requirement
        J-->>C: both validated effective verdicts
      end
      C->>E: gather current campaigns
      loop each completed campaign
        E-->>C: retain conclusive survivors
      end
      opt all phases available
        C->>E: evidence_failed and entries
        E-->>C: current detection results
        C->>C: retain entries before merging history
        C->>C: reporter.write_record
      end
    end
  end
  C-->>S: bound observations even on a later check error
```

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

- Launch crosses the command surface once to bind the actual scope. The supervisor owns
  attempt identity, process lifetime and the deadline. The worker cannot certify the result.
- Inspection separates file identity and semantic validation from process control.
  The supervisor supplies the bounded launcher. It checks all available evidence before
  deciding, so a missing file cannot hide a known failure.
- The command surface interprets the test node for its case kind. The supervisor compares
  the bound observations, checks that each expected case ran and makes the final decision.
  This keeps runner notation out of the decision on completion.
- The check uses the existing command and one mandatory gate. Preserve the observed case
  identities and measured outcomes, effective verdict results, current mutation results
  and pending or error state. The supervisor compares the received facts with the plan.
  A saved assessment and an exit code cannot establish that these tests ran.

## Decisions

- A single deadline covers the attempt. Limit waits by the earlier of the remaining wall
  time and the initial monotonic budget. Recheck before acceptance. On interruption or
  timeout, send SIGTERM to the owned local process group. Allow bounded cleanup before
  forced termination and reaping. The check must have time to unwind its runner's
  separate session. Force termination only after the grace period expires. A signal
  interruption or a missed deadline leaves the attempt incomplete even after an earlier
  rejection. Keep both reasons. Never signal a process identified only by an old receipt. Per-phase timeouts could extend a run.
- Use one private observation of the real check. A worker-supplied report could describe
  another attempt. Repeating the check to collect more facts would repeat work and could
  ask a judge twice. Preserve the existing compatible verdict cache and retain earlier
  conclusive failures if a later phase supplies no result. Observe each validated pair
  and each completed campaign at its source, before the next requirement can fail.
  An original test failure alone says nothing about a mutation. Keep the saved assessment
  atomic and retain no raw answer text in attempt records.
- A missing result and a rejected result have different consequences. Check both effective
  obligations per requirement, including a matching override. Do not equate every warning
  with rejection. Only fresh conclusive mutation results can establish detection.

## Risks

Local commands are trusted project tools. This boundary detects stale or incorrect work.
It provides no operating system sandbox or proof of remote termination. A broken validator
must signal unavailability separately from an invalid artifact. If evidence cannot be
read or matched, withhold completion. Production cancellation and proof validation retain
their own [acceptance steps](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).
