# Spec Delta

## MODIFIED Requirements

### Requirement: Both commands select one open change by name

`earnest-req-38`

At the project root, `earnest lint` and `earnest check` SHALL default to main. With `--change <name>` they
SHALL apply one open change in memory, even without main specs, and list the effective headings, requirement
and scenario IDs and linked tests. Other changes and archived deltas inform only ID allocation. Both commands
SHALL explain and fail invalid, repeated or unreadable selections and selections with no delta operations.

#### Scenario: Only the named change joins the main specs

`earnest-scn-77`

- **GIVEN** the repo maintainer has a tested main requirement and two open changes that each add an untested requirement
- **AND** an archived delta contains a fourth requirement and all tasks are ticked
- **WHEN** the coding agent runs both commands first by default and then with one change selected and an offline judge for `check`
- **THEN** the default reports cover only the main requirement
- **AND** both selected reports list just the main requirement and the chosen addition by heading, requirement ID and scenario IDs
- **AND** they locate the main tests by kind, tag file and line and report only the addition's two missing links, one unit test and one BDD scenario

#### Scenario: A first addition works without main specs

`earnest-scn-78`

- **GIVEN** the coding agent has one addition under `openspec/changes/first/specs/`, passing linked tests and no main specs
- **WHEN** the coding agent runs `earnest lint --change first` and `earnest check --change first` with a passing offline judge
- **THEN** both commands show the new heading, requirement and scenario IDs and linked test locations and exit 0
- **AND** the assessment records its requirement and scenario IDs and the main specs remain absent

#### Scenario: A bad selector cannot fall back to main

`earnest-scn-79`

- **GIVEN** the CI pipeline has passing main specs, an open change, an archived change and an offline judge
- **WHEN** it runs both commands in turn with a blank name, an unknown name, a path, an archived name or `--change` twice
- **THEN** each command identifies the invalid selection and exits nonzero without asking the offline judge

#### Scenario: An explicit selection needs a readable delta

`earnest-scn-80`

- **GIVEN** the coding agent has a proposal without specs, a delta with only a fenced example and a change with an unreadable spec
- **WHEN** the coding agent selects each change in turn with both commands and an offline judge for `check`
- **THEN** each command identifies the change or offending file and exits nonzero without judgement
- **WHEN** the coding agent selects a valid removal of the only main requirement in a separate project with the same commands
- **THEN** both reports show zero remaining requirements without a missing delta error or credit for completion

### Requirement: Pending links are limited to unfinished work

`earnest-req-41`

Only while the selected change's `tasks.md` has an unchecked task, both commands SHALL report missing required
links on added or modified requirements, including missing BDD links, and tags for removed requirements or
scenarios as pending SARIF notes. They SHALL count notes separately and keep the usual levels for unrelated
findings and invalid links. Pending links supply no evidence.

#### Scenario: Pending notes leave unrelated gaps visible

`earnest-scn-86`

- **GIVEN** the coding agent has an unticked task, an addition missing just its required unit test and only a unit tag left for a removed requirement
- **AND** an untouched main requirement lacks only its unit test, all retained scenarios have BDD matches and another tag names an unknown ID
- **WHEN** the coding agent selects the change with both commands and an offline judge for `check`
- **THEN** both report two pending notes at the added requirement and the removed requirement's tag
- **AND** both count those notes separately from the two unrelated errors and exit 1

#### Scenario: The final tick restores ordinary link errors

`earnest-scn-87`

- **GIVEN** the repo maintainer has one unticked task and a selected addition with matching BDD scenarios missing only its unit test
- **WHEN** the coding agent runs lint before and after ticking it, then with a list without checkboxes and with no task file
- **AND** repeats lint with an unchecked example inside a code fence and an unchecked task in an unselected change
- **THEN** only the first run reports a pending note and exits 0
- **AND** each other run reports the same gap as an error and exits 1

#### Scenario: An unfinished addition needs its missing BDD link before judgement

`earnest-scn-103`

