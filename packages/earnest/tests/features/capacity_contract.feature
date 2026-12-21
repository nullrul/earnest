Feature: Capacity contract
  The coding agent compares the translation with independent cases before
  freezing a reviewed version. These checks use an offline Lean process double.

  @earnest-scn-49
  Scenario: Independent checks reject both permissive and overstrict counter contracts
    Given the repo maintainer has independent cases for capacity, occupancy and proposed result
    When the coding agent prepares the three translations
    Then the weak contract admits the forbidden result 0 for 5 slots and 2 occupied
    And the overstrict contract excludes the valid result 0 for 5 slots and 5 occupied
    And the correction matches all cases including over capacity and zero capacity

  @earnest-scn-50
  Scenario: An incomplete Lean run supplies no verdict
    Given the repo maintainer has independent cases for capacity, occupancy and proposed result
    When the coding agent prepares with failed, incomplete and unreadable Lean runs
    Then each failure is reported without a verdict

  @earnest-scn-51
  Scenario: A missing rule goes back to the maintainer
    Given the coding agent removes the equality rule and the exactly full scenario in a copy
    When the coding agent tries to validate and freeze the counter for 5 slots and 5 occupied
    Then the maintainer is asked to resolve the full case before Lean runs
    And the requirement is unchanged and no contract is frozen

  @earnest-scn-52
  Scenario: The reviewed correction verifies against fresh decisions
    Given the repo maintainer has a corrected contract matching the independent cases
    When the coding agent tries to freeze it with missing and mismatched review fingerprints
    Then neither attempt creates frozen output
    When the coding agent freezes the reviewed version and verifies it without changes
    Then verification repeats the challenges and confirms the same reviewed version

  @earnest-scn-53
  Scenario: Changed inputs invalidate the frozen evidence
    Given the repo maintainer has a frozen contract and its evidence
    When the coding agent changes only the requirement, scenario, case, contract or Lean version in turn
    Then verification refuses each change without rewriting the frozen files
