Feature: Credit a detected mutation only to a failed test

  @earnest-scn-203
  Scenario: A hook that ends the mutation run detects nothing
    Given the maintainer has linked cases that check nothing and a pytest_configure hook that exits under a mutation
    When the agent runs earnest check on the project without checks
    Then the check says that no test reported a failure, saves nothing and exits 2

  @earnest-scn-204
  Scenario: A mutation that only breaks collection detects nothing
    Given the maintainer has linked cases that check nothing and a conftest.py that refuses to load under a mutation
    When the agent runs earnest check on the project without checks
    Then the check calls the mutation run incomplete, saves nothing and exits 2

  @earnest-scn-205
  Scenario: A failed teardown of a linked test detects the mutation
    Given the maintainer has linked cases that check nothing and a fixture that checks the code after each test
    When the agent runs earnest check on the project without checks
    Then the requirement with the fixture is evidenced and the check exits 0

  @earnest-scn-206
  Scenario: A leftover of another pytest run ends no mutation run
    Given the maintainer has linked cases that check nothing and a leftover that pytest cannot delete under a mutation
    When the agent runs earnest check on the project without checks
    Then the check reports the surviving mutation and exits 1

  @earnest-scn-197
  Scenario: A test that needs another test first detects nothing
    Given the maintainer has linked cases that check nothing and a unit test that passes only after the BDD case
    When the agent runs earnest check on the project without checks
    Then the check names the unit test that fails on the unchanged code, saves nothing and exits 2
