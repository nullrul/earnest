Feature: Marks of changes in shared code
  Two requirements run the same function. One of its changes behaves exactly like the original.
  A person marks that change once, and the judge's one answer holds for both requirements.

  @earnest-scn-450
  Scenario: One mark counts for every requirement that measures the change
    Given the maintainer has two requirements for one function and a mark of its only survivor in the first
    When the agent runs earnest check with a judge that confirms the mark
    Then the judge is asked once, both requirements are evidenced and the check exits 0
    And one note stands at the mark and the summary counts one equivalent mutant

  @earnest-scn-451
  Scenario: A rejected mark wins no second answer in another requirement
    Given the maintainer has two requirements for one function and a mark that the judge rejected in the first
    When the maintainer moves the mark into the second requirement, where the judge would confirm it, and the agent checks
    Then the judge is not asked and the check exits 1
    And both requirements have an error that points to the moved mark and gives the first answer

  @earnest-scn-452
  Scenario: Lint credits a requirement that rests on another's mark only while the mark stands
    Given the agent has completed a check in which both requirements rest on the mark in the first
    When the agent runs earnest lint
    Then both requirements are evidenced and one note stands at the mark
    When the maintainer removes the mark and the agent runs earnest lint
    Then both requirements are only traced and no note remains

  @earnest-scn-453
  Scenario: A change that two requirements mark is asked about and reported once
    Given the maintainer has two requirements for one function, and both mark its only survivor
    When the agent runs earnest check with a judge that confirms the mark
    Then the judge is asked once, both requirements are evidenced and the check exits 0
    And one note gives both reasons and the summary counts one equivalent mutant
