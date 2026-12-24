Feature: Rejected marks
  A judge that rejected a question about a mark is never asked that question again.
  Neither another file, another judge nor other tests in between win a second answer.

  @earnest-scn-470
  Scenario: Going back to the rejected file wins no second answer
    Given the maintainer has a mark that the judge rejected and has moved it where the judge would confirm it
    When the agent adds a comment to the marked file and runs earnest check
    Then the judge is asked once and confirms the mark
    When the agent takes the comment out again and runs earnest check
    Then the judge is not asked, the check exits 1 and the errors give the first answer
    And earnest lint credits neither requirement with evidence

  @earnest-scn-471
  Scenario: Going back to the judge that rejected a mark wins no second answer
    Given the maintainer has a mark that the judge rejected and has moved it where the judge would confirm it
    When the agent runs earnest check with another judge
    Then the judge is asked once and confirms the mark
    When the agent runs earnest check with the first judge again
    Then the judge is not asked, the check exits 1 and the errors give the first answer

  @earnest-scn-472
  Scenario: Going back to the rejected tests of unmutable code wins no second answer
    Given the maintainer has an Unmutable mark that the judge rejected
    When the agent adds a comment to the test and runs earnest check, and the judge now confirms the mark
    Then the judge has answered twice and the check exits 0
    When the agent takes the comment out of the test and runs earnest check
    Then the judge has still answered twice, the check exits 1 and the error gives the first answer
