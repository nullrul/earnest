Feature: Check the current evidence before judging or reusing verdicts

  @earnest-scn-54
  Scenario: Missing mandatory evidence blocks both fresh and cached judgement
    Given the coding agent has two required unit tests, a matching BDD case and a recording offline judge
    When the agent runs earnest check with one result missing before and after a passing run
    Then each incomplete run measures the tests and names the missing case without credit or a write
    And a passing repeat measures and mutates again but reuses both verdicts without asking

  @earnest-scn-55
  Scenario: A passing unit test cannot excuse a missing integration pass
    Given the maintainer requires unit, integration and BDD cases and an optional test skips
    When the agent checks a skipped, deselected, failing and finally passing integration test
    Then only the passing integration case allows judgement and mutation

  @earnest-scn-56
  Scenario: A passing result requires matching measurements
    Given the CI pipeline has a passing run with measured coverage
    When the pipeline checks with stale or missing measurements for a passing test
    Then each mismatch stops the check without judgement, reuse, mutation or a write

  @earnest-scn-57
  Scenario: An edit during measurement invalidates the run
    Given the agent has a saved assessment for passing tests
    When the maintainer edits the spec, test or source while measuring the tests
    Then each edit stops the check before judgement, reuse, mutation or a write

  @earnest-scn-58
  Scenario: Two pytest cases share a line and take separate branches
    Given the maintainer links separate requirements to two tests of different branches
    When the agent runs earnest check with the recording judge
    Then both requirements cover the shared line and each covers only its own branch
    And the completed check reports and saves the mutation missed by the weaker test

  @earnest-scn-380
  Scenario: Only a comment separates two tags
    Given the maintainer has a test below two tags with a comment between them and another test below a third tag
    When the agent runs earnest check with the first test failing and then with only the second one failing
    Then the first run reports the failure at the first two tags only
    And the second run reports the failure at the third tag only

  @earnest-scn-480
  Scenario: A skipped TestCase below a tag stops the check
    Given the maintainer has a passing test and a skipped method of a TestCase named CartCase
    When the agent runs earnest check with that class below the tag and then above it
    Then the first run names the method and its line in an error at the tag, asks no judge and exits 1
    And the second run judges the requirement and exits 0

  @earnest-scn-59
  Scenario: Migration keeps compatible entries and refreshes a missing key
    Given the maintainer has a version 3 assessment with two compatible entries and an extension
    And the second entry loses its prompt key
    When the agent runs earnest lint then earnest check
    Then lint preserves the original and only the second pair needs new questions
    And the migrated assessment keeps the compatible verdicts, regions, evidence and extension

  @earnest-scn-60
  Scenario: Interrupted migration leaves the original assessment intact
    Given the maintainer has a version 3 assessment with two compatible entries and an extension
    When the migrated assessment cannot replace the original during earnest check
    Then the check exits 2 and preserves every byte of the original

  @earnest-scn-61
  Scenario: A newer assessment requires a compatible reader
    Given the CI pipeline has an unsupported newer assessment
    When the agent runs earnest lint then earnest check
    Then both commands report the unsupported version, exit 2 and preserve the original

  @earnest-scn-62
  Scenario: A passing sibling cannot hide an empty production measurement
    Given the maintainer has two passing required tests but only one runs production code
    When the agent runs earnest check with the recording judge
    Then a gap at the untraced requirement names the empty test
    And the check exits 1 without judgement, reuse, mutation or a write

  @earnest-scn-63
  Scenario: An absent required link blocks the entire check
    Given the maintainer has passing BDD cases but a unit test for only the first of two requirements
    When the agent runs earnest check with the recording judge
    Then a gap at the second requirement identifies the missing unit test link
    And the check exits 1 without judgement, reuse, mutation or a write

  @earnest-scn-64
  Scenario: A late edit prevents assessment replacement
    Given the agent has a saved assessment for passing tests
    When the source changes while a different offline judge answers
    Then the check reports changed inputs and preserves the previous assessment

  @earnest-scn-65
  Scenario: Another configured judge cannot reuse a saved verdict
    Given the agent has a saved assessment for passing tests
    When the pipeline changes the offline judge and checks twice without editing the project
    Then the second judge receives both questions in full
    And a passing repeat measures and mutates again but reuses both verdicts without asking

  @earnest-scn-410
  Scenario: A record folder linked out of the project stops lint
    Given the repo maintainer has a project whose record folder links to a folder outside it
    When the coding agent runs earnest lint
    Then lint exits 2, names the symlink and leaves the outside folder unchanged
    When the coding agent runs earnest check
    Then check exits 2 with the same message and leaves the outside folder unchanged

  @earnest-scn-411
  Scenario: A record that repeats a key stops lint
    Given the repo maintainer has a record that writes one key twice
    When the coding agent runs earnest lint
    Then lint exits 2, names the reason and leaves the record unchanged
