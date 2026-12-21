Feature: Spec lint
  The coding agent, the repo maintainer and the CI pipeline learn from the
  check which requirements and scenarios in the OpenSpec specs have a broken
  ID, cannot be checked, or lack a required test.

  @earnest-scn-12
  Scenario: A project whose specs, code and tests agree has no findings
    Given the repo maintainer's project has main specs in two capability folders, one of them inside another folder
    And every requirement has an ID and a unit test that names it
    When the CI pipeline runs earnest lint
    Then the SARIF log holds no finding
    And the SARIF log gives every requirement the level traced
    And the check exits with code 0

  @earnest-scn-13
  Scenario: Every broken ID and every gap in the main specs is a finding at its file and line
    Given the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID
    And a requirement that no unit test names
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                  | file                           | line | level |
      | earnest/no-id         | openspec/specs/orders/spec.md  | 22   | error |
      | earnest/no-id         | openspec/specs/orders/spec.md  | 26   | error |
      | earnest/duplicate     | openspec/specs/orders/spec.md  | 31   | error |
      | earnest/duplicate     | openspec/specs/orders/spec.md  | 37   | error |
      | earnest/other-project | openspec/specs/orders/spec.md  | 44   | error |
      | earnest/other-project | openspec/specs/orders/spec.md  | 50   | error |
      | earnest/gap           | openspec/specs/orders/spec.md  | 57   | error |
    And the check exits with code 1

  @earnest-scn-14
  Scenario: The finding for a missing ID gives the ID to write
    Given the repo maintainer's main specs hold two requirements without an ID
    And the highest requirement number in the project is in an archived change
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule          | file                          | line | level |
      | earnest/no-id | openspec/specs/orders/spec.md | 22   | error |
      | earnest/no-id | openspec/specs/orders/spec.md | 33   | error |
    And the finding at "openspec/specs/orders/spec.md" line 22 says "write `shop-req-10`"
    And the finding at "openspec/specs/orders/spec.md" line 33 says "write `shop-req-11`"

  @earnest-scn-15
  Scenario: A Needs line sets what a requirement needs
    Given the repo maintainer has written `Needs: itest` in a requirement that has code and a unit test
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule             | file                          | line | level |
      | earnest/gap      | openspec/specs/orders/spec.md | 9    | error |
      | earnest/unwanted | tests/test_orders.py          | 1    | error |
    And the finding at "openspec/specs/orders/spec.md" line 9 says "tag an integration test"
    And the finding at "tests/test_orders.py" line 1 says "does not need a `utest` cover"

  @earnest-scn-17
  Scenario: A requirement without a statement or a scenario is a finding
    Given the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no scenario
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                 | file                          | line | level |
      | earnest/no-statement | openspec/specs/orders/spec.md | 9    | error |
      | earnest/no-scenario  | openspec/specs/orders/spec.md | 22   | error |
    And the finding at "openspec/specs/orders/spec.md" line 9 says "has no statement with SHALL or MUST"
    And the finding at "openspec/specs/orders/spec.md" line 22 says "has no scenario"
    And the check exits with code 1

  @earnest-scn-18
  Scenario: A folder without specs or changes cannot be checked
    Given the CI pipeline starts in a folder that has code and no `openspec/` folder
    When the CI pipeline runs earnest lint
    Then the check exits with code 2
    And the check writes no SARIF log
    And stderr says that the folder has no OpenSpec specs or changes

  @earnest-scn-19
  Scenario: One open change is enough for the check to run
    Given the repo maintainer's project has no main spec yet, and one open change that holds only a proposal
    When the coding agent runs earnest lint
    Then the SARIF log holds no finding
    And the summary counts 0 requirements
    And the check exits with code 0

  @earnest-scn-32
  Scenario: earnest lint runs without a model and leaves the record as it was
    Given the repo maintainer's "seeded-change" repository, with overrides
    And the judge is the stub model with the canned verdicts of "seeded-change"
    And the coding agent has run earnest check
    And no EARNEST_JUDGE is set
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                 | file                           | line | level |
      | earnest/no-statement | openspec/specs/lockout/spec.md | 43   | error |
    And the finding at "openspec/specs/lockout/spec.md" line 43 says "has no statement with SHALL or MUST"
    And the assessment record is the same as before the run
    And the check exits with code 1

  @earnest-scn-46
  Scenario: A tagged test with no production hits leaves a gap at the requirement
    Given the repo maintainer has a linked test that passes without running production code
    When the coding agent confirms the link with lint and runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule        | file                          | line | level |
      | earnest/gap | openspec/specs/orders/spec.md | 9    | error |
    And the SARIF log gives each requirement one trace level:
      | requirement | level     |
      | shop-req-1  | untraced |
    And the check exits with code 1
