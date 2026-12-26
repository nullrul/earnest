# model-proof Specification

## Purpose

Have Lean check a proved rule about a small model of a requirement, have the judge confirm that the model states the
requirement, and tell the coding agent, the repo maintainer and the CI pipeline exactly what was proved and what was not.

## ADDED Requirements

### Requirement: An incomplete proof folder is an error

`earnest-req-195`

If a requirement in scope has a folder `proofs/<requirement ID>/` where pytest runs, lint and check SHALL report an
`earnest/gap` error at it unless the folder holds `Proof.lean` and a `Model.lean` that starts with a summary comment. The
error SHALL stop a check before any test, and no open task excuses it. Both SHALL exit 2 when `proofs/`, such a folder or
one of its files is a symlink. With an unusable `earnest.toml`, which a check refuses, lint SHALL give no such finding.

#### Scenario: A proof folder without its model, proof or summary is an error

`earnest-scn-510`

- **GIVEN** the coding agent has an open change with an unticked task and a tested requirement with a proof folder
- **WHEN** the folder lacks its model file, lacks its proof file or holds a model file without a summary, one at a time
- **THEN** `earnest lint` and `earnest check` with the change selected each exit 1 with an `earnest/gap` error at the
  requirement that names what to add
- **AND** no test runs and the judge is not asked

#### Scenario: A linked proof folder is refused

`earnest-scn-511`

- **GIVEN** the CI pipeline has a project in which `proofs/`, a proof folder or a model file is a symlink
- **WHEN** it runs `earnest lint` and `earnest check`
- **THEN** each command exits 2 and names the link on stderr

### Requirement: A proof folder names a known requirement

`earnest-req-196`

`earnest lint` and `earnest check` SHALL report each folder in `proofs/` whose name is the ID of no requirement in the
main specs or an open change as an `earnest/orphaned` error. A folder of a requirement outside the selected scope SHALL
give no finding and SHALL NOT be checked. With an unusable `earnest.toml`, which names where `proofs/` is, `earnest lint`
SHALL give no finding about any proof folder.

#### Scenario: A proof folder under an unknown ID is an error

`earnest-scn-512`

- **GIVEN** the coding agent has a proof folder named after a scenario and one named after a requirement that only an
  archived change holds
- **WHEN** the coding agent runs `earnest lint`
- **THEN** each folder is an `earnest/orphaned` error that says to rename or delete it, and lint exits 1

#### Scenario: A proof folder of an open change waits for that change

`earnest-scn-513`

- **GIVEN** the repo maintainer has an open change that adds a requirement, and a proof folder for it without a proof file
- **WHEN** the repo maintainer runs `earnest lint` without a selection
- **THEN** the folder gives no finding
- **WHEN** the repo maintainer runs `earnest lint` with that change selected
- **THEN** the missing proof file is an `earnest/gap` error at the added requirement

### Requirement: A model gives the results that its scenarios state

`earnest-req-197`

Before any test, `earnest check` SHALL have Lean's kernel compute each model's outputs from its definition, never from
compiled code. It SHALL report an `earnest/evidence-failed` error if the model does not compile, the kernel cannot compute
an output, an output differs from its example or the rule accepts a reject. It SHALL do so too if there is no example or no
reject, or if one is computed or names a scenario of another requirement.

#### Scenario: A model that contradicts a scenario example fails its requirement

`earnest-scn-514`

- **GIVEN** the coding agent has a model whose example states the result of a scenario
- **WHEN** the model gives another result for that input and the coding agent runs `earnest check`
- **THEN** the check exits 1 with an `earnest/evidence-failed` error that names the scenario, the input and both results
- **AND** no test runs and the judge is not asked

#### Scenario: Examples and rejects that test nothing fail the requirement

`earnest-scn-515`

- **GIVEN** the repo maintainer has a requirement with a proved model
- **WHEN** its rule accepts a reject, its list of examples or rejects is empty or computed from the model, or an example
  names a scenario of another requirement, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error that says what to change

#### Scenario: A compiled replacement changes no answer of the model

`earnest-scn-516`

- **GIVEN** the coding agent has a proved model file that replaces the compiled code of its model, so that running it
  gives another output than its definition
- **WHEN** an example states the output of the definition and the coding agent runs `earnest check`
- **THEN** the example holds and the note about the proof is in the report
- **WHEN** the example states the output of the replacement instead
- **THEN** the check exits 1 with an `earnest/evidence-failed` error that gives the output of the definition as the model's
  result

#### Scenario: A model that Lean's kernel cannot evaluate is refused

`earnest-scn-536`

- **GIVEN** the coding agent has a model that splits a text with `String.splitOn`, on which Lean's kernel gets stuck
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 with an `earnest/evidence-failed` error that names the input and advises to work on `s.toList`
- **AND** the same model written over `s.toList` gives its answers

