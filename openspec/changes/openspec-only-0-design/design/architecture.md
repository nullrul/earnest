# Architecture

The actors and the success criteria ([SC1](../proposal.md#sc1) through [SC16](../proposal.md#sc16)) are defined in [proposal.md](../proposal.md).

## Use cases

| Actor | Use case | Command | Criteria |
| --- | --- | --- | --- |
| Coding agent | Lint the IDs in a selected change, and fix what is reported | `earnest lint --change <name>` (new) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC5](../proposal.md#sc5), [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |
| Repo maintainer | Decide whether a change is ready to archive | `earnest check --change <name>` (new) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC3](../proposal.md#sc3), [SC4](../proposal.md#sc4), [SC11](../proposal.md#sc11) |
| CI pipeline | Block a merge that breaks the link between specs and tests | `earnest lint` | [SC6](../proposal.md#sc6), [SC10](../proposal.md#sc10) |
| Repo maintainer | Attribute each case and see gaps, including coverage lost after removal | `earnest check` | [SC12](../proposal.md#sc12), [SC13](../proposal.md#sc13) |
| Coding agent | Establish timely completion and correctness | Supervised run (new) | [SC14](../proposal.md#sc14) |
| Repo maintainer | Check the counter contract, theorem and executable separately | Capacity example (new) | [SC15](../proposal.md#sc15), [SC16](../proposal.md#sc16) |

## Domain terms

| Term | Meaning and rules |
| --- | --- |
| Requirement | A `### Requirement:` block in an OpenSpec spec: an ID line, a SHALL statement, then scenarios. A SHALL statement is text with the word SHALL or MUST, as OpenSpec accepts both. |
| Scenario | A `#### Scenario:` block inside a requirement: an ID line, then its steps. |
| ID | `<project>-<kind>-<number>`, such as `earnest-req-12`. The kind is `req` for a requirement and `scn` (new) for a scenario. Every ID in a project starts with the same project name, in lower-case letters, digits and hyphens. The number counts up from 1 for each kind and is used once. See [D2](#d2) and [D11](#d11). |
| ID line | The ID in backticks, alone on the first non-blank line under the block's heading. |
| Main specs | The specs of what the system does now. |
| Open change | A change folder that is not archived. Its deltas add, modify, rename or remove requirements. |
| Finished change | An open change whose tasks are all ticked. Only an explicit unticked task permits pending link findings. |
| Effective specs | Main specs alone by default, or main specs with exactly one selected change applied in memory. |
| Tag | An ID written beside a test, such as `[utest->earnest-req-12]`, or on a BDD scenario. It links the test to a requirement or a scenario. Code carries no tag ([D17](#d17)). |
| Requirement's tests | The tests whose tags name the requirement. For its code regions, from change 6 on, the BDD scenarios that carry the IDs of its scenarios count too. |
| Code region | Lines of one file that a requirement's tests run, as `earnest check` measures them with per-test coverage. In each file that is not a test file, the lines those tests run are merged into maximal runs of consecutive statement lines, one region per run. A test that exercises the file also receives the declarations shared by all observed loads. A branch specific to one load stays with that case. Share a line among the tests that ran it. An unmeasured region is unknown. See [D17](#d17). |
| Finding | One reported problem: a rule, a level, a file and a line. An error fails the run; a warning or a note does not. |

### Invariants

1. A delta replaces the main-spec block with the same capability and heading, as OpenSpec's archive does. Renames apply
   first. A removed requirement leaves the effective specs. Missing targets and conflicting edits are errors at their sources ([D16](#d16)).
2. Archiving an open change leaves the effective specs the same, so it leaves the findings the same ([SC2](../proposal.md#sc2)).
3. A modified or renamed requirement keeps its ID number. A delta that drops or changes it is an error, because OpenSpec
   2.2.0 archives such a delta without a warning and the main spec loses the ID.
4. A requirement needs a unit test by default. A `Needs:` line can specify the required test types instead.
   Each required case must pass and execute production code, even when another linked case reaches it.
   `earnest check` measures this per case ([D17](#d17)). A scenario needs exactly one BDD scenario.
   Every BDD scenario carries exactly one scenario ID and matches its title.
5. A requirement keeps its ID when its text changes. `earnest check` finds the change itself ([D5](#d5)).

## Context

```mermaid
flowchart LR
  maintainer["Repo maintainer"]
  agent["Coding agent"]
  ci["CI pipeline"]
  earnest["earnest"]
  repo[("Project files: specs, changes, code, tests")]
  openspec["OpenSpec CLI"]
  model["Installed Claude Code or offline stub"]
  supervisor["Supervisor and independent validator"]
  supervisor --> earnest
  supervisor -- "checks fresh outputs" --> repo
  maintainer --> earnest
  agent --> earnest
  ci --> earnest
  agent -- "propose, archive" --> openspec
  openspec -- "writes specs and changes" --> repo
  earnest -- "reads" --> repo
  earnest -- "asks, in earnest check" --> model
```

earnest and OpenSpec meet only in the project's files. earnest works like a test runner: it reads the files as they are
on disk and reports what it finds. It runs in the project's top folder, the one that holds `openspec/`.

## Containers

```mermaid
flowchart LR
  subgraph machine["Developer machine or CI runner"]
    cli["Earnest command"]
    record[("Assessment record")]
    copies[("Disposable project copies")]
    tools["pytest or Jest and mutation tools"]
    tree[("Project root")]
    supervisor["Supervisor and output checks"]
    lean["Lean counter and proof checker"]
    receipts[("Separate run and proof receipts")]
    model["Installed Claude Code or offline stub"]
  end
  controller["Authorized remote controller"]
  cli --> tree
  cli -- "read, write only on check" --> record
  cli --> copies
  cli --> tools
  tools --> copies
  cli -- "eligible verdicts only" --> model
  supervisor --> cli
  supervisor --> lean
  supervisor --> receipts
  supervisor --> controller
```

## Components

```mermaid
flowchart TD
  command["Command surface"] --> scanner["Scanner"]
  command --> reader["Spec reader"]
  reader --> resolver["Selected change resolver"]
  scanner --> index["Index"]
  resolver --> index
  index --> checks["ID checks"]
  command --> runners["pytest and Jest runners"]
  runners --> coverage["Per-case coverage"]
  coverage --> evidence["Evidence"]
  evidence -- "eligible" --> judge["Judge"]
  judge --> mutation["Mutation checks"]
  checks --> reporter["Reporter"]
  evidence --> reporter
  mutation --> reporter
  supervisor["Supervisor"] --> command
  supervisor --> validator["Independent output validator"]
  validator --> proof["Lean proof check"]
```

The command coordinates the evidence and judge steps. The diagram shows the flow of results. The supervisor
owns completion. A runner supplies observations and cannot decide for itself which required cases to omit.

## Layers

| Layer | Job | May call |
| --- | --- | --- |
| Supervisor | Bind attempts to deadlines, collect receipts and decide completion | Command, output validator, authorized controller |
| Output validator | Verify the expected artifact and evidence independently | Artifact reader, Lean checker |
| Command surface | Order the operations, set the exit code and write the report | Readers, index, checks, runners, coverage, evidence, judge, reporter |
| Judge | Compare compatible entries, apply overrides and validate verdicts | Spec reader for old text, measured regions, installed CLI or stub |
| Evidence | Verify every required case and run mutations on eligible regions | Coverage, index, mutation tool, Jest runner, finding types |
| Runners and coverage | Observe each case and attribute original lines | Disposable copy, project test tools, source inventory; the Jest runner calls back into evidence for tag regions, processes and copies |
| ID checks and index | Resolve links and issue findings | Parsed items, tags and locations |
| Readers | Parse main specs and tags, then apply one selected delta | Files, pure resolver and optional Git for prior spec text |
| Reporter | Serialize findings, levels and compatible assessment history | Local files and output streams |

## Data flow: one lint run

```mermaid
flowchart TD
  files["Files of the work tree"]
  main["Main specs"]
  deltas["Optional selected delta and tasks"]
  tags["Tags and BDD scenarios"]
  effective["Effective specs"]
  graph1["Index"]
  findings["Findings"]
  out["SARIF on stdout, summary on stderr, exit code"]
  files --> main
  files --> deltas
  files --> tags
  main --> effective
  deltas --> effective
  effective --> graph1
  tags --> graph1
  graph1 --> findings
  findings -- "only eligible missing links may be pending" --> out
```

## Data flow: one check run

```mermaid
flowchart TD
  start["Resolve scope and lint"] --> scope{"Valid scope?"}
  scope -- no --> stop["Report the problem and exit nonzero"]
  scope -- yes --> run["Bind required cases and remeasure the current tests"]
  run --> valid{"Every mandatory case passed with current evidence?"}
  valid -- no --> stop
  valid -- yes --> compatible{"Compatible scope, judge, prompt, schema and record?"}
  compatible -- no --> full["Use all current inputs"]
  compatible -- yes --> text{"Same statement and scenarios?"}
  text -- yes --> compare{"Same measured code and tests?"}
  text -- no --> prior{"Verified prior text available?"}
  prior -- no --> full
  prior -- yes --> obligation{"Same obligation?"}
  obligation -- yes --> compare
  obligation -- no --> full
  compare -- yes --> reuse["Use the saved verdicts"]
  compare -- no --> diff["Use changed regions"]
  diff --> judge["Judge current code and tests against all scenarios"]
  full --> judge
  judge -- "invalid or unavailable" --> stop
  judge -- "valid pair" --> mutation["Check mutations on measured lines"]
  reuse --> mutation
  mutation -- incomplete --> stop
  mutation -- complete --> report["Report findings and completed phases"]
```

Establish expected cases independently of reported passes. Require fresh results for every required unit,
integration and BDD case in this run, project, scope and input version. Missing, skipped, deselected, failing,
stale, unrelated or unmeasured mandatory evidence stops the check before any judge question, reuse or mutation.
Optional skips remain optional. Treat a passing case with no production hits as a gap at the requirement.
Check both shared and distinct lines with pytest and Jest. Map Jest results to the original TypeScript files.
A passing original and an executed mutation are required. Only the requirement's own linked tests
can establish detection on a shared line. A tool failure cannot establish detection.

### Independent completion

Record the expected run, attempt, worker, absolute deadline, inputs, required cases and outputs before launch.
A stall, interruption, missed deadline or missing terminal result stays **Incomplete**. For a finished attempt,
a worker failure, wrong artifact, failed mandatory test or unsatisfied required verdict is **Failed**, even when
another output is missing. Inspect verdicts even if the CLI exits zero. Otherwise, missing fresh output, evidence
or validation is **Incomplete**. Only timely success with every independent check satisfied is **Complete**.

Exercise the atlas and manifest in an isolated copy of the selected asset change. Check missing, incorrect
and correct frame data against the actual validator. Require new measurements and zero new calls on a
compatible unchanged rerun. For production, an authorized controller must wake after restart, preserve the
original deadline, cancel idempotently and independently confirm termination for that attempt and worker.
A cancellation acknowledgement alone leaves termination unverified. The local proof covers only local runs.

### Capacity counter

Use the [example specification](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md).
The translator and independent checker start with the requirement and scenarios. The checker records positive,
forbidden and boundary examples before seeing the contract, implementation or proof. Use Lean and counterexamples
or mutations to expose both permissive and overstrict translations. Refer ambiguity to the maintainer.

Freeze only the reviewed, validated contract. Generate a proof for the same executable Lean definition as the tests.
Lean must check the intended theorem. Bind the proof to exact requirement and scenario text and IDs, independent
challenges, contract, implementation, theorem, proof and toolchain. Even a wording edit invalidates prior proof
evidence. Reject absent, unfinished, invalid, unrelated and stale proofs. Repair the proof or implementation on
failure. A contract change starts validation and review again. Report contract validation, checked proof and
executed behavior separately. Each is required.

Before launch, the supervisor binds each required scenario ID to its inputs and expected result from the
specification. For each case the runner records the actual invocation, inputs, exit status and output of the
counter built from the definition Lean checked. Bind each observation to the attempt and the exact versions
of the specification, frozen contract, implementation and executable. The output validator independently
matches these observations to the expected cases and current build. Require a passing test, successful exit
and correct result for every case. Python wrapper coverage alone cannot establish that the counter ran.

## Interfaces

### Command line

| Command | Work | Exit code |
| --- | --- | --- |
| `earnest lint` | Read files, validate IDs and links, display compatible history | 0 with no error, 1 with an error, 2 when unable to run |
| `earnest check` | Lint, measure tests, validate evidence, judge or reuse, then check mutations | Same conventions. Mandatory evidence failures are nonzero. |

Both commands run at the project root and accept `--change <name>` (new) to select one open change.
With no main specs and no open change, explain the problem and exit 2 ([SC6](../proposal.md#sc6)).
Proposal-only lint can report zero requirements. An empty selection can never certify completion.

### Operations

| Operation | Component | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Resolve scope | Spec reader and resolver | Main and selected specs, tasks | Effective requirements, scenarios, origins and conflicts | Read only |
| Scan and link | Scanner, index and checks | Files, stable IDs and tags | Two-way matches and findings | Read only |
| Measure | Runners and coverage | Expected cases, source inventory | Outcomes, original lines, gaps and losses | Execute in disposable copies |
| Validate | Evidence | Required and observed results | Nonzero stop or eligible regions | Read measurements |
| Judge | Judge | Statement, scenarios, tests, measured code and compatible history | Validated verdicts for implementation and tests | Read prior text, ask CLI or stub when needed |
| Mutate | Evidence | Eligible code and tests | Surviving mutations by source line, detection evidence | Execute in a copy |
| Report | Reporter | Findings, levels, completed phases | SARIF, summary and assessment | Only check can update the assessment |
| Supervise | Supervisor and validator | Attempt, deadline, expected outputs and evidence | Completion result and reasons | Independent verification and separate receipts |

### How an ID is written

In a spec:

```markdown
### Requirement: Login
`earnest-req-12`

The system SHALL accept a valid password.

#### Scenario: Valid password
`earnest-scn-34`

- **WHEN** a valid password is sent
- **THEN** access is given
```

In unit and integration tests: a comment that holds `[utest->earnest-req-12]` or `[itest->earnest-req-12]`. Code holds
no ID: the requirement's code is the lines that its tests run ([D17](#d17)).

In a `.feature` file:

```gherkin
@earnest-scn-34
Scenario: Valid password
```

### Findings of the lint step

| Problem | Level | Criteria |
| --- | --- | --- |
| A requirement or scenario has no ID line, or a malformed one | error | [SC5](../proposal.md#sc5) |
| A number is used twice for one kind in the effective specs, or an ID has another project name than the rest | error | [SC5](../proposal.md#sc5) |
| A requirement has no SHALL statement or no scenario, or a modified or renamed delta names a requirement that does not exist | error | [SC5](../proposal.md#sc5) |
| A REMOVED delta names a requirement that the main spec does not hold | error | [SC5](../proposal.md#sc5) |
| A delta drops or renumbers the ID of a requirement it modifies | error | [SC5](../proposal.md#sc5) |
| A requirement has no test of a type it needs | error, with pending links under [D4](#d4) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |
| A scenario has no BDD scenario | error, with pending links under [D4](#d4) | [SC9](../proposal.md#sc9) |
| A scenario has more than one BDD scenario | error | [SC9](../proposal.md#sc9) |
| A BDD scenario has no scenario ID, or several | error | [SC9](../proposal.md#sc9) |
| A tag names a removed requirement or scenario | error, with pending links under [D4](#d4) | [SC9](../proposal.md#sc9) |
| A tag names an ID that no spec defines | error | [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |

`earnest check` adds these findings, because only its test run can see them:

| Problem | Level | Criteria |
| --- | --- | --- |
| A required test passes without running production code ([D17](#d17)) | error | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |
| No measured test runs a region of production code ([D17](#d17)) | note | [SC13](../proposal.md#sc13) |
| A region lost its last test since the main assessment ([D17](#d17)) | warning | [SC13](../proposal.md#sc13) |
| A production file could not be measured | note | [SC13](../proposal.md#sc13) |

### Assessment record

Keep compatible verdicts, measured regions and evidence in `.earnest/assessment.json`. Migrate version 3
atomically on the next successful check. Preserve compatible entries and extensions. Reject unknown newer
formats. A missing key is a cache miss. Keep project, scope and version provenance for the last reliable
measurements of each requirement, which include those of its scenarios. A failed or interrupted run cannot replace this history. Separate the
supervisor and proof receipts from the assessment. Historical evidence may inform lint but cannot establish
a fresh run.

## Runtime and permissions

- Lint only reads files. It needs no test run, model, Git, network access or OpenSpec CLI.
- Check uses Git only for verified prior spec text ([D9](#d9)). Reports omit commit and working-tree state.
- Check runs the tests and mutations in disposable copies. Only check may update the assessment.
- Choose an offline stub or the installed Claude Code CLI explicitly through `EARNEST_JUDGE`.
  The live path uses the existing subscription login. Claude Code manages authentication and plan selection.
  Keep the requested model. For each needed verdict pair, make one bounded noninteractive call with tools
  and session persistence disabled. Validate the response schema and evidence. Reported model identity is
  optional. Stop on refusal, timeout or malformed output. Never retry automatically, use API keys, switch
  accounts or fall back to an SDK or another provider.
- The supervisor needs its own run record and an authorized controller for remote operations. The judge has
  no authority to dispatch, cancel or certify a worker. Source files and the approved counter spec stay intact.

## Decisions

### D1

earnest reads the spec files itself. A test compares its reading with the pinned OpenSpec CLI's, so a format change shows up.

Alternatives it beat: calling `openspec show --json`: its spec output has no line numbers, which [SC1](../proposal.md#sc1) and [SC5](../proposal.md#sc5) need, and every lint run would need Node.

### D2

A scenario's ID is the same text in the spec and in the `.feature` file, where it is a plain tag.

Alternatives it beat: `@stest:` before the ID, today's tag form: longer, and the two IDs no longer look the same. Matching by title: a reworded title breaks the link.

### D3

`earnest lint` is the linter. It reads files only, and the pre-commit hook, an editor hook and CI run it.
On this repository they lint each open change that has spec deltas applied to main, and main alone without one: the
change's tests name IDs that reach main only on archive.
`earnest check` runs on demand: the lint step, then one test run with per-test coverage ([D17](#d17)), then the mandatory evidence check, the judge,
then the mutation evidence. The judge is part of `earnest check`, with no `--judge` option.

Alternatives it beat: `earnest check` without options as the linter, with `--judge` to add the judge: one command with two
jobs, and a check run that leaves out the judge, which is the part a person asks for. a custom markdownlint rule with a Gherkin linter: each checks one file at a time, so matching would still need a third tool, and the ID grammar would live in three places. A separate script: a second reader of the same files.

### D4

An unticked task in the selected change permits missing links on affected work to appear as pending.
Use a SARIF note and count it separately. An unselected proposal, a missing task list or a finished change
does not relax the check. Pending links never substitute for required evidence or certify completion.
An unconditional error during authoring would prevent useful incremental feedback.

### D5

A requirement or scenario keeps its ID when its text changes. `earnest check` finds the change by comparing texts
([D13](#d13), [D14](#d14)), so the author raises nothing.

Alternatives it beat: a revision that must rise when the text changes, as change 3 shipped it: every typo fix touches
every tag, and the author still decides what counts as a change.

### D6

A folder below the root that has its own `openspec/` is a separate project, and the scan leaves it out. This keeps test fixtures out of this repository's lint run.

Alternatives it beat: a configuration file with exclusions: a new file format for one need.

### D7

The judge reads the statement and all scenarios of a requirement in one question, as untrusted text.

Alternatives it beat: one question per scenario: more model calls for the same code.

### D8

A BDD scenario covers its spec scenario. Required unit and integration tests stay mandatory. The
code that it runs joins its requirement's code regions ([D17](#d17)). The judge reads the test regions of the tests
tagged to the requirement.

Alternatives it beat: giving the `.feature` text to the judge: it repeats the spec's own words, so it proves nothing about the code.

### D9

earnest runs without Git. The scanner walks the project folder for tests and `.feature` files, because the tags
live there and only the specs live in `openspec/`. It leaves out the folders that pytest leaves out by default: hidden
folders, `node_modules`, `build`, `dist` and virtual environments. It also leaves out a top-level `mutants` folder, which
mutmut fills with copies of the code. The report no longer names a commit or says whether files changed.

One exception: `earnest check` reads the old text of an edited spec from Git ([D15](#d15)), and only that. The spec reader uses one batched `git cat-file --batch` process for each check and one
`git rev-parse --verify HEAD`, through `subprocess`. Code and tests never come from Git. Without Git, or without the commit, earnest still runs and judges a changed requirement in full.

The evidence runs the tests in a copy that holds more than the scanner reads, because a test may read `.github` or a fixture
with a hidden folder. The copy leaves out the other hidden folders at the project's top, checkouts inside the project, caches
marked with `CACHEDIR.TAG`, `node_modules`, `__pycache__`, virtual environments, a top-level `mutants` folder and `.env` files.

Alternatives it beat: asking Git for the file list, as today: every project then has to be a Git repository with a commit.
Reading `.gitignore` files: a new dependency for a list that fixed names already cover.

### D10

An override names a fingerprint of the code it was written for, in place of a commit:
`Override: earnest-req-12 implemented at <fingerprint>, <reason>`. The judge's finding prints the fingerprint to copy. The
fingerprint covers the text of the requirement's code regions, which the test run gives ([D17](#d17)). When that code
changes, the fingerprint no longer matches, and earnest asks the judge again and reports the override. A changed test
can move a code region, because it runs more or fewer lines, and so change the fingerprint too.

Alternatives it beat: an override that holds until the requirement's text changes: later changes to the code would go
unjudged. A commit, as today: it needs Git.

### D11

An ID is the project name, the kind and a counter, such as `earnest-req-12`. The finding for a missing ID names the next free number,
one above the highest in the main specs, the open changes and the archive, so a removed requirement's number stays
retired. earnest learns the project name from the IDs already in the specs, and a person writes the first one.

Two branches can take the same number. Each is fine alone, and the lint step reports the duplicate once they are merged.
The change that is not archived yet then takes the next free number.

Messages show the heading beside the ID, because the ID alone does not say what it is about.

Alternatives it beat: a name in the ID, as today: names collide and read oddly, and go stale when the heading changes. A
random code: it avoids the clash between branches, and is harder to read, say and sort. A revision after the counter, as
change 3 shipped it: [D5](#d5) finds changed text without it.

### D12

Removing `earnest calibrate` avoids reusing a separate calibration run as acceptance evidence. Use the
explicitly selected judge and its validated verdicts, subject to the runtime rules above.

### D13

Fresh mandatory evidence precedes any judgment or reuse. Match requirement and scenario IDs and text,
measured code, linked tests, judge configuration, prompt and schema. Compatible unchanged entries need
zero calls. A legacy SDK entry or an offline verdict cannot serve a live CLI request. A blanket rerun would
spend a call on every unchanged requirement.

### D14

Compare edited text with verified prior text to decide whether the obligation changed. A wording edit
alone keeps valid verdicts. Removing scenario text alone can preserve both positive and negative verdicts
when every other input matches. Removing the linked test changes the inputs. Judge changed regions by diff
when the obligation is unchanged. Use full judgment for a changed obligation, incompatible entry or missing
prior text needed for comparison.

A small comparison based on both texts avoids a full judgment for typos while keeping the decision independent
of the author's description of the edit.

### D15

The assessment record keeps the text of each code and test region that it judged, so that earnest can send the diff of
a changed region. Per requirement, it keeps a commit whose spec holds the text it last judged, beside the digest of that
text, and it keeps no spec text. Git gives [D14](#d14) the old text of an edit made straight in a main spec, at that
commit, through the spec reader ([D9](#d9)). The record is a file that people commit to the repository; earnest writes no
`.gitignore` for it. The user decided this on 2026-12-05: the specs are versioned in Git, and Git is used for specs only.

Alternatives it beat: the full spec text in the record: a second copy of text that Git already keeps. The digest alone,
as today: it shows that the text changed, not how, so every change needs a full judgement. Code and tests from Git: the
judged code is often not committed yet.

### D16

Use the main specs unless a caller selects exactly one open change. Apply its edits in memory. A first
addition works without a baseline. Locate conflicts, missing targets, lost IDs and invalid selections at
their source. Leave unaffected requirements intact. Unselected and archived deltas only inform allocation
([D11](#d11)). Combining every open change would conflate independent proposals and hide conflicts.

### D17

Code carries no tag. Use each linked case's measured lines, including shared lines and excluding unexecuted
branches. Keep complete statements and declaration context. Exclude test files and test helpers from production
code. Preserve the existing handling of legacy implementation tags. Link BDD hits to their parent requirement.
Grouping entire functions or using aggregate coverage would falsely credit missed branches.

Report unexecuted lines, including unloaded files. To report a scenario's lost coverage, compare its prior
measurements on surviving source with all current hits. Only a region that lost its last test becomes newly
uncovered. If history or region correspondence is unavailable, report current gaps and mark the comparison
unavailable. Distinguish unmeasured from measured zero. Leave the source untouched.

## Risks

- An integration test may execute unobserved subprocess code. Missing attribution cannot count as coverage.
- Large regions increase the cost of a judgment. Only compatible history can reduce that work.
- A changed measured region can invalidate an override. Report its current fingerprint for review.
- A pure CLI warning can still indicate an unmet obligation. The supervisor checks the result independently.

## Open questions

The approved scope and current baseline settle the preconditions for change 9. Every requirement needs
measured production code. Use line regions, exclude test helpers, ignore obsolete code tags and retain
compatible history in read-only lint. The package already declares pytest-cov and mutmut. Change 11 adds Jest
and change 12 reports gaps. A failed required BDD case blocks judgment like other mandatory failures.

| Question | Owner | When to settle |
| --- | --- | --- |
| How can the runner reliably attribute each original TypeScript branch? | Runner maintainer | Settled by change 11: a Babel transform counts original statements and arms in each test body |
| Which controller supplies independent wake, status, cancel and termination evidence? | Integration owner | Before the production exercise in change 15 |
| Does a challenge reveal a genuine requirement ambiguity? | Maintainer | Before freezing any affected contract in change 16 |
