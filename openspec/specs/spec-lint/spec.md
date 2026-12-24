# spec-lint Specification

## Purpose

Tell the coding agent, the repo maintainer and the CI pipeline which requirements and scenarios in the OpenSpec specs have a
broken ID, cannot be checked, or lack a required test.

## Requirements

### Requirement: Requirements come from the main specs

`earnest-req-9`

`earnest lint` and `earnest check` SHALL read requirements and scenarios from every `spec.md` below
`openspec/specs/` by default. With `--change <name>`, both SHALL check the effective specs after applying
only the named open change to main, including additions when no main spec exists. Neither command
requires Git.

#### Scenario: A project whose specs, code and tests agree has no findings

`earnest-scn-12`

- **GIVEN** the repo maintainer's project has main specs in two capability folders, one of them inside another folder
- **AND** every requirement has an ID and a unit test that names it
- **WHEN** the CI pipeline runs `earnest lint`
- **THEN** the SARIF log holds no finding and gives every requirement the level traced
- **AND** the check exits with code 0

### Requirement: Every requirement and scenario has an ID of its own

`earnest-req-10`

For each effective requirement and scenario, `earnest lint` SHALL report an error at the file and line for a
missing or malformed ID in backticks on the first non-blank line under its heading, a repeated number of its
kind or a wrong project name. It SHALL suggest restoring a lost ID and suggest new project IDs in sequence
from one above the highest number of each kind in main, open changes and the archive.

#### Scenario: Every broken ID and every gap in the main specs is a finding at its file and line

`earnest-scn-13`

- **GIVEN** the repo maintainer's main specs hold a requirement and a scenario with each kind of broken ID
- **AND** a requirement that no unit test names
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one error for each of them, with its rule, file and line
- **AND** the check exits with code 1

#### Scenario: The finding for a missing ID gives the ID to write

`earnest-scn-14`

- **GIVEN** the repo maintainer's main specs hold two requirements without an ID
- **AND** the highest requirement number in the project is in an archived change
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the finding for the first requirement gives an ID with the project's name and the number after that highest one
- **AND** the finding for the second gives the number after that

### Requirement: A requirement needs a tagged test

`earnest-req-11`

Each effective requirement SHALL need a unit test by default or the kinds listed by `Needs:`. That line SHALL be an
error inside an HTML comment. `earnest lint` SHALL report each missing tag kind as an error at the requirement's
file and line unless the link is pending on work affected by a selected change with an unticked task. `earnest check`
SHALL report an error there naming each passing required test that runs no production code, even when another test runs
it.

#### Scenario: A Needs line sets what a requirement needs

`earnest-scn-15`

- **GIVEN** the repo maintainer has written `Needs: itest` in a requirement that has code and a unit test
- **WHEN** the coding agent runs `earnest lint`
- **THEN** an error at the requirement's line says that it needs an integration test
- **AND** an error at the unit test's tag says that the requirement does not need it

#### Scenario: A Needs line in an HTML comment is an error

`earnest-scn-333`

- **GIVEN** the repo maintainer has a unit-tested requirement with `Needs: utest, itest` inside an HTML comment
- **WHEN** the coding agent runs `earnest lint`
- **THEN** an error at the `Needs:` line says to move it out of the comment or delete it
- **AND** the report asks for no integration test, and the check exits with code 1

#### Scenario: A tagged test with no production hits leaves a gap at the requirement

`earnest-scn-46`

- **GIVEN** the repo maintainer has a correctly tagged test that passes without executing production code
- **WHEN** the coding agent runs `earnest lint` and then `earnest check` with the offline judge
- **THEN** lint accepts the link and the check reports a gap at the requirement's file and line
- **AND** the requirement is untraced and the check exits 1

#### Scenario: A passing sibling cannot hide an empty production measurement

`earnest-scn-62`

- **GIVEN** the repo maintainer has two passing required tests for one requirement and only one runs production code
- **WHEN** the coding agent runs `earnest check` with an offline judge
- **THEN** a gap at the requirement's file and line identifies the test that ran no production code
- **AND** the requirement is untraced and the check exits 1 before judgement, reuse or mutation

### Requirement: Every requirement has a statement and a scenario

`earnest-req-13`

`earnest lint` SHALL report an error at each effective requirement's file and line if its statement contains
neither SHALL nor MUST outside HTML comments. It SHALL report a separate error there if the requirement has no
scenario. If the statement has SHALL or MUST, it SHALL report an error at each scenario whose steps are all inside HTML
comments.

#### Scenario: A requirement without a statement or a scenario is a finding

`earnest-scn-17`

- **GIVEN** the repo maintainer's main specs hold a requirement whose text has neither SHALL nor MUST, and another with no
  scenario
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds an error at each requirement's line that says what is missing
- **AND** the check exits with code 1

#### Scenario: A SHALL inside an HTML comment is no statement

`earnest-scn-332`

