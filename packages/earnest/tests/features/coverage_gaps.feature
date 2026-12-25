Feature: Report code that no test runs and coverage that a change leaves behind
  Notes locate the gaps. A warning marks code that has lost its last test since the main assessment.
  Neither changes the exit code.

  @earnest-scn-144
  Scenario: Uncovered code in both languages is reported at its file and line
    Given the repo maintainer has a tested Python and a tested TypeScript function, each beside one that no test runs
    When the CI pipeline checks both languages twice without edits
    Then each report holds one uncovered note for each untested function at its first uncovered line
    And no such note names a line that a test runs
    And both requirements reach evidenced and both checks exit 0

  @earnest-scn-145
  Scenario: A file that no test loads is reported without running it
    Given the coding agent has added a Python and a TypeScript file that no test loads and a file of types
    When the coding agent runs earnest check on the files that write a marker when they run
    Then uncovered notes cover the executable lines of the first two files and none names the types
    And no marker file exists and the check exits 0

  @earnest-scn-146
  Scenario: A missing measurement is not reported as zero coverage
    Given the repo maintainer has a passing pytest project with a function that no test runs
    And it holds a TypeScript file without a linked Jest test and an unloaded Python file that does not parse
    When the CI pipeline checks the project with Node on its path
    Then the function gets an uncovered note
    And each of the two files gets one unmeasured note with its reason and no uncovered note
    And the check exits 0 without starting Node

  @earnest-scn-560
  Scenario: A test that runs only code outside production files proves nothing
    Given the repo maintainer has a passing pytest project with a function that no test runs
    And a second requirement whose passing tests run only code outside production files
    When the coding agent runs earnest check on both requirements
    Then one error names both tests of the second requirement as running no production code
    And no uncovered note names a file that holds no production code
    And the check exits 1 without an error for the first requirement

  @earnest-scn-147
  Scenario: Removing a scenario exposes only the lines that lost their final test
    Given the repo maintainer has a main assessment in which only the second scenario runs the express fee
    And a finished change removes the second scenario, and its BDD case is deleted
    When the CI pipeline checks the change twice
    Then each report holds one newly uncovered warning, at the express fee, which names the requirement
    And the unused function stays an uncovered note and the shared line has no finding
    And both checks exit 0 and leave the source files and the main assessment unchanged

  @earnest-scn-148
  Scenario: A removed Jest scenario exposes its original TypeScript line
    Given the repo maintainer has a main assessment in which only the second Jest scenario runs the negative branch
    And a finished change removes that scenario, and its feature case and Jest binding are deleted
    When the CI pipeline checks the TypeScript change
    Then the only newly uncovered warning is at the original line of the negative branch
    And the declaration and the condition have no finding and the check exits 0

  @earnest-scn-149
  Scenario: A loss follows moved code and stays unknown for edited code
    Given the repo maintainer has a main assessment in which only the second scenario runs the express fee
    And a finished change removes the second scenario, and its BDD case is deleted
    When the coding agent adds comment lines above the function and checks the change
    Then the newly uncovered warning is at the new line of the express fee
    When the coding agent instead edits the saved text of the function and repeats the check
    Then the express fee is an uncovered note whose comparison is unavailable because the code changed
    And neither check exits nonzero

  @earnest-scn-150
  Scenario: Gaps are reported when no comparison is possible
    Given the CI pipeline has a project with a function that no test runs
    When it is checked with no main assessment, a version 3 one, malformed regions and a failing required test
    Then each report holds an uncovered note for the function and no newly uncovered warning
    And each log and summary marks the comparison unavailable with its own reason
    And only the check with the failing test exits 1

  @earnest-scn-151
  Scenario: A loss stays new until the main specs are assessed without the scenario
    Given the repo maintainer has checked a change that removes the only scenario of the express fee and archived it
    When the coding agent checks the main specs twice without edits
    Then the first report holds the same newly uncovered warning as the check of the change
    And the second report holds an uncovered note at that line instead
    And lint reports neither and both checks exit 0
