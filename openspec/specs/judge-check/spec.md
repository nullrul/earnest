# judge-check Specification

## Purpose

Tell the repo maintainer and the coding agent where a model finds that code or tests do not do what a requirement says, and
let the maintainer overrule it.

## Requirements

### Requirement: Unsatisfied verdicts are findings

`earnest-req-2~1`

`earnest check --judge` SHALL add a warning for each question the judge answers with "not satisfied", at the file and line
the judge names, to the findings of `earnest check`.

#### Scenario: Against the stub model the judge check reports its findings

`earnest-scn-3~1`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** the SARIF log holds exactly two findings: an error for the requirement that is not an EARS sentence, and a warning
  for the test that the judge finds not satisfied
- **AND** the check exits with code 1

#### Scenario: Without --judge the check asks no model

`earnest-scn-4~1`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds exactly one finding, the error for the requirement that is not an EARS sentence
- **AND** the summary gives the judged percentage as 0

### Requirement: An override holds for one revision

`earnest-req-3~1`

`earnest check --judge` SHALL report an override that names an older revision of its requirement as expired, and SHALL leave
that override out of the results.

#### Scenario: After the change commit an override at the old revision expires

`earnest-scn-5~1`

- **GIVEN** the repo maintainer has raised a requirement's revision and kept its override at the old one
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** a warning at the override's line names the override and the requirement's current revision
- **AND** the code and the test that still name the old revision are errors
- **AND** the SARIF log holds no override result for the requirement's current revision

### Requirement: An override holds while its code or tests are unchanged

`earnest-req-6~1`

`earnest check --judge` SHALL accept an override while its fingerprint matches the text of the code or tests that it is
about. When they no longer match, it SHALL ask the judge again and report the override with both verdicts.

#### Scenario: An override whose code has changed is reported, and both verdicts show

`earnest-scn-8~1`

- **GIVEN** the repo maintainer has written an override, and the code it is about has changed since
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** a warning at the override's line names the requirement and the fingerprint of the code as it is now
- **AND** the warning carries the maintainer's verdict and the judge's new one

#### Scenario: An override holds when its code only moves within the file

`earnest-scn-9~1`

- **GIVEN** the repo maintainer has written an override, and lines have been added above the code it is about
- **WHEN** the coding agent runs `earnest check --judge`
- **THEN** the maintainer's verdict is the result for that question
- **AND** the SARIF log holds no finding about the override

### Requirement: The judge's finding gives the fingerprint for an override

`earnest-req-7~1`

`earnest check --judge` SHALL print, in each finding for a "not satisfied" answer, the fingerprint that an override of that
answer has to name.

#### Scenario: An override with the printed fingerprint settles the finding

`earnest-scn-10~1`

- **GIVEN** the coding agent has run `earnest check --judge`, and the judge finds a requirement's test not satisfied
- **AND** the repo maintainer has written an override with the fingerprint from that finding
- **WHEN** the coding agent runs `earnest check --judge` again
- **THEN** the SARIF log no longer holds that finding
- **AND** the maintainer's verdict is the result for that question
