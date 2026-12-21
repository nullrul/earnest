# evidence-check Specification

## Purpose

Show the repo maintainer and the coding agent which requirements have tests that notice when the code is broken.

## Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4`

A requirement's code SHALL be the source lines its tagged tests execute, measured per test.
`earnest check` SHALL judge those lines and report an error at each mutation's file and line
when the linked tests miss it, even if other tests detect it. A failed mutation process,
timeout, runner error or type-check rejection SHALL take precedence. The command SHALL then
explain the incomplete run, exit 2 and preserve the previous assessment.

#### Scenario: Against the stub model the evidence check reports a surviving mutant in code its tagged test executes

`earnest-scn-6`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a test too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at each covered source line where a break went unnoticed
- **AND** its only other finding is the warning for the test that the judge finds not satisfied
- **AND** the check exits with code 1

#### Scenario: The code that a requirement's tests run is judged and broken

`earnest-scn-44`

- **GIVEN** the repo maintainer's seeded checkout has a weak tagged notice test, unrelated code and an offline judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the saved implementation for the notice includes the two exercised bodies and excludes unrelated bodies
- **AND** the report includes the implementation and test verdicts for the notice
- **AND** its surviving mutations are attributed to the notice at the two exercised lines only
- **AND** there is no finding on the unused function and the check exits 1

#### Scenario: An inconclusive mutation run cannot establish test detection

`earnest-scn-45`

- **GIVEN** the repo maintainer has an assessment and a passing test run with measured production code
- **WHEN** the coding agent runs `earnest check` and the mutation tool reports a timeout on a covered line
- **THEN** the command explains the incomplete mutation result and exits 2
- **AND** the previous assessment is unchanged

#### Scenario: One requirement cannot borrow another test's mutation detection

`earnest-scn-48`

- **GIVEN** the repo maintainer has two requirements for the exact result 1 on the same source line
- **AND** the first test checks for a positive number and the second checks for 1
- **WHEN** the coding agent runs `earnest check` with an offline judge that satisfies both and a mutation to 2
- **THEN** only the first requirement gets a surviving mutation error at that line
- **AND** only the second is evidenced and the check exits 1

### Requirement: Evidence holds until the code or its tests change

`earnest-req-5`

`earnest lint` SHALL count compatible prior evidence only while the code and tests match. `earnest check` SHALL
require current mandatory passes and a completed mutation check for evidence. A linked test SHALL detect a
mutation in the requirement's measured code with no surviving mutation there. Passes that relied on unlinked
tests or inconclusive results are stale. A mandatory stop SHALL give no judged or evidenced credit.

#### Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns

`earnest-scn-7`

- **GIVEN** the coding agent has run `earnest check`, and a requirement reached the level evidenced
- **WHEN** the coding agent edits that requirement's test and runs `earnest lint`
- **THEN** the requirement's level is traced
- **AND** the summary gives the evidenced percentage as 0

#### Scenario: Results that lack proof of test detection cannot raise the evidence level

`earnest-scn-47`

- **GIVEN** the repo maintainer has a saved pass under the previous mutation rule and unchanged source and tests
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the requirement remains traced and the assessment stays unchanged

### Requirement: Every required case passes with current evidence

`earnest-req-33`

`earnest check` SHALL require links for every required test kind and bind cases independently of outcomes.
Each required case SHALL pass on original code with its own measured lines for this run, project, scope and
input version. Any missing or invalid mandatory evidence SHALL stop judgement, reuse and mutation with a
nonzero exit. Optional skips alone SHALL allow progress. Changed inputs SHALL block assessment replacement.

#### Scenario: Missing mandatory evidence blocks both fresh and cached judgement

`earnest-scn-54`

- **GIVEN** the coding agent has a disposable project with two required tests and a recording offline judge
- **WHEN** the agent runs `earnest check` without a result for one test, both before and after a successful check
- **THEN** both runs execute pytest afresh, report missing evidence and exit nonzero
- **AND** neither asks the judge, returns a saved verdict, runs mutations or writes an assessment
- **AND** neither report credits any requirement as judged or evidenced
- **AND** an unchanged repeat with both tests passing measures them again and reuses the saved verdicts with zero new questions

