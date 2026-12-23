Feature: Mutations detected by linked BDD cases

  @earnest-scn-97
  Scenario: A linked BDD case detects a mutation on its own branch
    Given the repo maintainer checks the first count in a unit test and the second count only in a BDD case
    When the coding agent checks the counts with the offline judge and real mutations
    Then the two tests share the decision but only the BDD case covers the second count
    And the judge sees both branches and only the tagged unit test as test text
    And that branch's mutants are detected and the requirement is evidenced
    When the maintainer changes only the second return value in a disposable copy
    Then just the BDD case fails and the new check stops before judgement

  @earnest-scn-98
  Scenario: An unrelated BDD case cannot supply mutation detection
    Given the repo maintainer has two requirements for a shared count and only the second BDD case checks it exactly
    When the coding agent checks the counts with the offline judge and real mutations
    Then the same mutation survives for the first requirement and is detected for the second
    And only the first requirement gets a finding on the shared line and only the second reaches evidenced
