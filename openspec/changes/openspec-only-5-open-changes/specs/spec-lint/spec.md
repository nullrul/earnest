# spec-lint Specification

## MODIFIED Requirements

### Requirement: Every requirement and scenario has an ID of its own

`earnest-req-10`

`earnest lint` SHALL report an error, at the file and line, for each requirement and each scenario in the main specs or
in an open change's delta specs that has no ID on the first non-blank line under its heading, or a malformed one, or a
number that another one of its kind already has, or a project name other than the one that the project's IDs start with.

#### Scenario: Every broken ID and every gap in the main specs is a finding at its file and line

`earnest-scn-13`

- **GIVEN** the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID
- **AND** one requirement that no code names, and one that no unit test names
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one error for each of them, with its rule, file and line
- **AND** the check exits with code 1

#### Scenario: The finding for a missing ID gives the ID to write

`earnest-scn-14`

- **GIVEN** the repo maintainer's main specs hold two requirements without an ID
- **AND** the highest requirement number in the project is in an archived change
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the finding for the first requirement gives an ID with the project's name and the number after that highest one
- **AND** the finding for the second gives the number after that

#### Scenario: A broken ID in an open change is a finding at its file and line

`earnest-scn-30`

- **GIVEN** the coding agent's unfinished open change adds a requirement without an ID, and a scenario whose number a
  scenario in the main specs already has
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at each of the two lines in the change's delta spec
- **AND** the finding for the requirement gives an ID with the next free number
- **AND** the check exits with code 1

### Requirement: Every requirement has a statement and a scenario

`earnest-req-13`

`earnest lint` SHALL report an error, at the file and line of the requirement, for each requirement in the main specs or
in an open change's delta specs that has no statement with the word SHALL or MUST, and for each that has no scenario.

#### Scenario: A requirement without a statement or a scenario is a finding

`earnest-scn-17`

- **GIVEN** the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no
  scenario
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at each requirement's line that says what is missing
- **AND** the check exits with code 1

## ADDED Requirements

### Requirement: Every main spec has requirements

`earnest-req-22`

`earnest lint` SHALL report an error for each main spec that has no Requirements section, or one that holds no
requirement, at the section's heading or, when there is none, at the first line of the file.

#### Scenario: A main spec without requirements is a finding

`earnest-scn-31`

- **GIVEN** the repo maintainer's main specs hold one `spec.md` with no Requirements section, and another whose
  Requirements section holds no requirement
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at the first line of the first file and at the Requirements heading of the second,
  and each says to add a requirement
- **AND** the check exits with code 1