#### Scenario: A model of a wrong shape is refused

`earnest-scn-542`

- **GIVEN** the CI pipeline has a project with a proved model
- **WHEN** its model takes or gives a type that is not permitted, `model` or `holds` is no function, a definition is missing
  or no plain `def`, the rule cannot be built or computed, the model takes a name that Earnest needs or `examples` is no
  list of triples, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error at the model file that gives the reason
- **AND** no test runs and the judge is not asked

#### Scenario: A wrong element in a list of the model is refused

`earnest-scn-543`

- **GIVEN** the CI pipeline has a project with a proved model
- **WHEN** an example holds a text where the model takes a `Nat`, an `Int`, a `Bool`, an `Option` or a tuple, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error that names the type at which Lean got stuck
- **AND** no test runs and the judge is not asked

### Requirement: A scenario without an example is a warning

`earnest-req-198`

For each scenario of a requirement with an accepted proof that no example names, `earnest check` SHALL report an
`earnest/unproved` warning that names the scenario. The warning SHALL NOT change the exit code.

#### Scenario: A scenario that no example names is listed

`earnest-scn-517`

- **GIVEN** the repo maintainer has a requirement with two scenarios and a proved model with an example for one of them
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the log holds one `earnest/unproved` warning at the other scenario, which says to add an example
- **AND** an example for that scenario removes the warning and leaves the exit code as it was

### Requirement: Lean's comparator judges each proof

`earnest-req-199`

If a model's examples hold, `earnest check` SHALL have the sandboxed comparator of Lean 4.37.0 judge `Proof.lean` against
the rule that Earnest builds itself: `holds` is true for every input. Nothing in the model file SHALL change what that rule
says. A proof that skips a step, adds an assumption or proves another rule SHALL be an `earnest/evidence-failed` error. An
error of a model or a proof SHALL stop the check before any test, once every model in scope was checked.

#### Scenario: A sound proof is accepted and a skipped one is rejected

`earnest-scn-518`

- **GIVEN** the repo maintainer has a tested requirement with a model of free slots, its proof and an offline judge that
  confirms the model
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** a note says that Lean 4.37.0 proved the rule for every input of the model, and repeats the summary as its
  author's words
- **WHEN** the coding agent replaces a step of the proof with `sorry` and runs `earnest check`
- **THEN** the check exits 1 with an `earnest/evidence-failed` error for the proof and no note about it
- **AND** no test runs and the judge is not asked

#### Scenario: A proof that adds an assumption or proves another rule is rejected

`earnest-scn-519`

- **GIVEN** the coding agent has a model with a sound proof
- **WHEN** the proof file adds an axiom, uses native evaluation, proves a weaker rule under the expected name or lacks the
  theorem, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error that gives the comparator's reason

#### Scenario: A model file cannot bend the rule that is proved

`earnest-scn-535`

- **GIVEN** the coding agent has a wrong model, and a proof of a rule that only looks like the expected one
- **WHEN** the model file redefines `=`, or reads its environment while it compiles and weakens its rule only inside the
  sandbox, one at a time
- **THEN** each `earnest check` exits 1 with an `earnest/evidence-failed` error for the proof and no note about it

#### Scenario: One report names every failed model

`earnest-scn-520`

- **GIVEN** the repo maintainer has three requirements with models: one sound, one with a wrong example and one with a
  rejected proof
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** one report holds the note for the first and an error for each of the other two, and the check exits 1

### Requirement: A proof that cannot be checked ends with exit 2

`earnest-req-200`

With a complete proof folder in scope, `earnest check` SHALL exit 2 before any test and name the cause if Earnest runs as
root, if Lean 4.37.0, its comparator, `git` or `bwrap` is missing, if Lean has another version, if the sandbox does not
start or if the comparator gives no usable report in time. The result SHALL be neither a rejected proof nor a pass. Without
such a folder `earnest check` SHALL NOT look for Lean.

#### Scenario: A missing tool or another Lean version stops the check

`earnest-scn-521`

- **GIVEN** the CI pipeline has a project with a proved model
- **WHEN** `lean`, `git` or `bwrap` is missing, Lean reports another version or Lean has no comparator, one at a time
- **THEN** each `earnest check` exits 2, names the cause on stderr and writes no SARIF log
- **AND** no test runs, the judge is not asked and the assessment stays as it was

#### Scenario: A sandbox that does not start is no verdict on the proof

`earnest-scn-522`

- **GIVEN** the CI pipeline has a proved model and a system that refuses the sandbox its namespace
- **WHEN** the comparator ends with the exit code of a rejected proof, without a readable report or at the time limit, one
  at a time
