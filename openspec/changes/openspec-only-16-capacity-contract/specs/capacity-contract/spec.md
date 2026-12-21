# capacity-contract Specification

## Purpose

Show the repo maintainer where a Lean translation of the
[capacity counter](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md) disagrees with OpenSpec
and whether the reviewed contract still matches its evidence.

## ADDED Requirements

### Requirement: Challenge the translation with independent cases

`earnest-req-31`

Earnest SHALL derive a candidate Lean contract from the counter requirement and its four scenarios, retaining
their IDs. An independent checker SHALL record permitted, forbidden and boundary cases from that text alone
before seeing the contract, implementation or proof. For each case Earnest SHALL compare Lean's decision on
the proposed result with the recorded expectation and report any disagreement.

#### Scenario: Independent checks reject both permissive and overstrict counter contracts

`earnest-scn-49`

- **GIVEN** the repo maintainer has independent cases for capacity, occupancy and proposed result
- **WHEN** the coding agent checks both faulty translations and the corrected contract with Lean
- **THEN** the report rejects the contract allowing any result from zero through capacity because Lean admits `(5, 2, 0)` when only 3 is valid
- **AND** it rejects the contract requiring a positive result at full capacity because Lean excludes the valid `(5, 5, 0)`
- **AND** the corrected contract matches every expectation, including zero when over capacity and at zero capacity

#### Scenario: An incomplete Lean run supplies no verdict

`earnest-scn-50`

- **GIVEN** the coding agent has a candidate and the independent cases
- **WHEN** Lean fails or returns an incomplete or unreadable set of decisions
- **THEN** validation exits nonzero and reports the failure without accepting or rejecting the contract

#### Scenario: A missing rule goes back to the maintainer

`earnest-scn-51`

- **GIVEN** the coding agent has a disposable copy that omits the rule and example for occupancy equal to capacity
- **WHEN** the coding agent requests validation of the case with 5 slots and 5 occupied
- **THEN** Earnest identifies the unresolved full-capacity case for the repo maintainer and blocks freezing
- **AND** it leaves the requirement and contract unchanged

### Requirement: Freeze and verify a reviewed contract

`earnest-req-32`

Earnest SHALL freeze a version of the contract only after review and successful validation. It SHALL bind the
review and Lean decisions to the exact contract, requirement and scenario IDs and text, independent cases and
Lean version. Verification SHALL obtain fresh decisions from Lean and compare them and their inputs with
the frozen evidence. Contract validation establishes neither a checked proof nor passing behavior tests.

#### Scenario: The reviewed correction verifies against fresh decisions

`earnest-scn-52`

- **GIVEN** the repo maintainer has a corrected contract that matches every independent expectation in Lean
- **WHEN** the coding agent tries to freeze it without a matching review
- **THEN** the attempt fails and creates no frozen output
- **WHEN** the coding agent freezes the same version after review and verifies it with unchanged inputs
- **THEN** verification repeats the challenges, confirms both counterexamples and exits zero for the matching version

#### Scenario: Changed inputs invalidate the frozen evidence

`earnest-scn-53`

- **GIVEN** the repo maintainer has a frozen contract and its evidence
- **WHEN** the coding agent verifies after changing just the requirement, a scenario, an independent case, the contract or the Lean version
- **THEN** verification exits nonzero even if the same decisions still hold
- **AND** the frozen version stays unchanged pending fresh validation and review
