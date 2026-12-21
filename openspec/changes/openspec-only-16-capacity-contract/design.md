# Capacity contract design

## Maps to

Change 16 implements the [capacity counter](/openspec/changes/openspec-only-0-design/design/architecture.md#capacity-counter)
part of the [output validator](/openspec/changes/openspec-only-0-design/design/structure.md#module-boundaries)
for [SC15](/openspec/changes/openspec-only-0-design/proposal.md#sc15). It follows the
[planned layout](/openspec/changes/openspec-only-0-design/design/structure.md#file-tree).
The [example requirement](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
and its four scenarios remain the sole authority in their own project. Proof and executable behavior belong to
[change 17](/openspec/changes/openspec-only-0-design/design.md#change-sequence).

## Structure

`examples/capacity-counter/validate.py` (new) owns the translation and commands.
`packages/earnest/src/earnest/lean.py` (new) checks the observations and evidence.
All operations below are new. Run the example commands from the repository root.

```bash
uv run --project packages/earnest python examples/capacity-counter/validate.py prepare
uv run --project packages/earnest python examples/capacity-counter/validate.py freeze --reviewed "$reviewed_fingerprint"
uv run --project packages/earnest python examples/capacity-counter/validate.py verify
```

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `main` | `validate.py` | Mode, optional review fingerprint | Report, exit 0 on success or nonzero with reason | Reads exact spec and case bytes and calls `earnest.specs.read` on the example root |
| `derive` | `validate.py` | Statement, scenarios and IDs from the spec alone | Candidate bytes with source IDs, or unresolved rule | Memory only |
| `challenge` | `validate.py` | Exact candidate bytes and ordered triples of capacity, occupancy and proposed result | One Lean program for three translations | Memory only |
| `run_lean` | `lean.py` | Generated program and expected dimensions | Checked build and boolean matrix, or tool error | Runs installed Lean with a timeout |
| `validate` | `lean.py` | Snapshot, expectations and fresh observations | Disagreements by case, validation evidence and fingerprint | Memory only |
| `freeze` | `validate.py` | Validated candidate, explicit review and pinned fingerprint | Reviewed version | Creates only `frozen-v1/Contract.lean` then `frozen-v1/validation.json` (both new) |
| `verify` | `lean.py` | Fresh candidate and evidence, pinned fingerprint, frozen bytes | Match or specific discrepancy | Read only |

`IndependentCases.json` (new) records 26 cases derived from OpenSpec alone before the checker sees a contract,
implementation or proof. Each case has a unique ID, natural-number capacity, occupancy and proposed result,
and a permit or forbid expectation. Preserve their order. Lean returns one JSON matrix of three rows
(weak, overstrict, candidate) with one boolean per case.

Use `earnest.index.digest` on exact spec, case and candidate bytes. Fingerprint deterministic JSON containing
those digests, version, requirement and scenario IDs, Lean version and build, case IDs, decisions and rejected
cases per translation. The final JSON adds the reviewed fingerprint outside the data it covers.
Preparation returns `contract`, `evidence` and `fingerprint`. The evidence maps `weak`, `overstrict` and
`candidate` to their decisions and `rejected` to the disagreeing case IDs by translation. A failure gives
a reason on stderr and cannot supply validation evidence.

Under `packages/earnest/tests/`, `features/capacity_contract.feature` and `steps/test_capacity_contract.py`
(both new) exercise the protocol with a bounded offline double. `unit/test_capacity_contract.py` (new)
tests both requirements directly in `lean.py`. `integration/test_capacity_contract.py` (new) exercises
the command and file boundary in disposable copies. The [exit scenario](proposal.md#exit-scenario)
requires both real Lean verification and the named behavior test, even when package CI passes.

## Runtime

[earnest-req-31](specs/capacity-contract/spec.md#requirement-challenge-the-translation-with-independent-cases)
covers [earnest-scn-49](specs/capacity-contract/spec.md#scenario-independent-checks-reject-both-permissive-and-overstrict-counter-contracts),
[earnest-scn-50](specs/capacity-contract/spec.md#scenario-an-incomplete-lean-run-supplies-no-verdict)
and [earnest-scn-51](specs/capacity-contract/spec.md#scenario-a-missing-rule-goes-back-to-the-maintainer).
All three commands start here.

```mermaid
sequenceDiagram
    participant M as validate.py
    participant S as earnest.specs
    participant V as earnest.lean
    participant L as Lean
    M->>S: read(example root)
    S-->>M: Statement, blocks, IDs and steps
    M->>M: derive(spec)
    break Missing equality rule or unresolved case
        M-->>M: Name the full-capacity case or ambiguity for the maintainer and stop before Lean
    end
    M->>M: challenge(candidate bytes, ordered triples)
    M->>V: run_lean(program, dimensions)
    V->>L: Check build and run one program with #eval decide
    L-->>V: Decisions or failure
    break Wrong build, timeout, nonzero exit, warning or malformed matrix
        V-->>M: Tool error, no verdict
    end
    V-->>M: Build and complete matrix
    M->>V: validate(snapshot, expectations, observations)
    Note over V: Weak admits forbidden C02 (5,2,0). Overstrict excludes permitted C04 (5,5,0).
    V-->>M: Report all disagreements and require both witnesses and every corrected decision
    M->>M: Reject changed inputs or failed validation before reporting success
```

[earnest-req-32](specs/capacity-contract/spec.md#requirement-freeze-and-verify-a-reviewed-contract)
covers [earnest-scn-52](specs/capacity-contract/spec.md#scenario-the-reviewed-correction-verifies-against-fresh-decisions)
and [earnest-scn-53](specs/capacity-contract/spec.md#scenario-changed-inputs-invalidate-the-frozen-evidence).
Each invocation continues from its own successful validation.

```mermaid
sequenceDiagram
    participant M as validate.py
    participant V as earnest.lean
    participant F as frozen-v1
    alt prepare
        M-->>M: Print candidate, validation and review fingerprint without writing
    else freeze
        M->>M: freeze(candidate, validation, reviewed, pin)
        break Absent or mismatched review, pin or existing destination conflict
            M-->>M: Refuse without writing
        end
        M->>F: Create version and write contract, then review record last
    else verify
        M->>F: Read both files as bytes
        M->>V: verify(fresh candidate, validation, pin, frozen bytes)
        V-->>M: Confirm exact match or fail on missing, stale or altered evidence
    end
```

## Layer review

Approved (Astra under owner delegation, 2026-12-21 UTC)

- Derivation crosses the [reader](/openspec/changes/openspec-only-0-design/design/architecture.md#layers)
  for OpenSpec structure. The example translates only the reviewed English form and refers gaps to the maintainer.
  The challenge embeds the exact candidate bytes intended for review and freezing. Only the comparison
  receives the recorded permit or forbid expectations.
- Validation crosses the Lean process boundary once for all decisions. The package checks the tool result
  before comparing it with independent expectations. The example rechecks input bytes before using the result.
- Preparation prints the review material directly. Freeze owns exclusive creation. The example owns the
  reviewed pin and passes it to `lean.py` to check the regenerated and frozen bytes. Neither path needs a
  judge or assessment writer.

## Decisions

Use installed Lean 4.19.0 build `6caaee842e94` with `--stdin -j1 -DwarningAsError=true`.
Generate the program from trusted templates and validated data. Executing a saved contract would let the
artifact under review decide its own checks. No dependency or download is needed.

After independent technical review, pin the accepted version's fingerprint in `validate.py`. Require the
explicit `--reviewed` value and the pin to match fresh validation. A fingerprint supplied by the caller
alone would let preparation authorize its own output.

## Risks

A partial write leaves an unverifiable version. Never overwrite it or accept a missing final record.
A missing rule or ambiguous independent case belongs to the maintainer before freeze. Keep the spec and
contract intact. Agreement on finite cases establishes neither a theorem nor a passing counter run.
