Feature: Checked models
  Lean checks a proved rule about a small model of a requirement, and the judge confirms the model.
  The report says exactly what was proved. It never says that the project's code is.

  @earnest-scn-510
  Scenario: A proof folder without its model, proof or summary is an error
    Given the coding agent has an open change with an unticked task and a tested requirement with a proof folder
    When the folder lacks its model file, its proof file or its summary and the agent runs lint and check, one at a time
    Then each command exits 1 with an error at the requirement that names what to add
    And no test runs and the judge is not asked

  @earnest-scn-511
  Scenario: A linked proof folder is refused
    Given the CI pipeline has a project with a proved model
    When the proof folder's parent, the folder or its model file is a symlink and the pipeline runs lint and check
    Then each command exits 2 and names the link

  @earnest-scn-512
  Scenario: A proof folder under an unknown ID is an error
    Given the coding agent has a proof folder named after a scenario and one after an archived requirement
    When the coding agent runs earnest lint
    Then each of the two folders is an error that says to rename or delete it

  @earnest-scn-513
  Scenario: A proof folder of an open change waits for that change
    Given the repo maintainer has an open change that adds a requirement, and its proof folder without a proof file
    When the maintainer runs earnest lint without and with the change selected
    Then only the run with the change reports the missing proof file, at the added requirement

  @earnest-scn-514
  Scenario: A model that contradicts a scenario example fails its requirement
    Given the CI pipeline has a project with a proved model
    When the model gives another result than its example and the agent runs earnest check
    Then the check fails with an error that names the scenario, the input and both results
    And no test runs and the judge is not asked

  @earnest-scn-515
  Scenario: Examples and rejects that test nothing fail the requirement
    Given the CI pipeline has a project with a proved model
    When its examples or rejects test nothing and the agent runs earnest check, one at a time
    Then each check fails with an error that gives the reason

  @earnest-scn-516
  Scenario: A compiled replacement changes no answer of the model
    Given the coding agent has a proved model file that replaces the compiled code of its model
    When an example states the output of the definition and the agent runs earnest check
    Then the note about the proof is in the report
    When the example states the output of the replacement and the agent runs earnest check
    Then the check fails with an error that gives the output of the definition

  @earnest-scn-536
  Scenario: A model that Lean's kernel cannot evaluate is refused
    Given the coding agent has a model that splits a text with String.splitOn
    When the agent runs earnest check on the model
    Then the check fails with an error that names the input and advises to work on s.toList
    When the agent writes the model over s.toList and runs earnest check
    Then the note about the proof is in the report

  @earnest-scn-542
  Scenario Outline: A model of a wrong shape is refused
    Given the CI pipeline has a project with a proved model
    And a stand-in for Lean, where one is used, refuses its model with <words>
    When its model file has <definition> for <name> and the agent runs earnest check
    Then the check fails with only an error at the model file that says <words>

    Examples:
      | name          | definition                                                        | words                                                                                                                      |
      | model         | def model (_ : Char) : Nat := 0                                   | the type `Char` is not permitted: use Nat, Int, Bool, String, List, Option and tuples                                      |
      | model         | def model (_ : Nat) : Float := Float.ofNat 0                      | the type `Float` is not permitted: use Nat, Int, Bool, String, List, Option and tuples                                     |
      | model         | def model : Nat := 0                                              | `model` is no function: give it one input                                                                                  |
      | holds         | def holds : Bool := true                                          | `holds` is no function                                                                                                     |
      | inputs        | def input : List Nat := []                                        | `inputs` is missing or no plain `def`: define it                                                                           |
      | model         | opaque model : Nat → Nat                                          | `model` is missing or no plain `def`: define it                                                                            |
      | model         | unsafe def model (n : Nat) : Nat := n                             | `model` is no plain definition: define it for fixed types                                                                  |
      | model         | def model.{u} (_ : PUnit.{u}) : Nat := 0                          | `model` is no plain definition: define it for fixed types                                                                  |
      | holds         | def holds (_ : Nat) (_ : String) : Bool := true                   | the rule `holds input (model input) = true` cannot be built, so check the types and leave the name `rule` free             |
      | rule          | def rule : Nat := 0                                               | the rule `holds input (model input) = true` cannot be built, so check the types and leave the name `rule` free             |
      | holds         | def holds (_ _ : Nat) : Bool := ("a,b".splitOn ",").length == 2   | Lean's kernel cannot compute the rule for [1,0]                                                                            |
      | earnest.check | def earnest.check : Nat := 0                                      | Lean's kernel cannot compute the model for 1: work on `s.toList` in place of a text `s`, or simplify it (refused by the kernel) |
      | examples      | def examples : Nat := 1                                           | stuck at a List                                                                                                            |
      | examples      | def examples : List (Nat × Nat × Nat) := [(3, 1, 1)]              | stuck at a List                                                                                                            |

  @earnest-scn-543
  Scenario Outline: A wrong element in a list of the model is refused
    Given the CI pipeline has a project with a proved model
    And a stand-in for Lean, where one is used, refuses its model with <words>
    When its model works on <type>, its example gives texts there and the agent runs earnest check
    Then the check fails with only an error at the model file that says <words>

    Examples:
      | type      | words              |
      | Nat       | stuck at a Nat     |
      | Int       | stuck at an Int    |
      | Bool      | stuck at a Bool    |
      | Option Nat | stuck at an Option |
      | Nat × Nat | stuck at a tuple   |

  @earnest-scn-517
  Scenario: A scenario that no example names is listed
    Given the CI pipeline has a project with a proved model
    When the pipeline runs earnest check without and with an example for the second scenario
    Then only the first report warns at that scenario to add an example, and the exit codes are the same

  @earnest-scn-518
  Scenario: A sound proof is accepted and a skipped one is rejected
    Given the CI pipeline has a project with a proved model
    When the agent runs earnest check on the model
    Then the note says that Lean 4.37.0 proved the rule for every input and repeats the summary
    When the coding agent replaces a step of the proof with sorry and runs earnest check
    Then the check fails with an error for the proof and no note about it
    And no test runs and the judge is not asked

  @earnest-scn-519
  Scenario: A proof that adds an assumption or proves another rule is rejected
    Given the CI pipeline has a project with a proved model
    When the proof adds an axiom, runs native code, proves a weaker rule or lacks the theorem, one at a time
    Then each check fails with an error at the proof file that gives the reason

  @earnest-scn-535
  Scenario: A model file cannot bend the rule that is proved
    Given the CI pipeline has a project with a proved model
    When a wrong model redefines the equals sign or weakens its rule inside the sandbox, one at a time
    Then each check fails with an error at the proof file that gives the reason

  @earnest-scn-520
  Scenario: One report names every failed model
    Given the repo maintainer has one sound model, one with a wrong example and one with a rejected proof
    When the agent runs earnest check on the model
    Then one report holds the note for the first and an error for each of the other two

  @earnest-scn-521
  Scenario: A missing tool or another Lean version stops the check
    Given the CI pipeline has a project with a proved model
    When a tool is missing, Lean has another version or Lean has no comparator, one at a time
    Then each check exits 2, names the cause and changes nothing
    And no test runs and the judge is not asked

  @earnest-scn-522
  Scenario: A sandbox that does not start is no verdict on the proof
    Given the CI pipeline has a project with a proved model
    When the sandbox is refused, the report is unreadable or the time runs out, one at a time
    Then each check exits 2, names the cause and changes nothing
    And each says that the proof was not checked

  @earnest-scn-523
  Scenario: Root cannot check a proof
    Given the coding agent works as root in a project with a proved model
    When the agent runs earnest check on the model
    Then it exits 2, says to run as another user and starts no Lean process
    And earnest lint still gives its findings

  @earnest-scn-524
  Scenario: A project without a model needs no Lean
    Given the repo maintainer has a tested project without a proof folder and no Lean on PATH
    When the maintainer runs earnest check as an ordinary user and as root
    Then both checks exit 0 and do not mention Lean

  @earnest-scn-534
  Scenario: A proof file cannot read the project or the home folder
    Given the CI pipeline has a secret in the project and in HOME, and a sound proof file that prints both and a word
    When the agent runs earnest check on the model
    Then the note about the proof is in the report
    And neither secret nor the word is in the report or on stderr
    When the same proof file also fails to compile and the agent runs earnest check
    Then the error quotes the word and holds neither secret

  @earnest-scn-537
  Scenario: A model file that rewrites itself changes nothing that is shown
    Given the CI pipeline has a project with a proved model
    When the model writes another text over its own file while it compiles and the agent runs earnest check
    Then the note about the proof is in the report
    And the note and the question to the judge hold the project's model file

  @earnest-scn-538
  Scenario: A model file leaves no library and no process behind
    Given the CI pipeline has a project with a proved model
    When the model writes a false library and starts a process while it compiles and the agent runs earnest check
    Then the note about the proof is in the report
    And the process has ended

  @earnest-scn-539
  Scenario: A model file cannot read the project or the home folder
    Given the CI pipeline has a secret in the project and in HOME, and a sound proof file that prints both and a word
    When the model file prints both and the word and fails to compile and the agent runs earnest check
    Then the error quotes the word and holds neither secret

  @earnest-scn-540
  Scenario: A model that no sandbox can hold is not compiled
    Given the CI pipeline has a project with a proved model
    When the system refuses the model's sandbox, Lean cannot run in it or HOME is the root folder, one at a time
    Then each check exits 2, names the cause and changes nothing
    And no test runs and the judge is not asked

  @earnest-scn-541
  Scenario: Lean's output cannot pass for Earnest's own words
    Given the CI pipeline has a project with a proved model
    When the model prints an escape sequence and a line for the CI log and fails to compile
    Then the error quotes both behind a mark on a line of its own

  @earnest-scn-525
  Scenario: A failed test leaves the proof in the report
    Given the CI pipeline has a project with a proved model
    When the Python code has a bug and the agent runs earnest check
    Then the report holds the failed test and the note, which says that the judge was not asked
    And no message says that the code is proved

  @earnest-scn-526
  Scenario: A summary cannot pass for Earnest's own words
    Given the coding agent has a summary with line breaks, an escape sequence and a claim that the code is proved
    When the agent runs earnest check on the model
    Then the note ends with the summary in quotes, on one line, as its author's description

  @earnest-scn-527
  Scenario: A model that the judge refuses fails only its own requirement
    Given the repo maintainer has two proved models, and the judge confirms one and refuses the other
    When the agent runs earnest check on the model
    Then the error at the refused requirement gives the judge's reason and the cited line of the model file
    And the notes say which model was confirmed and both requirements stay evidenced

  @earnest-scn-528
  Scenario: The judge sees the model and never the code
    Given the coding agent has a proved model and an isolated fake Claude Code
    When the agent runs earnest check with the fake
    Then one request holds the statement, each scenario with its steps, the model file and its outputs, as untrusted text
    And it holds no line of the code, the tests or the proof file

  @earnest-scn-529
  Scenario: An unusable answer about a model stops nothing
    Given the CI pipeline has a proved model and canned answers without one about the model
    When the agent runs earnest check on the model
    Then the check fails with an error that says the judge gave no usable answer
    And the mutation checks ran and the assessment is written

  @earnest-scn-530
  Scenario: Only a changed question asks about a model again
    Given the coding agent has a proved model that the judge confirmed
    When the agent repeats the check unchanged and after an edit to the code
    Then the judge gets no question about the model
    When a step, the IDs of two examples and the summary change, with a check after each
    Then each check asks about the model once

  @earnest-scn-531
  Scenario: A refused model wins no second answer
    Given the coding agent has a model that the judge refused, and a changed one that it confirmed
    When the agent restores the refused model and runs earnest check
    Then the judge is not asked about it and the error gives the first answer

  @earnest-scn-532
  Scenario: A failed request ends the questions about models and marks
    Given the CI pipeline has two proved models, a marked surviving mutant, saved verdicts and a fake that fails
    When the agent runs earnest check with the fake
    Then the fake gets one request, and the second model and the mark each say that they were not asked about
    And the check exits 1 and saves no refusal

  @earnest-scn-533
  Scenario: A confirmed model without a comparison still fails
    Given the CI pipeline has a project with a proved model
    When the agent runs earnest check on the model
    Then the only error says that the code was not compared with the model
    And the requirement is evidenced and the note stands beside the error
