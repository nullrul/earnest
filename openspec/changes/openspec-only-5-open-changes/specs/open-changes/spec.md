# open-changes Specification

## Purpose

Tell the coding agent, the repo maintainer and the CI pipeline what the specs will say once every open change is archived,
which work an open change still has to do, and which deltas OpenSpec would archive wrongly or not at all.

## ADDED Requirements

### Requirement: Open changes are laid over the main specs

`earnest-req-17`

`earnest lint` and `earnest check` SHALL lay the delta specs of every open change over the main specs, as OpenSpec's
archive applies them, and run every check on the result. In each change, renames apply first, then removals,
modifications and additions. Open changes apply in order of their folder names. Two open changes that name one
requirement give no finding of their own.

#### Scenario: Archiving a finished change leaves the findings the same

`earnest-scn-23`

- **GIVEN** the repo maintainer's project has a finished open change that adds, modifies, renames and removes a
  requirement, and breaks no rule about the form of a delta
- **AND** code and tests name the current IDs, and leave the added requirement without a unit test
- **WHEN** the CI pipeline runs `earnest check`, the repo maintainer archives the change with `openspec archive`, and the
  CI pipeline runs `earnest check` again
- **THEN** both SARIF logs hold the same findings, with the same rule, level, ID and message
- **AND** a finding at a requirement in the change points, after archiving, to that requirement in the main spec
- **AND** both runs exit with code 1

#### Scenario: A requirement that a finished change adds gets the checks of the main specs

`earnest-scn-24`

- **GIVEN** the coding agent's finished open change adds a requirement with neither SHALL nor MUST in its statement
- **AND** it modifies a requirement that no code names
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the SARIF log holds an error at each of the two requirements' lines in the change's delta spec
- **AND** the check exits with code 1

### Requirement: Open work of an unfinished change is pending

`earnest-req-18`

`earnest check` SHALL report as pending, not as an error, each requirement that an unfinished change adds or modifies
and that lacks code or a test, and each tag that names a requirement the change removed. A pending item is a note with
rule `earnest/pending`, counted apart from errors in the summary line, and it does not fail the run. A change is finished
when its `tasks.md` holds at least one task box and every box is ticked. Then each pending item is an error.

#### Scenario: An unfinished change reports its open work as pending

`earnest-scn-25`

- **GIVEN** the coding agent's open change has one task box that is not ticked
- **AND** it adds a requirement that no code names, modifies a requirement that no test names, and removes a requirement
  that a test still names
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds a note with rule `earnest/pending` at the added requirement's line, at the modified
  requirement's line and at the test's tag, and no error
- **AND** the summary line counts three pending items apart from the errors
- **AND** the check exits with code 0

#### Scenario: Ticking the last task turns the pending items into errors

`earnest-scn-26`

- **GIVEN** the coding agent's open change adds a requirement that no code names, modifies a requirement that no test
  names, and removes a requirement that a test still names
- **AND** every task box in its `tasks.md` is ticked
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the SARIF log holds an error at the added requirement's line, at the modified requirement's line and at the
  test's tag
- **AND** the check exits with code 1

### Requirement: A delta matches the requirement it changes

`earnest-req-19`

`earnest lint` SHALL report an error, at the delta's line, for each modified, renamed or removed requirement that the
main spec of its capability does not hold, each added requirement that it already holds, and each modified or renamed
requirement whose ID line is missing or has another number than the requirement it replaces. These errors need the files
only, so `earnest check` reports them through its lint step. This holds in an unfinished change too.

#### Scenario: A delta that misses its requirement or drops its ID is a finding

`earnest-scn-27`

- **GIVEN** the coding agent's unfinished open change modifies a requirement that the main spec does not hold, adds one
  that it already holds, and removes one that it does not hold
- **AND** it modifies one requirement without its ID line, and another with an ID of another number
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at each of the five delta lines, and each says what to fix
- **AND** the errors for the two modified requirements give the ID of the requirement each replaces
- **AND** the check exits with code 1
