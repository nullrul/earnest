Feature: Evidence check
  Against the stub model, the coding agent learns from the check which covered
  source lines hold a surviving mutant, and which level each requirement reaches
  with three separate percentages.

  @earnest-scn-6
  Scenario: Against the stub model the evidence check reports a surviving mutant in code its tagged test executes
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                        | file                 | line | level   |
      | earnest/judge-not-satisfied | tests/test_auth.py   | 17   | warning |
      | earnest/evidence-failed     | src/checkout/auth.py | 5    | error   |
      | earnest/evidence-failed     | src/checkout/auth.py | 10   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py | 15   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py | 19   | error   |
      | earnest/uncovered           | src/checkout/auth.py | 28   | note    |
    And the check exits with code 1

  @earnest-scn-44
  Scenario: The code that a requirement's tests run is judged and broken
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the only finding at "src/checkout/auth.py" line 28 is an earnest/uncovered note
    And the SARIF log holds an earnest/evidence-failed finding at "src/checkout/auth.py" line 19
    And both notice verdicts are based on the notice and duration bodies only
    And the only surviving mutations attributed to the notice are on lines 15 and 19
    And the check exits with code 1

  @earnest-scn-45
  Scenario: An inconclusive mutation run cannot establish test detection
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    And the repo maintainer has a previous assessment
    When the coding agent runs earnest check and the mutation runner reports a timeout
    Then the diagnostic identifies the incomplete mutation run
    And the check exits with code 2
    And the previous assessment has not changed

  @earnest-scn-99
  Scenario: Each requirement lands at exactly one trace level, with three percentages
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check
    Then the SARIF log gives each requirement one trace level:
      | requirement    | level     |
      | checkout-req-1 | evidenced |
      | checkout-req-2 | judged    |
      | checkout-req-3 | traced    |
    And the summary leads with "traced 100%, judged 66%, evidenced 33%; requirements: 3"

  @earnest-scn-7
  Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    And the coding agent has run earnest check, and "checkout-req-1" reached the level evidenced
    When the coding agent edits the test of "checkout-req-1"
    And the coding agent runs earnest lint
    Then the level of "checkout-req-1" is traced
    And the summary gives the evidenced percentage as 0

  @earnest-scn-47
  Scenario: Results that lack proof of test detection cannot raise the evidence level
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    And the coding agent has run earnest check, and "checkout-req-1" reached the level evidenced
    And the repo maintainer holds only the legacy evidence key for the rate limit
    When the coding agent runs earnest lint
    Then the level of "checkout-req-1" is traced
    And the previous assessment has not changed
    And the check exits with code 0

  @earnest-scn-48
  Scenario: One requirement cannot borrow another test's mutation detection
    Given the repo maintainer has weak and exact tests of the same result with matching BDD cases
    When the coding agent runs earnest check
    Then only the weak requirement misses the mutation on the shared line
    And the check exits with code 1
