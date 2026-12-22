# spec-lint Specification

## Purpose

Tell the coding agent, the repo maintainer and the CI pipeline which requirements and scenarios in the OpenSpec specs have a
broken ID, cannot be checked, or lack a required test.

## Requirements

### Requirement: Requirements come from the main specs

`earnest-req-9`

`earnest lint` and `earnest check` SHALL read requirements and scenarios from every `spec.md` below
`openspec/specs/` by default. With `--change <name>`, both SHALL check the effective specs after applying
only the named open change to main, including additions when no main spec exists. Neither command
requires Git.

#### Scenario: A project whose specs, code and tests agree has no findings

`earnest-scn-12`

- **GIVEN** the repo maintainer's project has main specs in two capability folders, one of them inside another folder
- **AND** every requirement has an ID and a unit test that names it
- **WHEN** the CI pipeline runs `earnest lint`
- **THEN** the SARIF log holds no finding and gives every requirement the level traced
- **AND** the check exits with code 0

### Requirement: Every requirement and scenario has an ID of its own

`earnest-req-10`

For each effective requirement and scenario, `earnest lint` SHALL report an error at the file and line for a
missing or malformed ID in backticks on the first non-blank line under its heading, a repeated number of its
kind or a wrong project name. It SHALL suggest restoring a lost ID and suggest new project IDs in sequence
from one above the highest number of each kind in main, open changes and the archive.

#### Scenario: Every broken ID and every gap in the main specs is a finding at its file and line

`earnest-scn-13`

- **GIVEN** the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID
- **AND** a requirement that no unit test names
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

### Requirement: A requirement needs a tagged test

`earnest-req-11`

Each effective requirement SHALL need a unit test by default or the kinds listed by `Needs:`. `earnest lint`
SHALL report each missing tag kind as an error at the requirement's file and line unless the link is pending
on work affected by a selected change with an unticked task. `earnest check` SHALL report an error there
naming each passing required test that runs no production code, even when another test runs it.

#### Scenario: A Needs line sets what a requirement needs

`earnest-scn-15`

- **GIVEN** the repo maintainer has written `Needs: itest` in a requirement that has code and a unit test
- **WHEN** the coding agent runs `earnest lint`
- **THEN** an error at the requirement's line says that it needs an integration test
- **AND** an error at the unit test's tag says that the requirement does not need it

#### Scenario: A tagged test with no production hits leaves a gap at the requirement

`earnest-scn-46`

- **GIVEN** the repo maintainer has a correctly tagged test that passes without executing production code
- **WHEN** the coding agent runs `earnest lint` and then `earnest check` with the offline judge
- **THEN** lint accepts the link and the check reports a gap at the requirement's file and line
- **AND** the requirement is untraced and the check exits 1

#### Scenario: A passing sibling cannot hide an empty production measurement

`earnest-scn-62`

- **GIVEN** the repo maintainer has two passing required tests for one requirement and only one runs production code
- **WHEN** the coding agent runs `earnest check` with an offline judge
- **THEN** a gap at the requirement's file and line identifies the test that ran no production code
- **AND** the requirement is untraced and the check exits 1 before judgement, reuse or mutation

### Requirement: Every requirement has a statement and a scenario

`earnest-req-13`

`earnest lint` SHALL report an error at each effective requirement's file and line if its statement contains
neither SHALL nor MUST. It SHALL report a separate error there if the requirement has no scenario.

#### Scenario: A requirement without a statement or a scenario is a finding

`earnest-scn-17`

- **GIVEN** the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no
  scenario
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at each requirement's line that says what is missing
- **AND** the check exits with code 1

### Requirement: The check needs specs or an open change

`earnest-req-14`

With neither a main spec nor an open change, `earnest lint` and `earnest check` SHALL explain what is
missing on stderr and exit 2. In a project with only a proposal, default lint SHALL report zero requirements
and exit 0. Both commands SHALL reject invalid selections with a nonzero exit. An empty scope SHALL never
certify completion.

#### Scenario: A folder without specs or changes cannot be checked

`earnest-scn-18`

- **GIVEN** the CI pipeline starts in a folder that has code and no `openspec/` folder
- **WHEN** the CI pipeline runs `earnest lint`
- **THEN** the check exits with code 2 and writes no SARIF log
- **AND** stderr says that the folder has no OpenSpec specs or changes

#### Scenario: One open change is enough for the check to run

`earnest-scn-19`

- **GIVEN** the repo maintainer's project has no main spec yet, and one open change that holds only a proposal
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds no finding, and the summary counts 0 requirements
- **AND** the check exits with code 0

### Requirement: earnest lint reads the files only

`earnest-req-23`

`earnest lint` SHALL give the findings that the project's files alone decide, and the trace level of each requirement,
without a model and without a test run. It SHALL leave every file of the project as it was.

#### Scenario: earnest lint runs without a model and leaves the record as it was

`earnest-scn-32`

- **GIVEN** the coding agent has run `earnest check` on the repo maintainer's "seeded-change" repository, which wrote an
  assessment record
- **AND** no `EARNEST_JUDGE` is set
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds the error for the requirement that has no SHALL statement
- **AND** the assessment record is the same as before the run
- **AND** the check exits with code 1
