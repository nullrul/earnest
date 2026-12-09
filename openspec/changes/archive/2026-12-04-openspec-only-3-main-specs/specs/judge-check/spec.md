# judge-check Specification

## MODIFIED Requirements

### Requirement: Unsatisfied verdicts are findings

`earnest-req-2~1`

`earnest check --judge` SHALL add a warning for each question the judge answers with "not satisfied", at the file and line
the judge names, to the findings of `earnest check`.

#### Scenario: Against the stub model the judge check reports its findings

`earnest-scn-3~2`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** the SARIF log holds exactly two findings: an error for the requirement that has no SHALL statement, and a warning
  for the test that the judge finds not satisfied
- **AND** the check exits with code 1

#### Scenario: Without --judge the check asks no model

`earnest-scn-4~2`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds exactly one finding, the error for the requirement that has no SHALL statement
- **AND** the summary gives the judged percentage as 0

## ADDED Requirements

### Requirement: The judge reads the SHALL statement

`earnest-req-16~1`

`earnest check --judge` SHALL ask the model whether the code does, and the tests check, what a requirement's statement says.
The statement is the text between the requirement's ID and its first scenario, less its `Needs:` and `Override:` lines. A
requirement with neither SHALL nor MUST in that text SHALL go unjudged.

#### Scenario: The judge is asked about the whole statement

`earnest-scn-21~1`

- **GIVEN** the repo maintainer has written a requirement with a statement of two sentences, and an override below it
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** the question to the model holds both sentences and leaves out the override

#### Scenario: A requirement without a SHALL statement is reported and never judged

`earnest-scn-22~1`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a requirement whose text has neither SHALL nor MUST, and
  the stub model as the judge
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** an error at that requirement's line says that it has no statement with SHALL or MUST
- **AND** the SARIF log holds no verdict for it
