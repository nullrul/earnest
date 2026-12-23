# local-completion Specification

## MODIFIED Requirements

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
