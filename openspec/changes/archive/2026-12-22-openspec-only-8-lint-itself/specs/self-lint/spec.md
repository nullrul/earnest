# self-lint Specification

## Purpose

Keep this repository's own specs and tests linked, so that the repo maintainer, the coding agent and the CI pipeline see a
broken link before it is merged.

## ADDED Requirements

### Requirement: This repository runs its own lint

`earnest-req-53`

Needs: itest

This repository SHALL run `earnest lint` on its own specs and tests in `make lint`, in a pre-commit hook on every
commit and in a CI job on every push and pull request. The command SHALL exit 0 on the completed repository. An
error SHALL make each of the three fail and print the file and line of the finding.

#### Scenario: `earnest lint` passes on this repository and fails on a copy with a broken ID

`earnest-scn-152`

- **GIVEN** the repo maintainer has this repository and a copy of it in which one requirement ID is malformed
- **WHEN** the maintainer runs `make lint-specs` in each
- **THEN** it exits 0 in this repository and reports no error
- **AND** it fails in the copy and prints the file and line of the malformed ID

#### Scenario: Each kind of broken link fails at its file and line

`earnest-scn-153`

- **GIVEN** the coding agent has copies of this repository, each with one fault: a missing, malformed, unreadable or
  repeated ID, an ID of another project, or a test tag or scenario tag that names no spec ID
- **WHEN** the agent runs `make lint-specs` in each copy
- **THEN** each run fails and prints the rule, file and line of the fault

#### Scenario: A commit that breaks a link is stopped

`earnest-scn-154`

- **GIVEN** the coding agent has a copy of this repository with its pre-commit hooks installed
- **WHEN** the agent commits a malformed ID, and then only the deletion of a linked feature file
- **THEN** each commit is stopped with the file and line of the broken link
- **AND** a commit that leaves the links whole goes through

#### Scenario: The CI workflow fails on a broken ID

`earnest-scn-155`

- **GIVEN** the CI pipeline has a job that runs on every push and pull request with this repository's lint as a step
- **WHEN** the pipeline runs that step in this repository and in a copy with a malformed ID
- **THEN** the step passes in this repository and fails in the copy with the file and line of the ID

### Requirement: The repository's lint applies each open change

`earnest-req-54`

Needs: itest

While an open change has spec deltas, this repository's lint SHALL check the main specs with that change applied.
With several such changes it SHALL check each in turn and fail if any check fails. Without one it SHALL check the
main specs alone.

#### Scenario: A finished change passes before its archive and a broken one fails

`earnest-scn-156`

- **GIVEN** the coding agent has a project with this repository's lint and one open change whose new requirement has its
  tests
- **WHEN** the agent runs `make lint-specs` before and after breaking the new requirement's ID
- **THEN** the first run passes and names the change
- **AND** the second run fails and prints the file and line in the change's spec
