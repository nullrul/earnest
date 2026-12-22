# evidence-check Specification

## Purpose

Show the repo maintainer and the coding agent which requirements have tests that notice when the code is broken.

## Requirements

### Requirement: Surviving mutants are findings

`earnest-req-4`

`earnest check` SHALL judge the production lines measured per tagged test and linked BDD case for each
requirement. It SHALL report an error at each mutant's file and line if these tests miss it, even if other
tests detect it. A mutation process failure, timeout, runner error or type-check rejection SHALL take
precedence. The command SHALL explain the incomplete run, exit 2 and preserve the prior assessment.

#### Scenario: Against the stub model the evidence check reports a surviving mutant in code its tagged test executes

`earnest-scn-6`

- **GIVEN** the repo maintainer's "seeded-change" repository, with a test too weak for its code, and the stub model as the judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds an error at each covered source line where a break went unnoticed
- **AND** its only other finding is the warning for the test that the judge finds not satisfied
- **AND** the check exits with code 1

#### Scenario: The code that a requirement's tests run is judged and broken

`earnest-scn-44`

- **GIVEN** the repo maintainer's seeded checkout has a weak tagged notice test, unrelated code and an offline judge
- **WHEN** the coding agent runs `earnest check`
- **THEN** the saved implementation for the notice includes the two exercised bodies and excludes unrelated bodies
- **AND** the report includes the implementation and test verdicts for the notice
- **AND** its surviving mutations are attributed to the notice at the two exercised lines only
- **AND** there is no finding on the unused function and the check exits 1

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

### Requirement: Evidence holds until the code or its tests change

`earnest-req-5`

Lint SHALL credit compatible evidence only for matching code and tests. Check SHALL require current mandatory
passes and a complete mutation run where linked tests detect at least one mutant and miss none in the measured
code. Unlinked or inconclusive results cannot count. Mandatory stops preclude judged or evidenced credit.
Reports SHALL show one level per requirement and cumulative percentages.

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

### Requirement: Every required case passes with current evidence

`earnest-req-33`

`earnest check` SHALL require all mandatory links and bind cases independently of outcomes. Each required
unit, integration and BDD case SHALL pass on original code with its own production hits for this run,
project, scope and input version. Missing or invalid mandatory evidence SHALL stop judgement, reuse and
mutation with a nonzero exit. Optional skips alone SHALL allow progress. Changed inputs SHALL block
assessment replacement.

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
