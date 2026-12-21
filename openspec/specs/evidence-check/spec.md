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

`earnest lint` and `earnest check` SHALL count a requirement as evidenced while its code and tests are the ones that the
last compatible evidence run passed, and SHALL stop counting it when either changes.
To establish evidence, a linked test SHALL detect a mutation in that requirement's measured code with no surviving
mutation there. A pass that allowed unlinked tests or inconclusive results SHALL be treated as stale.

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
