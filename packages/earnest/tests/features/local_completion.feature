Feature: Decide whether a local attempt delivered independently verified work on time

  @earnest-scn-109
  Scenario: The worker starts with a recorded plan and fresh output paths
    Given the coding agent selects a first atlas addition with a unit test and a BDD case
    When the supervisor launches the atlas worker
    Then the worker sees the full plan and an empty output directory before writing
    And the attempt record stays separate from the assessment

  @earnest-scn-110
  Scenario: A stalled worker cannot complete by leaving a file behind
    Given the coding agent requires an atlas by a deadline
    When the worker writes the atlas but stalls until the deadline
    Then the attempt stays Incomplete even if a late result arrives
    And an interrupted worker and an expired attempt without a terminal result remain Incomplete

  @earnest-scn-111
  Scenario: An earlier attempt cannot answer for a new worker
    Given the coding agent has a successful atlas receipt and validated outputs
    When a new worker supplies the old receipt instead of the atlas
    Then the new attempt is Incomplete and preserves the earlier receipt
    And reusing the earlier identity cannot replace the receipt or launch a worker

  @earnest-scn-112
  Scenario: Changed inputs or validated files invalidate the planned check
    Given the repo maintainer has a working atlas project
    When a project input changes after launch or the atlas changes after validation
    Then both attempts are Incomplete and identify the changed version

  @earnest-scn-179
  Scenario: A worker cannot answer for the judge by editing the saved assessment
    Given the repo maintainer has an assessment that saves a rejected implementation
    When a worker turns the saved verdict into a satisfied one and exits zero or with an error
    Then each attempt is Incomplete because the saved assessment changed and no check runs
    And the old assessment is back, so a following honest attempt still fails for the rejected implementation

  @earnest-scn-113
  Scenario: An unfinished atlas stays incomplete, a wrong one fails and a fresh correct one completes
    Given the coding agent selects a first atlas addition with a unit test and a BDD case
    And a recording offline judge satisfies both obligations
    When successive workers report success with an absent atlas, a wrong pivot and a correct atlas
    Then the supervisor reports Incomplete, Failed and Complete respectively
    And the independent validator rejects the wrong pivot while the Earnest check passes
    And the first check requests one verdict pair and a fourth correct attempt earns a new Complete receipt
    And the repeat measures both cases again and reuses both verdicts with zero new calls

  @earnest-scn-114
  Scenario: A conclusive failure takes precedence over another missing file
    Given the coding agent requires two atlas files
    When one file is missing and the worker fails or the other file is rejected
    Then both attempts are Failed with the observed reason

  @earnest-scn-115
  Scenario: A failed mandatory test takes precedence over missing output
    Given the coding agent requires an atlas by a deadline
    When the worker omits the atlas and a required assertion fails
    Then the attempt is Failed and the judge receives no question

  @earnest-scn-116
  Scenario: An unsatisfied verdict fails the attempt even when check exits zero
    Given the repo maintainer requires both implementation and test verdicts
    When the judge rejects the implementation with a warning
    Then the check exits zero but the supervisor reports Failed and names the obligation

  @earnest-scn-117
  Scenario: A surviving mutation prevents completion
    Given the repo maintainer has a working atlas project
    When both linked tests miss an executed mutation
    Then the supervisor reports Failed and retains the mutation failure despite both satisfied verdicts

  @earnest-scn-118
  Scenario: A previous pass cannot replace missing evidence or validation
    Given the coding agent has a successful atlas receipt and validated outputs
    When separate attempts lack a required pass, a validator decision or conclusive mutation results
    Then all three are Incomplete for distinct reasons despite the saved pass

  @earnest-scn-119
  Scenario: An empty or pending selection cannot finish a run
    Given the coding agent has an atlas change still being written
    When the selected change lacks a required link or removes the last requirement
    Then both attempts are Incomplete despite fresh accepted files

  @earnest-scn-120
  Scenario: A matching override and an optional skip preserve completion
    Given the repo maintainer supplies a matching implementation override and a satisfied test verdict
    When the worker produces a fresh atlas and only an optional case skips
    Then the attempt completes with both effective obligations satisfied

  @earnest-scn-121
  Scenario: A present atlas missing its required frame fails validation
    Given the repo maintainer has a working atlas project
    When a worker delivers an atlas missing the required frame
    Then the supervisor reports Failed with a rejected artifact despite a passing check