- **GIVEN** the coding agent has a selected addition with a passing unit test, one unpaired scenario and an unchecked task
- **WHEN** the agent runs both commands with an offline judge for `check`
- **THEN** both report one pending note at the delta scenario's heading and leave its requirement untraced
- **AND** lint exits 0 and check exits 1 before judgement, verdict reuse or mutation
- **WHEN** the agent ticks the final task and repeats both commands
- **THEN** both report the missing match as an error at the same location and exit 1

#### Scenario: A removed scenario leaves a pending tag without excusing unrelated errors

`earnest-scn-104`

- **GIVEN** the repo maintainer selects a modification that removes one scenario and leaves its BDD tag
- **AND** a task is unchecked and every retained obligation has passing tests
- **WHEN** the coding agent runs both commands with a passing offline judge for `check`
- **THEN** both report only a pending note at the removed scenario's tag and exit 0
- **AND** only the retained scenarios contribute evidence to their requirement
- **WHEN** the agent adds an unrelated BDD scenario with an unknown ID and repeats lint
- **THEN** lint reports the unrelated error separately from the pending note and exits 1
- **WHEN** the agent ticks the final task and repeats lint
- **THEN** both unmatched tags are errors at their own files and lines

### Requirement: Judgement requires current evidence for the selected scope

`earnest-req-42`

`earnest check` SHALL require all mandatory links and current passing evidence in the selected scope
before judgement, verdict reuse or mutation. Missing evidence SHALL stop the check with a nonzero exit.
A compatible unchanged repeat SHALL measure tests again and reuse valid verdicts without a new judge call.
Verdicts from another scope SHALL receive no credit. Neither a pending note nor an empty scope establishes
completion.

#### Scenario: A pending required link blocks fresh and saved verdicts

`earnest-scn-88`

- **GIVEN** the coding agent has an unticked task, an addition missing just its unit test and an unaffected tested requirement
- **WHEN** the coding agent checks the change with a recording offline judge, once with no history and once with saved verdicts
- **THEN** each run identifies the pending link, exits nonzero and leaves the assessment unchanged
- **AND** neither requirement receives a fresh or reused verdict and no mutation runs

#### Scenario: Only the unchanged repeat reuses the selected verdicts

`earnest-scn-89`

- **GIVEN** the CI pipeline has two named changes with identical edits to one tested requirement
- **AND** it has a recording offline judge and no saved verdicts
- **WHEN** it runs `earnest check` for the first change once and the second twice with the same inputs
- **THEN** all three checks measure passing tests and exit 0
- **AND** the judge receives both full questions on each scope's first run and no call on the repeat
- **AND** the repeat reports both saved verdicts

#### Scenario: A tag left by a removal gives the removed requirement no credit

`earnest-scn-90`

- **GIVEN** the coding agent has an unchecked task and a change removing one requirement but leaving just its unit test tag
- **AND** all required links and tests for the surviving requirement pass
- **WHEN** the coding agent runs both commands with the change selected and a recording offline judge for `check`
- **THEN** the only finding is a pending note at the old test tag and both commands exit 0
- **AND** `check` gives credit and verdicts only to the surviving requirement
- **AND** the pending note remains visible and cannot certify completion

#### Scenario: Preview distinguishes a new scenario title from a removed scenario

`earnest-scn-91`

- **GIVEN** the repo maintainer has a tested requirement with two scenarios and two disposable copies without saved verdicts
- **AND** one change edits only the first scenario's title and the other removes that whole scenario
- **AND** the BDD scenarios in each copy match the preview, including its titles
- **WHEN** the coding agent runs both commands with a recording offline judge for `check` without archiving either change
- **THEN** the title edit retains both scenario IDs and both sets of steps in order
- **AND** after removal both reports show only the surviving scenario ID under the original requirement
- **AND** after removal the offline judge receives only the surviving scenario's ID and unchanged steps with each question
- **AND** both previews leave the main specs and the open changes untouched