#### Scenario: A passing unit test cannot excuse a missing integration pass

`earnest-scn-55`

- **GIVEN** the repo maintainer requires both unit and integration tests and an unrelated optional test is skipped
- **WHEN** the coding agent runs `earnest check` with the unit test passing and the integration test skipped, deselected or failed
- **THEN** each run identifies the unmet integration case and exits nonzero before judgement, reuse or mutation
- **AND** when both required tests pass, the optional skip allows the check to proceed

#### Scenario: A passing result requires matching measurements

`earnest-scn-56`

- **GIVEN** the CI pipeline has a passing result for a required test
- **WHEN** the result or its measurements are missing or belong to an earlier run, another project, scope, input version or test
- **THEN** `earnest check` rejects the evidence and exits nonzero without judgement, reuse or mutation

#### Scenario: An edit during measurement invalidates the run

`earnest-scn-57`

- **GIVEN** the repo maintainer has a saved assessment and starts `earnest check`
- **WHEN** the requirement, linked test or production code changes while pytest runs
- **THEN** the check reports changed inputs and exits nonzero before judgement, reuse or mutation
- **AND** the prior assessment remains unchanged

#### Scenario: Two pytest cases share a line and take separate branches

`earnest-scn-58`

- **GIVEN** the repo maintainer has two requirements each linked to a different passing pytest case
- **WHEN** the coding agent runs `earnest check` and both cases execute a shared Python line before taking different branches
- **THEN** each requirement's measured code includes the shared line and only its own branch

#### Scenario: An absent required link blocks the entire check

`earnest-scn-63`

- **GIVEN** the repo maintainer has one tested requirement and another without a required unit test link
- **WHEN** the coding agent runs `earnest check` with an offline judge
- **THEN** the report locates the missing link at the second requirement and the command exits 1
- **AND** neither requirement receives a verdict or a mutation run and the assessment is unchanged

#### Scenario: A late edit prevents assessment replacement

`earnest-scn-64`

- **GIVEN** the coding agent has a prior assessment and new measured passes for every required case
- **WHEN** an input changes during offline judgement in `earnest check`
- **THEN** the check identifies changed inputs, exits nonzero and leaves the prior assessment unchanged

### Requirement: A completed check preserves compatible assessment history

`earnest-req-34`

`earnest lint` SHALL read compatible history without writing it. The next successful `earnest check`
SHALL migrate version 3 atomically, retaining compatible entries and extensions. A missing cache key
SHALL count as a miss. Both commands SHALL reject unsupported newer formats. An aborted check SHALL
leave the prior assessment intact. A completed check with findings SHALL still report its results.

#### Scenario: Migration keeps compatible entries and refreshes a missing key

`earnest-scn-59`

- **GIVEN** the repo maintainer has a version 3 assessment with an extension, one compatible verdict pair and another pair missing its cache key
- **WHEN** the coding agent runs `earnest lint` followed by a successful `earnest check` on unchanged inputs
- **THEN** lint leaves the file unchanged and the check asks questions only for the pair with the missing key
- **AND** the migrated assessment retains the compatible verdicts, measured regions, evidence and extension

#### Scenario: Interrupted migration leaves the original assessment intact

`earnest-scn-60`

- **GIVEN** the coding agent has a version 3 assessment with compatible entries
- **WHEN** `earnest check` cannot finish writing the migrated assessment
- **THEN** the command exits 2 and the original assessment remains byte for byte unchanged

#### Scenario: A newer assessment requires a compatible reader

`earnest-scn-61`

- **GIVEN** the CI pipeline has an assessment newer than the installed Earnest supports
- **WHEN** it runs `earnest lint` and `earnest check` with an offline judge configured
- **THEN** both commands explain the unsupported version, exit 2 and leave the assessment unchanged
