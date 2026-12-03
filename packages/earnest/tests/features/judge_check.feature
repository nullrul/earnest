Feature: Judge check
  Against the stub model, the coding agent learns from the check which
  requirements are not EARS, which judge verdicts are weak, with the judge's
  reasoning and location, and how many requirements are judged. An override
  stands as the maintainer's observation until its revision expires or its
  code drifts.

  @earnest-scn-3~1
  Scenario: Against the stub model the judge check reports its findings
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                        | file                 | line | level   |
      | earnest/req-not-ears        | docs/requirements.md | 21   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py   | 6    | warning |
    And the check exits with code 1

  @earnest-scn-4~1
  Scenario: Without --judge the check asks no model
    Given the repo maintainer's "seeded-change" repository, with overrides
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                 | file                 | line | level |
      | earnest/req-not-ears | docs/requirements.md | 21   | error |
    And the summary gives the judged percentage as 0

  Scenario: A requirement that is not one EARS sentence is flagged with the five templates and never judged
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the earnest/req-not-ears finding names "req~audit-log~1" and lists these templates:
      | template                                      |
      | The system shall response.                    |
      | When trigger, the system shall response.      |
      | While state, the system shall response.       |
      | If condition, then the system shall response. |
      | Where feature, the system shall response.     |
    And the SARIF log holds no observation of record for "req~audit-log~1"

  Scenario: A not-satisfied verdict is a warning with the judge's reasoning and location (SC3)
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the earnest/judge-not-satisfied finding carries this observation:
      | field     | value                                                                                                       |
      | subject   | req~rate-limit~1                                                                                            |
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
      | requirement          | level  |
      | req~audit-log~1      | traced |
      | req~lockout-notice~1 | judged |
      | req~rate-limit~1     | traced |
    And the SARIF log gives the judged percentage as 33
    And the summary leads with "traced 100%, judged 33%, evidenced 0%; requirements: 3"

  Scenario: An override is the observation of record, and the judge is not asked its question (SC11)
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these observations of record:
      | subject              | question    | author     | result        | location                |
      | req~lockout-notice~1 | implemented | maintainer | satisfied     | docs/requirements.md:19 |
      | req~lockout-notice~1 | tested      | judge      | satisfied     | tests/test_auth.py:11   |
      | req~rate-limit~1     | implemented | maintainer | satisfied     | docs/requirements.md:10 |
      | req~rate-limit~1     | tested      | judge      | not-satisfied | tests/test_auth.py:6    |
    And the observation of record for "req~rate-limit~1" "implemented" gives the reasoning "the gateway enforces the lockout; this code only counts the window."
    And the judge cache holds exactly these questions:
      | subject              | question |
      | req~lockout-notice~1 | tested   |
      | req~rate-limit~1     | tested   |

  Scenario: The judge cache answers a second run with the same log
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    When the coding agent runs earnest check --judge twice
    Then both runs write the same SARIF log
    And the judge cache holds exactly these questions:
      | subject              | question |
      | req~lockout-notice~1 | tested   |
      | req~rate-limit~1     | tested   |

  @earnest-scn-5~1
  Scenario: After the change commit an override at the old revision expires
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the repo maintainer has raised a requirement's revision and kept its override at the old one
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                     | file                 | line | level   |
      | earnest/outdated         | src/checkout/auth.py | 4    | error   |
      | earnest/outdated         | tests/test_auth.py   | 4    | error   |
      | earnest/req-not-ears     | docs/requirements.md | 21   | error   |
      | earnest/override-expired | docs/requirements.md | 10   | warning |
      | earnest/override-drift   | docs/requirements.md | 19   | warning |
    And the earnest/override-expired finding names "req~rate-limit~1" and the current revision "req~rate-limit~2"
    And the SARIF log holds no observation of record for "req~rate-limit~2"

  @earnest-scn-8~1
  Scenario: An override whose code has changed is reported, and both verdicts show
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the code of "req~lockout-notice~1" has changed since its override
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                        | file                 | line | level   |
      | earnest/req-not-ears        | docs/requirements.md | 21   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py   | 6    | warning |
      | earnest/override-drift      | docs/requirements.md | 19   | warning |
    And the earnest/override-drift finding names "req~lockout-notice~1" and the current fingerprint "a399acf943be"
    And the earnest/override-drift finding carries these observations:
      | author     | result        | location                |
      | maintainer | satisfied     | docs/requirements.md:19 |
      | judge      | not-satisfied | src/checkout/auth.py:11 |
    And the SARIF log gives each requirement one trace level:
      | requirement          | level  |
      | req~audit-log~1      | traced |
      | req~lockout-notice~1 | judged |
      | req~rate-limit~1     | traced |

  @earnest-scn-9~1
  Scenario: An override holds when its code only moves within the file
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And lines have been added above the code that the overrides are about
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these observations of record:
      | subject              | question    | author     | result        | location                |
      | req~lockout-notice~1 | implemented | maintainer | satisfied     | docs/requirements.md:19 |
      | req~lockout-notice~1 | tested      | judge      | satisfied     | tests/test_auth.py:11   |
      | req~rate-limit~1     | implemented | maintainer | satisfied     | docs/requirements.md:10 |
      | req~rate-limit~1     | tested      | judge      | not-satisfied | tests/test_auth.py:6    |
    And the SARIF log holds exactly these findings:
      | rule                        | file                 | line | level   |
      | earnest/req-not-ears        | docs/requirements.md | 21   | error   |
      | earnest/judge-not-satisfied | tests/test_auth.py   | 6    | warning |

  @earnest-scn-10~1
  Scenario: An override with the printed fingerprint settles the finding
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the coding agent has run earnest check --judge, and the judge finds the test of "req~rate-limit~1" not satisfied
    And the repo maintainer has written an override with the fingerprint from that finding
    When the coding agent runs earnest check --judge
    Then the SARIF log holds exactly these findings:
      | rule                 | file                 | line | level |
      | earnest/req-not-ears | docs/requirements.md | 22   | error |
    And the SARIF log holds exactly these observations of record:
      | subject              | question    | author     | result    | location                |
      | req~lockout-notice~1 | implemented | maintainer | satisfied | docs/requirements.md:20 |
      | req~lockout-notice~1 | tested      | judge      | satisfied | tests/test_auth.py:11   |
      | req~rate-limit~1     | implemented | maintainer | satisfied | docs/requirements.md:10 |
      | req~rate-limit~1     | tested      | maintainer | satisfied | docs/requirements.md:11 |
