# local-completion Specification

## Purpose

Decide whether one local attempt delivered independently verified work on time.

## Requirements

### Requirement: Bind one local attempt before launch

`earnest-req-44`

The supervisor SHALL record the run, attempt, worker, absolute deadline, project, scope,
versions of the inputs and saved assessment, required cases and outputs before starting a
local worker. Keep its evidence separate. Only results for this worker, attempt, inputs and
independently validated output versions SHALL count. A stall, interruption, missed deadline,
absent terminal result or assessment changed before the check (then restored) SHALL leave the
attempt Incomplete.

#### Scenario: The worker starts with a recorded plan and fresh output paths

`earnest-scn-109`

- **GIVEN** the coding agent selects a first addition with mandatory unit and BDD cases
- **WHEN** the supervisor launches the local worker
- **THEN** the expected identities, absolute deadline, inputs, cases and outputs are already recorded
- **AND** the output paths start empty and the attempt record is separate from the assessment

#### Scenario: A stalled worker cannot complete by leaving a file behind

`earnest-scn-110`

- **GIVEN** the coding agent gives a worker a deadline to produce an atlas
- **WHEN** the worker writes a file but does not finish by the deadline
- **THEN** the supervisor returns Incomplete with a deadline reason
- **AND** a late result cannot turn that attempt into a success
- **AND** an interrupted run and a run with no terminal result also remain Incomplete

#### Scenario: An earlier attempt cannot answer for a new worker

`earnest-scn-111`

- **GIVEN** the coding agent has a successful receipt and validated outputs from an earlier attempt
- **WHEN** a new worker supplies the old receipt instead of producing the requested file
- **THEN** the new attempt is Incomplete and the earlier receipt is preserved
- **AND** reusing the earlier attempt identity cannot replace its record or launch a worker

#### Scenario: Changed inputs or validated files invalidate the planned check

`earnest-scn-112`

- **GIVEN** the repo maintainer has an otherwise successful attempt
- **WHEN** before the completion decision a project input changes after launch or an output changes after validation
- **THEN** the supervisor reports Incomplete and identifies which version changed

#### Scenario: A worker cannot answer for the judge by editing the saved assessment

`earnest-scn-179`

- **GIVEN** the repo maintainer has an assessment that saves a rejected implementation
- **WHEN** a worker writes a correct atlas, turns the saved verdict into a satisfied one and exits zero or with an error
- **THEN** the supervisor reports Incomplete because the saved assessment changed and runs no check
- **AND** it puts the old assessment back, so a following honest attempt still fails for the rejected implementation

### Requirement: Require independent evidence to accept finished work

`earnest-req-45`

For a timely terminal result the supervisor SHALL report Failed for a failed worker,
an independently rejected artifact, a failed mandatory test, an unsatisfied required verdict
or a failed mutation check, even when another output is missing. Otherwise it SHALL report
Incomplete for missing fresh output, validation or required evidence. It SHALL report Complete
only for timely success with fresh validated outputs and all required checks satisfied.

#### Scenario: An unfinished atlas stays incomplete, a wrong one fails and a fresh correct one completes

`earnest-scn-113`

- **GIVEN** the coding agent selects an open asset change without a main spec and supplies a manifest
- **AND** a linked unit test and BDD case pass with a recording offline judge that satisfies both obligations
- **WHEN** successive workers report success with an absent atlas, a wrong pivot and a correct atlas
- **THEN** the supervisor reports Incomplete, Failed and Complete respectively
- **AND** the independent validator identifies the wrong pivot while the Earnest check passes
- **AND** the first check requests one verdict pair and a fourth correct attempt earns a new Complete receipt
- **AND** the repeat measures both cases again and reuses both verdicts with zero new calls

#### Scenario: A conclusive failure takes precedence over another missing file

`earnest-scn-114`

- **GIVEN** the coding agent expects two files and one is missing
- **WHEN** a worker exits unsuccessfully or independent validation rejects the other file
- **THEN** each finished attempt is Failed with the observed reason

#### Scenario: A failed mandatory test takes precedence over missing output

`earnest-scn-115`

- **GIVEN** the coding agent runs a worker that omits an output and exits successfully
- **WHEN** a required assertion fails in the current check
- **THEN** the supervisor reports Failed and the judge receives no question

#### Scenario: An unsatisfied verdict fails the attempt even when check exits zero

`earnest-scn-116`

- **GIVEN** the repo maintainer requires both implementation and test verdicts
- **WHEN** a current check exits zero with one unsatisfied verdict and a warning
- **THEN** the supervisor reports Failed and identifies the unsatisfied obligation

#### Scenario: A surviving mutation prevents completion

`earnest-scn-117`

- **GIVEN** the repo maintainer has a verified output and two satisfied verdicts
- **WHEN** the current mutation check shows that the linked tests missed an executed mutation
- **THEN** the supervisor reports Failed and retains the mutation failure

#### Scenario: A previous pass cannot replace missing evidence or validation

`earnest-scn-118`

- **GIVEN** the coding agent has a saved positive assessment and a worker that reports success
- **WHEN** one attempt lacks a required observation without a recorded failure, another lacks an independent validation result and a third has an inconclusive mutation run
- **THEN** all three are Incomplete with separate reasons and none receives completion credit

### Requirement: Check the planned obligations for the current attempt

`earnest-req-46`

For completion the supervisor SHALL require a fresh Earnest check for the bound project,
nonempty scope and inputs. It SHALL require a measured pass for every mandatory case,
both effective verdicts satisfied for every requirement after applicable overrides,
and conclusive mutation detection, which a requirement that a confirmed `Unmutable` mark clears does not need. Pending
work and prior reports SHALL supply no completion credit.

#### Scenario: An empty or pending selection cannot finish a run

`earnest-scn-119`

- **GIVEN** the coding agent has a valid artifact and a selected change still being written
- **WHEN** the selection has no requirement or only a pending required link
- **THEN** the supervisor reports Incomplete for each attempt

#### Scenario: A matching override and an optional skip preserve completion

`earnest-scn-120`

- **GIVEN** the repo maintainer supplies a matching override for one verdict and the judge satisfies the other
- **WHEN** all mandatory cases and mutations pass with validated fresh output and an optional case is skipped
- **THEN** the timely attempt completes with both effective obligations satisfied

#### Scenario: A present atlas missing its required frame fails validation

`earnest-scn-121`

- **GIVEN** the coding agent has a passing project check and a manifest that requires a frame
- **WHEN** a worker reports success with an atlas missing that frame
- **THEN** the supervisor reports Failed with a rejected artifact
