# judge-check Specification

## Purpose

Tell the repo maintainer and the coding agent where a model finds that code or tests do not do what a requirement says, and
let the maintainer overrule it.

## Requirements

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

### Requirement: The judge reads no hidden comment

`earnest-req-125`

`earnest check` SHALL show the judge the statement and the scenario steps, old and new, without the text of an HTML
comment in them. A comment that Markdown could show SHALL stay, such as one in a code span, a code
fence or an indented line, or one that a paragraph opens and does not close. All other text SHALL stay as written, so
that the saved verdicts of a requirement without a comment still count.

#### Scenario: Text inside an HTML comment never reaches the judge

`earnest-scn-334`

- **GIVEN** the repo maintainer has a statement and a scenario step that each hold an HTML comment with a note to the judge
- **AND** the statement shows a comment in a code span
- **WHEN** the coding agent runs `earnest check` with a model that records each question
- **THEN** both verdict questions hold the statement and every step without the notes
- **AND** both hold the code span as written

#### Scenario: An added comment asks the judge nothing

`earnest-scn-335`

- **GIVEN** the coding agent has run `earnest check` on committed specs with a model that records each question
- **AND** the repo maintainer has since added an HTML comment below a statement
- **WHEN** the coding agent runs `earnest check` again
- **THEN** the model receives no question in that run
- **AND** the SARIF log gives the requirement its saved verdicts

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

### Requirement: Claude Code answers the required verdict questions together

`earnest-req-35`

With Claude Code selected, `earnest check` SHALL ask the installed CLI for each requirement’s
unresolved verdicts together in one bounded, noninteractive request with tools and session persistence disabled.
It SHALL ask a needed change question separately and omit questions settled by matching overrides.
It SHALL keep the requested model unchanged and use the configured selector for reuse. Reported model
identity is optional diagnostic information.

#### Scenario: One valid CLI response supplies both verdicts and an unchanged repeat makes no call

`earnest-scn-68`

- **GIVEN** the repo maintainer has one requirement, passing mandatory tests, no saved verdicts and an offline
  Claude Code fixture that confirms the subscription login and returns a valid pair without model identity
- **WHEN** the coding agent runs `earnest check` with `EARNEST_JUDGE=claude-code:<full-id>`
- **THEN** the fixture records one status process followed by one noninteractive model request with that full
  ID, tools disabled and session persistence disabled
- **AND** the request includes the statement, all current scenarios, measured code and linked tests together
- **AND** the report shows distinct `implemented` and `tested` observations from that response
- **WHEN** the coding agent repeats the check unchanged
- **THEN** the required tests run and are measured again, both observations remain the same and the fixture
  records no additional status process or model request

#### Scenario: A different reported model ID preserves a valid negative verdict

`earnest-scn-69`

- **GIVEN** the repo maintainer has passing mandatory tests and an offline Claude Code fixture reporting a
  different model ID with a valid negative implementation verdict and a satisfied test verdict
- **WHEN** the coding agent runs `earnest check`
- **THEN** the implementation warning gives the cited source line and reason and the test verdict stays satisfied
- **AND** the saved judge selection still names the requested model

#### Scenario: A change of judge selector requires a fresh Claude Code pair

`earnest-scn-70`

- **GIVEN** the coding agent has two copies of a project with one passing requirement, one with saved stub verdicts
  and one with saved verdicts from the retired SDK
- **WHEN** the coding agent runs `earnest check` in each copy with a Claude Code selector and an offline CLI fixture
  and repeats each check with only the requested model changed
- **THEN** each check sends one full verdict request for its own model
- **AND** an unchanged third check in each copy with the second model sends none

#### Scenario: A separate change request leaves a matching override in force

`earnest-scn-71`

- **GIVEN** the repo maintainer has a verified prior statement, a matching implementation override and passing
  tests for an edited requirement with unchanged code
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture that answers yes to the change question
- **THEN** one comparison request carries only the old and new statements and scenario steps
- **AND** the next request asks only for the test verdict and the report credits the maintainer for implementation

### Requirement: Live requests require the existing Claude Code subscription login

`earnest-req-36`

`earnest check` SHALL accept only `stub:<path>` offline or `claude-code:<full-id>` live. It SHALL run read-only
`claude auth status` through the same launcher only for a fresh live question after required tests pass and require
JSON confirming the existing subscription login before sending it. Claude Code manages login, policy and
plan selection. Earnest SHALL never use API keys, switch accounts, inspect billing or fall back to another
judge, SDK or provider.

#### Scenario: An invalid or retired selector starts no judge process

