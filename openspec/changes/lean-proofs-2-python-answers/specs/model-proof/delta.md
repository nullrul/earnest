# model-proof delta

## MODIFIED Requirements

### Requirement: A proved model alone completes no requirement

`earnest-req-204`

For each requirement with an accepted proof and a linked Jest case, `earnest check` SHALL report an
`earnest/evidence-failed` error which says that Earnest cannot compare TypeScript code with a model yet. It SHALL change no
saved answer for that requirement, also when it has linked pytest cases. The error SHALL come after the question about the
model, stop nothing and leave the requirement's level as its tests and code earned it.

#### Scenario: A confirmed model without a comparison still fails

`earnest-scn-533`

- **GIVEN** the repo maintainer has a requirement with strong Jest tests, a proved model with its saved answers and a judge
  that confirms it
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the only error says that TypeScript code cannot be compared with a model yet, and the check exits 1
- **AND** the requirement is evidenced, and the only note about the model is the one about its proof

## ADDED Requirements

### Requirement: Earnest saves the answers of each model

`earnest-req-208`

After it accepted a proof, `earnest check` SHALL require `answers.json` in the proof folder to hold exactly the outputs that
Lean's kernel computed, each once with its input, the examples first. If the file is missing or differs in any byte, the
check SHALL write it, report an `earnest/evidence-failed` error at it and stop before any test. It SHALL do so for every
accepted model in scope before it stops. `earnest lint` SHALL NOT write the file.

#### Scenario: A missing, outdated or edited answers file is written and fails the check

`earnest-scn-544`

- **GIVEN** the coding agent has a proved model that is compared with the code
- **WHEN** the answers file is deleted, keeps an answer of an earlier model or has one answer edited by hand, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error at the answers file, and the note about the
  proof stays
- **AND** no test runs, the judge is not asked, and the file holds the inputs and outputs of the model again
- **AND** the next `earnest check` exits 0

### Requirement: A model gives answers that a test can compare

`earnest-req-209`

`earnest check` SHALL report an `earnest/evidence-failed` error at the model file, and write no answers file, if an input or
output holds a whole number outside ±(2^53 - 1), if a type holds an `Option` directly inside an `Option`, or if every answer
is the same. The error SHALL say what to change.

#### Scenario: Values that JSON cannot keep apart are refused

`earnest-scn-545`

- **GIVEN** the coding agent has a proved model
- **WHEN** an answer is 9007199254740992, or the model gives an `Option` of an `Option`, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error at the model file that names the number or
  the type
- **AND** no answers file is written and no test runs

#### Scenario: A model that always gives the same answer is refused

`earnest-scn-546`

- **GIVEN** the coding agent has a proved model whose examples and inputs all give 0
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 with an `earnest/evidence-failed` error at the model file that asks for an input with another
  output

### Requirement: A linked test compares each saved answer with the code

`earnest-req-210`

Once all mandatory cases passed, `earnest check` SHALL run each modelled requirement's own pytest cases alone in private
copies: with the saved answers, once for each answer with another output of the model in its place, and with the saved
answers again. An assertion in a test file SHALL fail for each changed answer, and all cases SHALL pass with the saved ones.
Anything else SHALL be an `earnest/evidence-failed` error that stops the check before the judge.

#### Scenario: A planted bug fails the Python comparison while the rule stays proved

`earnest-scn-547`

- **GIVEN** the repo maintainer has Python code, a proved model and a linked test that compares the code with every saved
  answer, and an offline judge that confirms the model
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the check exits 0
- **WHEN** the coding agent plants a bug that shows only for an input that no scenario states, and runs `earnest check`
- **THEN** the check exits 1 with an `earnest/evidence-failed` error for the test that compares the answers
- **AND** the same report says that Lean proved the rule for every input of the model, and nowhere that the code is proved

#### Scenario: An answer that no test compares is named

`earnest-scn-548`

- **GIVEN** the coding agent has a linked test that compares the code with the first two of four saved answers
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 with one `earnest/evidence-failed` error for each of the other two, at its line of the answers
  file
- **AND** each error names the input, the saved output and the output that replaced it
- **AND** the judge is not asked, and the project's own answers file is unchanged

#### Scenario: A crash or an assertion of the code is no comparison

`earnest-scn-549`

- **GIVEN** the CI pipeline has a linked test that fails on a changed answer
- **WHEN** it raises a `KeyError`, or only an `assert` in the production code fails, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error for each answer that names the failed test
- **AND** it says that no assertion of the requirement's own tests failed

#### Scenario: A test that needs other tests supports no comparison

`earnest-scn-550`

- **GIVEN** the coding agent has a linked test that compares every answer and passes only after an unlinked test has run
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 with one `earnest/evidence-failed` error, which says that the requirement's own tests fail when
  they run alone with the saved answers

#### Scenario: Each usual form of a pytest case can compare the answers

`earnest-scn-551`

- **GIVEN** the coding agent has a linked test that compares every saved answer
- **WHEN** it is parametrized over the answers with names that hold them, a method of `unittest.TestCase`, a pytest-bdd step
  or a call of a helper in the test folder, one at a time
- **THEN** each `earnest check` exits 0

### Requirement: The report says what the changed answers showed

`earnest-req-211`

For each requirement whose changed answers were all noticed, `earnest check` SHALL report an `earnest/proof` note at the
answers file, apart from the note about the proof. It SHALL give the number of answers and say that other inputs are untested
and that the note does not show how closely the test compares. Without a comparison, or after a failed one, there SHALL be no
such note.

#### Scenario: A compared model gives two separate notes

`earnest-scn-552`

- **GIVEN** the repo maintainer has a requirement with strong tests that compare its four saved answers, and a judge that
  confirms the model
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** one note says that Lean proved the rule about the model
- **AND** another says that a linked test failed when each of the 4 saved answers was changed, and what that leaves open
- **AND** the requirement is evidenced, the check exits 0 and no message says that the code is proved

### Requirement: Saved evidence holds only for the saved answers

`earnest-req-212`

The key of a requirement's saved evidence SHALL hold a digest of its answers file. If that file changes, goes or
cannot be found because `earnest.toml` is unusable, `earnest lint` SHALL NOT call the requirement evidenced. The key of a
requirement without such a file SHALL stay as it was, in each of these cases.

#### Scenario: An edited answers file ends the saved evidence

`earnest-scn-553`

- **GIVEN** the repo maintainer has an evidenced requirement with a compared model and one without a model
- **WHEN** an answer in the answers file is edited and the CI pipeline runs `earnest lint`
- **THEN** lint gives the first requirement as traced and the second as evidenced
- **AND** both are evidenced again once the answer is restored
