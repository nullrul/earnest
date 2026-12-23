Feature: Try only the measured mutants, within limits that never turn a failure into a pass

  @earnest-scn-280
  Scenario: Enough survivors end a requirement's mutation run
    Given the maintainer has a requirement whose weak tests let more than 20 mutants survive
    When the agent runs earnest check on the weak tests
    Then the report counts the mutants not tried and names the option for the full list
    And the requirement stays judged with a failed result and the check exits 1

  @earnest-scn-281
  Scenario: A marked survivor is judged before the run ends early
    Given the maintainer has marked one of the last of the many survivors, and the judge confirms it
    When the agent runs earnest check on the weak tests
    Then the report holds the note for the confirmed mark and no warning about it
    And the report counts the mutants not tried and names the option for the full list
    And the requirement stays judged with a failed result and the check exits 1

  @earnest-scn-282
  Scenario: An inconclusive mutant outweighs an early end
    Given the maintainer has the same weak tests, and one mutation ends the test process
    When the agent runs earnest check on the weak tests
    Then the check calls the run incomplete, saves nothing and exits 2

  @earnest-scn-345
  Scenario: A failed requirement does not end the tries for another
    Given the maintainer has a weak requirement that also runs a function which another requirement tests exactly
    When the agent runs earnest check on the weak tests
    Then only mutants of the first function were not tried and those of the second were all detected
    And only the other requirement is evidenced and the check exits 1

  @earnest-scn-283
  Scenario: The option for all mutants gives the full list of survivors
    Given the maintainer has a requirement whose weak tests let more than 20 mutants survive
    When the agent runs earnest check with --all-mutants
    Then the report names every survivor and counts no mutant as not tried
    And the requirement stays judged with a failed result and the check exits 1

  @earnest-scn-284
  Scenario: Several workers give the result of one
    Given the maintainer has a requirement whose weak tests let more than 20 mutants survive
    And each test needs a file that it creates and removes in its folder and in the temporary folder
    When the agent runs earnest check with --all-mutants under one worker and under three
    Then both reports and both saved assessments are the same and both checks exit 1

  @earnest-scn-285
  Scenario: A wrong mutation setting stops the check before any test runs
    Given the maintainer has a project whose tests leave a file behind
    When the agent runs earnest check with each wrong mutation setting
    Then each check names earnest.toml and the setting, runs no test and exits 2

  @earnest-scn-286
  Scenario: A mutation run over its total time ends without a result
    Given the maintainer allows one second for a mutation run whose tests need longer
    When the agent runs earnest check on the weak tests
    Then the check says that the time limit was passed, saves nothing and exits 2
