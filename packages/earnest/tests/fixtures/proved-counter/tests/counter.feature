Feature: Free slots

  @shop-scn-3
  Scenario: Room remains
    Given a counter with room for 5
    When 2 slots are occupied
    Then 3 slots are free

  @shop-scn-4
  Scenario: Exactly full
    Given a counter with room for 5
    When 5 slots are occupied
    Then 0 slots are free
