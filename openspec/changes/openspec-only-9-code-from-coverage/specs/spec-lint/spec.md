# spec-lint Specification

## MODIFIED Requirements

### Requirement: A requirement needs a tagged test

`earnest-req-11`

`earnest lint` SHALL report an error, at the file and line of the requirement, for each kind of tag that a requirement
needs and no tag gives it. A requirement SHALL need a unit test by default, or the test kinds that its `Needs:` line lists.
If all required test links are present but the linked tests execute no production code, `earnest check`
SHALL report a gap at the requirement's file and line.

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
