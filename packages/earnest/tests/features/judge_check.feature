Feature: Judge check
  Against the stub model, the coding agent learns from the check which
  requirements have no SHALL statement, which judge verdicts are weak, with the
  judge's reasoning and location, and how many requirements are judged. An
  override stands as the maintainer's observation until its code drifts. The
  judge asks the model only about what changed since it last judged.

  @earnest-scn-3
  Scenario: Against the stub model the judge check reports its findings
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 6    | warning |
      | earnest/evidence-failed     | src/checkout/auth.py           | 5    | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 5    | error   |
    And the check exits with code 1

  @earnest-scn-4
  Scenario: earnest lint asks no model even when a judge is set
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                 | file                           | line | level |
      | earnest/no-statement | openspec/specs/lockout/spec.md | 43   | error |
    And the summary gives the judged percentage as 0

  @earnest-scn-21
  Scenario: The judge is asked about the whole statement
    Given the repo maintainer has written two sentences, a Needs line, a stale override and two scenarios
    When the coding agent runs earnest check, with a model that records each question
    Then both verdict questions hold both sentences and both scenarios in order in one untrusted block
    And neither question contains the Needs line, the override or its reason

  @earnest-scn-334
  Scenario: Text inside an HTML comment never reaches the judge
    Given the repo maintainer has a statement and a step that each hold a comment with a note to the judge
    And the statement shows a comment in a code span
    When the coding agent runs earnest check, with a model that records each question
    Then both verdict questions hold the statement and every step without the notes
    And both hold the code span as written

  @earnest-scn-335
  Scenario: An added comment asks the judge nothing
    Given the repo maintainer's "seeded-change" repository
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has since added an HTML comment below the statement of "checkout-req-1"
    When the coding agent runs earnest check again
    Then the model receives no question in that run
    And the SARIF log gives "checkout-req-1" its saved verdicts

  @earnest-scn-66
  Scenario: Code that meets the SHALL statement and breaks a scenario is reported
    Given the table size tests pass for even seat counts but the large table has four seats instead of six
    When the coding agent runs earnest check, with a model that records each question
    Then both questions compare the statement and both scenarios with the measured table code
    And the implementation warning names "tables-req-1" at "src/tables.py" line 3 and explains the wrong seat count
    When the coding agent fixes only the large table size and runs earnest check again
    Then the implementation verdict is satisfied and its warning clears
    And an unchanged repeat measures the tests again and reuses both verdicts without any new questions

  @earnest-scn-22
  Scenario: A requirement without a SHALL statement is reported and never judged
    Given the repo maintainer's "seeded-change" repository, with overrides
    And "checkout-req-3" has MUST in a scenario but no SHALL or MUST in its statement
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the earnest/no-statement finding is at "openspec/specs/lockout/spec.md" line 43
    And the check exits with code 1
    And the earnest/no-statement finding says that "checkout-req-3" has no statement with SHALL or MUST
    And the SARIF log holds no observation of record for "checkout-req-3"
    And the SARIF log holds an observation of record for "checkout-req-2"

  @earnest-scn-94
  Scenario: A not-satisfied verdict is a warning with the judge's reasoning and location
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the earnest/judge-not-satisfied finding carries this observation:
      | field     | value                                                                                                       |
      | subject   | checkout-req-1                                                                                              |
      | question  | tested                                                                                                      |
      | method    | inspection                                                                                                  |
      | author    | judge                                                                                                       |
      | result    | not-satisfied                                                                                               |
      | reasoning | test_count_failed_logins counts three failed logins and never reaches the fifth, so no lockout is asserted. |
      | location  | tests/test_auth.py:6                                                                                        |
    And the summary lists the finding with its reasoning
    And the check exits with code 1

  @earnest-scn-95
  Scenario: The judged percentage counts the requirements whose every question is satisfied or overridden
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log gives each requirement one trace level:
      | requirement    | level     |
      | checkout-req-1 | traced    |
      | checkout-req-2 | evidenced |
      | checkout-req-3 | traced    |
    And the SARIF log gives the judged percentage as 33
    And the summary leads with "traced 100%, judged 33%, evidenced 33%; requirements: 3"
    And the check exits with code 1

  @earnest-scn-96
  Scenario: An override is the observation of record, and the judge is not asked its question
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check and records the stub's questions
    Then the SARIF log holds exactly these observations of record:
      | subject        | question    | author     | result        | location                          |
      | checkout-req-1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1 | tested      | judge      | not-satisfied | tests/test_auth.py:6              |
      | checkout-req-2 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2 | tested      | judge      | satisfied     | tests/test_auth.py:11             |
    And the observation of record for "checkout-req-1" "implemented" gives the reasoning "the gateway enforces the lockout; this code only counts the window."
    And the stub receives and the assessment stores exactly these verdict questions:
      | subject        | question |
      | checkout-req-1 | tested   |
      | checkout-req-2 | tested   |
    And the check exits with code 1

  @earnest-scn-8
  Scenario: An override whose code has changed is reported, and both verdicts show
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the code of "checkout-req-2" has changed since its override
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 6    | warning |
      | earnest/override-drift      | openspec/specs/lockout/spec.md | 33   | warning |
      | earnest/judge-not-satisfied | src/checkout/auth.py           | 11   | warning |
      | earnest/evidence-failed     | src/checkout/auth.py           | 5    | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 5    | error   |
    And the earnest/override-drift finding names "checkout-req-2" and the current fingerprint "5078929c1dbd"
    And the earnest/override-drift finding carries these observations:
      | subject        | question    | author     | result        | location                          |
      | checkout-req-2 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2 | implemented | judge      | not-satisfied | src/checkout/auth.py:11           |
    And the judge's drift verdict is the effective implementation verdict and has its own warning
    And the SARIF log gives each requirement one trace level:
      | requirement    | level     |
      | checkout-req-1 | traced    |
      | checkout-req-2 | traced    |
      | checkout-req-3 | traced    |

  @earnest-scn-9
  Scenario: An override holds when its code only moves within the file
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the stub has no answers for implementation questions
    And lines have been added above the code that the overrides are about
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these observations of record:
      | subject        | question    | author     | result        | location                          |
      | checkout-req-1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1 | tested      | judge      | not-satisfied | tests/test_auth.py:6              |
      | checkout-req-2 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2 | tested      | judge      | satisfied     | tests/test_auth.py:11             |
    And the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 6    | warning |
      | earnest/evidence-failed     | src/checkout/auth.py           | 7    | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 7    | error   |

  @earnest-scn-10
  Scenario: An override with the printed fingerprint settles the finding
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the coding agent has run earnest check, and the judge finds the test of "checkout-req-1" not satisfied
    And the repo maintainer has written an override with the fingerprint from that finding
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                 | file                           | line | level |
      | earnest/no-statement | openspec/specs/lockout/spec.md | 44   | error |
      | earnest/evidence-failed| src/checkout/auth.py           | 5    | error |
      | earnest/evidence-failed| src/checkout/auth.py           | 5    | error |
    And the SARIF log holds exactly these observations of record:
      | subject        | question    | author     | result    | location                          |
      | checkout-req-1 | implemented | maintainer | satisfied | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1 | tested      | maintainer | satisfied | openspec/specs/lockout/spec.md:17 |
      | checkout-req-2 | implemented | maintainer | satisfied | openspec/specs/lockout/spec.md:34 |
      | checkout-req-2 | tested      | judge      | satisfied | tests/test_auth.py:11             |

  @earnest-scn-35
  Scenario: earnest check reports the findings of the lint step, the judge and the evidence
    Given the repo maintainer's "seeded-change" repository, with a requirement that has no SHALL statement and a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 9    | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 17   | warning |
      | earnest/evidence-failed     | src/checkout/auth.py           | 5    | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 15   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 19   | error   |
      | earnest/uncovered           | src/checkout/auth.py           | 28   | note    |
    And the check exits with code 1

  @earnest-scn-36
  Scenario: earnest check without a model says what to set
    Given the repo maintainer's "seeded-change" repository
    And no EARNEST_JUDGE is set
    When the CI pipeline runs earnest check
    Then the check exits with code 2
    And the check writes no SARIF log
    And stderr says to set EARNEST_JUDGE

  @earnest-scn-37
  Scenario: An unchanged requirement keeps its saved verdicts
    Given the repo maintainer's "seeded-change" repository
    And the coding agent has run earnest check, with a model that records each question
    When the coding agent runs earnest check again
    Then both runs write the same SARIF log
    And the list of questions that the model has received is the same as after the first run

  @earnest-scn-38
  Scenario: A requirement whose test changed is judged again
    Given the repo maintainer's "seeded-change" repository
    And the coding agent has run earnest check, with a model that records each question
    And the coding agent has since edited the test of "checkout-req-2"
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly the judge's questions for "checkout-req-2", with the diff of the edited test

  @earnest-scn-39
  Scenario: A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again
    Given the repo maintainer's "seeded-change" repository
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has reworded the statement of "checkout-req-1" and kept what it demands
    And the repo maintainer has changed what the statement of "checkout-req-2" demands
    And the model answers the change question for "checkout-req-1" with "no"
    And the model answers the change question for "checkout-req-2" with "yes"
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly these:
      | subject        | kind        |
      | checkout-req-1 | change      |
      | checkout-req-2 | change      |
      | checkout-req-2 | implemented |
      | checkout-req-2 | tested      |
    And each change question holds the old statement and scenario steps from Git and the new ones from the work tree
    And both verdict questions for "checkout-req-2" hold the current statement and all steps with full code and tests
    And the SARIF log gives "checkout-req-1" its saved verdicts

  @earnest-scn-40
  Scenario: A requirement whose old text Git cannot give is judged in full
    Given the repo maintainer's "seeded-change" repository
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the record holds the verdicts of "checkout-req-1" with no commit and of "checkout-req-2" with a commit that the Git repository does not hold
    And the repo maintainer has changed what the statement of "checkout-req-1" demands
    And the repo maintainer has changed what the statement of "checkout-req-2" demands
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly these:
      | subject        | kind        |
      | checkout-req-1 | implemented |
      | checkout-req-1 | tested      |
      | checkout-req-2 | implemented |
      | checkout-req-2 | tested      |
    And the judge's questions for "checkout-req-1" hold its statement as it is now
    And the judge's questions for "checkout-req-2" hold its statement as it is now

  @earnest-scn-41
  Scenario: A requirement whose scenario changed gets the change question first
    Given the repo maintainer's "seeded-change" repository
    And "checkout-req-3" has a second scenario with a matching BDD case
    And the judge finds the audit implementation satisfactory but its test unsatisfactory
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has added a scenario under "checkout-req-1" with a matching BDD case
    And the repo maintainer has changed a step of a scenario under "checkout-req-2"
    And the repo maintainer has removed the second scenario under "checkout-req-3" and its matching BDD case
    And the repo maintainer has kept all three statements
    And the model answers the change question for "checkout-req-1" with "yes"
    And the model answers the change question for "checkout-req-2" with "no"
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly these:
      | subject        | kind        |
      | checkout-req-1 | change      |
      | checkout-req-2 | change      |
      | checkout-req-1 | implemented |
      | checkout-req-1 | tested      |
    And each change question holds the old statement and scenario steps from Git and the new ones from the work tree
    And both verdict questions for "checkout-req-1" hold the current statement and all steps with full code and tests
    And the SARIF log gives "checkout-req-2" its saved verdicts
    And the SARIF log gives "checkout-req-3" its saved verdicts
    And those audit verdicts include one satisfied and one unsatisfied answer
    And all measured code and tagged test regions remain unchanged

  @earnest-scn-67
  Scenario: Removing a scenario and its linked test changes the judgement inputs
    Given the repo maintainer's "seeded-change" repository
    And "checkout-req-3" has a second scenario with a matching BDD case
    And a second linked unit test checks two lockouts
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has removed the second scenario under "checkout-req-3" and its matching BDD case
    And the repo maintainer removes its linked unit test
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly these:
      | subject        | kind        |
      | checkout-req-3 | implemented |
      | checkout-req-3 | tested      |
    And the remaining test passes and both questions hold only the remaining scenario and a deletion diff for the removed test
    And only the deleted unit test has left the judged regions

  @earnest-scn-42
  Scenario: A requirement whose code changed is judged again from the diff
    Given the repo maintainer's "seeded-change" repository
    And the coding agent has run earnest check, with a model that records each question
    And the coding agent has since changed two lines in the code of "checkout-req-1"
    When the coding agent runs earnest check again
    Then the judge asks both questions again for each requirement whose tests load the changed function definition
    And the questions that the model receives about the code of "checkout-req-1" hold its current statement, all scenario steps and a diff of the two changed lines
    And the assessment record then holds the new text of the code region of "checkout-req-1"

  @earnest-scn-43
  Scenario: A requirement whose demand changed is judged against its new statement with its full code and tests
    Given the repo maintainer's "seeded-change" repository
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has changed what the statement of "checkout-req-1" demands
    And the coding agent has since changed two lines in the code of "checkout-req-1"
    And the model answers the change question for "checkout-req-1" with "yes"
    When the coding agent runs earnest check again
    Then both verdict questions for "checkout-req-1" hold the current statement and all steps with full code and tests

  @earnest-scn-68
  Scenario: One valid CLI response supplies both verdicts and an unchanged repeat makes no call
    Given a table requirement with passing tests and an offline Claude Code returning both verdicts without a model ID
    When the coding agent runs earnest check with the requested Claude Code model
    Then one status check precedes one bounded print request with the statement, both scenarios, measured code and tests
    And the report gives the two distinct verdicts from that response
    When the coding agent repeats the Claude Code check unchanged
    Then the tests are measured again and both observations stay the same without any new Claude Code process

  @earnest-scn-69
  Scenario: A different reported model ID preserves a valid negative verdict
    Given an offline Claude Code reporting a different model and a negative implementation verdict for the large table
    When the coding agent runs earnest check with the requested Claude Code model
    Then the report warns at the cited code line with the reason and keeps the satisfied test verdict and requested model

  @earnest-scn-70
  Scenario: A change of judge selector requires a fresh Claude Code pair
    Given one table project with saved stub verdicts and a copy with saved verdicts from the retired SDK
    When the coding agent checks each project with one Claude Code model, changes the model and repeats unchanged
    Then each project sends a full pair for each model and only remeasures the tests on the third check

  @earnest-scn-71
  Scenario: A separate change request leaves a matching override in force
    Given an edited table requirement with verified prior text and a matching implementation override
    When the coding agent runs earnest check with the requested Claude Code model
    Then the comparison asks only about the old and new statements and steps
    And after a yes only the test question is sent and the maintainer gets credit for implementation

  @earnest-scn-72
  Scenario: An invalid or retired selector starts no judge process
    Given a table project ready to check with an offline Claude Code fixture
    When the CI pipeline checks with the retired SDK selector and then an empty Claude Code selector
    Then each check exits 2 naming both supported selectors without starting a judge

  @earnest-scn-73
  Scenario: An unconfirmed subscription login stops before a model request
    Given an offline Claude Code that cannot confirm a subscription for a fresh table judgement
    When the coding agent runs earnest check with the requested Claude Code model
    Then the check exits 2 after status alone with a private login diagnostic and no fallback

  @earnest-scn-74
  Scenario: A failed required case prevents even a Claude Code status check
    Given a saved Claude Code pair and a required table test that now fails
    When the coding agent runs earnest check with the requested Claude Code model
    Then the failed test blocks reuse and mutation without starting Claude Code

  @earnest-scn-75
  Scenario: A failed Claude Code request stops after one attempt
    Given an edit to the table code that needs a fresh verdict pair after a saved judgement
    When separate requests time out, refuse, exit unsuccessfully, return malformed output or omit a verdict
    Then each check exits 2 with a private diagnostic after one request without fallback, mutation or a record change

  @earnest-scn-76
  Scenario: A verdict citing the wrong current region invalidates the pair
    Given an edit to the table code that needs a fresh verdict pair after a saved judgement
    When the implementation verdict cites the code and the test verdict cites that same code line
    Then the check exits 2 after one request without accepting either verdict or replacing the assessment

  @earnest-scn-180
  Scenario: A judge process starts without personal customizations
    Given a table project ready to check with an offline Claude Code fixture
    When the coding agent runs earnest check with the requested Claude Code model
    Then the status process and the model request start with safe mode and an empty list of setting sources

  @earnest-scn-181
  Scenario: Both judge processes receive the network settings and no credential
    Given a table project ready to check with an offline Claude Code fixture
    And the CI pipeline has proxy, certificate authority and API key variables in its environment
    When the CI pipeline runs earnest check with the requested Claude Code model
    Then both processes receive the proxy and certificate variables and no key or token

  @earnest-scn-370
  Scenario: A file that holds no answer to a question stops the check
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with a file of canned verdicts that holds no answer
    When the coding agent runs earnest check
    Then the check writes no SARIF log
    And stderr says that "checkout-req-1" has no answer to its tested question
    And the check exits with code 2

  @earnest-scn-561
  Scenario: A canned verdict that cites line zero stops the check
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the stub model has a tested verdict that cites line zero
    When the coding agent runs earnest check
    Then the check writes no SARIF log
    And stderr names the file of canned answers and says that lines start at one
    And the check exits with code 2

  @earnest-scn-371
  Scenario: A repeated override is reported at its line
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the repo maintainer has written a second implementation override of "checkout-req-1"
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the earnest/duplicate error at "openspec/specs/lockout/spec.md" line 17 names "checkout-req-1"
    And the check exits with code 1

  @earnest-scn-372
  Scenario: A verdict that cites a missing file is listed at the heading
    Given the repo maintainer's "seeded-change" repository
    And the judge is the stub model whose verdicts all cite a file that is not there
    When the coding agent runs earnest check
    Then each observation of record is at the line of its requirement's heading
