# remote-cancellation Specification

## Purpose

Enforce one deadline on a remote worker and confirm from its control plane how it ended.

## ADDED Requirements

### Requirement: Launch a remote worker at most once

`earnest-req-55`

Before asking a controller to start a worker, the remote supervisor SHALL durably record the run, attempt,
absolute deadline, controller and a fresh correlation. It SHALL send at most one start for that record. After a
restart it SHALL find the worker by its correlation. It SHALL refuse a reused attempt identity, a resume through
another controller and a second supervisor on the same record.

#### Scenario: A crash around the launch never starts a second worker

`earnest-scn-157`

- **GIVEN** the coding agent supervises a remote worker
- **WHEN** the supervisor is killed just before the start request, just after it, or just after it first sees the worker
- **THEN** a restarted supervisor sends no further start request
- **AND** it cancels the worker that did start at the original deadline
- **AND** where no worker started it reports Incomplete

#### Scenario: A recorded attempt cannot be launched again or moved to another controller

`earnest-scn-158`

- **GIVEN** the coding agent has a recorded remote attempt
- **WHEN** it supervises the same identity again, resumes it through another controller or resumes it while a supervisor is running
- **THEN** each request is refused, the record is unchanged and the controller receives no request

### Requirement: Enforce the original deadline with one durable cancellation

`earnest-req-56`

The remote supervisor SHALL keep the recorded absolute deadline across restarts. Once it has passed, or the caller
asks for cancellation, a worker still running SHALL be cancelled, even while evidence about its job is unusable. The
supervisor SHALL durably record that intent before the first cancel request and keep that one intent through every
restart. Repeating a cancellation SHALL leave a confirmed result unchanged.

#### Scenario: A restarted supervisor enforces the original deadline and confirms one cancellation

`earnest-scn-159`

- **GIVEN** the repo maintainer supervises a remote worker that outlasts its deadline
- **WHEN** the supervisor is killed with SIGKILL and restarted before the deadline
- **THEN** the restarted supervisor sends no cancel request before the original deadline
- **AND** it sends one afterwards and reports Cancelled
- **AND** a separate termination receipt names the same run, attempt and worker

#### Scenario: A deadline that passed while the supervisor was down is enforced on restart

`earnest-scn-160`

- **GIVEN** the repo maintainer has a remote worker whose supervisor was killed before the deadline
- **WHEN** the supervisor restarts after the deadline
- **THEN** it cancels the worker at once and confirms the termination against the original deadline

#### Scenario: A crash around the cancellation still ends in one confirmed cancellation

`earnest-scn-161`

- **GIVEN** the repo maintainer has a remote worker past its deadline
- **WHEN** the supervisor is killed before or after it records the intent, after the cancel request, or before or after the receipt
- **THEN** a restarted supervisor reports Cancelled with one intent and one receipt
- **AND** the worker was cancelled once

#### Scenario: Repeating a requested cancellation changes nothing

`earnest-scn-162`

- **GIVEN** the coding agent has a running remote worker well before its deadline
- **WHEN** it asks for cancellation and then asks again
- **THEN** the first request is confirmed as Cancelled
- **AND** the repeat returns the same receipt without asking the controller

### Requirement: Decide the ending only from the control plane

`earnest-req-57`

The remote supervisor SHALL report Cancelled or Finished only from a terminal status that it reads from the
controller and that names the recorded correlation, run, attempt and worker. It SHALL keep that evidence in a
separate termination receipt. An accepted cancel request SHALL establish no ending. Without a matching terminal
status the attempt SHALL stay Incomplete and open to another resume. A Finished worker SHALL earn no completion credit.

#### Scenario: An accepted cancellation that never ends stays Incomplete

`earnest-scn-163`

- **GIVEN** the repo maintainer has a remote worker past its deadline
- **WHEN** the controller accepts the cancel request and the worker keeps running
- **THEN** the supervisor reports Incomplete without a termination receipt
- **AND** a later resume confirms the cancellation once the worker has ended

#### Scenario: A worker that finished just before the cancellation keeps its true result

`earnest-scn-164`

- **GIVEN** the coding agent has a remote worker that ends as its deadline passes
- **WHEN** the worker succeeds before the cancel request takes effect
- **THEN** the supervisor reports Finished with the worker's own conclusion
- **AND** the receipt keeps the cancellation intent and says that the worker ended late

#### Scenario: Responses about other work or without authority decide nothing

`earnest-scn-165`

- **GIVEN** the repo maintainer has a remote worker past its deadline
- **WHEN** the terminal response names another run, attempt, worker or correlation, is malformed or is unauthenticated
- **THEN** the supervisor reports Incomplete with the reason and writes no termination receipt

### Requirement: Read one fresh GitHub Actions run as evidence

`earnest-req-58`

The GitHub Actions controller SHALL use the installed `gh` login and find a run by its exact title. It SHALL accept
only its first attempt. Both 202 and 409 answers to a cancel request SHALL lead to a status read, and after 409 a
running worker SHALL be cancelled again. It SHALL report an ending only when the run and its single job are both
completed for the same run and attempt, and a cancellation only when both conclusions are cancelled.

#### Scenario: Either answer to a cancel request leads to a status read

`earnest-scn-166`

- **GIVEN** the CI pipeline has a GitHub Actions run past its deadline
- **WHEN** GitHub answers the cancel request with 202 or with 409
- **THEN** the supervisor decides only after a later status read shows the run and its job completed

#### Scenario: A run that was started again is refused

`earnest-scn-167`

- **GIVEN** the CI pipeline has a GitHub Actions run past its deadline
- **WHEN** GitHub reports a second attempt of that run
- **THEN** the supervisor reports Incomplete and sends no cancel request to the second attempt

#### Scenario: Unusable job evidence does not stop the cancellation

`earnest-scn-168`

- **GIVEN** the CI pipeline has a GitHub Actions run past its deadline
- **WHEN** its job list is unreadable or names more than one job
- **THEN** the supervisor cancels the run that its own record identifies and reports Incomplete with the reason
- **AND** a later resume confirms the cancellation once a single job is readable