`earnest-scn-72`

- **GIVEN** the CI pipeline has an offline CLI fixture and a project ready to check
- **WHEN** it runs `earnest check` separately with the retired `anthropic:<model>` selector and an empty `claude-code:` selector
- **THEN** each run exits 2 with guidance naming the supported selectors and starts no judge process

#### Scenario: An unconfirmed subscription login stops before a model request

`earnest-scn-73`

- **GIVEN** the coding agent needs a fresh verdict after all required tests pass
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture whose status reports no subscription login
- **THEN** one status check runs and the command exits 2 with a login diagnostic that omits account data
- **AND** no model request or alternate judge runs

#### Scenario: A failed required case prevents even a Claude Code status check

`earnest-scn-74`

- **GIVEN** the repo maintainer has a saved Claude Code verdict pair for one requirement and an offline CLI fixture
- **WHEN** the coding agent runs `earnest check` with the same selector and a required case fails
- **THEN** the command exits nonzero before reuse or mutation and the offline fixture records no status or model process

### Requirement: Claude Code failures leave the previous assessment intact

`earnest-req-37`

`earnest check` SHALL validate the entire structured CLI answer before accepting any part. Each requested verdict
requires a result, nonblank reasoning and a file and positive integer line number in the corresponding
current region. On CLI failure, timeout, refusal or invalid answer, the command SHALL exit 2 with a concise
diagnostic, preserve the previous assessment and stop without retry or fallback. Diagnostics SHALL omit account data, prompts and raw responses.

#### Scenario: A failed Claude Code request stops after one attempt

`earnest-scn-75`

- **GIVEN** the coding agent has a previous assessment and needs a new verdict pair after a code edit
- **WHEN** the coding agent runs separate checks with an offline Claude Code fixture that times out, refuses, exits
  unsuccessfully, returns malformed output or supplies only one verdict
- **THEN** each model request is time-limited and `earnest check` exits 2 with a diagnostic identifying the failure
  without disclosing account data, prompt text or raw output
- **AND** each run sends one model request, uses no fallback and leaves the previous assessment unchanged

#### Scenario: A verdict citing the wrong current region invalidates the pair

`earnest-scn-76`

- **GIVEN** the repo maintainer has a prior assessment and changed code needing both verdicts
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture returning a valid implementation
  verdict and a test verdict citing a measured production line outside the linked tests
- **THEN** the command exits 2 after one verdict request, records neither verdict and preserves the prior assessment

### Requirement: A marked mutant is equivalent only when the judge confirms it

`earnest-req-61`

For each surviving mutant `earnest check` SHALL print the change and the `**Equivalent**:` line that marks it. For a mark
that names exactly one change it SHALL ask the judge once whether both versions are functionally equivalent.
Only a confirmed mark SHALL stop the mutant from counting as a miss. Otherwise the report SHALL say why it still counts.
An answer SHALL be reused only for the same judge and file, and a rejection SHALL outlive a removed mark or requirement.

#### Scenario: A confirmed mark stops one equivalent mutant from counting

`earnest-scn-173`

- **GIVEN** the repo maintainer has a limit function with exact tests and one mutant that behaves like the original
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 and the error at the mutant's line shows the change and the line that marks it
- **WHEN** the repo maintainer copies that line into the requirement with a reason and the judge confirms it
- **THEN** the next check asks one equivalence question that shows both versions and leaves out the maintainer's reason
- **AND** the requirement reaches evidenced and the check exits 0
- **AND** an unchanged repeat asks nothing and gives the same report

#### Scenario: A mark that the judge does not confirm leaves the mutant counting

`earnest-scn-174`

- **GIVEN** the repo maintainer has marked the surviving mutant
- **WHEN** the coding agent runs `earnest check` with a judge that rejects the mark, has no answer or gives a malformed one
- **THEN** each check exits 1 with the error at the mutant's line and the reason why the mark does not count
- **AND** the requirement stays judged

#### Scenario: An edit to the marked function voids the mark

`earnest-scn-175`

- **GIVEN** the repo maintainer has a mark that the judge confirmed
- **WHEN** the coding agent edits the marked function and runs `earnest check`
- **THEN** a warning at the mark says that no surviving mutant has its fingerprint
- **AND** the error at the mutant's line prints a new fingerprint and the check exits 1

#### Scenario: An answer serves only the judge that gave it and the file that it saw

`earnest-scn-176`

