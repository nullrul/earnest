# Spec Delta

## ADDED Requirements

### Requirement: Each spec scenario has exactly one matching BDD scenario

`earnest-req-43`

Both commands SHALL match each effective spec scenario to exactly one project `.feature` scenario
and vice versa by one plain `@<project>-scn-<number>` tag and the same title. They SHALL report missing,
duplicate, ambiguous, malformed and unmatched links at the affected files and lines. Only unique valid
matches contribute to tracing the parent requirement. Eligible missing links may be pending.

#### Scenario: Every spec scenario and BDD scenario without its match is a finding

`earnest-scn-105`

- **GIVEN** the repo maintainer has a unit-tested requirement with a scenario lacking a BDD match
- **AND** one BDD scenario names an undefined ID and another is in a file with no tags
- **WHEN** the coding agent runs `earnest lint` and `earnest check` with an offline judge
- **THEN** both report errors at the unmatched spec heading, the orphan tag and the untagged BDD heading
- **AND** each finding identifies the affected scenario and how to fix its link
- **AND** both leave the incomplete requirement untraced and exit 1

#### Scenario: Duplicate and ambiguous scenario claims cannot establish a match

`earnest-scn-106`

- **GIVEN** the coding agent has separate projects with two BDD scenarios claiming one spec ID, one BDD scenario carrying two scenario IDs or two spec scenarios claiming one ID
- **WHEN** the agent runs `earnest lint` in each project
- **THEN** each report identifies the conflicting claims by file and line and lint exits 1
- **AND** no ambiguous claim supplies a match to either side or traces its parent requirement

#### Scenario: A malformed tag or a mismatched title or project breaks the link

`earnest-scn-107`

- **GIVEN** the coding agent has a selected change with an unchecked task and a scenario with a matching BDD test
- **WHEN** the agent runs lint in separate copies after giving the tag a leading zero, a revision suffix, a requirement ID or another project's name, or changing only the BDD title
- **THEN** each report locates the invalid tag or mismatched heading and identifies the missing match
- **AND** each error remains an error during authoring, the requirement stays untraced and lint exits 1

#### Scenario: Equal titles in different capabilities match by ID

`earnest-scn-108`

- **GIVEN** the repo maintainer has two unit-tested requirements in different capabilities with identical scenario titles and distinct scenario IDs
- **AND** each BDD scenario has its own matching ID and title alongside an unrelated tag
- **AND** excluded generated folders and a nested project contain copies of the BDD scenarios
- **WHEN** the CI pipeline runs `earnest lint` without a judge
- **THEN** lint traces both requirements without duplicate or unmatched findings and exits 0
- **AND** it runs no tests and leaves the project unchanged
