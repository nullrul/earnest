# Spec Delta

## ADDED Requirements

### Requirement: Claude Code answers the required verdict questions together

`earnest-req-35`

With Claude Code selected, `earnest check` SHALL ask the installed CLI for each requirement’s
unresolved verdicts together in one bounded, noninteractive request with tools and session persistence disabled.
It SHALL ask a needed change question separately and omit questions settled by matching overrides.
It SHALL keep the requested model unchanged and use the configured selector for reuse. Reported model
identity is optional diagnostic information.

#### Scenario: One valid CLI response supplies both verdicts and an unchanged repeat makes no call

`earnest-scn-68`

- **GIVEN** the repo maintainer has one requirement, passing mandatory tests, no saved verdicts and an offline
  Claude Code fixture that confirms the subscription login and returns a valid pair without model identity
- **WHEN** the coding agent runs `earnest check` with `EARNEST_JUDGE=claude-code:<full-id>`
- **THEN** the fixture records one status process followed by one noninteractive model request with that full
  ID, tools disabled and session persistence disabled
- **AND** the request includes the statement, all current scenarios, measured code and linked tests together
- **AND** the report shows distinct `implemented` and `tested` observations from that response
- **WHEN** the coding agent repeats the check unchanged
- **THEN** the required tests run and are measured again, both observations remain the same and the fixture
  records no additional status process or model request

#### Scenario: A different reported model ID preserves a valid negative verdict

`earnest-scn-69`

- **GIVEN** the repo maintainer has passing mandatory tests and an offline Claude Code fixture reporting a
  different model ID with a valid negative implementation verdict and a satisfied test verdict
- **WHEN** the coding agent runs `earnest check`
- **THEN** the implementation warning gives the cited source line and reason and the test verdict stays satisfied
- **AND** the saved judge selection still names the requested model

#### Scenario: A change of judge selector requires a fresh Claude Code pair

`earnest-scn-70`

- **GIVEN** the coding agent has two copies of a project with one passing requirement, one with saved stub verdicts
  and one with saved verdicts from the retired SDK
- **WHEN** the coding agent runs `earnest check` in each copy with a Claude Code selector and an offline CLI fixture
  and repeats each check with only the requested model changed
- **THEN** each check sends one full verdict request for its own model
- **AND** an unchanged third check in each copy with the second model sends none

#### Scenario: A separate change request leaves a matching override in force

`earnest-scn-71`

- **GIVEN** the repo maintainer has a verified prior statement, a matching implementation override and passing
  tests for an edited requirement with unchanged code
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture that answers yes to the change question
- **THEN** one comparison request carries only the old and new statements and scenario steps
- **AND** the next request asks only for the test verdict and the report credits the maintainer for implementation

### Requirement: Live requests require the existing Claude Code subscription login

`earnest-req-36`

`earnest check` SHALL accept only `stub:<path>` offline or `claude-code:<full-id>` live. It SHALL run read-only
`claude auth status` through the same launcher only for a fresh live question after required tests pass and require
JSON confirming the existing subscription login before sending it. Claude Code manages login, policy and
plan selection. Earnest SHALL never use API keys, switch accounts, inspect billing or fall back to another
judge, SDK or provider.

#### Scenario: An invalid or retired selector starts no judge process

`earnest-scn-72`

- **GIVEN** the CI pipeline has an offline CLI fixture and a project ready to check
- **WHEN** it runs `earnest check` separately with the retired `anthropic:<model>` selector and an empty `claude-code:` selector
- **THEN** each run exits 2 with guidance naming the supported selectors and starts no judge process

#### Scenario: An unconfirmed subscription login stops before a model request

`earnest-scn-73`

- **GIVEN** the coding agent needs a fresh verdict after all required tests pass
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture whose status reports no subscription login
- **THEN** one status check runs and the command exits 2 with a login diagnostic that omits account data
- **AND** no model request or alternate judge runs

#### Scenario: A failed required case prevents even a Claude Code status check

`earnest-scn-74`

- **GIVEN** the repo maintainer has a saved Claude Code verdict pair for one requirement and an offline CLI fixture
- **WHEN** the coding agent runs `earnest check` with the same selector and a required case fails
- **THEN** the command exits nonzero before reuse or mutation and the offline fixture records no status or model process

### Requirement: Claude Code failures leave the previous assessment intact

`earnest-req-37`

`earnest check` SHALL validate the entire structured CLI answer before accepting any part. Each requested verdict
requires a result, nonblank reasoning and a file and positive integer line number in the corresponding
current region. On CLI failure, timeout, refusal or invalid answer, the command SHALL exit 2 with a concise
diagnostic, preserve the previous assessment and stop without retry or fallback. Diagnostics SHALL omit account data, prompts and raw responses.

#### Scenario: A failed Claude Code request stops after one attempt

`earnest-scn-75`

- **GIVEN** the coding agent has a previous assessment and needs a new verdict pair after a code edit
- **WHEN** the coding agent runs separate checks with an offline Claude Code fixture that times out, refuses, exits
  unsuccessfully, returns malformed output or supplies only one verdict
- **THEN** each model request is time-limited and `earnest check` exits 2 with a diagnostic identifying the failure
  without disclosing account data, prompt text or raw output
- **AND** each run sends one model request, uses no fallback and leaves the previous assessment unchanged

#### Scenario: A verdict citing the wrong current region invalidates the pair

`earnest-scn-76`

- **GIVEN** the repo maintainer has a prior assessment and changed code needing both verdicts
- **WHEN** the coding agent runs `earnest check` with an offline Claude Code fixture returning a valid implementation
  verdict and a test verdict citing a measured production line outside the linked tests
- **THEN** the command exits 2 after one verdict request, records neither verdict and preserves the prior assessment
