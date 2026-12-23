# capacity-proof Specification

## Purpose

Check a proof about the remaining-capacity counter and show which required cases ran
against that same definition in this attempt.

## Requirements

### Requirement: Check the theorem on the actual counter

`earnest-req-47`

After fresh contract validation Earnest SHALL generate a proof that the frozen relation
accepts the executable counter's result for all natural capacities and occupancies.
The exit scenario and release demonstration SHALL use real pinned Lean to check this
exact theorem. Reject missing, invalid, unfinished or unrelated proofs even on exit
zero. Keep the requirement, challenges, contract and review intact on failure.

#### Scenario: An unverified contract stops generation

`earnest-scn-122`

- **GIVEN** the repo maintainer has a frozen contract and its reviewed validation
- **WHEN** the current translation, independent cases or frozen record disagree with the review
- **THEN** generation stops before proof checking or execution
- **AND** the report identifies the validation problem and leaves the reviewed files unchanged

#### Scenario: Only a complete valid proof earns credit

`earnest-scn-123`

- **GIVEN** the coding agent has a freshly validated capacity contract
- **WHEN** the proof is missing, its reasoning is invalid or it admits an unfinished obligation despite exit zero
- **THEN** each attempt returns nonzero and keeps the successful validation separate from the missing or rejected proof
- **AND** none changes the contract to make the proof pass

#### Scenario: A theorem about a separate counter gives no credit

`earnest-scn-124`

- **GIVEN** the coding agent has a valid proof about a different definition that returns the same four sample values
- **WHEN** it is offered as proof of the executable counter
- **THEN** verification rejects the unrelated theorem even if Lean accepts it in isolation

#### Scenario: An unavailable checker leaves the proof unverified

`earnest-scn-125`

- **GIVEN** the CI pipeline has a fresh proof candidate and validated contract
- **WHEN** the checker is unavailable, has the wrong build, stops early or leaves no checked result
- **THEN** the example cannot report a checked proof or verified run

### Requirement: Bind proof evidence to exact versions

`earnest-req-48`

Earnest SHALL bind proof evidence to the exact requirement and scenarios including IDs
and text, independent challenges, contract and reviewed validation, implementation,
theorem, proof, executable and Lean toolchain. A change to any bound version SHALL
invalidate the previous proof evidence, independently of any reusable judge answer.
Fresh checks SHALL keep the approved contract fixed. A contract change requires new
validation and review. Fail a Lean step after 30 seconds.

**Equivalent**: earnest-req-48 at 01375122fda9735829f7559593050bcf, json reads allow_nan only as true or false, so None refuses NaN and infinity with the same error as False
**Equivalent**: earnest-req-48 at 107f9261e639747aaf931773f5a4e287, Popen decides text mode with `encoding or errors or text or universal_newlines`, and encoding is always set, so text=None changes nothing
**Equivalent**: earnest-req-48 at 334ea04a7c3c10b846a86d23abf08486, Popen decides text mode with `encoding or errors or text or universal_newlines`, and encoding is always set, so leaving text out changes nothing
**Equivalent**: earnest-req-48 at 46d53b2d6f36989c3a2542fa97782dbf, Popen decides text mode with `encoding or errors or text or universal_newlines`, and encoding is always set, so text=False changes nothing
**Equivalent**: earnest-req-48 at 015e4a7461ad1d7bc518245e64d51dd4, subprocess.run reads check only in `if check and retcode`, where None acts as False
**Equivalent**: earnest-req-48 at c310afea4ad2ac7fa066dd1b98f5302c, False is the default of check in subprocess.run, so leaving it out passes the same value
**Equivalent**: earnest-req-48 at 9643b2ccdb9a969763c84df8bd8dea93, UTF-8 and utf-8 name the same Python codec, with the same text and the same decoding errors
**Equivalent**: earnest-req-48 at a98d9823b0e0671d5e7c6f5e9fc7b154, subprocess.run reads check only in `if check and retcode`, where None acts as False
**Equivalent**: earnest-req-48 at ccd1399ec48fd1f807a9261a49e33c57, False is the default of check in subprocess.run, so leaving it out passes the same value

#### Scenario: A change to any proof input invalidates the earlier evidence

`earnest-scn-126`

- **GIVEN** the repo maintainer has a checked counter proof
- **WHEN** each bound input changes separately, including a wording edit and a behavior-preserving implementation edit
- **THEN** verification identifies the earlier evidence as stale for each edit
- **AND** restoring the inputs allows a fresh check without turning the earlier run into a new one

### Requirement: Verify every planned execution independently

`earnest-req-49`

Before launch the supervisor SHALL bind the attempt, deadline, required tests and
scenario IDs to their inputs and expected results. The output validator SHALL
require one passing test and one successful call per case on the same checked build.
Match test identity, arguments, exit and output against the plan. Bind each observation
to the attempt and exact input and executable versions.

#### Scenario: Lean verifies the actual executable counter while missing behavior evidence still blocks completion

`earnest-scn-127`

- **GIVEN** the repo maintainer has the reviewed counter example and the pinned Lean build
- **WHEN** the supervisor uses real Lean to check the generated proof and runs the required tests on the same compiled definition
- **THEN** the verified run records the unit pass and all four results, (5, 2) → 3, (5, 5) → 0, (5, 6) → 0 and (0, 0) → 0
- **AND** exit zero accompanies separate validation, proof and execution results without granting general project completion
- **WHEN** a new attempt withholds the over-capacity BDD test but retains the original scenario and plan
- **THEN** the proof still checks and the missing case leaves the run Incomplete with a nonzero exit

#### Scenario: Only current calls to the planned executable count

`earnest-scn-128`

- **GIVEN** the coding agent has a checked proof and a prior passing attempt
- **WHEN** a required invocation is replaced by a wrapper pass, an older result, a different build or a duplicate call for another case with the same answer
- **THEN** the validator identifies the missing current case and the attempt remains Incomplete

### Requirement: Decide the counter run from three independent results

`earnest-req-50`

Earnest SHALL report validation, checked proof and test evidence separately outside
the assessment and require all three for a verified counter run. A stopped or expired
attempt remains Incomplete. In a finished attempt, a conclusive failure takes precedence
over missing evidence. Otherwise missing evidence leaves it Incomplete. The example alone
confers no general project completion credit.

#### Scenario: A wrong result or a failed required test rejects the run

`earnest-scn-129`

- **GIVEN** the CI pipeline has a checked proof for the current counter
- **WHEN** the counter returns zero with three slots left, exits unsuccessfully or a required test fails
- **THEN** the report identifies the failed case, retains the separate proof result and returns Failed with a nonzero exit even when another case is missing

#### Scenario: A stopped attempt cannot supply executable evidence

`earnest-scn-130`

- **GIVEN** the coding agent has an attempt with a recorded deadline and four required scenarios
- **WHEN** the attempt expires or is interrupted before verification finishes
- **THEN** the attempt remains Incomplete even if partial results are present

#### Scenario: Every invocation still needs a matching test pass

`earnest-scn-131`

- **GIVEN** the repo maintainer has a checked proof and correct current invocation results for all planned inputs
- **WHEN** the passing test result for a required unit or BDD case is missing
- **THEN** the matching output alone earns no pass and the supervisor reports that case as Incomplete with a nonzero exit
