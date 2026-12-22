# Spec Delta

## ADDED Requirements

### Requirement: Code that no measured test runs is reported

`earnest-req-51`

`earnest check` SHALL report by original file and line the production code that no measured pytest or Jest
case runs, including a file that no test loads, which it SHALL read without running it. Module and class
statements that ran during a load SHALL count as run. A file that cannot be measured SHALL be reported as
unmeasured, apart from zero coverage. These findings SHALL be notes that leave the exit code, levels, verdicts
and project files unchanged.

#### Scenario: Uncovered code in both languages is reported at its file and line

`earnest-scn-144`

- **GIVEN** the repo maintainer has a tested Python function and a tested TypeScript function, each beside a function that no test runs
- **WHEN** the CI pipeline runs `earnest check` twice without edits, with a satisfying offline judge
- **THEN** each report holds one `earnest/uncovered` note for each untested function at its original file and first uncovered line
- **AND** no such note names a line that a test runs
- **AND** both requirements reach evidenced and both checks exit 0

#### Scenario: A file that no test loads is reported without running it

`earnest-scn-145`

- **GIVEN** the coding agent has added a Python file in a folder without `__init__.py` and a TypeScript file, and no test loads either
- **AND** each file would write a marker file if it ran, and a third file holds only TypeScript types
- **WHEN** the coding agent runs `earnest check` with passing tests and a satisfying offline judge
- **THEN** `earnest/uncovered` notes cover the executable lines of the first two files and none names the third
- **AND** no marker file exists and the check exits 0

#### Scenario: A missing measurement is not reported as zero coverage

`earnest-scn-146`

- **GIVEN** the repo maintainer has a passing pytest project with a function that no test runs
- **AND** it holds a TypeScript file without any linked Jest test, and an unloaded Python file outside any package that does not parse
- **WHEN** the CI pipeline runs `earnest check` with a satisfying offline judge
- **THEN** the function gets an `earnest/uncovered` note
- **AND** each of the two files gets one `earnest/unmeasured` note with its reason and no `earnest/uncovered` note
- **AND** the check exits 0 without starting Node

### Requirement: Coverage lost since the main assessment is reported apart from other gaps

`earnest-req-52`

`earnest check` SHALL compare uncovered lines with the code measured in the last main assessment, also for a
selected change. A line in a saved region that its file still holds, in the same order as the other regions, SHALL
be a warning naming the requirements that ran it. Other uncovered lines SHALL stay notes. Lines that a remaining test
runs SHALL be neither. Without a reliable comparison, or for a saved file that now has no measurement, the check SHALL
say why it is unavailable. A loss SHALL leave the exit code and project files unchanged.

#### Scenario: Removing a scenario exposes only the lines that lost their final test

`earnest-scn-147`

- **GIVEN** the repo maintainer has a completed main assessment of a requirement with a unit test and two linked BDD cases
- **AND** all three run a shared Python line, only the second BDD case runs one branch, and no test runs an unused function
- **AND** a finished change removes the second scenario, and its BDD case is deleted
- **WHEN** the CI pipeline runs `earnest check` twice with the change selected and a satisfying offline judge
- **THEN** each report holds one `earnest/newly-uncovered` warning, at that branch, which names the requirement
- **AND** the unused function stays an `earnest/uncovered` note and the shared line has no finding
- **AND** both checks exit 0 and leave the source files and the main assessment unchanged

#### Scenario: A removed Jest scenario exposes its original TypeScript line

`earnest-scn-148`

- **GIVEN** the repo maintainer has a completed main assessment of a TypeScript requirement whose second linked scenario alone runs one branch
- **AND** a finished change removes that scenario, and its feature case and Jest binding are deleted
- **WHEN** the CI pipeline runs `earnest check` with the change selected and a satisfying offline judge
- **THEN** the only `earnest/newly-uncovered` warning is at the original line of that branch
- **AND** the declaration and the condition that the remaining cases run have no finding and the check exits 0

#### Scenario: A loss follows moved code and stays unknown for edited code

`earnest-scn-149`

- **GIVEN** the repo maintainer has a completed main assessment and a finished change that removes the only scenario of a branch
- **WHEN** the coding agent adds comment lines above the function and runs `earnest check` with the change selected
- **THEN** the `earnest/newly-uncovered` warning is at the new line of the branch
- **WHEN** the coding agent instead edits the function's saved text and repeats the check
- **THEN** the branch is an `earnest/uncovered` note that says its comparison is unavailable because the code changed
- **AND** neither check exits nonzero

#### Scenario: Gaps are reported when no comparison is possible

`earnest-scn-150`

- **GIVEN** the CI pipeline has a project with a function that no test runs
- **WHEN** it runs `earnest check` with no main assessment, with a version 3 one, with one whose saved regions are malformed, and with a failing required test
- **THEN** each report holds an `earnest/uncovered` note for the function and no `earnest/newly-uncovered` warning
- **AND** each log and summary marks the comparison unavailable with its own reason
- **AND** only the check with the failing test exits 1

