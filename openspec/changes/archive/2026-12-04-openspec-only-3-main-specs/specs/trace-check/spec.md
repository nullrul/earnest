# trace-check Specification

## ADDED Requirements

### Requirement: Every finding names its fix

`earnest-req-15~1`

`earnest check` SHALL say, in the message of each finding, which change to the file would fix it.

#### Scenario: Every finding names the change that fixes it

`earnest-scn-20~1`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest check`
- **THEN** the message of each finding names its fix, such as the ID to write or the tag to add
