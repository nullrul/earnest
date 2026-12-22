Feature: Self lint
  This repository runs its own lint in Make, in a pre-commit hook and in CI,
  so that a broken link is found before it is merged.

  @earnest-scn-152
  Scenario: `earnest lint` passes on this repository and fails on a copy with a broken ID
    Given the repo maintainer has this repository
    And a copy of it in which one requirement ID is malformed
    When the maintainer runs make lint-specs in each
    Then it exits 0 in this repository and reports no error
    And it fails in the copy and prints the file and line of the malformed ID

  @earnest-scn-153
  Scenario: Each kind of broken link fails at its file and line
    Given the coding agent has a copy of this repository
    When the agent runs make lint-specs in the copy with each of these faults alone:
      | fault                                 | rule                  |
      | a requirement without an ID           | earnest/no-id         |
      | a malformed ID                        | earnest/no-id         |
      | an ID with a revision                 | earnest/near-miss     |
      | an ID that is already in use          | earnest/duplicate     |
      | an ID of another project              | earnest/other-project |
      | a test tag that names no spec ID      | earnest/orphaned      |
      | a scenario tag that names no spec ID  | earnest/orphaned      |
    Then each run fails and prints the rule, file and line of the fault

  @earnest-scn-154
  Scenario: A commit that breaks a link is stopped
    Given the coding agent has a copy of this repository
    And its pre-commit hooks are installed
    When the agent commits a malformed ID, and then only the deletion of a linked feature file
    Then each commit is stopped with the file and line of the broken link
    And a commit that leaves the links whole goes through

  @earnest-scn-155
  Scenario: The CI workflow fails on a broken ID
    Given the CI pipeline has a job that runs on every push and pull request with this repository's lint as a step
    And a copy of it in which one requirement ID is malformed
    When the pipeline runs that step in each
    Then it exits 0 in this repository and reports no error
    And it fails in the copy and prints the file and line of the malformed ID

  @earnest-scn-156
  Scenario: A finished change passes before its archive and a broken one fails
    Given the coding agent has a project with this repository's lint and one open change whose new requirement has its tests
    When the agent runs make lint-specs before and after breaking the new requirement's ID
    Then the first run passes and names the change
    And the second run fails and prints the file and line in the change's spec
