# Architecture

The actors and the success criteria ([SC1](../proposal.md#sc1) through [SC9](../proposal.md#sc9)) are defined in
[proposal.md](../proposal.md). File paths and sizes are in [structure.md](structure.md).

## Use cases

| Actor | Use case | Command | Criteria |
| --- | --- | --- | --- |
| Repo maintainer | Approve a model, its rule, its examples and its inputs | Paste the line that `earnest lint` prints | [SC2](../proposal.md#sc2), [SC3](../proposal.md#sc3) |
| Coding agent | Learn why a proof is refused, and correct it | `earnest check` | [SC1](../proposal.md#sc1) |
| Coding agent | Learn that the code or its test does not follow the model | `earnest check` | [SC4](../proposal.md#sc4), [SC5](../proposal.md#sc5), [SC6](../proposal.md#sc6) |
| CI pipeline | Refuse stale approvals without Lean | `earnest lint` | [SC2](../proposal.md#sc2) |
| CI pipeline | Repeat the proof and the comparison | `earnest check` | [SC7](../proposal.md#sc7), [SC8](../proposal.md#sc8) |

## Domain terms

| Term | Meaning and rules |
| --- | --- |
| Model file | The Lean file that a person approves. It defines the names in [D4](#d4) and may import only what the Lean release ships. |
| Rule | `holds input (model input) = true` for every input. Earnest writes this theorem, never the author of the proof. |
| Example | A pair of an input and an output. The rule must accept each pair in `accepts` and reject each one in `rejects`. Each list holds at least one pair. |
| Proof file | The Lean file with the proof of the rule. Anyone may write it, so it counts as untrusted. |
| Answer | The model's output for one input of the approved list. |
| Answers file | All answers with their inputs, written by Earnest and kept in the project for the tests to read. |
| Approval | A line in the requirement's text that names one fingerprint ([D5](#d5)). Only a person writes it. |
| Permitted axioms | `propext`, `Quot.sound` and `Classical.choice`, the three standard assumptions of Lean. The list is a constant of Earnest. |
| Changed-answer run | One run of the requirement's own linked tests in a private copy whose answers file has one swapped answer. |

### Invariants

1. Nothing in the approved file or the proof file runs before the approval is current.
2. A requirement that asks for a proof passes only in a check that accepted its proof, found its answers file exact and
   saw a linked test fail on each swapped answer.
3. A proof never replaces a test: the word `proof` alone in a `Needs:` line is an error.
4. No message says that code is proved.

## Context

```mermaid
flowchart LR
  maintainer["Repo maintainer"]
  agent["Coding agent"]
  ci["CI pipeline"]
  earnest["earnest"]
  repo[("Project: specs, code, tests, proof files")]
  lean["Installed Lean release with its comparator"]
  runners["pytest or Jest"]
  maintainer -- "approves the model" --> repo
  agent -- "writes proof, code and tests" --> repo
  maintainer --> earnest
  agent --> earnest
  ci --> earnest
  earnest -- "reads, writes the answers file" --> repo
  earnest -- "asks, only when a requirement needs a proof" --> lean
  earnest --> runners
```

## Containers

```mermaid
flowchart LR
  subgraph machine["Developer machine or CI runner"]
    cli["Earnest command"]
    tree[("Project root")]
    record[("Assessment record")]
    model["Private folder: approved model only"]
    judge["Private Lean project: model, proof, generated files"]
    sandbox["Lean's sandbox around build and export"]
    copies[("Private project copies, one swapped answer each")]
  end
  cli --> tree
  cli --> record
  cli -- "runs the approved model" --> model
  cli -- "starts the comparator" --> judge
  judge --> sandbox
  cli -- "runs the linked tests" --> copies
```

## Components

```mermaid
flowchart TD
  command["Command surface"] --> reader["Spec reader"]
  command --> gate["Proof gate (new)"]
  gate --> lean["Lean release"]
  command --> measure["Runners and coverage"]
  command --> swaps["Answer check (new)"]
  swaps --> measure
  command --> judge["Judge"]
  command --> mutation["Mutation checks"]
  gate --> reporter["Reporter"]
  swaps --> reporter
  mutation --> key["Evidence key"]
  gate -. "file digests" .-> key
```

## Layers

| Layer | Job | May call |
| --- | --- | --- |
| Command surface | Order the steps and stop on the first unmet one | Every layer below |
| Proof gate (new) | Compare the approval, run the approved model, have the proof judged | Lean release, process helper, finding types |
| Answer check (new) | Swap answers and decide what each run showed | Runners, project copies, finding types |
| Runners | Run selected cases in a copy and say how each one failed | pytest, Jest |
| Evidence | Bind saved mutation results to the proof files | Files |
| Spec reader | Read the word `proof` and the approval line | Index types |

The proof gate and the answer check share one module, because neither is useful alone. No layer only passes a call along.

## Data flow: one check with a proof

```mermaid
flowchart TD
  start["Lint: specs, links, approval fingerprints"] --> current{"Every needed approval current?"}
  current -- no --> stop["Report and exit nonzero"]
  current -- yes --> run["Run the approved model on its examples and inputs"]
  run --> examples{"Examples hold and the kernel confirms each answer?"}
  examples -- no --> stop
  examples -- yes --> proof["Comparator judges the proof file"]
  proof --> sound{"Accepted?"}
  sound -- no --> stop
  sound -- yes --> file{"Answers file exact?"}
  file -- no --> write["Write the answers file"] --> stop
  file -- yes --> tests["Original pytest and Jest runs"]
  tests --> passed{"Every mandatory case passed?"}
  passed -- no --> stop
  passed -- yes --> swaps["Run the linked tests once for each swapped answer"]
  swaps --> compared{"An assertion failed each time?"}
  compared -- no --> stop
  compared -- yes --> rest["Judge, mutation checks, record"]
```

The step order gives cheap answers first and saves judge calls. The proof is reported before the tests run, so a planted
bug leaves both facts in one report ([SC4](../proposal.md#sc4)).

## Interfaces

### In a spec

```markdown
### Requirement: Remaining capacity

`shop-req-12`

The counter SHALL return the free slots, and zero when it is full or over capacity.

Needs: utest, proof

**Approved**: shop-req-12 at 0123456789abcdef0123456789abcdef, the four examples match the scenarios
```

The lines `Needs:` and `**Approved**` are key lines, which the judge's question already leaves out. Adding them to a
requirement therefore keeps its valid verdicts.

### In the model file

This example has not been compiled, because this design was written without Lean:

```lean
def model : Nat × Nat → Nat
  | (capacity, occupied) => capacity - occupied

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def accepts : List ((Nat × Nat) × Nat) := [((5, 2), 3), ((5, 5), 0)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0), ((5, 5), 1)]
def inputs : List (Nat × Nat) := [(5, 2), (5, 5), (5, 6), (0, 0)]
```

The proof file starts with `import Model` and proves the theorem that Earnest writes into its own file:

```lean
theorem rule : ∀ input, holds input (model input) = true
```

### Answers file

```json
{
  "answers": [
    { "input": [5, 2], "output": 3 },
    { "input": [5, 5], "output": 0 }
  ]
}
```

Inputs and outputs can hold natural numbers, integers, booleans, text, lists, optional values and tuples. A whole number
outside ±(2^53 - 1) is refused: `JSON.parse` would round it, so a TypeScript bug that rounds the same way could pass.
Such a model gives the number as text. Decimal numbers are refused too, and so is a type with two values that have the same
JSON, such as an optional value inside another one.

### Operations

| Operation | Component | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Read the need and the approval | Spec reader | Requirement text | A flag and the approval lines on the item | Read only |
| Compare approvals | Proof gate | Items, model files | Gaps that print the current fingerprint | Read only |
| Run the model | Proof gate | Approved model file | Example results and confirmed answers | Runs Lean in a private folder |
| Judge the proof | Proof gate | Model and proof files | Accepted, or the comparator's reason | Runs the comparator in a second private folder |
| Compare the answers file | Proof gate | Confirmed answers | Nothing, or a finding | Writes the answers file when it differs |
| Check each answer | Answer check | Original results, linked cases, answers | Nothing, or a finding for each ignored input | Runs tests in private copies |
| Bind saved results | Evidence | Approval, model, proof and answers files | One more part of the evidence key | Read only |

### Findings

| Problem | Rule and level | Command | Criteria |
| --- | --- | --- | --- |
| No model file, no approval, a stale one or more than one | `earnest/gap`, error; `earnest/pending` for an unfinished selected change | lint, check | [SC2](../proposal.md#sc2) |
| An approval line or a folder `proofs/<requirement ID>/` for a requirement in scope that does not ask for a proof | `earnest/gap`, error, never pending | lint, check | [SC2](../proposal.md#sc2) |
| `proof` without a test kind, or a malformed approval line | `earnest/near-miss`, error | lint, check | [SC2](../proposal.md#sc2) |
| An example disagrees or is computed, a list is empty or the kernel cannot confirm an answer | `earnest/evidence-failed`, error | check | [SC3](../proposal.md#sc3) |
| The comparator rejects the proof, or the proof file is missing | `earnest/evidence-failed`, error | check | [SC1](../proposal.md#sc1) |
| The answers file differs, and is now written | `earnest/evidence-failed`, error | check | [SC7](../proposal.md#sc7) |
| No linked test failed an assertion after an answer was swapped | `earnest/evidence-failed`, error | check | [SC6](../proposal.md#sc6) |
| The rule is proved about the model | `earnest/proof` (new), note | check | [SC1](../proposal.md#sc1), [SC4](../proposal.md#sc4) |
| A linked test failed when each saved answer was swapped | `earnest/proof` (new), note | check | [SC4](../proposal.md#sc4), [SC5](../proposal.md#sc5) |

The two notes read, for example:

- "Lean 4.37.0 proved the approved rule for every input of the model in `proofs/shop-req-12/Model.lean`. This says nothing
  about the project's code."
- "A linked test of `shop-req-12` failed when each of the 4 saved answers of the model was swapped. Other inputs are
  untested, and this does not show how closely the test compares."

### Exit codes, levels and the record

- Exit 1 for each error above, like any unmet mandatory evidence. Exit 2 when Lean, its comparator, `git` or the sandbox is missing,
  Lean has another version, the sandbox cannot start ([D6](#d6)) or Earnest runs as root: the check could not run, as for a missing mutmut or Node.
- The levels stay untraced, traced, judged and evidenced. A requirement without a current approval is untraced. An unmet
  proof stops the check before the judge, so its requirement cannot rise above traced.
- The record stays at version 4. The evidence key of a requirement that asks for a proof gains a `proof` part (new) with the
  approval and the digests of its three files. Lint recomputes it from the files, so an edit to any of them withdraws the
  evidenced level. The keys of all other requirements stay byte for byte the same.

## Runtime and permissions

- Lint only reads files. It needs no Lean and cannot say that a proof holds.
- Check writes one file into the project besides its record: the answers file, only when the approval is current and the
  proof was accepted. It then ends with exit 1, because the tests must be run against the new file. A supervised attempt
  sees that as changed inputs and stays incomplete.
- Lean starts only for a requirement that asks for a proof. Its environment holds `PATH`, `HOME` and the locale, so no
  `LAKE_`, `LEAN_` or `COMPARATOR_` variable of the caller reaches it. `PATH` still selects `lean`, `bwrap`, `git` and `env`,
  so whoever controls it is trusted.
- Earnest never downloads Lean, and never passes `--inadvisably-no-sandbox`.
- The approved model runs outside the sandbox, as project tests do. The proof file is untrusted, so it is built only
  inside the comparator's sandbox, and nothing built there is run afterwards.
- Each step stops after the 900 seconds that every Earnest process gets.

## What can still pass falsely

1. A person approves a model or a rule that is wrong or too weak. The examples catch only what they mention.
2. A linked test compares the answers with something other than the real code: copied values, a digest of the file or a
   second implementation. Earnest sees that an assertion failed, not what it compared. Each linked test must still run
   production code, and the judge and the reviewer read the test.
3. The code is wrong on an input that is not in the list. Fixed inputs make the result repeatable and never try
   anything new.
4. An agent writes the approval itself. That only a person approves is a convention, as for equivalence marks. The line
   and its author are visible in the pull request.
5. A test compares loosely: only a part of a structured answer, only whether it is zero, only its sign, or within a
   tolerance. With the answers 3, 0, 0 and 0, `assert bool(code(x)) == bool(answer)` fails on every swap, yet code that
   returns 99 for 3 passes. The swap shows that the answer matters, not that the comparison is exact.
6. The approved model file hides something from its reader. It can redefine notation, macros or instances, so that its rule
   means something else than it seems to. [D4](#d4) limits this to the file itself and what a person reads there.
7. A flaky test fails by chance in a swapped run. The two runs with the untouched file make that less likely, not
   impossible.
8. One edit removes the word `proof`, the approval line and the proof folder together. Nothing is left to notice, as
   when a whole requirement is deleted, and only the reviewer of the diff sees it.
9. Lean, its kernels, its sandbox or the installed copy of it is faulty, or `PATH` names a false copy. Earnest checks the
   reported version, not the files.

A crash on a changed answer, a leftover result, a missing tool, a hand-edited answers file and
a compiled replacement of a Lean function are not on this list, because the decisions below refuse them.

## Decisions

### D1

The promise is "a rule about a Lean model is proved, and the project's Python or TypeScript code is tested against
that model". Earnest may check a model and a theorem of any user. This replaces the earlier rule that limited Lean to the
capacity counter, proved against the running Lean program. The owner chose it on 2026-12-25 at 11:58 UTC ("Yes, write
the design").

Alternatives it beat: translating the user's function into Lean, which proves a translation that nobody has shown to
behave like the code. Generating the user's code from Lean, which makes users replace their code. Keeping the
example only, which offers users nothing.

### D2

A requirement opts in with the word `proof` in its `Needs:` line, always beside `utest` or `itest`. The spec reader turns
the word into a flag of its own. The list of test kinds stays as it is, because that list also defines the test tags:
adding the word there would create a `[proof->…]` tag and demand a linked test of that kind.

Deleting the word must not drop the demand in silence. An approval line or a proof folder that is left behind is therefore an
error, in lint too.

Alternatives it beat: a third test kind, for that reason. A setting in `earnest.toml`, which holds no evidence rule.
Asking for a proof wherever a model file exists, because deleting the file would then drop the demand in silence.

### D3

Each such requirement has the folder `proofs/<requirement ID>/` inside the folder where pytest runs, which is the project
root unless `earnest.toml` names another. It holds the model file, the proof file and the answers file.
`proofs/`, this folder and its three files must be real, not symlinks. Lint and check refuse a link before they read or write
through it, as `_refuse_symlink` does for the record.

The mutation run copies the entries of the test folder into a `mutants` folder one level deeper and runs the tests there.
A test that finds the answers relative to its own file keeps working only if both lie in the test folder. Jest runs from
the root of a whole copy, so any folder suits it.

Alternatives it beat: a folder beside `openspec/`, which breaks the mutation run of a project with a named test folder.
`.earnest/`, which no private copy contains. A path in the approval line, which is one more thing to validate.

### D4

The model file defines `model`, `holds`, `accepts`, `rejects` and `inputs`, and Earnest writes the theorem from the first two.
`holds` answers with a boolean, so Earnest can run the same rule on the examples that the proof is about. At least one
example of each kind is required: a rule that is always true fails on the rejected one. A person takes the examples from the
requirement and its scenarios, without looking at the model's answers, which exist only after the approval. The examples are
literal pairs. A list that is computed, above all from `model`, is refused, because it would agree with any model.

The comparator trusts everything that the statement file imports, and that file imports the model. Notation, a macro or an
instance in the model file could thus change what Earnest's own text means. Earnest should therefore build the theorem and the
kernel checks as Lean terms over the full names of the five definitions, from a program that loads the compiled model
without taking over its syntax, and compare the statement file's compiled theorem with that term. Parsing generated text
after the import is the fallback only if the first trial shows that hostile model files cannot bend it.

Alternatives it beat: a free theorem, where Earnest could neither run an example nor notice a statement that is true for no
interesting reason. Examples as separate Lean theorems, which would need a rule for finding and counting them.

### D5

A person approves with `**Approved**: <requirement ID> at <fingerprint>, <reason>` in the requirement's text, above the
first scenario. It follows the exact rules of the `**Equivalent**` line: 32 hex digits, a reason with a word of its own,
the ID of the requirement it stands under, and nothing before it that could hide it from a reader. It is kept apart
from the marks, whose readers would otherwise take it for an equivalence mark. No judge confirms it.

The fingerprint covers the requirement's ID, its statement and scenarios as the judge reads them, the scenario IDs, the
bytes of the model file, the permitted axioms, the Lean version with its commit, and a rule number that Earnest
raises when its generated Lean text changes meaning. The axioms and the version are constants of Earnest, so lint needs no Lean. A model file can import only what the pinned Lean release ships, because
it is run in a folder without any other project file. Its imports are therefore covered by the version. A wording edit voids the
approval on purpose: only a person can say whether the model still fits. The proof and the answers stay out, so an agent can
repair a proof without a new approval.

The gap that lint prints holds the line with `<reason>` in place of the reason, which the reader refuses. Neither Claude
nor another agent replaces it.

Alternatives it beat: a separate approval file, which hides the approval from a reader of the requirement. A judge's
confirmation, which would let a model approve what a person has to.

### D6

`lake comparator --paranoid --json` judges the proof. For each run Earnest makes a fresh private folder with the two
files under their fixed names, a generated statement file whose proof is `sorry`, a Lake configuration without
dependencies, its manifest and the comparator's configuration. It accepts only exit 0 together with a report that says
`accepted`, `sandboxed` and the expected configuration.

Exit 1 alone does not say that the proof is bad. In 4.37.0 `sandboxed` means only that a `bwrap` program was found. When the
system refuses the namespace, the first sandboxed step, `resolve_dependencies`, fails and the exit code is 1. Earnest
therefore reads the steps of the report. The proof is rejected only when the first failed step builds or exports the
solution, compares the statements, checks the axioms or runs a kernel. The export counts because a proof file
without the theorem may fail only there. An earlier failure, exit 2 or an unreadable report means that the check could not run.

The comparator compares the statement and every definition it uses with the trusted copy, permits only the listed axioms, and
replays the proof with several independent kernels. That refuses `sorry`, native evaluation, an added axiom, changed
notation and a theorem that never met the kernel. Its manual requires a trusted configuration, a clean build, the sandbox and
an unprivileged user. Earnest provides the first two, relies on the default for the third and refuses to run as root.

Alternatives it beat: today's `#print axioms`, which the Lean manual shows being fooled by a proof that skips the
kernel. Searching the proof for forbidden words, which a macro defeats. A mode without the sandbox, which would run
untrusted code with the user's rights.

### D7

Lean's kernel confirms each answer. Earnest first runs the compiled model to obtain the outputs, then has Lean check, by
evaluation in the kernel, that `model` gives exactly these outputs, that `holds` accepts every accepted example and that it
rejects every rejected one. The kernel knows only the definition that the theorem is about. An `implemented_by` or
`extern` replacement that changes an answer therefore fails the check, and one that changes nothing does no harm.

A model that the kernel cannot evaluate in time is refused, which can cost a user a rewrite and never gives a false pass.

Alternatives it beat: refusing the words `implemented_by`, `extern` and `native_decide` in the model file, as first planned. A list
of forbidden words misses the next one, such as `csimp`, and a macro can hide any of them.

### D8

For each answer Earnest makes a private copy of the project, replaces that one output with the next different output of the same
file, and runs only the requirement's own linked cases. It picks them, and reads their results, by test function in pytest and by
file and position in Jest, never by case name, because a name built from the file changes with the swapped answer. At least
one of them must fail in its body because an assertion failed. If pytest and Jest both hold linked cases, this must happen in each, or a compared Python function could hide an
uncompared TypeScript one. The same cases also run with the untouched file before the first and after the last swap, and must pass both
times. So a list of N inputs costs N + 2 runs in each of the two that is used.

- The swapped value is itself an output of the model, so its form is always valid. A model whose inputs all give the same
  output is refused, and the finding asks for another input.
- An assertion is what Jest runs already report as one. In pytest it is an `AssertionError` or a call of `pytest.fail` in the
  test's call phase whose innermost frame in the project lies in a test file, by the same rule as for Jest: a linked test file
  or a file in a test folder. An `assert` inside production code is a crash. Today the pytest observer reports only that
  a phase failed, so it gains that one fact.
- A crash, a failed fixture, a timeout or a case that did not run shows nothing. If no assertion failed, the requirement fails and the
  finding names the crash. A run that pytest or Jest cannot finish stops the check with exit 2.
- The runs with the untouched file refuse a test that passes only together with other tests. They also make a flaky test less
  likely to pass, but one that fails by chance only in the swapped runs still counts.

Mutation testing cannot replace this. It breaks the code and accepts a catch by any linked test, so it does not show that the
comparison caught anything.

Alternatives it beat: an invented value, such as the output plus one, which can be impossible for the test to read and then
crashes it. Changing all answers in one run, which shows only that one of them was compared. Swapping
every answer with every other one, which multiplies the runs for little.

### D9

The proof and the answer check are mandatory evidence. They run in every check, before the judge, and a failure stops the check like a
failed linked test. Nothing is reused between checks, so nothing can be stale. The saved mutation result
is bound to the approval and the three files, because lint shows it without running anything.

Judge verdicts stay valid when the answers or the approval change. The judge sees the requirement, the code and the tests, and the
answers file is part of none of them.

Alternatives it beat: a fifth level, which would change the percentages of every project. A saved proof result, which
needs its own rules for staleness. Running after the judge, which spends model calls on a requirement that fails anyway.

### D10

Earnest pins one Lean release, 4.37.0, as it pins 4.19.0 today. The comparator ships with Lean since 4.35.0. Release
4.37.0 (2026-12-14) adds the report that [D6](#d6) relies on, and its `--paranoid` runs five checkers besides Lean's own kernel.
Earnest asks the installed `lean` for its location and version from an empty private folder, so that no `lean-toolchain` file
of the project selects another one, and then calls the tools of that installation by absolute path.
A later pin makes every approval stale, so it needs a reason. Release 4.38 is the likely next one: it brings the sandbox to macOS,
and its candidate drops two of the bundled checkers for the time being.

Alternatives it beat: any release from 4.35 on, because the same approval would then mean different things on two machines.
Keeping 4.19.0 with the separate comparator tool, which its authors have archived.

### D11

The capacity counter becomes an ordinary example project, with a small Python function, a model file, a proof and linked
tests. The code, tests and requirements that exist only for it go in the same change.
[What the capacity code becomes](structure.md#what-the-capacity-code-becomes) names each one.

Alternatives it beat: keeping both, which leaves two ways to check a proof and 1,269 lines that serve one example. Removing the
example first, which would leave the retired requirements without a successor for a while.

## Risks

- **Sandbox.** The comparator needs `git`, `bubblewrap` and either unprivileged user namespaces or a `bwrap` installed setuid
  root. Some containers and hardened systems refuse these. The comparator itself then ends with exit 1, like for a bad
  proof. Earnest tells the two apart by the failed step ([D6](#d6)) and ends with exit 2. Neither is a pass. Project cloud sessions run as root and so cannot run the real
  proof. The stand-in does not replace the refusal to run as root, so the scenarios that reach a verdict run only as another
  user, as in GitHub CI. In a root session they are skipped and say so.
- **Time.** Each check repeats the proof and N + 2 test runs for each such requirement. The first real measurement comes with
  changes 1 and 2. The README then says how many inputs are sensible.
- **Download.** Lean is large, about 600 MB by the plan's own sources, which could not be checked again here.
- **Value.** For a simple rule a property-based test says almost as much. The README says so, and recommends a
  proof where the rule itself is subtle.

## Facts and their sources

Read on 2026-12-25 from the files behind the Lean manual and from Lean's source at the named releases:

- [Validating a Lean proof](https://github.com/leanprover/reference-manual/blob/main/Manual/ValidatingProofs.lean): the
  challenge and solution files, `--paranoid` for unreviewed AI-written proofs, and what remains to be trusted.
- [Lake's help text at 4.37.0](https://github.com/leanprover/lean4/blob/v4.37.0/src/lake/Lake/CLI/Help.lean): options,
  configuration, exit codes, the JSON report, its requirements, and Linux only.
- [The comparator's source at 4.37.0](https://github.com/leanprover/lean4/blob/v4.37.0/src/lake/Lake/CLI/Check.lean): the
  steps, what `sandboxed` means, the exit codes and the need for `git`.
- [Release notes of 4.35.0](https://github.com/leanprover/reference-manual/blob/main/Manual/Releases/v4_35_0.lean),
  [4.37.0](https://github.com/leanprover/reference-manual/blob/main/Manual/Releases/v4_37_0.lean) and
  [the 4.38.0 candidate](https://github.com/leanprover/reference-manual/blob/main/Manual/Releases/v4_38_0.lean): when the
  comparator, its report, the macOS sandbox and the changed set of checkers arrived.

Not verified, because no Lean was available and the download pages were not reachable: the sizes and digests of the
release files, whether CI runners allow the sandbox, and any Lean text in this design.

## Open questions

| Question | Owner | When to settle |
| --- | --- | --- |
| Can a proof file read the user's home folder or reach the network from the sandbox, or make `elan` fetch a toolchain, and can what it reads reach the report? | Builder of change 1 | First task of change 1 |
| Does the generated Lean text compile, does the kernel confirm answers of each permitted type, and which manifest does Lake accept? | Builder of change 1 | First task of change 1, with the real release, before any other code |
| Can a hostile model file bend Earnest's theorem or kernel checks? Try one that redefines `=`, `∀`, `true`, the commands and the instances that Earnest uses, and one with computed examples. | Builder of change 1 | First task of change 1 |
| Does the comparator's sandbox start on the CI runner, and what does the runner need for it? | Builder of change 1 | First task of change 1 |
| How long do the proof and the swapped answers take, and how many inputs should the README recommend? | Builder of change 2 | Measured on the exit scenario of change 2 |
| Is 4.38.0 stable by then, and worth the pin for macOS? | Owner | With the download approval |

If the kernel cannot confirm the answers of ordinary models, stop and bring [D7](#d7) back to the owner. A list of
forbidden words is weaker and is no silent substitute.

## Open approvals

The owner has answered none of these yet:

| Approval | Why it is needed | Blocks |
| --- | --- | --- |
| Approve building, after reviewing this design | The owner's card says "Nothing gets built or downloaded yet", and the owner has seen none of these files | `lean-proofs-1-approved-proof`, and so every build change |
| Download Lean 4.37.0 in CI and on developer machines, and install `bubblewrap` in CI | The owner's approval says that nothing gets downloaded yet, and Lean 4.19.0 has no comparator | The real proof run of change 1, and so its archive |
| Retire the requirements [earnest-req-31](/openspec/specs/capacity-contract/spec.md#requirement-challenge-the-translation-with-independent-cases), [earnest-req-32](/openspec/specs/capacity-contract/spec.md#requirement-freeze-and-verify-a-reviewed-contract), [earnest-req-47](/openspec/specs/capacity-proof/spec.md#requirement-check-the-theorem-on-the-actual-counter), [earnest-req-48](/openspec/specs/capacity-proof/spec.md#requirement-bind-proof-evidence-to-exact-versions), [earnest-req-49](/openspec/specs/capacity-proof/spec.md#requirement-verify-every-planned-execution-independently) and [earnest-req-50](/openspec/specs/capacity-proof/spec.md#requirement-decide-the-counter-run-from-three-independent-results) | They are promises of the released example, and the successor drops the 26 independently recorded cases | Change 4 |
| Approve the model file of the rebuilt example with an `**Approved**` line | Only a person approves a model | Change 4 |
