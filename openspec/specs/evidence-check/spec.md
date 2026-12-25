# evidence-check Specification

## Purpose

Show the repo maintainer and the coding agent which requirements have tests that notice when the code is broken.

## Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4`

`earnest check` SHALL judge production lines measured per tagged test and linked BDD case. It SHALL report an
error at its original file and line for each mutant there that every requirement's linked tests miss. Jest
detection needs a passing original and a mutation that fails a linked assertion. An incomplete
campaign, compilation failure, type-check rejection, timeout or runner error SHALL take precedence. Explain the failure,
exit 2 and preserve the prior assessment.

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

#### Scenario: A requirement whose own tests detect nothing fails

`earnest-scn-48`

- **GIVEN** the repo maintainer has two requirements for the exact result 1 on the same source line
- **AND** the first test checks for a positive number and the second checks for 1
- **WHEN** the coding agent runs `earnest check` with an offline judge that satisfies both and a mutation to 2
- **THEN** only the first requirement gets an error at that line, which says that its own linked tests detect nothing
- **AND** only the second is evidenced and the check exits 1

#### Scenario: A linked BDD case detects a mutation on its own branch

`earnest-scn-97`

- **GIVEN** the repo maintainer has a tagged unit test and a linked BDD case that execute a shared line
- **AND** only the BDD case executes a second branch and checks its exact result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge and a mutation that changes that result
- **THEN** the judged implementation includes the shared line and the branch reached only by the BDD case
- **AND** the BDD case passes on the original code and fails on the mutant
- **AND** the requirement reaches evidenced and the check exits 0

#### Scenario: Another requirement's BDD case detects a mutation in shared code

`earnest-scn-98`

- **GIVEN** the repo maintainer has two requirements whose linked tests execute the same line with two mutants
- **AND** the first requirement's tests detect one of them, and only the second requirement's BDD case detects both
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** both mutants count as detected for both requirements
- **AND** both requirements reach evidenced and the check exits 0

#### Scenario: A requirement needs a detection by its own Jest cases

`earnest-scn-132`

- **GIVEN** the repo maintainer tests the total and shipping and another requirement tests exactly 50
- **WHEN** the CI pipeline runs `earnest check` with `+` changed to `-` at line 9 and `>=` to `>` at line 14 of `src/cart.ts` in separate mutation runs
- **THEN** the total test detects the first mutation and only the other requirement detects the threshold change
- **AND** check exits 1 with a single error at `src/cart.ts` line 14, which says that shipping's own tests detect nothing
- **AND** only shipping stays judged and the other two requirements reach evidenced
- **AND** adding 50 to the shipping test makes the repeat exit 0 with all three evidenced

#### Scenario: An incomplete TypeScript campaign cannot establish detection

`earnest-scn-133`

- **GIVEN** the repo maintainer has a passing Jest baseline and a previous assessment
- **WHEN** the CI pipeline runs `earnest check` and one mutation is detected while a second fails to compile, times out or has a runner error
- **THEN** each attempt explains the incomplete campaign, exits 2 and preserves the assessment
- **AND** a missing, ignored, unrecognized or unreadable expected result has the same outcome

### Requirement: Evidence holds until the code or its tests change

`earnest-req-5`

Lint SHALL credit compatible evidence only for matching code, tests, bindings and tool versions from files. Check
SHALL require current mandatory passes and complete campaigns across measured languages. Linked tests must
miss no mutant in the measured code, and the requirement's own must detect one. Unlinked or inconclusive
results cannot count. Mandatory stops preclude judged or evidenced credit. Reports SHALL show one level
per requirement and cumulative percentages.

#### Scenario: An edit under an evidenced requirement drops it below evidenced until the evidence check reruns

`earnest-scn-7`

- **GIVEN** the coding agent has run `earnest check`, and a requirement reached the level evidenced
- **WHEN** the coding agent edits that requirement's test and runs `earnest lint`
- **THEN** the requirement's level is traced
- **AND** the summary gives the evidenced percentage as 0

#### Scenario: Results that lack proof of test detection cannot raise the evidence level

`earnest-scn-47`

- **GIVEN** the repo maintainer has a saved pass under the previous mutation rule and unchanged source and tests
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the requirement remains traced and the assessment stays unchanged

#### Scenario: Each requirement lands at exactly one trace level, with three percentages

`earnest-scn-99`

- **GIVEN** the repo maintainer's "seeded-change" repository has a test too weak for its code
- **AND** the stub judge uses the repository's canned evidence verdicts
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log gives the rate limit only evidenced, the notice only judged and the audit log only traced
- **AND** the summary reports 100 percent traced, 66 percent judged and 33 percent evidenced across the three requirements

#### Scenario: A mixed requirement needs every relevant campaign

`earnest-scn-134`

- **GIVEN** the repo maintainer links passing Python and TypeScript tests to one requirement
- **WHEN** the CI pipeline runs `earnest check` with a surviving mutation in one language and a detection in the other
- **THEN** either survivor produces exit 1 at the original location and prevents detection credit
- **AND** an omitted TypeScript campaign after a Python detection produces exit 2 and preserves the assessment
- **AND** the requirement reaches evidenced with exit 0 when both complete and detect the changes

#### Scenario: A changed Jest binding invalidates its saved detection evidence

`earnest-scn-135`

- **GIVEN** the coding agent has completed a TypeScript check with detection evidence for two requirements
- **WHEN** the coding agent edits only the first feature binding and runs `earnest lint`
- **THEN** both requirements lose their detection credit, since each can rest on the other's cases
- **AND** lint runs neither tests nor a judge and leaves the assessment unchanged

