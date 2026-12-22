# evidence-check Specification

## ADDED Requirements

### Requirement: Earnest's own observation of a run is never credited

`earnest-req-59`

Lines that Earnest's own observation of the run executes SHALL never count as production hits, also when the project under
test is Earnest itself. A test that calls the observer's code in the project SHALL be credited with the lines that it runs.
A case's hits SHALL come from its own run: the test, its fixtures, its steps and any pytest hooks that the project itself
defines. Earnest does not tell the lines of such a hook from those of the test.

#### Scenario: Tests that run nothing are gaps in Earnest's own package below the top folder

`earnest-scn-169`

- **GIVEN** the repo maintainer has Earnest's package in `packages/earnest` below a top folder that holds `openspec/`
  and an `earnest.toml` naming that folder
- **AND** a tagged unit test and a linked BDD case pass without running any production code
- **WHEN** the coding agent runs `earnest check` in the top folder
- **THEN** the report holds a gap at the requirement that names the unit test and the BDD case
- **AND** the check exits 1 before judgement, reuse or mutation

#### Scenario: A test that calls the observer's code is credited with it

`earnest-scn-170`

- **GIVEN** the repo maintainer has the same project, and both cases call one function of the observer
- **WHEN** the coding agent runs `earnest check` in the top folder
- **THEN** each case is credited with the lines it runs in that function and in no other function
- **AND** the check goes on to ask the judge

### Requirement: A project can name the folder its Python tests run in

`earnest-req-60`

`earnest check` SHALL run pytest and mutmut in the folder that `folder` under `[pytest]` in the project's `earnest.toml`
names, and else in the project root. Reported paths and test names SHALL stay relative to the project root. No setting
SHALL change an evidence rule. An unreadable file, an unknown key or a value that names no folder of the project SHALL
stop the check with exit 2 before any test runs.

#### Scenario: A package below the top folder is measured and mutated with its own pytest settings

`earnest-scn-171`

- **GIVEN** the repo maintainer has a package below the top folder whose pytest settings name its source and feature
  folders, with a tagged unit test, a linked BDD case and an `earnest.toml` naming the package folder
- **WHEN** the coding agent runs `earnest check` in the top folder with a satisfying offline judge
- **THEN** the requirement reaches evidenced and the check exits 0
- **AND** the assessment names the code and the BDD case by their paths from the top folder

#### Scenario: An invalid folder setting stops the check before any test runs

`earnest-scn-172`

- **GIVEN** the repo maintainer has an `earnest.toml` that does not parse, has an unknown key, or names a missing folder
  or one outside the project
- **WHEN** the coding agent runs `earnest check`
- **THEN** each check names `earnest.toml` and the fault, runs no test and exits 2
