Feature: Check the execution of every linked BDD case before crediting a requirement

  @earnest-scn-100
  Scenario: Fresh BDD evidence precedes both judgement and verdict reuse
    Given the coding agent has passing tagged tests, a linked BDD case and a recording offline judge
    When the agent runs earnest check twice without edits
    Then each run measures all three cases and the repeat reuses both verdicts without asking
    When the agent checks a missing, skipped, deselected, failing, inconclusive or empty BDD case with and without saved verdicts
    Then each check names the unmet scenario before judgement, reuse or mutation
    And none writes an assessment or credits the requirement as judged or evidenced

  @earnest-scn-101
  Scenario: BDD coverage cannot replace required tests or excuse an empty measurement
    Given the maintainer requires unit and integration tests as well as a linked BDD case
    When the agent checks a passing BDD case with each tagged test absent in turn
    Then each check reports the missing kind at the requirement
    When both tagged tests exercise the code but the passing BDD case runs none
    Then the gap names the empty case at the requirement
    And all three checks exit 1 before judgement, reuse, mutation or a write

  @earnest-scn-102
  Scenario: Each scenario outline example requires its own passing measurement
    Given the maintainer has a linked outline with two examples on different branches
    When the agent runs earnest check with both examples passing
    Then each example measures the shared line and only its own branch
    And the parent requirement includes the lines of both branches
    When the agent checks the second example with a missing call phase, a skip, deselection, failure or no hits
    Then each check measures the first example and names the unmet second example before crediting any evidence

  @earnest-scn-486
  Scenario: Examples rows that differ only in backslashes each own their run
    Given the maintainer has a linked outline whose two examples differ only in their backslashes
    When the agent runs earnest check on both backslash examples
    Then the check measures each backslash example on its own branch
