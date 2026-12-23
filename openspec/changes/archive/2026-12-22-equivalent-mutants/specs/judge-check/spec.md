# judge-check Specification

## ADDED Requirements

### Requirement: A marked mutant is equivalent only when the judge confirms it

`earnest-req-61`

For each surviving mutant `earnest check` SHALL print the change and the `**Equivalent**:` line that marks it. For a mark
that names exactly one change it SHALL ask the judge once whether original and mutated code are functionally
equivalent. Only a confirmed mark SHALL stop that mutant from counting as a miss. Otherwise it SHALL still count, and the
report SHALL say why. An answer SHALL be reused only for the same judge and file, and a rejection SHALL outlive a
removed mark.

#### Scenario: A confirmed mark stops one equivalent mutant from counting

`earnest-scn-173`

- **GIVEN** the repo maintainer has a limit function with exact tests and one mutant that behaves like the original
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 and the error at the mutant's line shows the change and the line that marks it
- **WHEN** the repo maintainer copies that line into the requirement with a reason and the judge confirms it
- **THEN** the next check asks one equivalence question that shows both versions and leaves out the maintainer's reason
- **AND** the requirement reaches evidenced and the check exits 0
- **AND** an unchanged repeat asks nothing and gives the same report

#### Scenario: A mark that the judge does not confirm leaves the mutant counting

`earnest-scn-174`

- **GIVEN** the repo maintainer has marked the surviving mutant
- **WHEN** the coding agent runs `earnest check` with a judge that rejects the mark, has no answer or gives a malformed one
- **THEN** each check exits 1 with the error at the mutant's line and the reason why the mark does not count
- **AND** the requirement stays judged

#### Scenario: An edit to the marked function voids the mark

`earnest-scn-175`

- **GIVEN** the repo maintainer has a mark that the judge confirmed
- **WHEN** the coding agent edits the marked function and runs `earnest check`
- **THEN** a warning at the mark says that no surviving mutant has its fingerprint
- **AND** the error at the mutant's line prints a new fingerprint and the check exits 1

#### Scenario: An answer serves only the judge that gave it and the file that it saw

`earnest-scn-176`

- **GIVEN** the repo maintainer has a mark that the stub judge confirmed
- **WHEN** the coding agent runs `earnest check` with an isolated fake Claude Code in place of the stub
- **THEN** the fake receives the equivalence question once and its negative answer makes the mutant count
- **WHEN** the coding agent returns to the stub and adds a function elsewhere in the file
- **THEN** the mark still names the mutant and the stub is asked again

#### Scenario: A line that marks no single mutant or gives no reason is an error

`earnest-scn-177`

- **GIVEN** the repo maintainer writes `**Equivalent**:` lines with a wildcard, without a reason or with the printed placeholder
- **WHEN** the coding agent runs `earnest lint`
- **THEN** each line is an `earnest/near-miss` error at its place and lint exits 1

### Requirement: Confirmed equivalent mutants stay visible

`earnest-req-62`

`earnest check` and `earnest lint` SHALL report each confirmed mark that supports a result as a note at its line, with the
change, the maintainer's reason, and the judge and its reasoning. The summary SHALL count these notes. Lint SHALL credit
the saved result only while the mark, the saved answer, the file and the question's rules are unchanged, and SHALL ask
no judge.

#### Scenario: Lint shows a confirmed mark and withdraws the credit with it

`earnest-scn-178`

- **GIVEN** the repo maintainer has a mark that the judge confirmed
- **WHEN** the coding agent runs `earnest lint` without a judge
- **THEN** the requirement is evidenced and a note at the mark gives the change, both reasons and the judge
- **AND** the summary counts one equivalent mutant
- **WHEN** the repo maintainer removes the mark, or edits another function of the file, and lint runs again
- **THEN** the requirement is only traced and no note remains
