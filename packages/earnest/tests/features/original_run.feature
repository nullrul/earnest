Feature: Stop the first test run when it is stuck, not when its suite is slow

  @earnest-scn-440
  Scenario: Tests that together take longer than the idle limit complete
    Given the maintainer has tests that each finish within the limit without progress and together take longer
    When the agent runs earnest check under that limit
    Then the check completes and exits 0

  @earnest-scn-441
  Scenario: A test that never finishes ends the run without a result
    Given the maintainer has a linked test that never finishes
    When the agent runs earnest check under that limit
    Then the check names the limit that was passed, saves nothing and exits 2
