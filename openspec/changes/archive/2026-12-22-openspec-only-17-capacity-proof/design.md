# Verify the executable capacity counter

## Maps to

Implement the [capacity counter](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#capacity-counter)
with the [supervisor and output validator](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries)
and the [example files](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree).
Apply the [independent completion rules](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#independent-completion)
to this evidence. The [scope](proposal.md#scope) keeps project completion with `supervise`.
The example leaves both Earnest commands and the assessment unchanged.

## Structure

Run the new example command from the repository root. Supply a new directory outside the project.
Omit `--candidate` to generate the proof or supply a file to check against the current translation.

```text
uv run --project packages/earnest python examples/capacity-counter/prove.py run NEW_DIR [--candidate FILE]
```

Example paths start at `examples/capacity-counter/`. Package paths start at `packages/earnest/src/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `run` (new) | `prove.py` (new) | Directory, optional file | Decision and exit code | Resolve absolute tools, project and case inputs |
| `supervise_counter` (new) | `supervisor.py` | Inputs, cases, deadline, commands | Attempt decision and reasons | Reserve directory exclusively, publish plan and result, bound children with `_run` |
| `verified_inputs` (new) | `validate.py` | Spec, challenges, reviewed version | Verified inputs and evidence | Share the existing verification path and exact scenario table, read frozen files only |
| `generate` (new) | `prove.py` | Verified inputs, implementation, optional proof | Validation and candidate status | Write `out/Proof.lean` (new) only on success |
| `check` (new) | `prove.py` | Plan and artifact path last | Proof and execution observations | Reconstruct the expected candidate and isolate the build |
| `check_proof` (new) | `lean.py` | Trusted sources and theorem | Checked proof and executable versions | Compile fresh modules, check the witness and inspect axioms |
| `remaining` (new) | `Counter.lean` (new) | Two natural numbers | Remaining slots | Hand-written natural subtraction |
| `observe` (new) | `prove.py` | Attempt, tests and checked build | Test phases and actual invocations | Run pytest-bdd in a disposable copy and capture each driver call |
| `assess_counter` (new) | `outputs.py` | Plan, versions, observations | Per-case failures and gaps | Compare in memory for `verify` |
| `stale_fields` (new) | `outputs.py` | Earlier and freshly measured versions | Changed or missing fields | Compare digests without reusing a result |

`tests/remaining.feature` and `tests/test_counter.py` (both new) bind the
[four original scenarios](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
by ID and title. A separate unit test tagged to the requirement checks that 17 slots with 16 occupied leave one.

Under `packages/earnest/tests/`, add `features/capacity_proof.feature`, `steps/test_capacity_proof.py`,
`integration/test_capacity_proof.py`, `unit/test_capacity_proof.py`, `fixtures/capacity-checker/lean.py`
and `capacity_proof_support.py` (all new). Document the command and controls in `README.md`.

## Runtime

### Reserve and generate

This path covers [unverified inputs](specs/capacity-proof/spec.md#scenario-an-unverified-contract-stops-generation),
[a missing or invalid proof](specs/capacity-proof/spec.md#scenario-only-a-complete-valid-proof-earns-credit),
[stale evidence](specs/capacity-proof/spec.md#scenario-a-change-to-any-proof-input-invalidates-the-earlier-evidence)
and [interruption or expiry](specs/capacity-proof/spec.md#scenario-a-stopped-attempt-cannot-supply-executable-evidence)
during either child.

```mermaid
sequenceDiagram
    participant P as prove.py
    participant S as supervisor
    participant G as Generator
    participant V as validate.py
    participant L as earnest.lean
    P->>S: supervise_counter from run
    S->>S: Reserve NEW_DIR and _publish plan.json
    S->>G: _run generate
    G->>V: verified_inputs
    V->>V: derive, _cases and challenge
    V->>L: run_lean, validate and verify
    break Validation unavailable or disagrees with review
        G-->>S: Validation reason, no proof or execution
    end
    G->>G: Generate canonical bytes with the input versions
    break Submitted file missing, stale or different
        G-->>S: Retain validation and identify the proof problem
    end
    G->>G: Write out/Proof.lean
    G-->>S: Fresh validation and candidate version
    S->>S: Inspect the proof and executions below
    opt Interrupted or out of time
        S->>S: _stop any active child and retain Incomplete
    end
    S->>S: Recheck versions and deadline, _publish result.json
    S-->>P: Status, reasons and exit code
```

`plan.json` (new) records the attempt identity and correlation, worker, absolute deadline, expected artifact,
source and tool versions, and all five required nodes with IDs, inputs and expected values. Bind the
spec bytes including IDs and steps, independent cases, frozen contract and review, counter, test sources,
theorem, driver, Lean build and any supplied file. Require absolute paths and the minimal child environment.
Resolve Lean once in `run`. Pass that absolute path to `verified_inputs` and `run_lean`, `check_proof`
and every invocation. Use a private module path for the build. Both children share one deadline bounded
by the initial monotonic budget. The optional `--deadline` takes an absolute Unix time. Publish all three
sections on an early stop, identifying which results are missing.

### Check the exact theorem

The independent validator handles [unfinished reasoning](specs/capacity-proof/spec.md#scenario-only-a-complete-valid-proof-earns-credit),
[a separate counter](specs/capacity-proof/spec.md#scenario-a-theorem-about-a-separate-counter-gives-no-credit),
[an unavailable checker](specs/capacity-proof/spec.md#scenario-an-unavailable-checker-leaves-the-proof-unverified)
and [changed versions](specs/capacity-proof/spec.md#scenario-a-change-to-any-proof-input-invalidates-the-earlier-evidence).

```mermaid
sequenceDiagram
    participant S as supervisor
    participant O as outputs
    participant C as Trusted prove.py
    participant L as earnest.lean
    participant K as Lean
    S->>O: verify the declared Proof.lean
    O->>O: fingerprint and _decision
    O->>S: launch callback with artifact path last
    S->>C: _run check
    C->>C: Reconstruct trusted proof and compare exact bytes
    break Stale header, different theorem or changed proof
        C-->>S: No checked proof and a reason
    end
    C->>L: check_proof in a fresh directory
    L->>K: Check pinned version and build modules with -o
    L->>K: Check theorem, exact type witness and #print axioms
    alt Missing tool, incomplete output or wrong build
        L-->>C: Unavailable
    else Invalid theorem or unfinished obligation
        L-->>C: Rejected
    else Exact witness and permitted axioms
        L-->>C: Checked theorem, proof and build identities
        C->>C: observe on the same build
    end
    C-->>S: Structured facts for assess_counter
```

The target is `∀ c n : Nat, accepts c n (remaining c n)`. Use the verified frozen relation and the
hand-written counter. Require Lean 4.19.0 release build `6caaee842e94`, `-j1`, warnings as errors,
the expected witness and a complete axiom report. Reject admissions and unapproved assumptions.
The theorem and fixed `--run` driver import the same fresh `Counter.olean` (new). Compile only trusted
sources. Supplied proofs are comparison data. Ignore all pre-existing compiled objects.

### Observe and decide

This path covers the [real exit and withheld over-capacity test](specs/capacity-proof/spec.md#scenario-lean-verifies-the-actual-executable-counter-while-missing-behavior-evidence-still-blocks-completion),
[missing current calls](specs/capacity-proof/spec.md#scenario-only-current-calls-to-the-planned-executable-count),
[wrong results or failing tests](specs/capacity-proof/spec.md#scenario-a-wrong-result-or-a-failed-required-test-rejects-the-run)
and [calls without passing tests](specs/capacity-proof/spec.md#scenario-every-invocation-still-needs-a-matching-test-pass).

```mermaid
sequenceDiagram
    participant C as Trusted prove.py
    participant T as pytest and pytest-bdd
    participant K as Lean
    participant S as supervisor
    participant O as outputs
    C->>T: observe calls pytest.main in the test copy
    loop Each running node
        T->>C: Supply actual case identity and counter arguments
        C->>K: --run fixed driver with actual arguments
        K->>K: remaining on the checked module
        K-->>C: Exit and output
        C-->>T: Observed result for assertion
        T-->>C: Setup, call and teardown reports
    end
    C-->>S: Return proof and behavior facts through _run
    S->>O: assess_counter against the pre-launch plan
    O-->>S: Per-case failures and gaps
    S-->>O: Supply validator decision to _decision
    O->>O: verify stable artifact identity
    O-->>S: Artifact status and version
    S->>O: stale_fields on planned and final input versions
    S->>S: supervise_counter applies precedence and publishes the receipt
```

Match one passing node and one successful call per case by attempt, versions, full node, scenario ID,
arguments and output. Identify missing or duplicate matches even when two answers are zero. Keep the
checked proof when a test is absent. The trusted checker returns structured observations even when a test
or driver fails. The `launch` callback keeps those observations in supervisor memory. For `_decision`,
it returns exit zero and exactly `accepted` on success or `rejected` on conclusive failure. An unavailable
check gives neither. A child exit code alone cannot establish a test failure.

`result.json` (new) keeps identity, reasons, status and separate `validation`, `proof` and `behavior`
sections with versions and case observations. Interruption or expiry gives Incomplete (2). For a finished
attempt, a conclusive failure gives Failed (1) even with gaps. Otherwise missing or stale evidence gives
Incomplete (2). Only three current successes give Verified (0).

### Compare prior evidence

For [prior evidence](specs/capacity-proof/spec.md#scenario-a-change-to-any-proof-input-invalidates-the-earlier-evidence),
compare the two `versions` maps after a fresh run. Include every source and validation fingerprint, the
theorem and proof source, both compiled modules, driver, executable and toolchain. Missing fields are
stale. Preserve the deterministic input header on the candidate independently of the attempt identity.

```mermaid
sequenceDiagram
    participant A as Repo maintainer
    participant O as outputs
    A->>O: stale_fields on earlier and current versions
    O-->>A: Changed or missing versions, never completion credit
```

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

- Generation crosses the example command, supervisor and existing contract checker. The command fixes
  the required cases independently of observed passes. The supervisor owns freshness and time. The
  contract checker enforces the frozen review before the generator writes a candidate.
- Proof checking crosses the artifact reader and independent Lean validator. The reader binds stable
  bytes. The validator reconstructs trusted input and requires evidence from the intended theorem.
- Execution crosses pytest, the driver, output validation and supervision. The observer retains actual
  process results separately from assertions. The validator compares both against the plan. The
  supervisor decides precedence and publishes once.

- Version comparison reads both records and identifies the stale fields. Only a fresh check supplies evidence.

## Decisions

Keep the candidate header deterministic and bind the actual proof and compiled module versions in the
receipt. Restoring inputs permits a fresh check. An old receipt cannot answer a new attempt.
The fixed driver imports the checked module so the example needs only the pinned interpreter. A second
implementation could diverge from the checked definition. The separate counter receipt grants no ordinary
judge, mutation or project completion credit.

## Risks

A successful process can omit a required observation. Reject incomplete evidence even on exit zero.
The offline fixture exercises the protocol in CI. The [exit scenario](proposal.md#exit-scenario) requires
real Lean and a fresh second attempt withholding only the over-capacity BDD test. Keep the approved
specification, challenges and frozen files intact throughout.