- **GIVEN** the repo maintainer's main specs hold a requirement whose only SHALL is inside an HTML comment
- **AND** another requirement has a SHALL in its text and a MUST in a comment
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the only error is at the first requirement's line and says to write SHALL or MUST outside any HTML comment
- **AND** the check exits with code 1

#### Scenario: A scenario whose steps an HTML comment hides is an error

`earnest-scn-337`

- **GIVEN** the repo maintainer has a requirement with one scenario whose steps are all inside an HTML comment
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the only error is at the scenario's line and says to move its steps out of the comment
- **AND** the check exits with code 1

### Requirement: The check needs specs or an open change

`earnest-req-14`

With neither a main spec nor an open change, `earnest lint` and `earnest check` SHALL explain what is
missing on stderr and exit 2. In a project with only a proposal, default lint SHALL report zero requirements
and exit 0. Both commands SHALL reject invalid selections with a nonzero exit. An empty scope SHALL never
certify completion.

#### Scenario: A folder without specs or changes cannot be checked

`earnest-scn-18`

- **GIVEN** the CI pipeline starts in a folder that has code and no `openspec/` folder
- **WHEN** the CI pipeline runs `earnest lint`
- **THEN** the check exits with code 2 and writes no SARIF log
- **AND** stderr says that the folder has no OpenSpec specs or changes

#### Scenario: One open change is enough for the check to run

`earnest-scn-19`

- **GIVEN** the repo maintainer's project has no main spec yet, and one open change that holds only a proposal
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds no finding, and the summary counts 0 requirements
- **AND** the check exits with code 0

### Requirement: earnest lint reads the files only

`earnest-req-23`

`earnest lint` SHALL give the findings that the project's files alone decide, and the trace level of each requirement,
without a model and without a test run. It SHALL leave every file of the project as it was.

#### Scenario: earnest lint runs without a model and leaves the record as it was

`earnest-scn-32`

- **GIVEN** the coding agent has run `earnest check` on the repo maintainer's "seeded-change" repository, which wrote an
  assessment record
- **AND** no `EARNEST_JUDGE` is set
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds the error for the requirement that has no SHALL statement
- **AND** the assessment record is the same as before the run
- **AND** the check exits with code 1

### Requirement: Each spec scenario has exactly one matching BDD scenario

`earnest-req-43`

Both commands SHALL match each effective spec scenario to exactly one project `.feature` scenario
and vice versa by one plain `@<project>-scn-<number>` tag and the same title. They SHALL report missing,
duplicate, ambiguous, malformed and unmatched links at the affected files and lines. Only unique valid
matches contribute to tracing the parent requirement. Eligible missing links may be pending.

#### Scenario: Every spec scenario and BDD scenario without its match is a finding

`earnest-scn-105`

- **GIVEN** the repo maintainer has a unit-tested requirement with a scenario lacking a BDD match
- **AND** one BDD scenario names an undefined ID and another is in a file with no tags
- **WHEN** the coding agent runs `earnest lint` and `earnest check` with an offline judge
- **THEN** both report errors at the unmatched spec heading, the orphan tag and the untagged BDD heading
- **AND** each finding identifies the affected scenario and how to fix its link
- **AND** both leave the incomplete requirement untraced and exit 1

#### Scenario: Duplicate and ambiguous scenario claims cannot establish a match

`earnest-scn-106`

- **GIVEN** the coding agent has separate projects with two BDD scenarios claiming one spec ID, one BDD scenario carrying two scenario IDs or two spec scenarios claiming one ID
- **WHEN** the agent runs `earnest lint` in each project
- **THEN** each report identifies the conflicting claims by file and line and lint exits 1
- **AND** no ambiguous claim supplies a match to either side or traces its parent requirement

#### Scenario: A malformed tag or a mismatched title or project breaks the link

`earnest-scn-107`

- **GIVEN** the coding agent has a selected change with an unchecked task and a scenario with a matching BDD test
- **WHEN** the agent runs lint in separate copies after giving the tag a leading zero, a revision suffix, a requirement ID or another project's name, or changing only the BDD title
- **THEN** each report locates the invalid tag or mismatched heading and identifies the missing match
- **AND** each error remains an error during authoring, the requirement stays untraced and lint exits 1

#### Scenario: Equal titles in different capabilities match by ID

`earnest-scn-108`

- **GIVEN** the repo maintainer has two unit-tested requirements in different capabilities with identical scenario titles and distinct scenario IDs
- **AND** each BDD scenario has its own matching ID and title alongside an unrelated tag
- **AND** excluded generated folders and a nested project contain copies of the BDD scenarios
- **WHEN** the CI pipeline runs `earnest lint` without a judge
- **THEN** lint traces both requirements without duplicate or unmatched findings and exits 0
- **AND** it runs no tests and leaves the project unchanged

### Requirement: An unclosed code fence is an error

`earnest-req-124`

A code fence is unclosed if the file ends, or another fence that it cannot hold opens, before it closes. `earnest lint`
and `earnest check` SHALL report the first one in each main spec and each delta of the selected change as an error at
the file and line that open it, wherever it stands. No edit in the change SHALL clear the error of a main spec.
`earnest check` SHALL then exit 1 before any test or judgement.

