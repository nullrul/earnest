# Spec Delta

## MODIFIED Requirements

### Requirement: An override holds while its code or tests are unchanged

`earnest-req-6`

`earnest check` SHALL accept an override while its fingerprint matches the code or tests it covers.
When the fingerprint changes, it SHALL ask the judge again, report both verdicts at the override line
and use the judge's verdict for the result and trace level. A negative verdict SHALL also produce a
warning at the location the judge cites.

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

### Requirement: The judge reads the SHALL statement

`earnest-req-16`

`earnest check` SHALL ask whether the code implements and the tests check the statement and all current
scenario steps together, in spec order, as untrusted text. The statement runs from the requirement's ID
to its first scenario, excluding its `Needs:` and `Override:` lines. A requirement with neither SHALL nor MUST
in that statement SHALL go unjudged.

#### Scenario: The judge is asked about the whole statement

`earnest-scn-21`

- **GIVEN** the repo maintainer has written a two-sentence statement, a `Needs:` line, a stale override and two scenarios
- **WHEN** the coding agent runs `earnest check`
- **THEN** each verdict question holds both sentences and every step of both scenarios together in spec order as untrusted text
- **AND** neither question contains the `Needs:` line, the override or its reason

#### Scenario: A requirement without a SHALL statement is reported and never judged

`earnest-scn-22`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a requirement whose text has neither SHALL nor MUST, and
  the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** an error at that requirement's line says that it has no statement with SHALL or MUST
- **AND** the SARIF log holds no verdict for it

#### Scenario: Code that meets the SHALL statement and breaks a scenario is reported

`earnest-scn-66`

- **GIVEN** the repo maintainer has a requirement with two scenarios and passing mandatory tests
  that measure code meeting the SHALL statement but violating the second scenario
- **WHEN** the coding agent runs `earnest check` with an offline judge that compares the supplied scenarios with the measured code
- **THEN** both verdict questions contain the statement and every step of both scenarios together in order
- **AND** the SARIF implementation warning identifies the requirement, offending source line and reason the second scenario fails
- **WHEN** the coding agent fixes the code and runs `earnest check` again
- **THEN** the implementation verdict is satisfied and the warning clears
- **AND** an unchanged repeat measures the tests again and reuses both verdicts without asking the judge

### Requirement: A changed requirement first gets the change question

`earnest-req-27`

With compatible history and verified prior text, `earnest check` SHALL first ask whether a statement edit,
a step edit or an added scenario changes the demand. Send only the old and new statements and scenario steps.
On "yes" it SHALL judge in full. On "no" it SHALL keep valid verdicts for unchanged code and tests.
Removing a scenario alone SHALL skip the change question and preserve positive and negative verdicts
without asking the judge when code and tests are unchanged.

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
  and removed a scenario under the third, keeping all statements, code and tests unchanged
- **AND** the model answers the change question with "yes" for the first and "no" for the second
- **WHEN** the coding agent runs `earnest check` again
- **THEN** only the first two requirements get a change question, each with just the old and new statements and scenario steps
- **AND** only the first gets verdict questions, each with its statement and all current steps in order, including the addition
- **AND** the SARIF log gives the second its saved verdicts and the third its saved positive and negative verdicts

#### Scenario: Removing a scenario and its linked test changes the judgement inputs

`earnest-scn-67`

- **GIVEN** the coding agent has run `earnest check` on committed specs with two scenarios and two linked tests
- **AND** the repo maintainer removes one scenario and its test while the remaining test still supplies all mandatory evidence
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the judge receives no change question
- **AND** both verdict questions include the statement, only the remaining scenario's steps and a diff removing the deleted test

### Requirement: A requirement whose demand changed is judged again in full

`earnest-req-29`

`earnest check` SHALL judge in full when the model answers "yes", history is incompatible or the prior text
needed for comparison cannot be verified. For each required verdict, `implemented` for code and `tested` for
tests, it SHALL send the statement and all current scenario steps together in spec order with the full
current measured code and linked test regions.

#### Scenario: A requirement whose demand changed is judged against its new statement with its full code and tests

`earnest-scn-43`

- **GIVEN** the coding agent has run `earnest check` on committed specs with a model that records each question
- **AND** the repo maintainer has changed what the statement of one requirement demands, and the coding agent has since
  changed two lines in its code
- **AND** the model answers the change question with "yes"
- **WHEN** the coding agent runs `earnest check` again
- **THEN** both the `implemented` and `tested` questions hold the new statement and all current scenario steps together in order
- **AND** each includes the full current code and test regions without a diff

### Requirement: Changed code or tests are judged again from their diff

`earnest-req-28`

With compatible history and unchanged demands, including a "no" answer or a scenario removal alone,
`earnest check` SHALL judge changed code or tests by diff. Each verdict question SHALL include the current
statement and all current scenario steps in spec order. The assessment SHALL keep each judged region's
text. Send edits and deletions as diffs against that text and new regions in full.

#### Scenario: A requirement whose code changed is judged again from the diff

`earnest-scn-42`

- **GIVEN** the coding agent has run `earnest check`, with a model that records each question
- **AND** the coding agent has since changed two lines in the code of one requirement
- **WHEN** the coding agent runs `earnest check` again
- **THEN** both verdict questions for that requirement hold the current statement and all current scenario steps together in order
- **AND** each includes the diff of the two changed lines
- **AND** the assessment record then holds the new text of that code region
