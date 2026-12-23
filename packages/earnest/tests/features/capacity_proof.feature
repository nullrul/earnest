Feature: Check the executable capacity counter
  Each attempt checks the frozen contract, the theorem and the actual calls separately.
  The release exit requires pinned Lean. Offline runs exercise the same protocol with a process double.

  @earnest-scn-122
  Scenario: An unverified contract stops generation
    Given the repo maintainer has the reviewed counter example
    When the translation, independent cases and review are changed one at a time
    Then each validation problem stops generation without rewriting the inputs

  @earnest-scn-123
  Scenario: Only a complete valid proof earns credit
    Given the coding agent has the reviewed counter example
    When the proof is missing, invalid or admitted despite a successful compiler exit
    Then validation stands but none of the attempts earns proof credit or changes the contract

  @earnest-scn-124
  Scenario: A theorem about a separate counter gives no credit
    Given the coding agent has the reviewed counter example
    When the coding agent submits a valid theorem for another natural subtraction function
    Then the unrelated theorem is rejected even if its own proof checks

  @earnest-scn-125
  Scenario: An unavailable checker leaves the proof unverified
    Given the CI pipeline has the reviewed counter example
    When Lean has the wrong version or leaves no checked module or axiom report
    Then the proof stays unverified and the attempt remains incomplete

  @earnest-scn-126
  Scenario: A change to any proof input invalidates the earlier evidence
    Given the repo maintainer has a verified attempt
    When the repo maintainer changes each bound version separately
    Then each changed version is stale even for equivalent wording or code
    And restoring the inputs allows a fresh check and preserves the earlier receipt

  @earnest-scn-127
  Scenario: Lean verifies the actual executable counter while missing behavior evidence still blocks completion
    Given the repo maintainer has the reviewed counter example and the pinned Lean build
    When the supervisor generates the proof and checks it against the executable
    Then the unit case and all four scenarios pass on that build without granting project completion
    When the supervisor repeats the check without the over-capacity BDD test
    Then the same five cases are planned and the missing case blocks verification despite a checked proof

  @earnest-scn-128
  Scenario: Only current calls to the planned executable count
    Given the coding agent has a verified attempt
    When a passing test has no call, a prior call, another build or a duplicate call with the same answer
    Then the validator reports the missing current case as a gap

  @earnest-scn-129
  Scenario: A wrong result or a failed required test rejects the run
    Given the CI pipeline has the reviewed counter example
    When a result is wrong, the counter exits unsuccessfully or a required test fails alongside a missing case
    Then each failure names the case and takes precedence over the gap while the proof stays checked

  @earnest-scn-130
  Scenario: A stopped attempt cannot supply executable evidence
    Given the coding agent has a slow compiler
    When the attempt reaches its deadline during the build
    Then the attempt stays incomplete despite the generated candidate

  @earnest-scn-131
  Scenario: Every invocation still needs a matching test pass
    Given the repo maintainer has the reviewed counter example
    When a unit case or a scenario lacks a full pass after all five correct calls
    Then the supervisor reports the affected case as incomplete despite the matching output
