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

  @earnest-scn-333
  Scenario: A Needs line in an HTML comment is an error
    Given the repo maintainer has a unit-tested requirement with `Needs: utest, itest` inside an HTML comment
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule              | file                          | line | level |
      | earnest/near-miss | openspec/specs/orders/spec.md | 16   | error |
    And the finding at "openspec/specs/orders/spec.md" line 16 says "move it out of the comment or delete it"
    And the check exits with code 1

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

  @earnest-scn-332
  Scenario: A SHALL inside an HTML comment is no statement
    Given the repo maintainer's main specs hold a requirement whose only SHALL is inside an HTML comment
    And another requirement has a SHALL in its text and a MUST in a comment
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                 | file                          | line | level |
      | earnest/no-statement | openspec/specs/orders/spec.md | 9    | error |
    And the finding at "openspec/specs/orders/spec.md" line 9 says "SHALL or MUST outside any HTML comment"
    And the check exits with code 1

  @earnest-scn-337
  Scenario: A scenario whose steps an HTML comment hides is an error
    Given the repo maintainer has a requirement with one scenario whose steps are all inside an HTML comment
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                | file                          | line | level |
      | earnest/no-scenario | openspec/specs/orders/spec.md | 15   | error |
    And the finding at "openspec/specs/orders/spec.md" line 15 says "move its steps out of the HTML comment"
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
    And the finding at "openspec/specs/orders/spec.md" line 9 says "test_example"
    And the SARIF log gives each requirement one trace level:
      | requirement | level     |
      | shop-req-1  | untraced |
    And the check exits with code 1

  @earnest-scn-105
  Scenario: Every spec scenario and BDD scenario without its match is a finding
    Given the repo maintainer has a unit-tested requirement with no BDD match
    And one BDD scenario names an undefined ID and another is in a file with no tags
    When the coding agent runs lint and check with a recording offline judge
    Then both reports locate exactly these link errors:
      | rule              | file                          | line |
      | earnest/gap       | openspec/specs/orders/spec.md | 15   |
      | earnest/orphaned  | tests/shop_scn_9.feature      | 3    |
      | earnest/no-id     | tests/untagged.feature        | 3    |
    And both explain how to repair each scenario link
    And both exit 1 with the requirement untraced and no judgement

  @earnest-scn-106
  Scenario: Duplicate and ambiguous scenario claims cannot establish a match
    Given the coding agent has separate projects with a repeated BDD claim, two IDs on one case and a repeated spec ID
    When the agent runs earnest lint in each project
    Then lint exits 1 and locates both sides of each conflict
    And none of the conflicting claims traces a parent requirement

  @earnest-scn-107
  Scenario: A malformed tag or a mismatched title or project breaks the link
    Given the coding agent has an unfinished selected addition with a matching BDD scenario
    When the agent lints separate copies with these changes to the BDD scenario:
      | original                | replacement             | rule                  | line |
      | @shop-scn-1             | @shop-scn-01            | earnest/near-miss     | 3    |
      | @shop-scn-1             | @shop-scn-1~2           | earnest/near-miss     | 3    |
      | @shop-scn-1             | @shop-req-1             | earnest/near-miss     | 3    |
      | @shop-scn-1             | @other-scn-1            | earnest/other-project | 3    |
      | Scenario: Count 1 works | Scenario: count 1 works | earnest/unwanted      | 4    |
    Then lint locates each broken claim and the missing match as errors
    And each copy exits 1 with the added requirement untraced

  @earnest-scn-108
  Scenario: Equal titles in different capabilities match by ID
    Given the repo maintainer has two unit-tested capabilities with identical scenario titles and distinct IDs
    And each BDD scenario has its own matching ID and title alongside an unrelated tag
    And excluded generated folders and a nested project contain copies of the BDD scenarios
    When the CI pipeline runs earnest lint without a judge
    Then lint traces both requirements without findings and exits 0
    And lint runs no tests and leaves the project unchanged

  @earnest-scn-330
  Scenario: An unclosed code fence above the requirements of a main spec is an error
    Given the repo maintainer has two main specs that each open a code fence above their requirements and never close it
    And one of the two fences is inside a leading `---` block
    When the coding agent runs lint and check with a recording offline judge
    Then both reports locate exactly these errors:
      | rule               | file                           | line |
      | earnest/open-fence | openspec/specs/orders/spec.md  | 3    |
      | earnest/open-fence | openspec/specs/refunds/spec.md | 3    |
    And both exit 1 with no test run and no judgement

  @earnest-scn-331
  Scenario: An unclosed code fence that hides an edit of the selected change is an error
    Given the coding agent has a selected change whose code fence opens above a removal and never closes
    When the coding agent runs both commands with the change selected and a recording offline judge
    Then both reports locate exactly these errors:
      | rule               | file                                          | line |
      | earnest/open-fence | openspec/changes/preview/specs/orders/spec.md | 1    |
    And both exit 1 with no test run and no judgement

  @earnest-scn-336
  Scenario: Two code fences on list markers cannot hide the requirement between them
    Given the repo maintainer has a main spec with a requirement between two list items that open a code fence
    When the coding agent runs lint and check with a recording offline judge
    Then both reports locate exactly these errors:
      | rule               | file                          | line |
      | earnest/open-fence | openspec/specs/orders/spec.md | 23   |
    And both exit 1 with no test run and no judgement

  @earnest-scn-338
  Scenario: Code fences inside list items cannot hide the requirement between them
    Given the repo maintainer has a main spec with a requirement between two list items that hold an unpaired marker
    When the coding agent runs lint and check with a recording offline judge
    Then both reports locate exactly these errors:
      | rule               | file                          | line |
      | earnest/open-fence | openspec/specs/orders/spec.md | 27   |
    And both exit 1 with no test run and no judgement

  @earnest-scn-339
  Scenario: A closing marker outside its list item cannot make a later code fence hide a removal
    Given the coding agent has a selected change with a fence in a list item whose closing marker is not indented
    And a later code fence without indentation holds a removal
    When the coding agent runs both commands with the change selected and a recording offline judge
    Then both reports locate exactly these errors:
      | rule               | file                                          | line |
      | earnest/open-fence | openspec/changes/preview/specs/orders/spec.md | 23   |
    And both exit 1 with no test run and no judgement
