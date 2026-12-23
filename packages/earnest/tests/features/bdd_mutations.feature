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
  Scenario: Another requirement's BDD case detects a mutation in shared code
    Given the repo maintainer has a shared count that the first tests check in part and only the second BDD case exactly
    When the coding agent checks the counts with the offline judge and real mutations
    Then both changes count as detected for both requirements
    And both requirements reach evidenced and the check exits 0

  @earnest-scn-340
  Scenario: A mutant that no linked test detects fails each requirement that measures it
    Given the repo maintainer has two requirements whose tests miss the same change of a shared count
    When the coding agent checks the counts with the offline judge and real mutations
    Then each requirement gets a surviving mutant error at the shared line
    And both requirements stay judged and the check exits 1

  @earnest-scn-341
  Scenario: A test without a link detects nothing
    Given the repo maintainer has two requirements whose tests miss the same change of a shared count
    And a test without a tag checks that count exactly
    When the coding agent checks the counts with the offline judge and real mutations
    Then each requirement gets a surviving mutant error at the shared line
    And both requirements stay judged and the check exits 1

  @earnest-scn-342
  Scenario: No option and no number of workers replaces an own detection
    Given the repo maintainer has two requirements for a shared count and only the tests of the second detect a change
    When the coding agent checks it as it is, with --all-mutants and with three workers
    Then each check reports only that the first requirement's own tests detect nothing, and exits 1
    And only the second requirement reaches evidenced each time

  @earnest-scn-343
  Scenario: An edit to another requirement's test ends the evidence
    Given the coding agent has checked two requirements that share a line and both are evidenced
    When the agent edits only the tagged test of the second requirement and runs earnest lint
    Then both requirements are traced and the assessment is unchanged

  @earnest-scn-344
  Scenario: A saved entry without the matching list of linked tests counts for nothing
    Given the coding agent has checked two requirements that share a line and both are evidenced
    When the saved list of linked tests of the first is removed, emptied or changed and earnest lint runs
    Then the first requirement is traced each time and the second stays evidenced
    When a step file of the second is weakened, its row is removed from the first's list and earnest lint runs
    Then both requirements are traced and the assessment is unchanged
