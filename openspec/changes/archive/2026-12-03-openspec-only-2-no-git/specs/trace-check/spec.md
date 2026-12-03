# trace-check Specification

## ADDED Requirements

### Requirement: The check reads the project folder

`earnest-req-8~1`

`earnest check` SHALL read the files in the folder it runs in and in its subfolders. It SHALL leave out hidden folders,
`node_modules`, `build`, `dist`, virtual environments, a top-level `mutants` folder, and every subfolder that has its own
`openspec/` folder.

#### Scenario: Generated folders and nested projects add no findings

`earnest-scn-11~1`

- **GIVEN** the repo maintainer's "broken-links" project, with a broken link of every kind
- **AND** a copy of its code in each kind of folder that the check leaves out
- **WHEN** the coding agent runs `earnest check`
- **THEN** the SARIF log holds exactly one finding for each seeded link in the project's own files
