Feature: Command surface
  The repo maintainer, the coding agent and the CI pipeline learn what a command
  does, and can trust its exit code when it cannot finish.

  @earnest-scn-412
  Scenario: A termination signal ends a run with exit 2
    Given the coding agent has a project with the signal handlers of a fresh process
    When earnest lint receives SIGTERM in one run and SIGHUP in another
    Then each run exits 2, says that it was interrupted and writes no log
    And the signal handlers are as they were before the run

  @earnest-scn-413
  Scenario: A result that cannot be written ends with exit 2
    Given the CI pipeline has a project whose lint would exit 1
    When it runs earnest lint and the disk under its output is full
    Then lint exits 2 and stderr names the reason
    When it runs earnest lint and the reader of the log has gone away
    Then lint exits 2 without a message

  @earnest-scn-414
  Scenario: Help says what each command and option does
    Given the repo maintainer has a terminal
    When they ask earnest, earnest lint and earnest check for help
    Then the help names each command and each option and says what it does
    And each exits with code 0

  @earnest-scn-415
  Scenario: A bare earnest is refused with its usage
    Given the coding agent has a project with specs
    When it runs earnest without a command
    Then stderr gives the usage and says that a command is required
    And it exits 2 and writes nothing on stdout
