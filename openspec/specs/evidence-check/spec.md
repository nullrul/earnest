# evidence-check Specification

## Purpose

Show the repo maintainer and the coding agent which requirements have tests that notice when the code is broken.

## Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4~1`

`earnest check --evidence` SHALL report an error for each deliberate break in a requirement's code that the requirement's
tests fail to notice, at the file and line of the break.

#### Scenario: Against the stub model the evidence check reports a surviving mutant in a tagged region

`earnest-scn-6~1`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a test too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check --evidence`
- **THEN** the SARIF log holds an error at each line of tagged code where a break went unnoticed
- **AND** its only other finding is the warning for the test that the judge finds not satisfied
- **AND** the check exits with code 1

### Requirement: Evidence holds until the code or its tests change

`earnest-req-5~1`

`earnest check` SHALL count a requirement as evidenced while its code and tests are the ones that the last evidence run
passed, and SHALL stop counting it when either changes.

#### Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns

`earnest-scn-7~1`

- **GIVEN** the coding agent has run `earnest check --evidence`, and a requirement reached the level evidenced
- **WHEN** the coding agent edits that requirement's test and runs `earnest check`
- **THEN** the requirement's level is traced
- **AND** the summary gives the evidenced percentage as 0
