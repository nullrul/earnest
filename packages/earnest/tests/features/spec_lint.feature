Feature: Spec lint
  The coding agent, the repo maintainer and the CI pipeline learn from the
  check which requirements and scenarios in the OpenSpec specs have a broken
  ID, cannot be checked, or lack code or a test.

  @earnest-scn-12~1
  Scenario: A project whose specs, code and tests agree has no findings
    Given the repo maintainer's project has main specs in two capability folders, one of them inside another folder
    And every requirement has an ID, and code and a unit test that name it
    When the CI pipeline runs earnest check
    Then the SARIF log holds no finding
    And the SARIF log gives every requirement the level traced
    And the check exits with code 0

  @earnest-scn-13~1
  Scenario: Every broken ID and every gap in the main specs is a finding at its file and line
    Given the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID
    And one requirement that no code names, and one that no unit test names
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                  | file                           | line | level |
      | earnest/no-id         | openspec/specs/orders/spec.md  | 22   | error |
      | earnest/no-id         | openspec/specs/orders/spec.md  | 26   | error |
      | earnest/near-miss     | openspec/specs/orders/spec.md  | 33   | error |
      | earnest/near-miss     | openspec/specs/orders/spec.md  | 39   | error |
      | earnest/duplicate     | openspec/specs/orders/spec.md  | 44   | error |
      | earnest/duplicate     | openspec/specs/orders/spec.md  | 50   | error |
      | earnest/other-project | openspec/specs/orders/spec.md  | 57   | error |
      | earnest/other-project | openspec/specs/orders/spec.md  | 63   | error |
      | earnest/gap           | openspec/specs/orders/spec.md  | 70   | error |
      | earnest/gap           | openspec/specs/orders/spec.md  | 83   | error |
    And the check exits with code 1

  @earnest-scn-14~1
  Scenario: The finding for a missing ID gives the ID to write
    Given the repo maintainer's main specs hold two requirements without an ID
    And the highest requirement number in the project is in an archived change
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule          | file                          | line | level |
      | earnest/no-id | openspec/specs/orders/spec.md | 22   | error |
      | earnest/no-id | openspec/specs/orders/spec.md | 33   | error |
    And the finding at "openspec/specs/orders/spec.md" line 22 says "write `shop-req-10~1`"
    And the finding at "openspec/specs/orders/spec.md" line 33 says "write `shop-req-11~1`"

  @earnest-scn-15~1
  Scenario: A Needs line sets what a requirement needs
    Given the repo maintainer has written `Needs: impl, itest` in a requirement that has code and a unit test
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule             | file                          | line | level |
      | earnest/gap      | openspec/specs/orders/spec.md | 9    | error |
      | earnest/unwanted | tests/test_orders.py          | 1    | error |
    And the finding at "openspec/specs/orders/spec.md" line 9 says "tag an integration test"
    And the finding at "tests/test_orders.py" line 1 says "does not need a `utest` cover"

  @earnest-scn-16~1
  Scenario: Code and a test at an older revision are findings
    Given the repo maintainer has raised a requirement's revision, and its code and its test still name the old one
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule             | file                 | line | level |
      | earnest/outdated | src/orders.py        | 1    | error |
      | earnest/outdated | tests/test_orders.py | 1    | error |
    And the finding at "src/orders.py" line 1 says "write `shop-req-1~2`"
    And the finding at "tests/test_orders.py" line 1 says "write `shop-req-1~2`"
    And the check exits with code 1

  @earnest-scn-17~1
  Scenario: A requirement without a statement or a scenario is a finding
    Given the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no scenario
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                 | file                          | line | level |
      | earnest/no-statement | openspec/specs/orders/spec.md | 9    | error |
      | earnest/no-scenario  | openspec/specs/orders/spec.md | 22   | error |
    And the finding at "openspec/specs/orders/spec.md" line 9 says "has no statement with SHALL or MUST"
    And the finding at "openspec/specs/orders/spec.md" line 22 says "has no scenario"
    And the check exits with code 1

  @earnest-scn-18~1
  Scenario: A folder without specs or changes cannot be checked
    Given the CI pipeline starts in a folder that has code and no `openspec/` folder
    When the CI pipeline runs earnest check
    Then the check exits with code 2
    And the check writes no SARIF log
    And stderr says that the folder has no OpenSpec specs or changes

  @earnest-scn-19~1
  Scenario: One open change is enough for the check to run
    Given the repo maintainer's project has no main spec yet, and one open change that holds only a proposal
    When the coding agent runs earnest check
    Then the SARIF log holds no finding
    And the summary counts 0 requirements
    And the check exits with code 0
