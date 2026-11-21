Feature: AI-DLC fork
  The repo maintainer approves an AI-DLC stage at the fork's gate. The fork's
  earnest sensor shows Earnest's check there, and the fork's approve transition
  writes into AI-DLC's audit trail the assessment the approval rests on (UC9;
  SC9). The feature drives a local fork checkout with Bun, and fails when
  either is missing.

  Background:
    Given a local AI-DLC fork checkout with Bun

  Scenario: The earnest sensor passes a stage with no error behind or current (SC9)
    Given the repo maintainer's "seeded-change" repository with "code-generation" at its gate
    When AI-DLC fires the earnest sensor for "requirements-analysis" on "inception/requirements-analysis/requirements.md"
    Then the sensor prints pass true with findings count 0
    And the sensor exits zero

  Scenario: The earnest sensor fails a stage while an error sits behind (SC9)
    Given the repo maintainer's "seeded-change" repository with "code-generation" at its gate
    And the coding agent defines "req~rate-limit~1" a second time at the end of the requirements
    When AI-DLC fires the earnest sensor for "requirements-analysis" on "inception/requirements-analysis/requirements.md"
    Then the sensor prints pass false with findings count 1
    And the sensor exits zero

  Scenario: Approving a stage at the gate records the assessment it rests on (SC9)
    Given the repo maintainer's "seeded-change" repository with "code-generation" at its gate
    When AI-DLC opens the gate of "code-generation"
    And the repo maintainer approves "code-generation" at the fork's gate
    And the coding agent runs earnest plan
    Then the fork's audit holds one approval of "code-generation" with the hash and items of the run header for "construction/code-generation", approved by "human"
    And "construction/code-generation" has the approval "current, human"

  Scenario: The earnest sensor names a per-unit stage by its unit directory (SC9)
    Given the repo maintainer's "seeded-change" units variant with the functional design of "u2-notice" at its gate
    When AI-DLC fires the earnest sensor for "functional-design" on "construction/u2-notice/functional-design/functional-spec.md"
    Then the sensor prints pass true with findings count 0
    And the sensor exits zero
    And the record holds a run header for "construction/u2-notice/functional-design"

  Scenario: Approving a per-unit stage records its unit with the assessment (SC9)
    Given the repo maintainer's "seeded-change" units variant with the functional design of "u2-notice" at its gate
    When AI-DLC opens the gate of unit "u2-notice" for "functional-design"
    And the repo maintainer approves for unit "u2-notice" the stage "functional-design" at the fork's gate
    And the coding agent runs earnest plan
    Then the fork's audit holds one approval for unit "u2-notice" of "functional-design" with the hash and items of the run header for "construction/u2-notice/functional-design", approved by "human"
    And "construction/u2-notice/functional-design" has the approval "current, human"
