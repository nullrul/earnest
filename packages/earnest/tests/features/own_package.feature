Feature: Check a package below the top folder, also Earnest's own

  @earnest-scn-169
  Scenario: Tests that run nothing are gaps in Earnest's own package below the top folder
    Given the maintainer has Earnest's package below the top folder, whose two linked cases run nothing
    When the agent runs earnest check in the top folder
    Then the report holds a gap at the requirement that names both cases
    And the check exits 1 before judgement, reuse or mutation

  @earnest-scn-170
  Scenario: A test that calls the observer's code is credited with it
    Given the maintainer has the same project, whose two linked cases call one function of the observer
    When the agent runs earnest check in the top folder
    Then each case is credited with the lines it runs in that function and in no other
    And the check goes on to ask the judge

  @earnest-scn-171
  Scenario: A package below the top folder is measured and mutated with its own pytest settings
    Given the maintainer has a package below the top folder with its own pytest settings and a satisfying offline judge
    When the agent runs earnest check in the top folder
    Then the requirement is evidenced and the check exits 0
    And the assessment names the code and the BDD case from the top folder

  @earnest-scn-172
  Scenario: An invalid folder setting stops the check before any test runs
    Given the maintainer has a project whose tests leave a marker file
    When the agent runs earnest check with each invalid earnest.toml
    Then each check names the file and the fault, runs no test and exits 2
