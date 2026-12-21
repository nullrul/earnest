# Spec Delta

## MODIFIED Requirements

### Requirement: A requirement needs a tagged test

`earnest-req-11`

`earnest lint` SHALL report an error at the requirement's file and line for each missing required kind of test tag.
A requirement SHALL need a unit test by default, or the test kinds that its `Needs:` line lists. If any linked
required test passes without executing production code, `earnest check` SHALL report a gap at the requirement's
file and line and identify that test, even when another linked test executes production code.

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