#### Scenario: An unclosed code fence above the requirements of a main spec is an error

`earnest-scn-330`

- **GIVEN** the repo maintainer has two main specs that each open a code fence above their requirements and never close it
- **AND** one of the two fences is inside a leading `---` block
- **WHEN** the coding agent runs lint and check with a recording offline judge
- **THEN** both commands report exactly one error for each main spec, at the line that opens its fence
- **AND** both exit 1 with no test run and no judgement

#### Scenario: An unclosed code fence that hides an edit of the selected change is an error

`earnest-scn-331`

- **GIVEN** the coding agent has a selected change whose code fence opens above a removal and never closes
- **WHEN** the coding agent runs both commands with the change selected and a recording offline judge
- **THEN** both commands report exactly one error, at the delta file and the line that opens the fence
- **AND** both exit 1 with no test run and no judgement

### Requirement: A code fence that Markdown and OpenSpec read differently is an error

`earnest-req-126`

OpenSpec sees no code fence that opens on a list marker's line, nor that a line indented less than a fence can end it.
In each main spec and selected delta, `earnest lint` and `earnest check` SHALL report as an error the first fence that is
unclosed or on a list marker, or without one the first `# Requirements` or deeper heading, rename, removal or key line
in a fence from the first loose indentation on. `earnest check` SHALL then exit 1 before any test or judgement.

#### Scenario: Two code fences on list markers cannot hide the requirement between them

`earnest-scn-336`

- **GIVEN** the repo maintainer has a main spec with a requirement between two list items that each open a code fence on
  the line of the list marker
- **WHEN** the coding agent runs lint and check with a recording offline judge
- **THEN** both commands report exactly one error, at the line of the first list marker
- **AND** both exit 1 with no test run and no judgement

#### Scenario: Code fences inside list items cannot hide the requirement between them

`earnest-scn-338`

- **GIVEN** the repo maintainer has a main spec with a requirement between two list items that each hold an indented code
  fence marker without its pair
- **WHEN** the coding agent runs lint and check with a recording offline judge
- **THEN** both commands report exactly one error, at the heading of the hidden requirement
- **AND** both exit 1 with no test run and no judgement

#### Scenario: A closing marker outside its list item cannot make a later code fence hide a removal

`earnest-scn-339`

- **GIVEN** the coding agent has a selected change with a code fence in a list item whose closing marker is not indented
- **AND** a later code fence without indentation holds a removal
- **WHEN** the coding agent runs both commands with the change selected and a recording offline judge
- **THEN** both commands report exactly one error, at the delta file and the line of the removal's section heading
- **AND** both exit 1 with no test run and no judgement

### Requirement: A command that cannot finish exits 2

`earnest-req-157`

`earnest lint` and `earnest check` SHALL exit 2 when stdout or stderr is closed, Ctrl-C, SIGTERM or SIGHUP interrupts
them, a reader goes away or the result cannot be written. An interrupt SHALL unwind the run and say `interrupted`.
A write that fails for another reason than a gone reader SHALL give its reason on a working stderr. A stream lost
after the result SHALL keep the exit code. Only a default signal handler SHALL be replaced, and only for the run.

**Reason**: otherwise a run that reported nothing could read as a pass, or leave its processes and copies behind.

#### Scenario: A termination signal ends a run with exit 2

`earnest-scn-412`

- **GIVEN** the coding agent has a project with the signal handlers of a fresh process
- **WHEN** `earnest lint` receives SIGTERM in one run and SIGHUP in another
- **THEN** each run exits 2, says that it was interrupted and writes no log
- **AND** the signal handlers are as they were before the run

#### Scenario: A result that cannot be written ends with exit 2

`earnest-scn-413`

- **GIVEN** the CI pipeline has a project whose lint would exit 1
- **WHEN** it runs `earnest lint` and the disk under its output is full
- **THEN** lint exits 2 and stderr names the reason
- **WHEN** it runs `earnest lint` and the reader of the log has gone away
- **THEN** lint exits 2 without a message

### Requirement: The commands explain themselves

`earnest-req-158`

`earnest --help` SHALL say what each command does, and `earnest lint --help` and `earnest check --help` what each
option does; all three SHALL exit 0. `earnest` without a command SHALL run none: it SHALL print its usage and what is missing on stderr, and exit 2.

**Reason**: the help is where the repo maintainer and the coding agent learn what a command runs and changes.

#### Scenario: Help says what each command and option does

`earnest-scn-414`

- **GIVEN** the repo maintainer has a terminal
- **WHEN** they ask `earnest`, `earnest lint` and `earnest check` for help
- **THEN** the help names each command and each option and says what it does
- **AND** each exits with code 0

#### Scenario: A bare earnest is refused with its usage

`earnest-scn-415`

- **GIVEN** the coding agent has a project with specs
- **WHEN** it runs `earnest` without a command
- **THEN** stderr gives the usage and says that a command is required
- **AND** it exits 2 and writes nothing on stdout