- **GIVEN** the repo maintainer has a mark that the stub judge confirmed
- **WHEN** the coding agent runs `earnest check` with an isolated fake Claude Code in place of the stub
- **THEN** the fake receives the equivalence question once and its negative answer makes the mutant count
- **WHEN** the coding agent returns to the stub and adds a function elsewhere in the file
- **THEN** the mark still names the mutant and the stub is asked again

#### Scenario: A line that marks no single mutant or gives no reason is an error

`earnest-scn-177`

- **GIVEN** the repo maintainer writes `**Equivalent**:` lines with a wildcard, without a reason or with the printed placeholder
- **WHEN** the coding agent runs `earnest lint`
- **THEN** each line is an `earnest/near-miss` error at its place and lint exits 1

### Requirement: Confirmed equivalent mutants stay visible

`earnest-req-62`

`earnest check` and `earnest lint` SHALL report each change whose confirmed mark supports a result as one note at its
first mark, with the change, each maintainer's reason, and the judge and its reasoning. The summary SHALL count these
notes. Lint SHALL credit the saved result only while a mark of the change, the saved answer, the file and the question's
rules are unchanged, and SHALL ask no judge.

#### Scenario: Lint shows a confirmed mark and withdraws the credit with it

`earnest-scn-178`

- **GIVEN** the repo maintainer has a mark that the judge confirmed
- **WHEN** the coding agent runs `earnest lint` without a judge
- **THEN** the requirement is evidenced and a note at the mark gives the change, both reasons and the judge
- **AND** the summary counts one equivalent mutant
- **WHEN** the repo maintainer removes the mark, or edits another function of the file, and lint runs again
- **THEN** the requirement is only traced and no note remains

### Requirement: A confirmed mark counts for every requirement that measures the change

`earnest-req-171`

`earnest check` SHALL count a confirmed `**Equivalent**` mark for every requirement that measures the change, whichever
requirement's text holds the mark. It SHALL ask the judge once for each change and reuse a saved answer to the same
question from any requirement. Where saved answers differ, a rejection SHALL win. A mark that fits different changes
SHALL count for none. Check SHALL warn about a mark only when no requirement has a survivor with its fingerprint.

**Decision**: the repo maintainer chose this rule, so that a change in shared code needs one mark, not one for each requirement.

**Reason**: the question shows the file and the change and names no requirement, so its answer is the same for all of them.

**Limit**: an `**Unmutable**` mark counts only for its own requirement, because its question shows that requirement's text and tests.

#### Scenario: One mark counts for every requirement that measures the change

`earnest-scn-450`

- **GIVEN** the repo maintainer has two requirements for one function and a mark of its only survivor in the first
- **WHEN** the coding agent runs `earnest check` with an offline judge that confirms the mark
- **THEN** the judge is asked once, both requirements reach evidenced and the check exits 0
- **AND** one note stands at the mark and the summary counts one equivalent mutant

#### Scenario: A rejected mark wins no second answer in another requirement

`earnest-scn-451`

- **GIVEN** the repo maintainer has two requirements for one function and a mark that the offline judge rejected in the first
- **WHEN** the repo maintainer moves the mark into the second requirement, where the judge would confirm it, and the coding agent runs `earnest check`
- **THEN** the judge is not asked and the check exits 1
- **AND** both requirements have an error that points to the moved mark and gives the first answer

#### Scenario: Lint credits a requirement that rests on another's mark only while the mark stands

`earnest-scn-452`

- **GIVEN** the coding agent has completed a check in which both requirements rest on the mark in the first
- **WHEN** the coding agent runs `earnest lint`
- **THEN** both requirements are evidenced and one note stands at the mark
- **WHEN** the repo maintainer removes the mark and the coding agent runs `earnest lint`
- **THEN** both requirements are only traced and no note remains

#### Scenario: A change that two requirements mark is asked about and reported once

`earnest-scn-453`

- **GIVEN** the repo maintainer has two requirements for one function, and both mark its only survivor
- **WHEN** the coding agent runs `earnest check` with an offline judge that confirms the mark
- **THEN** the judge is asked once, both requirements reach evidenced and the check exits 0
- **AND** one note gives both reasons and the summary counts one equivalent mutant

### Requirement: A rejected question wins no second answer

`earnest-req-179`

Once a completed `earnest check` holds a judge's rejection of an `**Equivalent**` or `**Unmutable**` mark, no later check
SHALL ask that judge the same question again, and neither check nor lint SHALL count a confirmation of it. This SHALL
hold after any other answers, and after the mark, its requirement or the file changed and came back. A changed question
or another judge MAY be asked. A failed or malformed answer SHALL NOT be a rejection.

**Reason**: a judge can answer the same question differently. Asking until it confirms would make every mark count in the end.

