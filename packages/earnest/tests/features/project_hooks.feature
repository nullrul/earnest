Feature: Give no credit for the pytest hooks of a project

  @earnest-scn-200
  Scenario: Production code that only a project's call hook runs earns no credit
    Given the maintainer has linked cases that run nothing and a conftest.py hook that runs and checks the code
    When the agent runs earnest check on the project with hooks
    Then the check names the hook "pytest_runtest_call" and its file, saves nothing and exits 2

  @earnest-scn-201
  Scenario: A project's teardown hook that fails under a mutation detects nothing
    Given the maintainer has linked cases that run the code unchecked and a teardown hook that checks their result
    When the agent runs earnest check on the project with hooks
    Then the check names the hook "pytest_runtest_teardown" and its file, saves nothing and exits 2

  @earnest-scn-202
  Scenario: Fixtures and collection hooks of a project keep working
    Given the maintainer has linked cases that a fixture checks and a conftest.py hook that orders the tests
    When the agent runs earnest check on the project with hooks
    Then the requirement with hooks is evidenced and the check exits 0
