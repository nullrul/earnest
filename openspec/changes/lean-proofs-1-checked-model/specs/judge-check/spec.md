# judge-check delta

## MODIFIED Requirements

### Requirement: earnest check runs the lint step, the judge and the evidence

`earnest-req-25`

`earnest check` SHALL first require the model named by `EARNEST_JUDGE` and exit 2 saying what to set if it is absent.
It SHALL run lint, check each proof, measure current tests and require all mandatory evidence to pass before judgement,
reuse or an override. Only then SHALL it evaluate verdicts, ask about each model and run mutations, in that order. One
SARIF log SHALL include findings from all completed steps. An unrelated lint error SHALL leave eligible findings visible.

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

### Requirement: An unusable file of canned answers stops the check

`earnest-req-139`

`earnest check` SHALL exit 2 and say what is wrong when the file of canned answers cannot be read, is not an object
of requirement entries with well-formed verdict and change answers, names a key twice or lacks a verdict or change
answer that it must ask for. A missing or unusable answer about a mark or a model SHALL NOT stop the check.

#### Scenario: A file that holds no answer to a question stops the check

`earnest-scn-370`

- **GIVEN** the repo maintainer has a requirement with passing tests and a file of canned answers that holds none of them
- **WHEN** the coding agent runs `earnest check`
- **THEN** it exits 2, names the requirement and the question that have no answer and writes no SARIF log

#### Scenario: A canned verdict that cites line zero stops the check

`earnest-scn-561`

- **GIVEN** the repo maintainer has a file of canned answers with a tested verdict that cites line zero
- **WHEN** the coding agent runs `earnest check`
- **THEN** it exits 2, names the file, says that lines start at one and writes no SARIF log
