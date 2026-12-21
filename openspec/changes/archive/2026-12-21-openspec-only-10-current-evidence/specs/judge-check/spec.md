# Spec Delta

## MODIFIED Requirements

### Requirement: earnest check runs the lint step, the judge and the evidence

`earnest-req-25`

`earnest check` SHALL first require the model named by `EARNEST_JUDGE` and exit 2 saying what to set if it is absent.
It SHALL run lint, measure current tests and require all mandatory evidence to pass before judgement, reuse or
an override. Only then SHALL it evaluate verdicts and run mutations, in that order. One SARIF log SHALL include
findings from all completed steps. An unrelated lint error SHALL leave eligible findings visible.

#### Scenario: earnest check reports the findings of the lint step, the judge and the evidence

`earnest-scn-35`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a requirement that has no SHALL statement and a test
  too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds the error for the requirement that has no SHALL statement
- **AND** it holds the warning for the test that the judge finds not satisfied
- **AND** it holds an error at each covered source line where a break went unnoticed
- **AND** the check exits with code 1

#### Scenario: earnest check without a model says what to set

`earnest-scn-36`

- **GIVEN** the repo maintainer's "seeded-change" repository, and no `EARNEST_JUDGE` set
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the check exits with code 2 and writes no SARIF log
- **AND** stderr says to set `EARNEST_JUDGE`

### Requirement: The judge asks the model only about what changed

`earnest-req-26`

After mandatory passes, `earnest check` SHALL reuse saved verdicts without new verdict questions once it
establishes unchanged obligations, code and tests with compatible scope, IDs, judge configuration, prompt and
schema. Removing scenario text alone asks for less. For a compatible entry with unchanged obligations, changed
code or tests SHALL trigger judgement by region diff. Incompatible history or changed obligations SHALL require
full judgement.

#### Scenario: An unchanged requirement keeps its saved verdicts

`earnest-scn-37`

- **GIVEN** the coding agent has run `earnest check`, with a model that records each question
- **WHEN** the coding agent runs `earnest check` again, with the same files
- **THEN** the SARIF log is the same as after the first run
- **AND** the list of questions that the model has received is the same as after the first run

#### Scenario: A requirement whose test changed is judged again

`earnest-scn-38`

- **GIVEN** the coding agent has run `earnest check`, with a model that records each question
- **AND** the coding agent has since edited the test of one requirement
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the questions that the model receives in that run are exactly the judge's questions for that requirement,
  with the diff of the edited test

#### Scenario: Another configured judge cannot reuse a saved verdict

`earnest-scn-65`

- **GIVEN** the CI pipeline has a successful assessment for one requirement from an offline judge
- **WHEN** it repeats `earnest check` with passing tests and a different offline judge ID
- **THEN** the new judge receives both full questions for the requirement
- **AND** an unchanged repeat with that judge measures the tests again and asks no new questions
