# Capacity contract design

## Maps to

Change 16 implements the [capacity counter](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#capacity-counter)
part of the [output validator](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries)
for [SC15](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc15). It follows the
[planned layout](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree).
The [example requirement](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
and its four scenarios remain the sole authority in their own project. Proof and executable behavior belong to
[change 17](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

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
| `main` | `validate.py` | Command arguments | JSON report and exit 0, or a reason on stderr and nonzero exit | Reads the spec and cases before and after Lean. Reads frozen files for verify |
| `derive` | `validate.py` | Parsed example from `earnest.specs.read` | Contract bytes, requirement ID and ordered scenario IDs | Memory only |
| `_cases` | `validate.py` | Case file bytes and requirement ID | Ordered numeric triples and a separate map of expected answers by case ID | Memory only |
| `challenge` | `validate.py` | Exact contract bytes and ordered triples | One Lean program for three translations | Memory only |
| `run_lean` | `lean.py` | Program and case count | Three rows of boolean decisions | Checks the installed build and runs the program with a timeout |
| `validate` | `lean.py` | `Inputs`, expected answers and fresh decisions | Evidence on success or an error listing disagreements by translation | Memory only |
| `fingerprint` | `lean.py` | Evidence | Digest of the deterministic JSON encoding | Memory only |
| `record` | `lean.py` | Evidence and reviewed fingerprint | Record bytes if the fingerprint matches | Memory only |
| `freeze` | `validate.py` | Contract bytes, evidence and explicit review fingerprint | Returns after creating the reviewed version | Checks `REVIEWED_V1` and creates `frozen-v1/Contract.lean` then `frozen-v1/validation.json` (both new) |
| `verify` | `lean.py` | `Inputs`, fresh evidence, pinned fingerprint, frozen contract and record bytes | Returns on an exact match or reports the discrepancy | Memory only |

`IndependentCases.json` (new) records 26 cases derived from OpenSpec alone before the checker sees a contract,
implementation or proof. Each case has a unique ID, natural-number capacity, occupancy and proposed result,
and a permit or forbid expectation. Lean returns one JSON matrix in case order with one boolean per case
for each translation (weak, overstrict, candidate).

`lean.Inputs` holds the exact spec, case and contract bytes, the requirement ID and the scenario IDs.
Evidence includes the `earnest.index.digest` of each byte sequence, version, IDs, Lean version and build,
case IDs, expected answers, the three decision rows and the disagreeing case IDs by translation in `rejected`.
The record adds `reviewed` outside the evidence it covers. On success every command reports `contract`,
`evidence` and `fingerprint`. A failure gives no validation evidence.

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
    M->>M: main(argv) reads the spec bytes
    M->>S: read(ROOT)
    S-->>M: Parsed example
    M->>M: derive(source) returns contract, requirement and scenarios
    break Missing rule or unresolved scenario
        M-->>M: Refer the rule to the maintainer, including full capacity if equality is missing
    end
    M->>M: Read case bytes and call _cases(cases, requirement)
    break Ambiguity, invalid cases or missing permitted or forbidden example
        M-->>M: Stop before Lean and refer ambiguities to the maintainer
    end
    M-->>M: Ordered triples and separate expected answers
    M->>V: Inputs(spec, cases, contract, requirement, scenarios)
    V-->>M: inputs
    M->>M: challenge(contract, triples) builds the program without answer flags
    M->>V: run_lean(program, len(triples))
    V->>L: _invoke runs lean --version
    L-->>V: Version and build
    V->>V: run_lean checks the pinned release build
    break Missing tool, failed check or wrong build
        V-->>M: Tool error before running the program
    end
    V->>L: _invoke runs one program with #eval and decide
    L-->>V: JSON decisions or failure
    V->>V: _matrix checks three boolean rows of the requested length
    break Timeout, nonzero exit, diagnostics or invalid matrix
        V-->>M: Tool error, no verdict
    end
    V-->>M: Complete boolean matrix only
    M->>M: Reread the spec and cases and compare bytes
    break Input changed
        M-->>M: Stop before validation
    end
    M->>V: validate(inputs, expected, decisions)
    Note over V: Weak must admit forbidden C02 (5,2,0). Overstrict must exclude permitted C04 (5,5,0).
    break Missing counterexample or candidate disagreement
        V-->>M: Report all disagreements by translation and stop
    end
    V-->>M: Evidence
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
        Note over M: No frozen files needed
    else freeze
        M->>M: freeze(contract, evidence, reviewed)
        break REVIEWED_V1 absent or different from reviewed
            M-->>M: Refuse before writing
        end
        M->>V: record(evidence, reviewed)
        V->>V: Compare reviewed with fingerprint(evidence)
        break Stale review
            V-->>M: Refuse before writing
        end
        V-->>M: Record bytes
        M->>F: Create version directory exclusively
        break Version already exists
            F-->>M: Stop without overwriting
        end
        M->>F: Create Contract.lean then validation.json exclusively
    else verify
        M->>F: Read both frozen files or stop if missing
        F-->>M: Frozen contract and record bytes
        M->>V: verify(inputs, evidence, REVIEWED_V1, frozen_contract, frozen_record)
        V->>V: Compare _identity(inputs) with evidence and frozen contract with inputs.contract
        V->>V: record(evidence, pin) checks fingerprint(evidence) and returns the expected bytes
        V->>V: Compare frozen_record with those bytes
        V-->>M: Return on an exact match or stop on any discrepancy
    end
    M->>V: fingerprint(evidence)
    V-->>M: Fingerprint
    M-->>M: main reports contract, evidence and fingerprint and exits 0
```

## Layer review

Approved (Astra under owner delegation, 2026-12-21 UTC)

The delegated review covers the unchanged layer boundaries. The contract has a separate technical review.

- The [reader](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers) supplies the OpenSpec
  structure. `derive` translates the reviewed form. Before Lean runs, `_cases` checks ambiguity, IDs, links
  and both witnesses for each scenario. The exact inputs must have the specified permitted result and a
  forbidden alternative. Only the contract and numeric triples enter `challenge`.
- `run_lean` checks the pinned build and validates the matrix from one challenge program. `main` rechecks
  the input bytes before `validate` compares each decision with its independent expectation.
- `freeze` checks the caller's review against `REVIEWED_V1`. `record` checks the fresh fingerprint before
  any write. `verify` regenerates the record and compares both files without writing. `main` computes the
  fingerprint for the report after the selected operation succeeds. No path calls a judge or writes an assessment.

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
