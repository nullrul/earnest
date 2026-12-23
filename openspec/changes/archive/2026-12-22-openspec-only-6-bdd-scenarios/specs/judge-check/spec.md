# Spec Delta

## MODIFIED Requirements

### Requirement: Unsatisfied verdicts are findings

`earnest-req-2`

`earnest check` SHALL report each unsatisfied judge verdict as a warning at the cited file and line.
The warning SHALL carry the judge's observation, including its reasoning, and the summary SHALL include
that reasoning.

#### Scenario: Against the stub model the judge check reports its findings

`earnest-scn-3`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the findings of the lint step and the judge are exactly two: an error for the requirement that has no SHALL
  statement, and a warning for the test that the judge finds not satisfied
- **AND** the check exits with code 1

#### Scenario: earnest lint asks no model even when a judge is set

`earnest-scn-4`

- **GIVEN** the repo maintainer's "seeded-change" repository, with overrides, and the stub model as the judge
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one finding, the error for the requirement that has no SHALL statement
- **AND** the summary gives the judged percentage as 0

#### Scenario: A not-satisfied verdict is a warning with the judge's reasoning and location

`earnest-scn-94`

- **GIVEN** the repo maintainer's "seeded-change" repository has overrides and a stub judge that finds the rate-limit test unsatisfactory
- **WHEN** the coding agent runs `earnest check`
- **THEN** the `earnest/judge-not-satisfied` warning carries the judge's negative test observation at `tests/test_auth.py` line 6
- **AND** the warning and summary explain that the test counts three failures and never reaches the fifth

### Requirement: An override holds while its code or tests are unchanged

`earnest-req-6`

`earnest check` SHALL use a matching override as the maintainer's observation without asking its question.
On fingerprint drift it SHALL ask again, report both verdicts at the override line, use the judge's verdict
for the result and trace level, and warn at the cited location for a negative verdict. Only requirements
with every question satisfied or overridden SHALL count as judged.

#### Scenario: An override whose code has changed is reported, and both verdicts show

`earnest-scn-8`

- **GIVEN** the repo maintainer has written an override, and the code it is about has changed since
- **AND** the judge finds the changed code unsatisfactory
- **WHEN** the coding agent runs `earnest check`
- **THEN** a warning at the override's line names the requirement and the fingerprint of the code as it is now
- **AND** the warning carries the maintainer's verdict and the judge's new one
- **AND** a separate `earnest/judge-not-satisfied` warning identifies the source file and line the judge cites
- **AND** the judge's negative verdict is the implementation result and the requirement remains traced

#### Scenario: An override holds when its code only moves within the file

`earnest-scn-9`

- **GIVEN** the repo maintainer has written an override, and lines have been added above the code it is about
- **WHEN** the coding agent runs `earnest check`
- **THEN** the maintainer's verdict is the result for that question
- **AND** the SARIF log holds no finding about the override

#### Scenario: The judged percentage counts the requirements whose every question is satisfied or overridden

`earnest-scn-95`

- **GIVEN** the repo maintainer's "seeded-change" repository has two matching implementation overrides
- **AND** one test verdict is satisfied, another is unsatisfied and the third requirement has no SHALL statement
- **WHEN** the coding agent runs `earnest check` with the stub judge
- **THEN** only the requirement with the matching override and satisfied test verdict reaches evidenced
- **AND** the other two remain traced
- **AND** the SARIF log and summary report 33 percent judged across the three requirements

#### Scenario: An override is the observation of record, and the judge is not asked its question

`earnest-scn-96`

- **GIVEN** the repo maintainer's "seeded-change" repository has matching implementation overrides for the rate limit and lockout notice
- **WHEN** the coding agent runs `earnest check` with the stub judge
- **THEN** the SARIF log gives the maintainer's implementation observations at their override locations with the rate-limit reason
- **AND** it gives the judge's unsatisfied rate-limit test verdict and satisfied lockout-notice test verdict at their cited lines
- **AND** the judge receives only the two test questions and the assessment stores only those two judge verdicts

### Requirement: A changed requirement first gets the change question

`earnest-req-27`

With compatible history and verified prior text, `earnest check` SHALL first ask whether statement edits, step
edits or added scenarios change the demand. Send only old and new statements and steps. On "yes" judge in full.
A removal alone skips that question. On "no" or removal alone it SHALL keep valid positive and negative
verdicts only if measured code and tagged unit and integration test regions match. Changed regions require verdict questions
showing their diffs.

#### Scenario: A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again

`earnest-scn-39`

- **GIVEN** the coding agent has run `earnest check` on committed specs with a model that records each question
- **AND** the repo maintainer has reworded the statement of a first requirement and kept what it demands, and has changed
  what the statement of a second requirement demands
- **AND** the model answers the change question with "no" for the first and "yes" for the second
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the questions that the model receives in that run are exactly these: one change question for each of the two,
  which holds only the old statement and scenario steps from Git and the new ones from the work tree, and for the second
  the question whether its code does and the question whether its tests check what its new statement demands
- **AND** the SARIF log gives the first requirement its saved verdicts

#### Scenario: A requirement whose scenario changed gets the change question first

`earnest-scn-41`

- **GIVEN** the coding agent has run `earnest check` on committed specs with a model that records each question
- **AND** the third requirement has one satisfied and one unsatisfied verdict
- **AND** the repo maintainer has added a scenario under the first requirement, reworded a step under the second
  and removed a scenario under the third, updating the matching BDD cases
- **AND** all statements, measured code regions and tagged unit and integration test bodies remain unchanged
- **AND** the model answers the change question with "yes" for the first and "no" for the second
- **WHEN** the coding agent runs `earnest check` again
- **THEN** only the first two requirements get a change question, each with just the old and new statements and scenario steps
- **AND** only the first gets verdict questions, each with its statement and all current steps in order, including the addition
- **AND** the SARIF log gives the second its saved verdicts and the third its saved positive and negative verdicts

#### Scenario: Removing a scenario and its linked test changes the judgement inputs

`earnest-scn-67`

- **GIVEN** the coding agent has run `earnest check` on committed specs with two scenarios, their matching BDD cases and two linked unit tests
- **AND** the repo maintainer removes one scenario, its matching BDD case and its linked unit test while all remaining mandatory cases pass and measure production code
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the judge receives no change question
- **AND** both verdict questions include the statement, only the remaining scenario's steps and a diff removing the deleted test
