# trace-check Specification

## Purpose

Tell the coding agent, the repo maintainer and the CI pipeline which links from tagged tests to requirements are broken, and where.

## Requirements

### Requirement: Broken links are findings

`earnest-req-1`

`earnest lint` and `earnest check` SHALL report every broken link between a test tag and a requirement
or scenario at the rule's level, with its rule, file and line. Each requirement SHALL have exactly one
trace level. Repeated lint runs on unchanged inputs SHALL produce identical SARIF.

#### Scenario: Every seeded broken link is a finding at its file and line

`earnest-scn-1`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one finding for each seeded link, with its rule, file and line
- **AND** every finding carries the trace observation behind it

#### Scenario: An error-level finding fails the check

`earnest-scn-2`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the check exits with code 1, with the SARIF log on stdout

#### Scenario: Two checks of an unchanged repository write the same SARIF log

`earnest-scn-92`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint` twice without changing any input
- **THEN** both runs write byte-for-byte identical SARIF logs

#### Scenario: Each requirement lands at exactly one trace level

`earnest-scn-93`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log gives each requirement exactly one trace level
- **AND** a located finding identifies each untraced requirement or its unpaired scenario
- **AND** the SARIF log and summary give the same traced percentage calculated from those levels

### Requirement: The check reads the project folder

`earnest-req-8`

`earnest lint` and `earnest check` SHALL read the files in the folder they run in and in its subfolders. They SHALL leave
out hidden folders, `node_modules`, `build`, `dist`, virtual environments, a top-level `mutants` folder, and every
subfolder that has its own `openspec/` folder.

#### Scenario: Generated folders and nested projects add no findings

`earnest-scn-11`

- **GIVEN** the repo maintainer's "broken-links" project, with a broken link of every kind
- **AND** a copy of its code in each kind of folder that the check leaves out
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one finding for each seeded link in the project's own files

### Requirement: Every finding names its fix

`earnest-req-15`

`earnest lint` and `earnest check` SHALL say, in the message of each finding, which change to the file would fix it.

#### Scenario: Every finding names the change that fixes it

`earnest-scn-20`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the message of each finding names its fix, such as the ID to write or the tag to add