**Limit**: a check that ends early, with exit 2 or an interrupt, leaves the assessment as it was, so a rejection it got is lost. So is one that a supervised worker's own check got, because the supervisor puts the assessment back.

**Limit**: main and each open change have their own history, so a rejection in one does not stop the question in another.

#### Scenario: Going back to the rejected file wins no second answer

`earnest-scn-470`

- **GIVEN** the repo maintainer has a mark that the offline judge rejected, and has moved it where the judge would confirm it
- **WHEN** the coding agent adds a comment to the marked file and runs `earnest check`
- **THEN** the judge is asked once and confirms the mark
- **WHEN** the coding agent takes the comment out again and runs `earnest check`
- **THEN** the judge is not asked, the check exits 1 and the errors give the first answer
- **AND** `earnest lint` credits neither requirement with evidence

#### Scenario: Going back to the judge that rejected a mark wins no second answer

`earnest-scn-471`

- **GIVEN** the repo maintainer has a mark that the offline judge rejected, and has moved it where the judge would confirm it
- **WHEN** the coding agent runs `earnest check` with another offline judge
- **THEN** that judge is asked once and confirms the mark
- **WHEN** the coding agent runs `earnest check` with the first judge again
- **THEN** the judge is not asked, the check exits 1 and the errors give the first answer

#### Scenario: Going back to the rejected tests of unmutable code wins no second answer

`earnest-scn-472`

- **GIVEN** the repo maintainer has an `**Unmutable**` mark that the offline judge rejected
- **WHEN** the coding agent adds a comment to the test and runs `earnest check`, and the judge now confirms the mark
- **THEN** the judge has answered twice and the check exits 0
- **WHEN** the coding agent takes the comment out of the test and runs `earnest check`
- **THEN** the judge has still answered twice, the check exits 1 and the error gives the first answer

### Requirement: Personal Claude Code customizations do not reach the judge

`earnest-req-63`

With Claude Code selected, `earnest check` SHALL start the login check and each model request with safe mode on and
no user, project or local settings source, so that the user's `CLAUDE.md` files, hooks and settings do not affect an
answer. Administrator-managed settings still apply.

#### Scenario: A judge process starts without personal customizations

`earnest-scn-180`

- **GIVEN** the repo maintainer needs a fresh verdict with an offline Claude Code fixture
- **WHEN** `earnest check` runs
- **THEN** the status process and each model request start with safe mode and an empty list of setting sources

### Requirement: Judge processes keep the network settings

`earnest-req-64`

With Claude Code selected, `earnest check` SHALL pass the proxy, certificate authority and client certificate variables
set in its environment to both judge processes, and SHALL pass no API key or authentication token. A relative
certificate path SHALL fail the judge request before either process starts.

#### Scenario: Both judge processes receive the network settings and no credential

`earnest-scn-181`

- **GIVEN** the CI pipeline runs behind a proxy with a custom certificate authority and has an API key in its environment
- **WHEN** `earnest check` runs
- **THEN** both processes receive the proxy and certificate variables and no key or token

### Requirement: An unusable file of canned answers stops the check

`earnest-req-139`

`earnest check` SHALL exit 2 and say what is wrong when the file of canned answers cannot be read, is not an object
of requirement entries with well-formed verdict and change answers, names a key twice or lacks a verdict or change
answer that it must ask for. A missing or unusable answer about a mark SHALL NOT stop the check.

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

### Requirement: A second override of one question is an error

`earnest-req-140`

After mandatory passes, `earnest check` SHALL report each override that repeats the requirement and question of an earlier one as an
`earnest/duplicate` error at its line, and SHALL use the earlier one.

#### Scenario: A repeated override is reported at its line

`earnest-scn-371`

- **GIVEN** the repo maintainer has written two implementation overrides of one requirement
- **WHEN** the coding agent runs `earnest check`
- **THEN** an `earnest/duplicate` error at the second override's line names the requirement

### Requirement: Each verdict is listed at a line that can be read

`earnest-req-141`

`earnest check` SHALL list the observations by requirement ID, `implemented` before `tested`, each at the line that
its verdict cites. A verdict that cites no line of a file in the work tree SHALL be listed at the requirement's
heading, and a warning whose citation lies outside the asked code or tests SHALL sit there too.

#### Scenario: A verdict that cites a missing file is listed at the heading

`earnest-scn-372`

- **GIVEN** the repo maintainer has a judge whose verdicts cite a file that the work tree does not hold
- **WHEN** the coding agent runs `earnest check`
- **THEN** each observation of record is at the line of its requirement's heading
