# evidence-check Specification

## Purpose

Show the repo maintainer and the coding agent which requirements have tests that notice when the code is broken.

## Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4`

`earnest check` SHALL report an error for each deliberate break in a requirement's code that the requirement's tests fail
to notice, at the file and line of the break. A requirement's code SHALL be the source lines its tagged tests execute,
as measured by per-test coverage.

#### Scenario: Against the stub model the evidence check reports a surviving mutant in code its tagged test executes

`earnest-scn-6`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a test too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at each covered source line where a break went unnoticed
- **AND** its only other finding is the warning for the test that the judge finds not satisfied
- **AND** the check exits with code 1

### Requirement: Evidence holds until the code or its tests change

`earnest-req-5`

`earnest lint` and `earnest check` SHALL count a requirement as evidenced while its code and tests are the ones that the
last evidence run passed, and SHALL stop counting it when either changes.

#### Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns

`earnest-scn-7`

- **GIVEN** the coding agent has run `earnest check`, and a requirement reached the level evidenced
- **WHEN** the coding agent edits that requirement's test and runs `earnest lint`
- **THEN** the requirement's level is traced
- **AND** the summary gives the evidenced percentage as 0