#### Scenario: File-only lint recognizes an incompatible Jest toolchain

`earnest-scn-136`

- **GIVEN** the repo maintainer has independent Python and TypeScript requirements with detection credit
- **WHEN** the repo maintainer changes the installed Jest or transformer version and runs `earnest lint`
- **THEN** only the TypeScript requirement loses detection credit
- **AND** lint calls neither runner nor Node and leaves the assessment unchanged

### Requirement: Every required case passes with current evidence

`earnest-req-33`

`earnest check` SHALL bind all required links and cases independently of outcomes. Every required unit,
integration and BDD case SHALL pass with its own original production hits for this run, project, scope
and input version. Use pytest for Python and Jest for TypeScript. Absent or invalid mandatory evidence
SHALL stop judgement, reuse and mutation with a nonzero exit. Optional skips alone SHALL allow progress.
Changed inputs SHALL block assessment replacement.

#### Scenario: Missing mandatory evidence blocks both fresh and cached judgement

`earnest-scn-54`

- **GIVEN** the coding agent has a disposable project with two required tests and a recording offline judge
- **WHEN** the agent runs `earnest check` without a result for one test, both before and after a successful check
- **THEN** both runs execute pytest afresh, report missing evidence and exit nonzero
- **AND** neither asks the judge, returns a saved verdict, runs mutations or writes an assessment
- **AND** neither report credits any requirement as judged or evidenced
- **AND** an unchanged repeat with both tests passing measures them again and reuses the saved verdicts with zero new questions

#### Scenario: A passing unit test cannot excuse a missing integration pass

`earnest-scn-55`

- **GIVEN** the repo maintainer requires both unit and integration tests and an unrelated optional test is skipped
- **WHEN** the coding agent runs `earnest check` with the unit test passing and the integration test skipped, deselected or failed
- **THEN** each run identifies the unmet integration case and exits nonzero before judgement, reuse or mutation
- **AND** when both required tests pass, the optional skip allows the check to proceed

#### Scenario: A passing result requires matching measurements

`earnest-scn-56`

- **GIVEN** the CI pipeline has a passing result for a required test
- **WHEN** the result or its measurements are missing or belong to an earlier run, another project, scope, input version or test
- **THEN** `earnest check` rejects the evidence and exits nonzero without judgement, reuse or mutation

#### Scenario: An edit during measurement invalidates the run

`earnest-scn-57`

- **GIVEN** the repo maintainer has a saved assessment and starts `earnest check`
- **WHEN** the requirement, linked test or production code changes while pytest runs
- **THEN** the check reports changed inputs and exits nonzero before judgement, reuse or mutation
- **AND** the prior assessment remains unchanged

#### Scenario: Two pytest cases share a line and take separate branches

`earnest-scn-58`

- **GIVEN** the repo maintainer has two requirements each linked to a different passing pytest case
- **WHEN** the coding agent runs `earnest check` and both cases execute a shared Python line before taking different branches
- **THEN** each requirement's measured code includes the shared line and only its own branch

#### Scenario: An absent required link blocks the entire check

`earnest-scn-63`

- **GIVEN** the repo maintainer has one tested requirement and another without a required unit test link
- **WHEN** the coding agent runs `earnest check` with an offline judge
- **THEN** the report locates the missing link at the second requirement and the command exits 1
- **AND** neither requirement receives a verdict or a mutation run and the assessment is unchanged

#### Scenario: A late edit prevents assessment replacement

`earnest-scn-64`

- **GIVEN** the coding agent has a prior assessment and new measured passes for every required case
- **WHEN** an input changes during offline judgement in `earnest check`
- **THEN** the check identifies changed inputs, exits nonzero and leaves the prior assessment unchanged

#### Scenario: Fresh BDD evidence precedes both judgement and verdict reuse

`earnest-scn-100`

- **GIVEN** the coding agent has a requirement with passing tagged tests, a linked BDD case and a recording offline judge
- **WHEN** the agent runs `earnest check` with all cases passing and repeats it unchanged
- **THEN** both runs measure every required case and the repeat reuses the first run's verdicts with zero new questions
- **WHEN** the agent runs the check with the BDD case missing, skipped, deselected or failed, with and without saved verdicts
- **THEN** each affected run identifies the unmet scenario and exits nonzero before judgement, reuse or mutation
- **AND** no affected run writes an assessment or credits a requirement as judged or evidenced

#### Scenario: BDD coverage cannot replace required tests or excuse an empty measurement

`earnest-scn-101`

- **GIVEN** the repo maintainer requires unit and integration tests and has a linked BDD case
- **WHEN** the coding agent runs `earnest check` with the BDD case passing and either required test absent
- **THEN** the report identifies the missing test kind at the requirement
- **WHEN** both tagged tests exercise production code but the passing BDD case runs none
- **THEN** the report identifies that case in a gap at the requirement's file and line
- **AND** each run exits 1 before judgement, reuse or mutation

#### Scenario: Each scenario outline example requires its own passing measurement

`earnest-scn-102`

- **GIVEN** the repo maintainer has one linked scenario outline with two examples that exercise different branches
- **WHEN** the coding agent runs `earnest check` with both examples passing
- **THEN** the runner's per-example results show each example's own branch and exclude the other example's branch
- **AND** the parent requirement's measured code includes both branches
- **WHEN** one example passes and the other is missing, skipped, deselected, failed or has no production hits
- **THEN** the check identifies the unmet example and exits nonzero before judgement, reuse or mutation

