Feature: Evidence check
  Against the stub model, the coding agent learns from the check which tagged
  regions hold a surviving mutant, and which level each requirement reaches
  with three separate percentages.

  @earnest-scn-6~1
  Scenario: Against the stub model the evidence check reports a surviving mutant in a tagged region
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check --evidence
    Then the SARIF log holds exactly these findings:
      | rule                        | file                 | line | level   |
      | earnest/judge-not-satisfied | tests/test_auth.py   | 17   | warning |
      | earnest/evidence-failed     | src/checkout/auth.py | 15   | error   |
      | earnest/evidence-failed     | src/checkout/auth.py | 19   | error   |
    And the check exits with code 1

  Scenario: A surviving mutant outside every tagged region raises nothing (SC3)
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check --evidence
    Then the SARIF log holds no finding at "src/checkout/auth.py" line 5
    And the SARIF log holds an earnest/evidence-failed finding at "src/checkout/auth.py" line 19

  Scenario: Each requirement lands at exactly one trace level, with three percentages (SC3)
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    When the coding agent runs earnest check --evidence
    Then the SARIF log gives each requirement one trace level:
      | requirement          | level     |
      | req~audit-log~1      | traced    |
      | req~lockout-notice~1 | judged    |
      | req~rate-limit~1     | evidenced |
    And the summary leads with "traced 100%, judged 66%, evidenced 33%; requirements: 3"

  @earnest-scn-7~1
  Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    And the judge is the stub model with the canned evidence verdicts of "seeded-change"
    And the coding agent has run earnest check --evidence, and "req~rate-limit~1" reached the level evidenced
    When the coding agent edits the test of "req~rate-limit~1"
    And the coding agent runs earnest check
    Then the level of "req~rate-limit~1" is traced
    And the summary gives the evidenced percentage as 0

  Scenario: Without --evidence the check runs no test and no mutant
    Given the repo maintainer's "seeded-change" repository, with a test too weak for its code
    When the coding agent runs earnest check
    Then the SARIF log holds no earnest/evidence-failed finding
    And the summary leads with "traced 100%, judged 0%, evidenced 0%; requirements: 3"
