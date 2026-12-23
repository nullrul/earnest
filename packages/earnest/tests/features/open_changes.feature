Feature: Preview one open change
  Earnest lint and check read the same selection from the project root.
  Checks use a recording offline judge.

  @earnest-scn-77
  Scenario: Only the named change joins the main specs
    Given the repo maintainer has tested main specs, two proposals and an archive
    When the coding agent runs both commands by default and with one proposal
    Then only the chosen addition joins main and it lacks both unit and BDD links

  @earnest-scn-78
  Scenario: A first addition works without main specs
    Given the coding agent has a tested addition in first and no main specs
    When the coding agent runs lint and check with --change first
    Then both pass with the new IDs and test locations without creating main specs

  @earnest-scn-79
  Scenario: A bad selector cannot fall back to main
    Given the CI pipeline has passing main specs and open and archived changes
    When both commands receive blank, unknown, path, archived or repeated selections
    Then both reject each bad selection by name or option before judgement

  @earnest-scn-80
  Scenario: An explicit selection needs a readable delta
    Given the coding agent has missing, example-only and unreadable deltas
    When both commands compare these selections with a valid final removal
    Then both reject the bad inputs and report zero after removal without completion

  @earnest-scn-81
  Scenario: A nested capability receives all four operations
    Given the repo maintainer has matching headings in two nested capabilities
    When both commands preview a rename, two removals, a revision and two additions
    Then only the targeted capability changes and the judge sees the revised steps

  @earnest-scn-82
  Scenario: Archiving a finished change leaves the findings the same
    Given the repo maintainer has a finished change missing one unit test
    When the coding agent runs both commands before and after OpenSpec archive
    Then only the gap location moves to main and both commands still exit 1

  @earnest-scn-83
  Scenario: A missing target never matches a similar heading
    Given the coding agent has targets differing from main only in case or spacing
    When both commands preview each rename, removal and modification
    Then both fail at the delta file and line naming the missing target

  @earnest-scn-84
  Scenario: Conflicting edits and incomplete renames are errors
    Given the repo maintainer has conflicting edits and split rename pairs
    When both commands compare those edits with a case-only rename of the source
    Then both locate each conflict and accept the case change with its original ID

  @earnest-scn-85
  Scenario: An unfinished edit cannot lose an ID or hide a malformed scenario
    Given the coding agent has an unfinished edit that retains a scenario
    When both commands encounter missing or changed IDs or a bad scenario heading
    Then both fail at each offending line and name any original ID to restore

  @earnest-scn-86
  Scenario: Pending notes leave unrelated gaps visible
    Given the coding agent has two unrelated errors beside an unfinished change
    When both commands preview a missing unit test and a removal with a stale unit tag
    Then both count two pending notes apart from the two errors and exit 1

  @earnest-scn-87
  Scenario: The final tick restores ordinary link errors
    Given the repo maintainer has a paired addition missing its unit test and one unchecked task
    When the coding agent lints before and after the tick and with no active task
    Then only the first lint passes with a note and all others fail on the same gap

  @earnest-scn-103
  Scenario: An unfinished addition needs its missing BDD link before judgement
    Given the coding agent has a unit-tested addition with an unpaired scenario and an unchecked task
    And a second copy has saved verdicts from a passing match in the same change
    When the agent runs both commands on the unpaired addition in both copies
    Then both report one pending note at the scenario and leave the requirement untraced
    And lint passes but check stops before judgement, reuse or mutation and preserves history
    When the agent ticks the last task and repeats both commands
    Then both fail at the same scenario heading without using or replacing saved verdicts

  @earnest-scn-104
  Scenario: A removed scenario leaves a pending tag without excusing unrelated errors
    Given the repo maintainer has an unfinished modification removing a scenario but keeping its BDD tag
    When the coding agent runs both commands on the modified requirement
    Then both pass with one pending note at the removed scenario's tag
    And only the retained scenario contributes BDD evidence to the questions and saved regions
    When the agent adds an unrelated BDD scenario with an unknown ID and repeats lint
    Then lint fails with the unrelated error beside the pending note
    When the agent ticks the last task and repeats lint
    Then both unmatched tags are errors at their own files and lines

  @earnest-scn-88
  Scenario: A pending required link blocks fresh and saved verdicts
    Given the coding agent has a pending unit link beside a tested requirement
    When the coding agent checks the change with and without saved verdicts
    Then both checks fail on the link without verdicts, mutation or assessment edits

  @earnest-scn-89
  Scenario: Only the unchanged repeat reuses the selected verdicts
    Given the CI pipeline has identical tested edits in two changes and no history
    When the pipeline checks the first change once and the second twice
    Then all three measure passing tests and only the repeat reuses both verdicts

  @earnest-scn-90
  Scenario: A tag left by a removal gives the removed requirement no credit
    Given the coding agent kept only a removed requirement's unit tag beside a tested sibling
    When the coding agent runs lint and check on the unfinished removal
    Then both pass with one pending tag and only the sibling earns verdicts

  @earnest-scn-91
  Scenario: Preview distinguishes a new scenario title from a removed scenario
    Given the repo maintainer has a tested requirement with two scenarios
    When both commands preview a title edit and a removal in separate copies
    Then only removal drops the first ID and its steps from the judge's questions