- **THEN** each `earnest check` exits 2, says that the proof was not checked and reports no rejected proof
- **AND** for the refused namespace stderr says that Ubuntu 24.04 needs an AppArmor profile for `bwrap`, which root loads once

#### Scenario: Root cannot check a proof

`earnest-scn-523`

- **GIVEN** the coding agent works as root in a project with a proved model
- **WHEN** the coding agent runs `earnest check`
- **THEN** it exits 2, says to run as another user and starts no Lean process
- **AND** `earnest lint` still gives its findings

#### Scenario: A project without a model needs no Lean

`earnest-scn-524`

- **GIVEN** the repo maintainer has a tested project without a proof folder and no Lean on `PATH`
- **WHEN** the repo maintainer runs `earnest check`, also as root
- **THEN** the check completes with exit 0 and its report does not mention Lean

### Requirement: A proof file cannot read the project

`earnest-req-205`

`earnest check` SHALL have each `Proof.lean` compiled in a sandbox without a network that hides the project root and the
folder that `HOME` names, and in which only the proof's own build folder can be written. Lean SHALL stay usable when it is
installed below that folder. Other files that the user can read stay readable to the proof. The report and stderr SHALL NOT
repeat what an accepted proof printed while it was compiled.

#### Scenario: A proof file cannot read the project or the home folder

`earnest-scn-534`

- **GIVEN** the CI pipeline has a project and a `HOME` in folders that the comparator's sandbox does not hide by itself, a
  secret text in each, Lean installed below `HOME`, and a sound proof file that prints both texts and a word of its own
- **WHEN** it runs `earnest check`
- **THEN** the note says that the rule is proved, and neither text nor the word is in the SARIF log or on stderr
- **WHEN** the same proof file also fails to compile
- **THEN** the check exits 1 with an error that quotes the comparator's reason with the word, and neither text is in it

### Requirement: A model file is read only in a sandbox

`earnest-req-206`

`earnest check` SHALL compile each `Model.lean` and read the compiled model only in sandboxes without a network that hide
the project root and `HOME`, let it write only throwaway folders and end its processes. A later step SHALL get only the
compiled model, never through a link. The judge, the note and the comparator SHALL get the file as it was before Lean
started. The check SHALL exit 2 if Lean cannot run in the sandbox, or a cover would hide the system or lie in Lean's folder.

#### Scenario: A model file that rewrites itself changes nothing that is shown

`earnest-scn-537`

- **GIVEN** the CI pipeline has a proved model that writes another text over its own file while it compiles
- **WHEN** it runs `earnest check`
- **THEN** the rule is proved, and the note repeats the summary of the project's file
- **AND** the question to the judge holds the project's model file

#### Scenario: A model file leaves no library and no process behind

`earnest-scn-538`

- **GIVEN** the CI pipeline has a proved model that writes a file `Lean.olean` and starts a process that outlives its
  compiler
- **WHEN** it runs `earnest check`
- **THEN** the rule is proved with Lean's own library
- **AND** the process has ended

#### Scenario: A model file cannot read the project or the home folder

`earnest-scn-539`

- **GIVEN** the CI pipeline has a project and a `HOME` in folders that no sandbox hides by itself, a secret text in each,
  and Lean installed below `HOME`
- **WHEN** the model file prints both texts and a word of its own and fails to compile, and the pipeline runs
  `earnest check`
- **THEN** the check exits 1 with an error that quotes the word, and neither text is in the SARIF log or on stderr

#### Scenario: A model that no sandbox can hold is not compiled

`earnest-scn-540`

- **GIVEN** the CI pipeline has a project with a proved model
- **WHEN** the system refuses the model's sandbox, Lean cannot run in it or `HOME` is the root folder, one at a time
- **THEN** each `earnest check` exits 2, reports no rejected model and changes no assessment
- **AND** stderr names the AppArmor profile for the first, repeats Lean's error for the second and advises another `HOME` for
  the third

### Requirement: The report says what was proved and what was not

`earnest-req-201`

For each accepted proof `earnest check` SHALL report an `earnest/proof` note: Lean proved the rule for every input of the
model, which says nothing about the project's code. It SHALL say whether the judge confirmed or refused it, gave no usable answer or was not asked, and end with the summary as its author's words on one line. A later error SHALL
NOT remove it. No message SHALL call the code proved. Text from the summary or Lean SHALL have control characters escaped
and later lines marked.

#### Scenario: A failed test leaves the proof in the report

`earnest-scn-525`

- **GIVEN** the coding agent has a proved model and a bug in the Python code that fails a linked test
- **WHEN** the coding agent runs `earnest check`
- **THEN** the check exits 1 with the failed test and the note about the proof in one report
- **AND** the note says that the judge was not asked, and no message says that the code is proved

