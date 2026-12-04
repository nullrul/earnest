Feature: Judge check
  Against the stub model, the coding agent learns from the check which
  requirements have no SHALL statement, which judge verdicts are weak, with the
  judge's reasoning and location, and how many requirements are judged. An
  override stands as the maintainer's observation until its revision expires
  or its code drifts.

  @earnest-scn-3~2
  Scenario: Against the stub model the judge check reports its findings
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                        | file                            | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md  | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py              | 6    | warning |
    And the check exits with code 1

  @earnest-scn-4~2
  Scenario: Without --judge the check asks no model
    Given the repo maintainer's "seeded-change" repository, with overrides
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                 | file                           | line | level |
      | earnest/no-statement | openspec/specs/lockout/spec.md | 43   | error |
    And the summary gives the judged percentage as 0

  @earnest-scn-21~1
  Scenario: The judge is asked about the whole statement
    Given the repo maintainer has written a requirement with a statement of two sentences, and an override below it
    When the coding agent runs earnest check --judge, with a model that records each question
    Then every question holds both sentences of the statement
    And no question holds the override

  @earnest-scn-22~1
  Scenario: A requirement without a SHALL statement is reported and never judged
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the earnest/no-statement finding is at "openspec/specs/lockout/spec.md" line 43
    And the earnest/no-statement finding says that "checkout-req-3~1" has no statement with SHALL or MUST
    And the SARIF log holds no observation of record for "checkout-req-3~1"

  Scenario: A not-satisfied verdict is a warning with the judge's reasoning and location (SC3)
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the earnest/judge-not-satisfied finding carries this observation:
      | field     | value                                                                                                       |
      | subject   | checkout-req-1~1                                                                                            |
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
    When the coding agent runs earnest check --judge
    Then the SARIF log gives each requirement one trace level:
      | requirement      | level  |
      | checkout-req-1~1 | traced |
      | checkout-req-2~1 | judged |
      | checkout-req-3~1 | traced |
    And the SARIF log gives the judged percentage as 33
    And the summary leads with "traced 100%, judged 33%, evidenced 0%; requirements: 3"

  Scenario: An override is the observation of record, and the judge is not asked its question (SC11)
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these observations of record:
      | subject          | question    | author     | result        | location                         |
      | checkout-req-1~1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1~1 | tested      | judge      | not-satisfied | tests/test_auth.py:6              |
      | checkout-req-2~1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2~1 | tested      | judge      | satisfied     | tests/test_auth.py:11             |
    And the observation of record for "checkout-req-1~1" "implemented" gives the reasoning "the gateway enforces the lockout; this code only counts the window."
    And the judge cache holds exactly these questions:
      | subject          | question |
      | checkout-req-1~1 | tested   |
      | checkout-req-2~1 | tested   |

  Scenario: The judge cache answers a second run with the same log
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge twice
    Then both runs write the same SARIF log
    And the judge cache holds exactly these questions:
      | subject          | question |
      | checkout-req-1~1 | tested   |
      | checkout-req-2~1 | tested   |

  @earnest-scn-5~1
  Scenario: After the change commit an override at the old revision expires
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the repo maintainer has raised a requirement's revision and kept its override at the old one
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                     | file                           | line | level   |
      | earnest/outdated         | src/checkout/auth.py           | 4    | error   |
      | earnest/outdated         | tests/test_auth.py             | 4    | error   |
      | earnest/no-statement     | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/override-expired | openspec/specs/lockout/spec.md | 16   | warning |
      | earnest/override-drift   | openspec/specs/lockout/spec.md | 33   | warning |
    And the earnest/override-expired finding names "checkout-req-1~1" and the current revision "checkout-req-1~2"
    And the SARIF log holds no observation of record for "checkout-req-1~2"

  @earnest-scn-8~1
  Scenario: An override whose code has changed is reported, and both verdicts show
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the code of "checkout-req-2~1" has changed since its override
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 6    | warning |
      | earnest/override-drift      | openspec/specs/lockout/spec.md | 33   | warning |
    And the earnest/override-drift finding names "checkout-req-2~1" and the current fingerprint "368b903b0958"
    And the earnest/override-drift finding carries these observations:
      | author     | result        | location                          |
      | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | judge      | not-satisfied | src/checkout/auth.py:11           |
    And the SARIF log gives each requirement one trace level:
      | requirement      | level  |
      | checkout-req-1~1 | traced |
      | checkout-req-2~1 | judged |
      | checkout-req-3~1 | traced |

  @earnest-scn-9~1
  Scenario: An override holds when its code only moves within the file
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And lines have been added above the code that the overrides are about
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these observations of record:
      | subject          | question    | author     | result        | location                          |
      | checkout-req-1~1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1~1 | tested      | judge      | not-satisfied | tests/test_auth.py:6              |
      | checkout-req-2~1 | implemented | maintainer | satisfied     | openspec/specs/lockout/spec.md:33 |
      | checkout-req-2~1 | tested      | judge      | satisfied     | tests/test_auth.py:11             |
    And the SARIF log holds exactly these findings:
      | rule                        | file                           | line | level   |
      | earnest/no-statement        | openspec/specs/lockout/spec.md | 43   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py             | 6    | warning |

  @earnest-scn-10~1
  Scenario: An override with the printed fingerprint settles the finding
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the coding agent has run earnest check --judge, and the judge finds the test of "checkout-req-1~1" not satisfied
    And the repo maintainer has written an override with the fingerprint from that finding
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                 | file                           | line | level |
      | earnest/no-statement | openspec/specs/lockout/spec.md | 44   | error |
    And the SARIF log holds exactly these observations of record:
      | subject          | question    | author     | result    | location                          |
      | checkout-req-1~1 | implemented | maintainer | satisfied | openspec/specs/lockout/spec.md:16 |
      | checkout-req-1~1 | tested      | maintainer | satisfied | openspec/specs/lockout/spec.md:17 |
      | checkout-req-2~1 | implemented | maintainer | satisfied | openspec/specs/lockout/spec.md:34 |
      | checkout-req-2~1 | tested      | judge      | satisfied | tests/test_auth.py:11             |