#### Scenario: A loss stays new until the main specs are assessed without the scenario

`earnest-scn-151`

- **GIVEN** the repo maintainer has checked a change that removes the only scenario of a branch, and then archived it
- **WHEN** the coding agent runs `earnest check` on the main specs twice without edits
- **THEN** the first report holds the same `earnest/newly-uncovered` warning as the check of the change
- **AND** the second report holds an `earnest/uncovered` note at that line instead
- **AND** `earnest lint` reports neither and both checks exit 0

## MODIFIED Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4`

`earnest check` SHALL judge production lines measured per tagged test and linked BDD case. It SHALL
report an error for misses at each original file and line even if others detect them. Jest detection needs a passing original
and an executed mutation that fails an owner assertion. An incomplete campaign, compilation failure, type-check
rejection, timeout or runner error SHALL take precedence. Explain the failure, exit 2 and preserve the
prior assessment.

#### Scenario: Against the stub model the evidence check reports a surviving mutant in code its tagged test executes

`earnest-scn-6`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a test too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at each covered source line where a break went unnoticed
- **AND** its only other findings are the warning for the test that the judge finds not satisfied and the note for the
  function that no test runs
- **AND** the check exits with code 1

#### Scenario: The code that a requirement's tests run is judged and broken

`earnest-scn-44`

- **GIVEN** the repo maintainer's seeded checkout has a weak tagged notice test, unrelated code and an offline judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the saved implementation for the notice includes the two exercised bodies and excludes unrelated bodies
- **AND** the report includes the implementation and test verdicts for the notice
- **AND** its surviving mutations are attributed to the notice at the two exercised lines only
- **AND** the only finding on the unused function is a separate `earnest/uncovered` note at its file and line
- **AND** the check exits 1

#### Scenario: An inconclusive mutation run cannot establish test detection

`earnest-scn-45`

- **GIVEN** the repo maintainer has an assessment and a passing test run with measured production code
- **WHEN** the coding agent runs `earnest check` and the mutation tool reports a timeout on a covered line
- **THEN** the command explains the incomplete mutation result and exits 2
- **AND** the previous assessment is unchanged

#### Scenario: One requirement cannot borrow another test's mutation detection

`earnest-scn-48`

- **GIVEN** the repo maintainer has two requirements for the exact result 1 on the same source line
- **AND** the first test checks for a positive number and the second checks for 1
- **WHEN** the coding agent runs `earnest check` with an offline judge that satisfies both and a mutation to 2
- **THEN** only the first requirement gets a surviving mutation error at that line
- **AND** only the second is evidenced and the check exits 1

#### Scenario: A linked BDD case detects a mutation on its own branch

`earnest-scn-97`

- **GIVEN** the repo maintainer has a tagged unit test and a linked BDD case that execute a shared line
- **AND** only the BDD case executes a second branch and checks its exact result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge and a mutation that changes that result
- **THEN** the judged implementation includes the shared line and the branch reached only by the BDD case
- **AND** the BDD case passes on the original code and fails on the mutant
- **AND** the requirement reaches evidenced and the check exits 0

#### Scenario: An unrelated BDD case cannot supply mutation detection

`earnest-scn-98`

- **GIVEN** the repo maintainer has two requirements whose linked tests execute the same line
- **AND** only the second requirement's BDD case checks the exact result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge and a mutation only that case detects
- **THEN** the report identifies the surviving mutation at its file and line for the first requirement only
- **AND** only the second requirement reaches evidenced and the check exits 1

#### Scenario: Only the owning Jest cases can detect a TypeScript mutation

`earnest-scn-132`

- **GIVEN** the repo maintainer tests the total and shipping and another requirement tests exactly 50
- **WHEN** the CI pipeline runs `earnest check` with `+` changed to `-` at line 9 and `>=` to `>` at line 14 of `src/cart.ts` in separate mutation runs
- **THEN** the total test detects the first mutation and only the other requirement detects the threshold change
- **AND** check exits 1 with a single surviving mutant for shipping at `src/cart.ts` line 14
- **AND** only shipping stays judged and the other two requirements reach evidenced
- **AND** adding 50 to the shipping test makes the repeat exit 0 with all three evidenced

#### Scenario: An incomplete TypeScript campaign cannot establish detection

`earnest-scn-133`

- **GIVEN** the repo maintainer has a passing Jest baseline and a previous assessment
- **WHEN** the CI pipeline runs `earnest check` and one mutation is detected while a second fails to compile, times out or has a runner error
- **THEN** each attempt explains the incomplete campaign, exits 2 and preserves the assessment
- **AND** a missing, ignored, unrecognized or unreadable expected result has the same outcome