#### Scenario: A summary cannot pass for Earnest's own words

`earnest-scn-526`

- **GIVEN** the coding agent has a summary with line breaks, an escape sequence and a sentence that calls the code proved
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the note gives the summary last, in quotes, after the words that name it as its author's description
- **AND** it stays on one line with the escape sequence written out

#### Scenario: Lean's output cannot pass for Earnest's own words

`earnest-scn-541`

- **GIVEN** the CI pipeline has a model that prints an escape sequence and a line that starts with `::warning::`
- **WHEN** the model also fails to compile and the pipeline runs `earnest check`
- **THEN** the error quotes both with the escape sequence written out, and no line on stderr starts with `::`

### Requirement: The judge confirms each model without seeing the code

`earnest-req-202`

After the verdicts and before the mutation checks, `earnest check` SHALL ask the judge about each accepted model, in a
request of its own, whether it states its requirement. The request SHALL hold the statement, the steps of each scenario
under its ID, the model file and its computed outputs, and SHALL NOT hold the code, the tests or the proof. A refusal or
an unusable answer SHALL be an `earnest/evidence-failed` error for that requirement and SHALL NOT stop the check.

#### Scenario: A model that the judge refuses fails only its own requirement

`earnest-scn-527`

- **GIVEN** the repo maintainer has two requirements with proved models, and an offline judge that confirms one and
  refuses the other
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** an `earnest/evidence-failed` error at the refused requirement gives the judge's reason and the cited line of the
  model file
- **AND** the notes say which model was confirmed and which was refused
- **AND** both requirements keep the level that their tests and code earned

#### Scenario: The judge sees the model and never the code

`earnest-scn-528`

- **GIVEN** the coding agent has a proved model and an isolated fake Claude Code
- **WHEN** the coding agent runs `earnest check`
- **THEN** the fake receives one request with the statement, each scenario ID with its steps, the model file and its outputs
- **AND** the request marks each of them as untrusted text and holds no line of the code, the tests or the proof file

#### Scenario: An unusable answer about a model stops nothing

`earnest-scn-529`

- **GIVEN** the CI pipeline has a proved model and a file of canned answers with verdicts and no answer about the model
- **WHEN** it runs `earnest check`
- **THEN** the check exits 1 with an error that says the judge gave no usable answer about the model
- **AND** the mutation checks still run and the assessment is written

### Requirement: A judge answers each question about a model once

`earnest-req-203`

A saved confirmation of a model SHALL count only for the same judge and the same prompt, schema, statement, scenario IDs
with their steps, model file and outputs. Once a completed `earnest check` saved a refusal, no later check in that scope
SHALL ask that judge the same question again or count a confirmation of it, whatever the outputs are then. After a failed request to Claude Code, the
check SHALL send no further question about a model or a mark and SHALL say so for each.

#### Scenario: Only a changed question asks about a model again

`earnest-scn-530`

- **GIVEN** the coding agent has a proved model that a recording offline judge confirmed
- **WHEN** the coding agent repeats `earnest check` unchanged, then after an edit to the code alone
- **THEN** the judge gets no question about the model
- **WHEN** a step of a scenario, the IDs of two examples or the summary change, one at a time
- **THEN** each check asks about the model once

#### Scenario: A refused model wins no second answer

`earnest-scn-531`

- **GIVEN** the coding agent has a model that the judge refused, and a changed model that the same judge confirmed
- **WHEN** the coding agent restores the refused model and runs `earnest check`
- **THEN** the judge is not asked about it, the check exits 1 and the error gives the first answer

#### Scenario: A failed request ends the questions about models and marks

`earnest-scn-532`

- **GIVEN** the CI pipeline has two proved models, a marked surviving mutant, saved verdicts and an isolated fake Claude Code
  that fails the first request about a model
- **WHEN** it runs `earnest check`
- **THEN** the fake receives no request about the second model or the mark, and each of the two says that it was not asked
- **AND** the check exits 1 and saves no refusal

### Requirement: A proved model alone completes no requirement

`earnest-req-204`

`earnest check` SHALL report an `earnest/evidence-failed` error for each requirement with an accepted proof, which says that
nothing has compared the project's code with the model yet. The error SHALL come after the question about the model, stop
nothing and leave the requirement's level as its tests and code earned it.

#### Scenario: A confirmed model without a comparison still fails

`earnest-scn-533`

- **GIVEN** the repo maintainer has a requirement with strong tests, a proved model and a judge that confirms it
- **WHEN** the CI pipeline runs `earnest check`
- **THEN** the only error says that the code was not compared with the model, and the check exits 1
- **AND** the requirement is evidenced, and the note about the proof stands beside the error
