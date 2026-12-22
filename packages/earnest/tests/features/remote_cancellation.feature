Feature: Enforce one deadline on a remote worker and confirm how it ended

  @earnest-scn-157
  Scenario: A crash around the launch never starts a second worker
    Given the coding agent supervises a remote worker
    When the supervisor is killed just before the start request, just after it, or just after it first sees the worker
    Then a restarted supervisor sends no further start request
    And it cancels the worker that did start at the original deadline
    And where no worker started it reports Incomplete

  @earnest-scn-158
  Scenario: A recorded attempt cannot be launched again or moved to another controller
    Given the coding agent has a recorded remote attempt with a running supervisor
    When it reuses the identity, resumes through another controller or resumes beside the running supervisor
    Then each request is refused, the record is unchanged and the controller receives no request

  @earnest-scn-159
  Scenario: A restarted supervisor enforces the original deadline and confirms one cancellation
    Given the repo maintainer supervises a remote worker that outlasts its deadline
    When the supervisor is killed with SIGKILL and restarted before the deadline
    Then the restarted supervisor sends no cancel request before the original deadline
    And it sends one afterwards and reports Cancelled
    And a separate termination receipt names the same run, attempt and worker

  @earnest-scn-160
  Scenario: A deadline that passed while the supervisor was down is enforced on restart
    Given the repo maintainer has a remote worker whose supervisor was killed before the deadline
    When the supervisor restarts after the deadline
    Then it cancels the worker at once and confirms the termination against the original deadline

  @earnest-scn-161
  Scenario: A crash around the cancellation still ends in one confirmed cancellation
    Given the repo maintainer has remote workers that outlast their deadline
    When each supervisor is killed at another point around the intent, the cancel request or the receipt
    Then each restarted supervisor reports Cancelled with one intent and one receipt
    And each worker was cancelled once

  @earnest-scn-162
  Scenario: Repeating a requested cancellation changes nothing
    Given the coding agent has a running remote worker well before its deadline
    When it asks for cancellation and then asks again
    Then the first request is confirmed as Cancelled
    And the repeat returns the same receipt without asking the controller

  @earnest-scn-163
  Scenario: An accepted cancellation that never ends stays Incomplete
    Given the repo maintainer has a remote worker that ignores cancellation
    When the controller accepts the cancel request and the worker keeps running
    Then the supervisor reports Incomplete without a termination receipt
    And a later resume confirms the cancellation once the worker has ended

  @earnest-scn-164
  Scenario: A worker that finished just before the cancellation keeps its true result
    Given the coding agent has a remote worker that ends as its deadline passes
    When the worker succeeds before the cancel request takes effect
    Then the supervisor reports Finished with the worker's own conclusion
    And the receipt keeps the cancellation intent and says that the worker ended late

  @earnest-scn-165
  Scenario: Responses about other work or without authority decide nothing
    Given the repo maintainer has remote workers that outlast their deadline
    When a terminal response is about other work, malformed or unauthenticated
    Then each supervisor reports Incomplete with the reason and writes no termination receipt

  @earnest-scn-166
  Scenario: Either answer to a cancel request leads to a status read
    Given the CI pipeline has GitHub Actions runs that outlast their deadline
    When GitHub answers the cancel request with 202 or with 409
    Then each supervisor decides only after a later status read shows the run and its job completed

  @earnest-scn-167
  Scenario: A run that was started again is refused
    Given the CI pipeline has a GitHub Actions run past its deadline
    When GitHub reports a second attempt of that run
    Then the supervisor reports Incomplete and sends no cancel request to the second attempt

  @earnest-scn-168
  Scenario: Unusable job evidence does not stop the cancellation
    Given the CI pipeline has GitHub Actions runs that outlast their deadline
    When the job list is unreadable or names two jobs
    Then each run is cancelled after its deadline and stays Incomplete with the reason
    And a later resume confirms each cancellation once its one job is readable
