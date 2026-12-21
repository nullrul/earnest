# judge-check Specification

## Purpose

Tell the repo maintainer and the coding agent where a model finds that code or tests do not do what a requirement says, and
let the maintainer overrule it.

## Requirements

### Requirement: Unsatisfied verdicts are findings

`earnest-req-2`

`earnest check` SHALL add a warning for each question the judge answers with "not satisfied", at the file and line the
judge names, to its findings.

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

### Requirement: An override holds while its code or tests are unchanged

`earnest-req-6`

`earnest check` SHALL accept an override while its fingerprint matches the text of the code or tests that it is about.
When they no longer match, it SHALL ask the judge again and report the override with both verdicts.

#### Scenario: An override whose code has changed is reported, and both verdicts show

`earnest-scn-8`

- **GIVEN** the repo maintainer has written an override, and the code it is about has changed since
- **WHEN** the coding agent runs `earnest check`
- **THEN** a warning at the override's line names the requirement and the fingerprint of the code as it is now
- **AND** the warning carries the maintainer's verdict and the judge's new one

#### Scenario: An override holds when its code only moves within the file

`earnest-scn-9`

- **GIVEN** the repo maintainer has written an override, and lines have been added above the code it is about
- **WHEN** the coding agent runs `earnest check`
- **THEN** the maintainer's verdict is the result for that question
- **AND** the SARIF log holds no finding about the override

### Requirement: The judge's finding gives the fingerprint for an override

`earnest-req-7`

`earnest check` SHALL print, in each finding for a "not satisfied" answer, the fingerprint that an override of that answer
has to name.

#### Scenario: An override with the printed fingerprint settles the finding

`earnest-scn-10`

- **GIVEN** the coding agent has run `earnest check`, and the judge finds a requirement's test not satisfied
- **AND** the repo maintainer has written an override with the fingerprint from that finding
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the SARIF log no longer holds that finding
- **AND** the maintainer's verdict is the result for that question

### Requirement: The judge reads the SHALL statement

`earnest-req-16`

`earnest check` SHALL ask the model whether the code does, and the tests check, what a requirement's statement says. The
statement is the text between the requirement's ID and its first scenario, less its `Needs:` and `Override:` lines. A
requirement with neither SHALL nor MUST in that text SHALL go unjudged.

#### Scenario: The judge is asked about the whole statement

`earnest-scn-21`

- **GIVEN** the repo maintainer has written a requirement with a statement of two sentences, and an override below it
- **WHEN** the coding agent runs `earnest check`
- **THEN** the question to the model holds both sentences and leaves out the override

#### Scenario: A requirement without a SHALL statement is reported and never judged

`earnest-scn-22`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a requirement whose text has neither SHALL nor MUST, and
  the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** an error at that requirement's line says that it has no statement with SHALL or MUST
- **AND** the SARIF log holds no verdict for it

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

### Requirement: A changed requirement first gets the change question

`earnest-req-27`

When a requirement's statement or a scenario step differs from the text it last judged, or it has a new scenario,
`earnest check` SHALL first ask the model whether the change alters what it demands, and send only the old and the new
text. On "no" it SHALL keep the verdicts of unchanged code and tests. On "yes" it SHALL judge the requirement again in full.
For a removed scenario alone it SHALL ask no model and keep the verdicts.

#### Scenario: A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again

`earnest-scn-39`

- **GIVEN** the specs are committed in a Git repository, and the coding agent has run `earnest check`, with a model that
  records each question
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

- **GIVEN** the specs are committed in a Git repository, and the coding agent has run `earnest check`, with a model that
  records each question
- **AND** the repo maintainer has added a scenario under the first requirement, has changed a step of a scenario under
  the second, and has removed a scenario under the third, and has kept all three statements
- **AND** the model answers the change question with "yes" for the first and "no" for the second
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the questions that the model receives in that run are exactly these: one change question for each of the first
  two, which holds the old and the new statement and scenario steps, and the judge's questions for the first, with its
  statement
- **AND** the SARIF log gives the second and the third requirement their saved verdicts

### Requirement: The old text of a requirement comes from Git

`earnest-req-30`

`earnest check` SHALL read the old statement and scenario steps of a changed requirement from Git, at the commit that the
assessment record keeps for it. Per requirement, the record SHALL keep a commit whose spec holds the text it last judged,
and the digest of that text. When the record has no commit, or Git cannot give the file at that commit, or the text from
Git has another digest, `earnest check` SHALL judge the requirement in full.

#### Scenario: A requirement whose old text Git cannot give is judged in full

`earnest-scn-40`

- **GIVEN** the coding agent has run `earnest check`, and the record holds the verdicts of two requirements: the first
  with no commit, as in a record from an earlier release, and the second with a commit that the Git repository does not
  hold
- **AND** the repo maintainer has since changed the statement of each
- **WHEN** the coding agent runs `earnest check` again, with a model that records each question
- **THEN** the questions that the model receives in that run are exactly the judge's questions for both requirements,
  each with its statement as it is now

### Requirement: A requirement whose demand changed is judged again in full

`earnest-req-29`

When the model answers "yes" to the change question, `earnest check` SHALL judge the requirement again in full, against
its new statement. It SHALL ask the `implemented` question, whether the code does what the new statement says, and the
`tested` question, whether the tests check that new demand. Each question SHALL send the full current code and test
regions.

#### Scenario: A requirement whose demand changed is judged against its new statement with its full code and tests

`earnest-scn-43`

- **GIVEN** the specs are committed in a Git repository, and the coding agent has run `earnest check`, with a model that
  records each question
- **AND** the repo maintainer has changed what the statement of one requirement demands, and the coding agent has since
  changed two lines in its code
- **AND** the model answers the change question with "yes"
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the model receives the `implemented` question with the new statement and the full current code region
- **AND** it receives the `tested` question with the new statement and the full current test regions

### Requirement: Changed code or tests are judged again from their diff

`earnest-req-28`

When a requirement's code or tests changed since its last verdict, and its text is unchanged or the change question
answers "no", `earnest check` SHALL judge them again. The question SHALL send the current statement and the diff of each
changed region since the last verdict. The assessment record SHALL keep the text of each region that it judged, and the
diff SHALL come from that text. For a region with no text in the record, the question SHALL send the full current region.

#### Scenario: A requirement whose code changed is judged again from the diff

`earnest-scn-42`

- **GIVEN** the coding agent has run `earnest check`, with a model that records each question
- **AND** the coding agent has since changed two lines in the code of one requirement
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the question that the model receives about that code holds the current statement and a diff of the two changed
  lines
- **AND** the assessment record then holds the new text of that code region