#### Scenario: Examples rows that differ only in backslashes each own their run

`earnest-scn-486`

- **GIVEN** the repo maintainer has a linked scenario outline whose two examples differ only in their backslashes
- **WHEN** the coding agent runs `earnest check` with both examples passing
- **THEN** each example is matched to its own run of pytest-bdd and the check exits 0

#### Scenario: Two Jest cases share one original TypeScript line and each owns only its branch

`earnest-scn-137`

- **GIVEN** the repo maintainer links two Jest cases and matching feature scenarios on opposite branches with a test helper and an offline judge
- **WHEN** the CI pipeline runs `earnest check` twice without edits or overrides
- **THEN** both checks exit 0 and measure `src/sign.ts` lines 4 and 5 for both tests with 6 for one and 8 for the other
- **AND** both judged regions include the shared declaration and only their own original branch with no helper code or generated locations
- **AND** the first check asks four judge questions and the second asks none with four observations in each report
- **AND** reversing execution order preserves each case’s original lines

#### Scenario: A wrong TypeScript result stops the entire check

`earnest-scn-138`

- **GIVEN** the coding agent has passing pytest tests and a TypeScript branch checked by a required Jest assertion
- **WHEN** the coding agent breaks that branch and runs `earnest check` with and without a prior assessment
- **THEN** each check identifies the failed case at its link, exits 1 and leaves the assessment unchanged
- **AND** neither attempt judges, reuses verdicts, runs mutations or awards judged or evidenced credit

#### Scenario: A skipped or missing Jest obligation stays mandatory

`earnest-scn-139`

- **GIVEN** the repo maintainer links two Jest cases and leaves an unrelated optional case skipped
- **WHEN** the CI pipeline runs `earnest check` with a required execution skipped, deselected or omitted
- **THEN** each attempt identifies the unmet case, exits 1 before judgement, reuse or mutation and preserves the assessment
- **AND** restoring both required executions allows the optional skip

#### Scenario: Every Jest feature example needs a matching execution

`earnest-scn-140`

- **GIVEN** the repo maintainer binds a feature with two examples to TypeScript steps
- **WHEN** the CI pipeline runs `earnest check` on both examples and then leaves a rendered step out of a passing wrapper
- **THEN** the first run measures each example against its own production lines
- **AND** the repeat identifies the unmet example, exits 1 before judgement, reuse or mutation and preserves the assessment

#### Scenario: An aggregate cannot replace an individual Jest measurement

`earnest-scn-141`

- **GIVEN** the coding agent has a passing Jest case with no production hits and a sibling that reaches production
- **WHEN** the coding agent runs `earnest check` and repeats with only suite totals or a result from another run
- **THEN** the empty case gets a gap at its requirement with exit 1 and the other attempts report unavailable measurements with exit 2
- **AND** each check stops before judgement, reuse and mutation and leaves the assessment unchanged

#### Scenario: Unavailable Jest tooling is a visible failure

`earnest-scn-142`

- **GIVEN** the CI pipeline checks a TypeScript project with a saved assessment
- **WHEN** the pipeline runs `earnest check` without Node or the required Jest tools
- **THEN** check identifies the missing tool, exits 2 before judgement, reuse or mutation and preserves the assessment
- **AND** `earnest lint` still checks links without running tools

#### Scenario: Unresolvable Jest locations cannot supply credit

`earnest-scn-143`

- **GIVEN** the repo maintainer needs current Jest evidence for a tagged case
- **WHEN** the CI pipeline runs `earnest check` with conflicting registrations or a transform that cannot identify original source
- **THEN** the command explains the ambiguous case or source, exits 2 and preserves the assessment
- **AND** neither attempt judges, reuses verdicts or runs mutations

### Requirement: A tag covers the tests down to the next tags

`earnest-req-143`

`earnest check` SHALL bind a tag in a Python or TypeScript file to the tests that start from its line to the next tag
group or file end: top-level `def test…` functions, direct methods of top-level `class Test…`, and `test`, `it`,
`xtest`, `xit` and `fit` calls, also `.only`, `.skip` and `.todo` of `test` and `it`. Tags with none between SHALL share
a group unless a line from the first's to the one above the second holds code. All but comments and white space SHALL be
code.

#### Scenario: Only a comment separates two tags

`earnest-scn-380`

- **GIVEN** the repo maintainer has one test below the tags of two requirements, which only a comment and a blank line
  separate, and below it a test with the tag of a third requirement
- **WHEN** the coding agent runs `earnest check` with the first test failing, and again with only the second one failing
- **THEN** the first run reports the failed test at the tags of the first two requirements only
- **AND** the second run reports the failed test at the tag of the third requirement only

### Requirement: No collected test below a tag is left out

`earnest-req-183`

