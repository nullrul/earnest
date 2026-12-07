# Architecture

The actors and the success criteria ([SC1](../proposal.md#sc1) to [SC11](../proposal.md#sc11)) are defined in [proposal.md](../proposal.md).

## Use cases

| Actor | Use case | Command | Criteria |
| --- | --- | --- | --- |
| Coding agent | Lint the IDs while building an open change, and fix what is reported | `earnest lint` | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC5](../proposal.md#sc5), [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |
| Repo maintainer | Decide whether a change is ready to archive | `earnest check` | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC3](../proposal.md#sc3), [SC4](../proposal.md#sc4), [SC11](../proposal.md#sc11) |
| CI pipeline | Block a merge that breaks the link between specs and tests | `earnest lint` | [SC6](../proposal.md#sc6), [SC10](../proposal.md#sc10) |

## Domain terms

| Term | Meaning and rules |
| --- | --- |
| Requirement | A `### Requirement:` block in an OpenSpec spec: an ID line, a SHALL statement, then scenarios. A SHALL statement is text with the word SHALL or MUST, as OpenSpec accepts both. |
| Scenario | A `#### Scenario:` block inside a requirement: an ID line, then its steps. |
| ID | `<project>-<kind>-<number>`, such as `earnest-req-12`. The kind is `req` for a requirement and `scn` (new) for a scenario. Every ID in a project starts with the same project name, in lower-case letters, digits and hyphens. The number counts up from 1 for each kind and is used once. See [D2](#d2) and [D11](#d11). |
| ID line | The ID in backticks, alone on the first non-blank line under the block's heading. |
| Main specs | The specs of what the system does now. |
| Open change | A change folder that is not archived. Its deltas add, modify, rename or remove requirements. |
| Finished change | An open change with a task list in which every box is ticked. Any other open change is unfinished. |
| Effective specs | The main specs with the deltas of every open change laid over them. Every check reads these. |
| Tag | An ID written beside a test, such as `[utest->earnest-req-12]`, or on a BDD scenario. It links the test to a requirement or a scenario. Code carries no tag ([D17](#d17)). |
| Requirement's tests | The tests whose tags name the requirement. For its code regions, from change 6 on, the BDD scenarios that carry the IDs of its scenarios count too. |
| Code region | Lines of one file that a requirement's tests run, as `earnest check` measures them with per-test coverage. In each file that is not a test file, the lines those tests run are merged into maximal runs of consecutive statement lines, one region per run. A module-level line that runs only at import counts as run when the requirement's tests ran another line of that file. A line that the tests of several requirements run is in the region of each. See [D17](#d17). |
| Finding | One reported problem: a rule, a level, a file and a line. An error fails the run; a warning or a note does not. |

Invariants:

1. A delta replaces the main-spec block with the same capability and heading, as OpenSpec's archive does. Renames apply
   first. A removed requirement leaves the effective specs. earnest applies open changes in folder-name order. When two open
   changes modify one requirement, the later one wins and earnest gives no finding ([D16](#d16)).
2. Archiving an open change leaves the effective specs the same, so it leaves the findings the same ([SC2](../proposal.md#sc2)).
3. A modified or renamed requirement keeps its ID number. A delta that drops or changes it is an error, because OpenSpec
   2.2.0 archives such a delta without a warning and the main spec loses the ID.
4. A requirement needs a unit test, and a `Needs:` line can name the test types it needs in its place. It also needs
   code: its tests run at least one line outside the test files, which only `earnest check` can see ([D17](#d17)). A
   scenario needs exactly one BDD scenario. Every BDD scenario carries exactly one scenario ID.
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
  model["Model API"]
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
    cli["earnest command (Python)"]
    record[("Assessment record (JSON, committed)")]
    copy[("Temporary copy of the work tree")]
    tools["pytest with pytest-cov, and mutmut"]
    tree[("Work tree")]
  end
  model["Model API"]
  cli -- "reads" --> tree
  cli -- "reads; writes in earnest check" --> record
  cli -- "creates and deletes, in earnest check" --> copy
  cli -- "runs, in earnest check" --> tools
  tools -- "run in" --> copy
  cli -- "asks, in earnest check" --> model
```

## Components

```mermaid
flowchart TD
  command["Command surface"]
  scanner["Scanner"]
  reader["Spec reader (new)"]
  index["Index"]
  checks["ID checks"]
  judge["Judge"]
  evidence["Evidence"]
  reporter["Reporter"]
  command --> scanner
  command --> reader
  command --> index
  command --> checks
  command --> judge
  command --> evidence
  command --> reporter
```

| Component | Job | Compared with today |
| --- | --- | --- |
| Command surface | Parse the arguments, call the parts in order, choose the exit code | Loses `plan`, `calibrate`, `--stage`, `--intent`, `--task` and `--judge`; gains `lint` |
| Scanner | List the project's files and pick out tags in tests and `.feature` files | Loses the AI-DLC file rules; walks the folders itself in place of asking Git; learns where a BDD scenario starts and where a nested project begins; reads no tag in code ([D17](#d17)) |
| Spec reader | Turn main specs and open changes into the effective specs | New. Replaces the reading of items from any Markdown file |
| Index | Join requirements and scenarios with the tags that name them | Loses the other item types and their link lines; gains scenarios; loses the `impl` tag type |
| ID checks | Report missing, malformed, duplicate and mismatched IDs, and missing tests | Loses the plan rules; gains the spec and BDD rules; leaves missing code to `earnest check` ([D17](#d17)) |
| Judge | Ask the model whether the code that a requirement's tests run does, and the tests check, what a requirement and its scenarios say | Reads the SHALL statement and the scenarios in place of one EARS sentence; loses calibration; asks first whether changed text alters what the requirement demands ([D14](#d14)); reads the code regions of the test run in place of tagged code ([D17](#d17)) |
| Evidence | Run the tests once in a temporary copy with per-test coverage and give each requirement's code regions; after the judge, break that code and see whether the tests notice | Keeps mutation evidence; loses diff impact; gains the coverage run and the code regions ([D17](#d17)) |
| Reporter | Write SARIF, the summary and the assessment record | Loses the stage, intent and unit fields |

The plan component and the EARS parser are removed.

Evidence stays one component and takes the coverage run as well ([D17](#d17)). It already makes the temporary copy and
runs pytest in it, so one copy serves the test run and the mutation run. The judge gets the code regions as plain values
from the command surface and calls nothing new. A separate coverage component would share the copy with Evidence and hold
only the region rule.

## Layers

| Layer | Its one job | May call |
| --- | --- | --- |
| Command surface | Order the work of one run | Every layer below |
| Judge | Add an opinion that needs a model | Index, Reporter's finding and record types, Scanner, Spec reader (for the old text of an edited spec, [D9](#d9)) |
| Evidence | Add a proof that needs a test run | Index, Reporter's finding and record types, Scanner |
| ID checks | Decide findings from the index alone | Index, Reporter's finding types |
| Index | Hold the joined graph | Nothing |
| Spec reader | Turn the spec files into plain values | Index's value types, Scanner's folder walk |
| Scanner | Turn the code, test and `.feature` files into plain values | Index's value types |
| Reporter | Turn results into output | Nothing |

The command surface passes each part's result to the next: the code regions go from Evidence's test run to the judge,
then back to Evidence's mutation step ([D17](#d17)). Evidence also calls the judge's helpers, as it does today.

## Data flow: one lint run

```mermaid
flowchart TD
  files["Files of the work tree"]
  main["Main specs"]
  deltas["Open changes: deltas and task lists"]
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
  findings -- "open work of an unfinished change is pending, D4" --> out
```

## Data flow: one check run

`earnest check` runs the lint step first. Then it runs the tests once in a temporary copy, with per-test coverage
([D17](#d17)). That run gives the result of each test and the code regions of each requirement. From "Requirement in
the index" on, the chart repeats for each requirement:

```mermaid
flowchart TD
  lint["Lint step"]
  run["One test run in the temporary copy, with per-test coverage"]
  regions["Code regions of each requirement"]
  start["Requirement in the index, with its code regions"]
  runs{"Its tests run code?"}
  nocode["Finding: its tests run no code"]
  same{"Text, code and tests the same as at the last judgement?"}
  text{"Text changed?"}
  ask{"Change question: does the new text alter what the requirement demands?"}
  keep["Keep the verdicts; record the digest of the new text"]
  judge["Judge code and tests against the current text"]
  cached["Keep the saved verdicts, with no model call"]
  tests{"Its tests passed in the test run?"}
  unmet["Requirement not met"]
  mutate["Mutation step: mutmut breaks the code regions"]
  lint --> run
  run --> regions
  regions --> start
  start --> runs
  runs -- "no" --> nocode
  runs -- "yes" --> same
  same -- "yes" --> cached
  same -- "no" --> text
  text -- "yes" --> ask
  text -- "no: code or tests changed" --> judge
  ask -- "no, and code and tests the same" --> keep
  ask -- "no, but code or tests changed: judge again from the diff" --> judge
  ask -- "yes" --> judge
  cached --> tests
  keep --> tests
  judge --> tests
  tests -- "no" --> unmet
  tests -- "yes" --> mutate
```

A requirement that has no old text goes straight to the judge: a change adds it, the record has no commit for it, or
Git cannot give its old text. See [D13](#d13), [D14](#d14) and [D15](#d15).

Every check runs the tests, because the code regions come from that run; [D13](#d13) saves model calls, not test runs.
A requirement whose tagged test fails is not met, and the judge still asks about it, as today. A failing test that names no
requirement stops the check with exit code 2 before the judge, where today it stops it before mutmut; in both cases
nothing is written. The mutation step runs mutmut in the same copy on the files that hold a code region. A surviving
mutant counts for a requirement when its line is in one of that requirement's code regions.

## Interfaces

### Command line

| Command | Does | Exit code |
| --- | --- | --- |
| `earnest lint` | The lint step: ID checks on the effective specs, from the files alone | 0 with no error, 1 with an error, 2 when it cannot run |
| `earnest check` | The lint step, then one test run with per-test coverage, then the judge, then the mutation evidence. The evidence always runs | the same |

A folder with no `openspec/`, or with neither a main spec nor an open change in it, gives exit code 2 and a message that
says so ([SC6](../proposal.md#sc6)). An open change without deltas, such as a design change, is enough for the check to
run.

### Operations

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Scan the project | Scanner | Project folder | Tags, BDD scenarios and test regions | Reads the work tree |
| Read the specs | Spec reader | Main specs, open changes | Effective specs, and findings for what it cannot read | Reads the work tree |
| Build the index | Index | Effective specs, tags | The joined graph | Neither |
| Check the IDs | ID checks | Index | Findings | Neither |
| Run the tests | Evidence | Index | The result of each test, the code regions of each requirement ([D17](#d17)), and a finding for each requirement whose tests run no code | Makes the temporary copy and runs pytest with per-test coverage in it |
| Judge the requirements | Judge | Index, code regions, record, Spec reader, model | Findings, levels, answers, judged regions, and per requirement a commit and a digest to keep | Reads code and tests; gets old spec text from the Spec reader, which reads Git; asks the model |
| Gather evidence | Evidence | Index, levels, code regions, test results | Findings, evidence entries | Runs mutmut in the temporary copy, then deletes the copy |
| Report | Reporter | Findings, levels, run details | SARIF, summary, record | Writes the record in an `earnest check` run |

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
| A requirement has no test of a type it needs | error; in an unfinished change, see [D4](#d4) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |
| A scenario has no BDD scenario | error; in an unfinished change, see [D4](#d4) | [SC9](../proposal.md#sc9) |
| A scenario has more than one BDD scenario | error | [SC9](../proposal.md#sc9) |
| A BDD scenario has no scenario ID, or several | error | [SC9](../proposal.md#sc9) |
| A tag names a removed requirement or scenario | error; while the change that removed it is unfinished, see [D4](#d4) | [SC9](../proposal.md#sc9) |
| A tag names an ID that no spec defines | error | [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |

`earnest check` adds one finding of the same kind, because only its test run can see it:

| Problem | Level | Criteria |
| --- | --- | --- |
| A requirement's tests run no code ([D17](#d17)) | error; in an unfinished change, see [D4](#d4) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |

### Assessment record

The record keeps the judge's answers, the text of each code and test region it judged, per requirement a commit and the
digest of the text it last judged ([D15](#d15)), and the evidence.
The calibration result, the stage runs, the approved texts and the
coverage map are removed, and the version rises. An older record is read without the removed parts and written back in
the new form by the next run that writes it.

The record keeps no coverage map: each `earnest check` takes its own in its test run ([D17](#d17)). `earnest lint` runs no
test, so it takes a requirement's code regions from the record, at the places the last check judged. Held evidence counts
while the text at those places is the same.

## Runtime and permissions

- The lint step is read-only. It needs no network, no model, no test run, no Git and no OpenSpec CLI.
- `earnest check` sends requirement text, scenarios, the code regions and the tagged tests to the model that
  `EARNEST_JUDGE` names.
  The change question sends only the old and the new text. Text from the repository is marked as untrusted data in the
  prompt, as it is today.
- `earnest check` reads the old text of an edited spec from Git, in `src/earnest/specs.py`: one batched
  `git cat-file --batch` process for the whole check and one `git rev-parse --verify HEAD`, through `subprocess`. It calls Git for
  nothing else. Without Git it
  judges a changed requirement in full ([D9](#d9)).
- `earnest check` makes one temporary copy of the work tree. It runs the repository's tests in it once, with per-test
  coverage (`pytest --cov=. --cov-context=test`), before the judge, and mutmut in it after the judge. It deletes the
  copy at the end. pytest-cov, like mutmut today, runs in the interpreter that runs earnest ([D17](#d17)).
- Only `earnest check` writes, and it writes only the assessment record.
- Specs and changes are written by people, agents and the OpenSpec CLI. earnest reads them.

## Decisions

### D1

earnest reads the spec files itself. A test compares its reading with the pinned OpenSpec CLI's, so a format change shows up.

Alternatives it beat: calling `openspec show --json`: its spec output has no line numbers, which [SC1](../proposal.md#sc1) and [SC5](../proposal.md#sc5) need, and every lint run would need Node.

### D2

A scenario's ID is the same text in the spec and in the `.feature` file, where it is a plain tag.

Alternatives it beat: `@stest:` before the ID, today's tag form: longer, and the two IDs no longer look the same. Matching by title: a reworded title breaks the link.

### D3

`earnest lint` is the linter. It reads files only, and the pre-commit hook, an editor hook and CI run it.
`earnest check` runs on demand: the lint step, then one test run with per-test coverage ([D17](#d17)), then the judge,
then the mutation evidence. The judge is part of `earnest check`, with no `--judge` option.

Alternatives it beat: `earnest check` without options as the linter, with `--judge` to add the judge: one command with two
jobs, and a check run that leaves out the judge, which is the part a person asks for. a custom markdownlint rule with a Gherkin linter: each checks one file at a time, so matching would still need a third tool, and the ID grammar would live in three places. A separate script: a second reader of the same files.

### D4

While an open change has an unticked box in its `tasks.md` (OpenSpec's own task checkboxes), a requirement that it adds
or modifies and that lacks code or a test is **pending**, not an error. The same holds for a scenario with no BDD
scenario, for a tag that names a requirement the change removes, and for the finding of `earnest check` that a
requirement's tests run no code ([D17](#d17)). Once every box is ticked, each of these is an error.
The finding of a pending item uses SARIF level `note` and the rule name `earnest/pending`, because SARIF has no
"pending" level. The summary line counts pending items apart from errors and warnings. OpenSpec keeps task boxes for each
change and not for each requirement, and earnest adds no syntax of its own.

Alternatives it beat: (a) always an error: a pull request that only proposes a change fails CI. A `--change` option lost
earlier, because the caller has to remember it.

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

A BDD scenario counts as the test of its spec scenario only: it does not stand in for the requirement's unit test. The
code that it runs joins its requirement's code regions ([D17](#d17)). The judge reads the test regions of the tests
tagged to the requirement.

Alternatives it beat: giving the `.feature` text to the judge: it repeats the spec's own words, so it proves nothing about the code.

### D9

earnest runs without Git. The scanner walks the project folder for tests and `.feature` files, because the tags
live there and only the specs live in `openspec/`. It leaves out the folders that pytest leaves out by default: hidden
folders, `node_modules`, `build`, `dist` and virtual environments. It also leaves out a top-level `mutants` folder, which
mutmut fills with copies of the code. The report no longer names a commit or says whether files changed.

One exception: `earnest check` reads the old text of an edited spec from Git ([D15](#d15)), and only that. The call sits in
`src/earnest/specs.py` (the spec reader): one batched `git cat-file --batch` process for each check and one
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

`earnest calibrate` is removed, with its saved result and the `judge-uncalibrated` warning. The judge runs with the model
that `EARNEST_JUDGE` names.

Alternatives it beat: keeping it: a second command, a fixture format and ten verdicts written by a person, for a check
that runs only when the model or the prompt changes.

### D13

`earnest check` asks the model about a requirement only when its text, its code or its tests changed since the last
judgement. The judge's saved answers already key on a digest of the statement, the code regions and the test regions,
so an unchanged requirement gets its saved verdict with no model call. Changed code or tests are judged again, as today.
The code regions come from the test run of the same check ([D17](#d17)), so every check runs the tests.

Alternatives it beat: asking about every requirement on every run: the cost grows with the specs, not with the change.

### D14

When the text of a requirement changes, `earnest check` first asks the model one small question with only the old and
the new text: does the change alter what the requirement demands? No, such as a typo or new wording: the verdicts stay,
and the record takes the digest of the new text. Yes: the judge asks about the code and tests against the new text.

For a requirement in an open change, the old text is the main spec's version and the new text is the delta's. For a
requirement edited in a main spec, the old text comes from Git, at the commit that the record keeps ([D15](#d15)).

Alternatives it beat: judging again on every text change: a typo fix costs a full judgement. A person who marks the
change as small: the author decides, as with the revision that [D5](#d5) dropped.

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

earnest checks the coverage and completeness of code and tests against the requirements. It reads each open change's
deltas to build the effective specs, and leaves the order and the dependencies of changes to the people who plan them.

Alternatives it beat: an error when two open changes touch one requirement: it judges how changes depend on each other,
which is planning work and not coverage.

### D17

earnest never tags code. A requirement links to its tests, and its code is the lines those tests run: its
code regions, from the per-test coverage contexts of one `pytest --cov=. --cov-context=test` run, where each context is
a pytest node ID. `earnest check` takes that coverage in its one test run, before the judge. The judge reads the code
regions, and mutmut breaks the files that hold them. A surviving mutant counts for a requirement when its line is in one
of that requirement's code regions. `earnest lint` runs no test, so it checks only that a requirement has the tests it
needs; a requirement whose tests run no code is a finding of `earnest check`.

The user decided this on 2026-12-07. It restores the decision of PR #41 (merge commit `6dfa78d`), decisions 2 and 8 of
[Decisions this plan implements](/docs/superpowers/plans/2026-11-27-openspec-package.md#decisions-this-plan-implements),
and its region rule, which the [Code region](#domain-terms) term states. It keeps one difference: PR #41 decision 8 also
took the IDs off the tests and bound a BDD scenario to its spec scenario by title. This design keeps the IDs on the tests
([D2](#d2), user, 2026-12-02), and the user's decision of 2026-12-07 confirms it: tests carry the requirement or scenario
ID.

Alternatives it beat: an `[impl->...]` tag in code, as earnest reads it until change 9: a tag goes stale when the code moves, an
agent can tag code that the tests never run, and the tag repeats what coverage measures.

## Risks

- **Nothing measures how often the judge is right.** A person who disagrees with a verdict records an override
  ([D10](#d10)).
- **The first judge run after the upgrade asks every question again.** The prompt changes, so saved answers no longer
  apply, and a real model costs money.
- **ID tags stop a strict pytest-bdd run.** pytest-bdd turns a tag into a pytest marker, and an unknown marker fails a run
  that treats warnings as errors. A `pytest_bdd_apply_tag` hook that accepts ID tags fixes it, as a trial run showed.
  This repository needs the hook, and the user guidance has to mention it.
- **A team can tick every box early or late.** [D4](#d4) trusts the task list. Archiving removes that trust,
  because the main specs are always checked in full.
- **Only `earnest check` sees a requirement whose tests run no code.** `earnest check` needs a model, and CI and the
  pre-commit hook run `earnest lint`. A tag in code gave that finding to the lint step; the test run now gives it to
  `earnest check` alone ([D17](#d17)).
- **Code regions can be large.** An integration test runs much of the program, and every line it runs is in its
  requirement's code regions ([D17](#d17)). The judge's question, and its cost, grow with them.
- **Code that a test reaches only through a subprocess is in no code region.** Per-test coverage records the test
  process only. This repository's BDD steps and integration tests run `earnest` as a subprocess, through
  `run_earnest` in `tests/sarif.py`.
- **Change 9 judges every requirement again.** Every code region and every override fingerprint changes, so the saved
  verdicts no longer apply and each `Override:` line needs its new fingerprint.
- **`earnest lint` sees the code regions of the last check.** Code that the tests start to run after that check counts
  from the next `earnest check`.

## Open questions

| Question | Owner | Settled |
| --- | --- | --- |
| Which of the 19 remaining BDD scenarios need new wording? | User | In the specs of the build change that moves each one |
| The `Needs:` line loses `impl` ([D17](#d17)). Does every requirement then need code, or may a requirement say that it needs no code? Recommended: every requirement needs code, with no opt-out until a real requirement asks for one. | User | Before change 9 is proposed |
| Per-test coverage is Python only; PR #41 decision 8 put JavaScript out of scope. Does a requirement whose tests are all TypeScript get no code region and a note, or wait for Jest per-test coverage? Recommended: a note now, and Jest coverage as a future direction. | User | Before change 9 is proposed |
| Is an `[impl->...]` left in code reported, or ignored, as PR #41 decision 19 accepted? Once `impl` leaves the tag types, the near-miss rule of the index reports it already, with a fix that names `utest` or `itest`. Recommended: keep that finding, with a fix that says to remove the tag; it needs no new rule, and ignoring it needs code of its own. [SC8](../proposal.md#sc8) as revised holds either way. | User | Before change 9 is proposed |
| Is a code region a run of lines, as PR #41 had it, or a whole function? Recommended: runs of lines, which coverage gives with no parser. | User | Before change 9 is proposed |
| pytest-cov must be installed in the interpreter that runs earnest, as mutmut is today. Is that dependency approved? Recommended: yes, with exit code 2 and a message that names it when it is missing. | User | Before change 9 is proposed |
| Does change 9 also report code that no test runs, and code left behind when a scenario is removed, or is that later? Recommended: later; the proposal lists it under future directions. | User | Before change 9 is proposed |
| `earnest lint` takes the code regions from the record, at the places the last check judged. Is that right, or does lint show no evidence level? Recommended: the record, so lint keeps showing held evidence. | User | Before change 9 is proposed |
| Test helpers that no test ID names, such as `tests/sarif.py`: part of a code region or left out with the test files? Recommended: left out when they sit in a folder named `tests` or `test`, as files of collected tests and `conftest.py` are. | User | Before change 9 is proposed |
| From change 6 on, is a requirement whose BDD scenario fails not met, as with a failing tagged test, or does the failure stop the check, as an untagged failing test does? Recommended: not met, because the scenario ID names the requirement. | User | Before change 6 is proposed |
