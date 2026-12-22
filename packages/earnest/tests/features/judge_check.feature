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

  Scenario: A not-satisfied verdict is a warning with the judge's reasoning and location (SC3)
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

  Scenario: The judged percentage counts the requirements whose every question is satisfied or overridden (SC3)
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

  Scenario: An override is the observation of record, and the judge is not asked its question (SC11)
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these observations of record:
      | subject        | question    | author     | result        | location                          |
      | checkout-req-1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1 | tested      | judge      | not-satisfied | tests/test_auth.py:6              |
      | checkout-req-2 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2 | tested      | judge      | satisfied     | tests/test_auth.py:11             |
    And the observation of record for "checkout-req-1" "implemented" gives the reasoning "the gateway enforces the lockout; this code only counts the window."
    And the record holds exactly these verdicts of the judge:
      | subject        | question |
      | checkout-req-1 | tested   |
      | checkout-req-2 | tested   |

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
      | earnest/evidence-failed     | src/checkout/auth.py           | 10   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 15   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py           | 19   | error   |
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
    And "checkout-req-3" has a second scenario
    And the judge finds the audit implementation satisfactory but its test unsatisfactory
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has added a scenario under "checkout-req-1"
    And the repo maintainer has changed a step of a scenario under "checkout-req-2"
    And the repo maintainer has removed the second scenario under "checkout-req-3"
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

  @earnest-scn-67
  Scenario: Removing a scenario and its linked test changes the judgement inputs
    Given the repo maintainer's "seeded-change" repository
    And "checkout-req-3" has a second scenario
    And a second linked test checks two lockouts
    And the specs are committed in a Git repository, and the coding agent has run earnest check, with a model that records each question
    And the repo maintainer has removed the second scenario under "checkout-req-3"
    And the repo maintainer removes its linked test
    When the coding agent runs earnest check again
    Then the questions that the model receives in that run are exactly these:
      | subject        | kind        |
      | checkout-req-3 | implemented |
      | checkout-req-3 | tested      |
    And the remaining test passes and both questions hold only the remaining scenario and a deletion diff for the removed test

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