`earnest check` SHALL exit nonzero before the judge if pytest collects a test below a tag that no tag
[binds](#requirement-a-tag-covers-the-tests-down-to-the-next-tags). An error at the tag SHALL name the test and its
line. An inherited test counts where its class or its code is. If its file does not show where a test starts, the error
SHALL be at the file's first tag. Each collected parameter of a bound test SHALL be required.

**Reason**: pytest collects more forms than Earnest binds, such as a test below `if` or in a nested class, a method of a
`unittest.TestCase` of any name, an assigned function, or what `python_functions` names. Such a test could be skipped
while its requirement counts as judged. The rule asks pytest what it collected, so it holds for a form that nobody
listed. A BDD case that ran and matched a linked scenario by its ID is required by that ID instead.

**Limit**: `earnest lint` runs no pytest, so it cannot tell which other forms are tests, and says nothing of them. A test
that pytest does not collect at all, such as one that an `if` leaves out, is not reported. A method that a class in
another file inherits is placed by its code. So the tag above the base class does not see a method there that a decorator
without `functools.wraps` replaces, or that the base class takes from an import. Nor does a tag see an item without a
line, such as a linter's for a whole file.

#### Scenario: A skipped TestCase below a tag stops the check

`earnest-scn-480`

- **GIVEN** the repo maintainer has a passing test below a tag, and below it a skipped method of a `unittest.TestCase`
  class whose name does not start with `Test`
- **WHEN** the coding agent runs `earnest check` with an offline judge, and again with the class above the tag
- **THEN** the first run names the method and its line in an error at the tag, asks no judge and exits 1
- **AND** the second run judges the requirement and exits 0

### Requirement: A project's own fit is no Jest case

`earnest-req-146`

Below a tag, `earnest check` SHALL require a Jest case for each direct `fit` call, except inside the call of another case
or of `earnestScenario`. It SHALL require none for `fit` in a file that imports a value of that name from anything but
`@jest/globals`, or declares one without `declare`, with `function`, `class` or first in a `const`, `let` or `var`.

**Reason**: `fit` is Jest's name for a focused test and also a common name for a function, such as one that fits a model.
A parameter named `fit`, or one declared later in `const a = 1, fit = 2`, is not recognised: the call then counts as
Jest's.

#### Scenario: An imported fit adds no required case

`earnest-scn-383`

- **GIVEN** the coding agent has a passing Jest case below a tag, in a file that also calls an imported function `fit`
- **WHEN** the coding agent runs `earnest check` with an offline judge, and again without the import
- **THEN** the first run requires no case for the `fit` call and exits 0
- **AND** the second run names the `fit` call as a required case without a result and exits 1

### Requirement: A completed check preserves compatible assessment history

`earnest-req-34`

`earnest lint` SHALL read compatible history without writing it. The next successful `earnest check`
SHALL migrate version 3 atomically, retaining compatible entries and extensions. A missing cache key
SHALL count as a miss. Both commands SHALL reject unsupported newer formats. An aborted check SHALL
leave the prior assessment intact. A completed check with findings SHALL still report its results.

#### Scenario: Migration keeps compatible entries and refreshes a missing key

`earnest-scn-59`

- **GIVEN** the repo maintainer has a version 3 assessment with an extension, one compatible verdict pair and another pair missing its cache key
- **WHEN** the coding agent runs `earnest lint` followed by a successful `earnest check` on unchanged inputs
- **THEN** lint leaves the file unchanged and the check asks questions only for the pair with the missing key
- **AND** the migrated assessment retains the compatible verdicts, measured regions, evidence and extension

#### Scenario: Interrupted migration leaves the original assessment intact

`earnest-scn-60`

- **GIVEN** the coding agent has a version 3 assessment with compatible entries
- **WHEN** `earnest check` cannot finish writing the migrated assessment
- **THEN** the command exits 2 and the original assessment remains byte for byte unchanged

#### Scenario: A newer assessment requires a compatible reader

`earnest-scn-61`

- **GIVEN** the CI pipeline has an assessment newer than the installed Earnest supports
- **WHEN** it runs `earnest lint` and `earnest check` with an offline judge configured
- **THEN** both commands explain the unsupported version, exit 2 and leave the assessment unchanged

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

### Requirement: Only a project's own source files hold production code

`earnest-req-207`

`earnest check` SHALL count no line as production code in a file that is not `.py`, TypeScript, `.feature` or a pytest or
coverage settings file. It SHALL count none in `conftest.py`, a `.env*` file, a file whose tests pytest or Jest runs, a
file whose BDD steps pytest runs, a `test` or `tests` folder, or a folder that
[`earnest-req-8`](../trace-check/spec.md#requirement-the-check-reads-the-project-folder) leaves out.

#### Scenario: A test that runs only code outside production files proves nothing

`earnest-scn-560`

- **GIVEN** the repo maintainer has a tested function in a `.py` file
- **AND** a second requirement whose passing tests run only a script without a suffix, a helper in `tests`, `conftest.py` and a file in a hidden folder
- **WHEN** the coding agent runs `earnest check` with an offline judge
- **THEN** one error names both tests of the second requirement as running no production code, and none names the first
- **AND** no `earnest/uncovered` note names any of those four files
- **AND** the check exits 1

### Requirement: Coverage lost since the main assessment is reported apart from other gaps

`earnest-req-52`

`earnest check` SHALL compare uncovered lines with the last main assessment, also for a selected change. A line
of a saved region that its file still holds, in the same order as other regions, SHALL be a warning naming the
requirements that ran it. Other uncovered lines SHALL stay notes. Lines that a test runs SHALL be neither. The check
SHALL say why a comparison is unreliable or a saved file now has no measurement. A loss SHALL leave the exit code
and project files unchanged.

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

### Requirement: Earnest's own observation of a run is never credited

`earnest-req-59`

Lines that Earnest's own observation of the run executes SHALL never count as production hits, also when the project under
test is Earnest itself. A test that calls the observer's code in the project SHALL be credited with the lines that it runs.
A case's hits SHALL come from its own run: the test, its fixtures and its steps.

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

### Requirement: A pragma cannot hide a mutant

`earnest-req-67`

`earnest check` SHALL report an `earnest/evidence-failed` error, naming the requirement, at each measured line where a
`# pragma: no mutate` comment, in any form, hides a mutant, or a `# pragma: no cover` comment excludes one. Code
that the tests run SHALL be measured despite coverage's exclusions. That requirement SHALL NOT reach evidenced. A pragma
that hides no mutant in measured code SHALL raise no finding. A supervised attempt SHALL fail and give the error as a
reason.

**Decision**: the project coordinator chose an error here, since the pragma would otherwise remove a surviving mutant without a trace.

#### Scenario: A pragma that hides a mutant in measured code fails the check

`earnest-scn-190`

- **GIVEN** the coding agent has a project whose exact test runs a comparison under `# pragma: no mutate`
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at that line that names the requirement and the pragma
- **AND** the requirement stays judged and the check exits 1

#### Scenario: A no cover pragma on code that the tests run fails the check

`earnest-scn-194`

- **GIVEN** the coding agent has a project whose exact test runs a line under `# pragma: no cover`
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at that line that names the requirement and the pragma
- **AND** the requirement stays judged and the check exits 1

### Requirement: A decorated function keeps its requirement unproven

`earnest-req-68`

Where the measured lines of a decorated function hold code that mutmut skips only for its decorators, `earnest check`
SHALL report an `earnest/unmutated` warning with the function, file and line. The requirement SHALL stay below
evidenced. The warning SHALL NOT change the exit code.

**Decision**: the project coordinator chose a warning here, since a decorator is ordinary code. Code with nothing else
to mutate still fails.

#### Scenario: A decorated function is reported and keeps the requirement judged

`earnest-scn-191`

- **GIVEN** the coding agent has a project whose test runs a plain function and a decorated one
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds a warning that names the decorated function, its file and line
- **AND** the requirement stays judged and the check exits 0

### Requirement: Code with nothing to mutate fails the check

`earnest-req-69`

Where no mutant lies in the measured code of a traced requirement, in Python and TypeScript together, `earnest check`
SHALL report an `earnest/evidence-failed` error that says mutation testing can check nothing there, and names the
decorated functions that are why, unless a confirmed `Unmutable` mark clears it. A confirmed equivalent mutant still
counts as a mutant. A check with a failing test SHALL NOT report this error. A supervised attempt SHALL fail and give
it as a reason.

**Decision**: the project coordinator chose an error here, since a test without an assertion would otherwise pass, with a person's `**Unmutable**:` mark that the judge confirms as the way out.

#### Scenario: A test without an assertion over code with nothing to mutate fails the check

`earnest-scn-192`

- **GIVEN** the coding agent has a project whose test calls a function that only returns its argument
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error that says mutation testing can check nothing in the measured code
- **AND** the requirement stays judged and the check exits 1

### Requirement: A confirmed Unmutable mark clears the error of code with nothing to mutate

`earnest-req-123`

For that error `earnest check` SHALL print an `**Unmutable**:` line with the fingerprint of the measured code, the one
that an override of `implemented` names. For such a line in the requirement's text it SHALL ask the judge whether the
tagged tests would fail if the code behaved wrongly. Only a confirmation that cites a tagged test SHALL clear the error,
with a note. The requirement SHALL stay below evidenced. Otherwise the error SHALL say why the mark does not count.

**Decision**: the project coordinator chose this way out. The mark clears no other error: a `no mutate` or `no cover` pragma, a surviving mutant or a failing test still fails. The judge does not see the reason, so no wording of it can win a confirmation, and rewording it asks nothing again.

#### Scenario: A confirmed mark clears the error until the measured code changes

`earnest-scn-195`

- **GIVEN** the repo maintainer has copied the printed line, with a reason, for a function that only returns its argument
- **WHEN** the coding agent runs `earnest check` with a judge that confirms the mark
- **THEN** a note at the mark says that it cleared the error, the requirement stays judged and the check exits 0
- **WHEN** the coding agent changes the measured code and runs `earnest check`
- **THEN** the error prints a new line, a warning at the mark says that it counts for nothing and the check exits 1

#### Scenario: A mark that the judge does not confirm leaves the error

`earnest-scn-196`

- **GIVEN** the repo maintainer has copied the printed line, with a reason, for a function that only returns its argument
- **WHEN** the coding agent runs `earnest check` with a judge that rejects the mark
- **THEN** the error says why the mark does not count, the requirement stays judged and the check exits 1

### Requirement: PYTHONPATH reaches the copy of the project

`earnest-req-70`

`earnest check` SHALL run pytest and mutmut with the caller's `PYTHONPATH`, resolving relative entries against the
project root. An entry naming a copied part of the project SHALL point into the copy, and for mutation into the tree
that mutmut changes. Other entries stay. The mutation run SHALL see every other `PYTHON*` variable and SHALL add
neither the current folder nor the user site to the import path.

#### Scenario: A project that imports only through PYTHONPATH is mutated

`earnest-scn-193`

- **GIVEN** the coding agent has a project whose package only `PYTHONPATH` puts on the import path
- **WHEN** the coding agent runs `earnest check` with an exact test and then with a test that asserts nothing
- **THEN** the exact test detects the mutations and the requirement is evidenced with exit 0
- **AND** the other test lets them survive at their line and the check exits 1

### Requirement: A project's pytest hooks outside session start and collection are refused

`earnest-req-71`

`earnest check` SHALL stop with exit 2 before the judge when the project itself defines a pytest hook that runs outside
session start and collection. The message SHALL name each hook and its file and say what to do instead. Hooks of
installed packages, and the project's fixtures, steps and collection hooks, SHALL keep working. No setting SHALL change
this rule.

**Chosen behaviour**: the check refuses such hooks instead of only documenting them as a limit.

**Limit**: a hook of session start or collection is allowed, and [detects no mutation](#requirement-a-detected-mutation-needs-a-failed-test) by ending the run.

#### Scenario: Production code that only a project's call hook runs earns no credit

`earnest-scn-200`

- **GIVEN** the repo maintainer has a tagged unit test and a linked BDD case that run nothing, and a `conftest.py` whose
  `pytest_runtest_call` hook runs and checks the production code
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message names the hook and its file, no assessment is saved and the check exits 2

#### Scenario: A project's teardown hook that fails under a mutation detects nothing

`earnest-scn-201`

- **GIVEN** the repo maintainer has two linked cases that run the production code without checking it, and a
  `conftest.py` whose `pytest_runtest_teardown` hook checks the result that they left
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message names the hook and its file, no assessment is saved and the check exits 2

#### Scenario: Fixtures and collection hooks of a project keep working

`earnest-scn-202`

- **GIVEN** the repo maintainer has two linked cases whose result a fixture checks, and a `conftest.py` whose
  `pytest_collection_modifyitems` hook orders the tests
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the requirement reaches evidenced and the check exits 0

### Requirement: A detected mutation needs a failed test

`earnest-req-72`

`earnest check` SHALL count a mutation as detected only if a linked test reports a failed setup, call or teardown in a
run whose tests pass on unchanged Python code, in the same order, right before their first and after their last
mutation, with nothing between. For a requirement's tests, a failed pass SHALL exit 2 naming the test, and exit 1
without a failed test SHALL exit 2 naming the mutant and line. A test found by search SHALL count nothing when its pass
fails. No setting SHALL change it.

**Chosen behaviour**: both are incomplete runs, not survivors, because nothing shows what the tests say about a mutation.

**Reason**: a run that counts starts only one test, or the tests of one requirement that reach a change, the fastest first. A test that needs another one, or that a failed run disturbs, then fails for every mutation, whatever it checks.

**Chosen behaviour**: a search first runs all linked tests that reach a change at once, without passes on the unchanged code, so it counts nothing. The test that failed then runs alone. The tests of one requirement after the other run instead when it does not pass alone on the unchanged code before or after its mutations, when it detects nothing alone, or when the search ends without a failed test. So such a test stops the check only if the tests of a requirement do not pass either.

**Chosen behaviour**: after a single mutation the last pass runs twice, because a test that fails every second time would pass once. Each worker counts its own mutations.

**Limit**: a search has no pass after it, so state that it leaves behind can make a later pass fail, and the check exits 2 although the same tests pass without it.

**Limit**: a failure can still count as a detection when it comes from time or chance, or from something that workers share outside their copies. So can that of a test that fails for as many runs in a row as its set has mutations in a worker and then recovers, or that trips over what a real detection left, if this is gone before the last pass.

#### Scenario: A hook that ends the mutation run detects nothing

`earnest-scn-203`

- **GIVEN** the repo maintainer has two linked cases that run the production code without checking it, and a
  `conftest.py` whose `pytest_configure` hook calls `pytest.exit(returncode=1)` when the code returns a wrong result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message says that no test reported a failure and names the mutant and its line
- **AND** no assessment is saved and the check exits 2

#### Scenario: A mutation that only breaks collection detects nothing

`earnest-scn-204`

- **GIVEN** the repo maintainer has two linked cases that run the production code without checking it, and a
  `conftest.py` that fails to load when the code returns a wrong result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message calls the mutation run incomplete, no assessment is saved and the check exits 2

#### Scenario: A failed teardown of a linked test detects the mutation

`earnest-scn-205`

- **GIVEN** the repo maintainer has two linked cases that run the production code without checking it, and a fixture
  that checks the code after each test
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the requirement reaches evidenced and the check exits 0

#### Scenario: A test that needs another test first detects nothing

`earnest-scn-197`

- **GIVEN** the repo maintainer has a slow BDD case and a fast unit test that run the production code without checking it
- **AND** the unit test passes only after the BDD case, which is their order in the original run
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message names the unit test and says that it does not pass on the unchanged code in a mutation run's order
- **AND** no assessment is saved and the check exits 2

### Requirement: A mutation run tries only measured mutants that can still change a result

`earnest-req-103`

`earnest check` SHALL try only the Python mutants on measured lines. It SHALL skip one only when every requirement that
measures it already has 20 survivors without an `**Equivalent**` mark, and no requirement marks it. A requirement with a
skipped mutant SHALL fail, whatever the judge says about its survivors. The error SHALL count the measured mutants not
tried and name `--all-mutants`. A missing result without this rule, or an inconclusive one, SHALL still exit 2.

**Decision**: 20 survivors already fail the requirement, and each one reruns all linked tests that reach it.

#### Scenario: Enough survivors end a requirement's mutation run

`earnest-scn-280`

- **GIVEN** the repo maintainer has a requirement whose two linked cases check so little that 31 mutants survive
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the summary and the SARIF log say how many measured mutants were not tried and name `--all-mutants`
- **AND** the requirement stays judged with a failed result and the check exits 1

#### Scenario: A marked survivor is judged before the run ends early

`earnest-scn-281`

- **GIVEN** the repo maintainer has marked a survivor on the last line of the same code, and the offline judge confirms it
- **WHEN** the coding agent runs `earnest check`
- **THEN** the report holds the `earnest/equivalent` note for the mark and no `earnest/equivalent-drift` warning
- **AND** it says how many measured mutants were not tried, the requirement stays judged and the check exits 1

#### Scenario: An inconclusive mutant outweighs an early end

`earnest-scn-282`

- **GIVEN** the repo maintainer has the same code, and one of the first mutants makes the tests end their own process
- **WHEN** the coding agent runs `earnest check`
- **THEN** the message calls the mutation run incomplete, no assessment is saved and the check exits 2

#### Scenario: A failed requirement does not end the tries for another

`earnest-scn-345`

- **GIVEN** the repo maintainer has a requirement whose weak tests let 31 mutants survive and also run a second function
- **AND** another requirement tests that second function exactly
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** every mutant of the second function was tried and detected, and only mutants of the first function were not tried
- **AND** only the other requirement reaches evidenced and the check exits 1

### Requirement: An option tries every measured mutant

`earnest-req-104`

`earnest check --all-mutants` SHALL try every measured mutant and never skip one for the number of
survivors. Every other rule SHALL stay the same, so the option SHALL NOT turn a failure into a pass.

#### Scenario: The option for all mutants gives the full list of survivors

`earnest-scn-283`

- **GIVEN** the repo maintainer has a requirement whose two linked cases check so little that 31 mutants survive
- **WHEN** the coding agent runs `earnest check --all-mutants` with a satisfying offline judge
- **THEN** the report names all 31 survivors at their lines and counts no mutant as not tried
- **AND** the requirement stays judged with a failed result and the check exits 1

### Requirement: Several workers can share a mutation run

`earnest-req-105`

`earnest check` SHALL split the measured Python mutants over as many workers as `workers` under `[mutation]` in
`earnest.toml` says, by default one. Each of several workers SHALL have its own copy of the project and temporary folder.
The survivors of all workers count together. If tests share nothing else, the number of workers SHALL NOT change which
mutants count or what detects them. A setting that is not a whole number of 1 or more SHALL exit 2 before any test
runs.

#### Scenario: Several workers give the result of one

`earnest-scn-284`

- **GIVEN** the repo maintainer has weak tests that fail if a file of a fixed name already stands in their folder or in
  the temporary folder
- **WHEN** the coding agent runs `earnest check --all-mutants` with one worker and then with three
- **THEN** both reports and both saved assessments are the same and both checks exit 1

#### Scenario: A wrong mutation setting stops the check before any test runs

`earnest-scn-285`

- **GIVEN** the repo maintainer has an `earnest.toml` whose `workers` is 0 or no number, whose `time_limit` is a text, or
  that has an unknown key under `[mutation]`
- **WHEN** the coding agent runs `earnest check`
- **THEN** each check names `earnest.toml` and the setting, runs no test and exits 2

### Requirement: A mutation run has a limit for a silent worker and one in total

`earnest-req-106`

`earnest check` SHALL stop the Python mutation run when one of its workers finishes neither a test nor a mutant for 900
seconds, or when the run takes longer in total than `time_limit` under `[mutation]` in `earnest.toml`, by default 14400
seconds, times the number of requirements in it. It SHALL then end every process of the run, save nothing and exit 2 with the limit that was passed. Every other
run of a tool but the original pytest run SHALL keep its total of 900 seconds.

#### Scenario: A mutation run over its total time ends without a result

`earnest-scn-286`

- **GIVEN** the repo maintainer has set `time_limit` to 1, and each linked case takes longer than that
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message names the requirements, the limit and the setting, no assessment is saved and the check exits 2

### Requirement: The first test run has a limit without progress and one in total

`earnest-req-167`

`earnest check` SHALL stop its original pytest run when no test phase, the setup, call or teardown of a case, finishes
for 900 seconds, or when the run takes more than 14400 seconds in total. It SHALL then end every process of the run, save
nothing and exit 2 with the limit that was passed.

**Reason**: a suite that keeps finishing tests is slow, not stuck, and one total of 900 seconds stopped a check of such a
suite before it could judge anything.

#### Scenario: Tests that together take longer than the idle limit complete

`earnest-scn-440`

- **GIVEN** the repo maintainer has tests that each finish within the limit without progress and together take longer
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the check completes and exits 0

#### Scenario: A test that never finishes ends the run without a result

`earnest-scn-441`

- **GIVEN** the repo maintainer has a linked test that never finishes
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the message starts with `coverage: pytest timed out` and names the limit that was passed
- **AND** no assessment is saved and the check exits 2

### Requirement: Other test runs do not change a result

`earnest-req-73`

`earnest check` SHALL give the original pytest run and each worker of the mutation run a private folder for pytest's
temporary files. What another pytest run does or leaves in the shared folder SHALL neither end one of these runs nor
count as a detected mutation.

**Limit**: this does not cover a project that names its own `--basetemp` or sets `PYTEST_DEBUG_TEMPROOT` itself.

**Reason**: pytest deletes its old temporary folders after the last test. When two runs delete the same one, that can
raise a warning, and under `filterwarnings = error` the run then ends with exit 1 although every test passed.

#### Scenario: A leftover of another pytest run ends no mutation run

`earnest-scn-206`

- **GIVEN** the repo maintainer has two linked cases that run the production code without checking it, and
  `filterwarnings = error`
- **AND** under a mutation, pytest's shared temporary folder holds a leftover that pytest cannot delete
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** the mutation is reported as surviving and the check exits 1

### Requirement: A linked test of any requirement counts for shared code

`earnest-req-127`

`earnest check` SHALL count a mutant in a requirement's measured code as detected when a linked test of any requirement
detects it. A linked test is a tagged test or a matched BDD case. No other test SHALL count. A mutant that every linked
test misses SHALL be an error for each requirement that measures it. Only a run of tests of one requirement SHALL count a
detection. One run of all linked tests that reach a mutant MAY come first, to pick the test to run alone, or to show that
the mutant survives.

**Decision**: the repo maintainer chose this rule, so that code which many requirements run needs one exact test, not one for each requirement.

**Reason**: one run of all tests up to the first failure takes far less time than one run for each requirement after the other.

**Limit**: a mutant that survives the first run counts as surviving, also when a test would detect it apart from the others, for example because an earlier test left state behind. This can fail a requirement, never pass one.

#### Scenario: A mutant that no linked test detects fails each requirement that measures it

`earnest-scn-340`

- **GIVEN** the repo maintainer has two requirements for one line with two mutants, and the tests of both miss the same one
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** each requirement gets a surviving mutant error at that line
- **AND** both requirements stay judged and the check exits 1

#### Scenario: A test without a link detects nothing

`earnest-scn-341`

- **GIVEN** the repo maintainer has the same project and a test without a tag that checks the exact result
- **WHEN** the coding agent runs `earnest check` with a satisfying offline judge
- **THEN** each requirement gets a surviving mutant error at that line
- **AND** both requirements stay judged and the check exits 1

### Requirement: A requirement's own tests detect at least one mutant

`earnest-req-128`

`earnest check` SHALL NOT call a requirement evidenced unless its own linked tests detect at least one mutant in its
measured code, in Python or in TypeScript. Where only tests of other requirements detect mutants there and none survives,
it SHALL report an `earnest/evidence-failed` error that says so. No option, number of workers or `**Equivalent**` mark
SHALL replace that detection.

**Reason**: otherwise a requirement whose tests check nothing would pass on the tests of its neighbours.

#### Scenario: No option and no number of workers replaces an own detection

`earnest-scn-342`

- **GIVEN** the repo maintainer has two requirements for a shared line, and only the tests of the second one detect mutants
- **WHEN** the coding agent runs `earnest check` as it is, with `--all-mutants` and with three workers
- **THEN** each check reports only that the first requirement's own linked tests detect nothing, and exits 1
- **AND** only the second requirement reaches evidenced each time

### Requirement: A change to any linked test ends saved evidence

`earnest-req-129`

`earnest lint` SHALL drop the saved detection evidence of every requirement when a tagged test, matched BDD case or its
feature file, of any requirement, was changed, added or removed. So SHALL a changed or missing binding or step file that
the saved entry of any present requirement names. An entry whose own list lacks such a file, or is missing or malformed,
SHALL count for nothing. `earnest check` SHALL measure detection again each time and never reuse a saved one.

**Reason**: any linked test can be the one that detected a mutant.

**Limit**: lint runs no test, so it knows binding and step files only from the saved entries. It cannot see a change to a file that every entry leaves out. The next check does.

#### Scenario: An edit to another requirement's test ends the evidence

`earnest-scn-343`

- **GIVEN** the coding agent has completed a check in which two requirements share a line and both reached evidenced
- **WHEN** the coding agent edits only the second requirement's tagged test and runs `earnest lint`
- **THEN** both requirements are traced and the assessment is unchanged

#### Scenario: A saved entry without the matching list of linked tests counts for nothing

`earnest-scn-344`

- **GIVEN** the coding agent has completed a check in which two requirements share a line and both reached evidenced
- **WHEN** the first requirement's saved list of linked tests is removed, emptied or changed and `earnest lint` runs
- **THEN** the first requirement is traced each time and the second stays evidenced
- **WHEN** a step file of the second is weakened, its row is removed from the first's list and `earnest lint` runs
- **THEN** both requirements are traced and the assessment is unchanged

### Requirement: The assessment stays inside the project

`earnest-req-155`

`earnest lint` and `earnest check` SHALL stop with exit 2 where `.earnest` or `.earnest/assessment.json` is a symlink,
and leave every file outside the project unchanged. A write that finds `.earnest` swapped for a link or a file when it
locks SHALL lock nothing in its place and write nothing.

**Reason**: otherwise a link in the project would let a command change a file outside it, or trust a history from there.

**Limit**: the last look for a link comes before the file is read or written. A link that another process puts there
after that look can be followed.

#### Scenario: A record folder linked out of the project stops lint

`earnest-scn-410`

- **GIVEN** the repo maintainer has a project whose record folder links to a folder outside it
- **WHEN** the coding agent runs `earnest lint`
- **THEN** lint exits 2 and names the symlink
- **AND** the outside folder stays unchanged
- **WHEN** the coding agent runs `earnest check` with an offline stub judge
- **THEN** check exits 2 with the same message
- **AND** the outside folder stays unchanged

### Requirement: An assessment that cannot be read is refused

`earnest-req-156`

`earnest lint` and `earnest check` SHALL stop with exit 2 and the reason, and leave the assessment unchanged, where it
does not parse, repeats a key, names an invalid change scope, holds version or scope fields that do not fit each other,
or holds another value where a JSON object is read.

**Reason**: a record read in part, or as empty, could credit what no check saved, or lose its history at the next write.

#### Scenario: A record that repeats a key stops lint

`earnest-scn-411`

- **GIVEN** the repo maintainer has a record that writes one key twice
- **WHEN** the coding agent runs `earnest lint`
- **THEN** lint exits 2 and names the reason
- **AND** the record stays unchanged
