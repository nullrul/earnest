Feature: Return the number of unoccupied slots

  @capacity-scn-1
  Scenario: Room remains
    Given a capacity of 5 and 2 occupied slots
    When remaining capacity is calculated
    Then the result is 3

  @capacity-scn-2
  Scenario: Exactly full
    Given a capacity of 5 and 5 occupied slots
    When remaining capacity is calculated
    Then the result is 0

  @capacity-scn-3
  Scenario: Over capacity
    Given a capacity of 5 and 6 occupied slots
    When remaining capacity is calculated
    Then the result is 0

  @capacity-scn-4
  Scenario: No capacity
    Given a capacity of 0 and 0 occupied slots
    When remaining capacity is calculated
    Then the result is 0
