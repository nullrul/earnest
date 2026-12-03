# Architecture

The actors and the success criteria ([SC1](../proposal.md#sc1) to [SC10](../proposal.md#sc10)) are defined in [proposal.md](../proposal.md).

## Use cases

| Actor | Use case | Command | Criteria |
| --- | --- | --- | --- |
| Coding agent | Lint the IDs while building an open change, and fix what is reported | `earnest check` | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC5](../proposal.md#sc5), [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |
| Repo maintainer | Decide whether a change is ready to archive | `earnest check --evidence` | [SC2](../proposal.md#sc2), [SC3](../proposal.md#sc3), [SC4](../proposal.md#sc4) |
| CI pipeline | Block a merge that breaks the link between specs, code and tests | `earnest check` | [SC6](../proposal.md#sc6), [SC10](../proposal.md#sc10) |

## Domain terms

| Term | Meaning and rules |
| --- | --- |
| Requirement | A `### Requirement:` block in an OpenSpec spec: an ID line, a SHALL statement, then scenarios. A SHALL statement is text with the word SHALL or MUST, as OpenSpec accepts both. |
| Scenario | A `#### Scenario:` block inside a requirement: an ID line, then its steps. |
| ID | `<project>-<kind>-<number>~<revision>`, such as `earnest-req-12~1`. The kind is `req` for a requirement and `scn` (new) for a scenario. Every ID in a project starts with the same project name, in lower-case letters, digits and hyphens. The number counts up from 1 for each kind and is used once; the revision counts up from 1. See [D2](#d2) and [D11](#d11). |
| ID line | The ID in backticks, alone on the first non-blank line under the block's heading. |
| Main specs | The specs of what the system does now. |
| Open change | A change folder that is not archived. Its deltas add, modify, rename or remove requirements. |
| Finished change | An open change with a task list in which every box is ticked. Any other open change is unfinished. |
| Effective specs | The main specs with the deltas of every open change laid over them. Every check reads these. |
| Tag | An ID written beside code or a test. It links them to a requirement or a scenario. |
| Finding | One reported problem: a rule, a level, a file and a line. An error fails the run; a warning or a note does not. |

Invariants:

1. A delta replaces the main-spec block with the same capability and heading, as OpenSpec's archive does. Renames apply
   first. A removed requirement leaves the effective specs.
2. Archiving an open change leaves the effective specs the same, so it leaves the findings the same ([SC2](../proposal.md#sc2)).
3. A modified or renamed requirement keeps its ID number. A delta that drops or changes it is an error, because OpenSpec
   2.2.0 archives such a delta without a warning and the main spec loses the ID.
4. At most one open change touches a requirement. A second is an error in both, because OpenSpec 2.2.0 lets the later
   archive overwrite the earlier one without a warning.
5. A requirement needs code and a unit test, as it does today, and a `Needs:` line can change that. A scenario needs
   exactly one BDD scenario. Every BDD scenario carries exactly one scenario ID.
6. A requirement's revision covers its statement, and a scenario's covers its steps. Each rises on its own.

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
  earnest -- "asks, with --judge or --evidence" --> model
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
    tools["pytest and mutmut"]
    tree[("Work tree")]
  end
  model["Model API"]
  cli -- "reads" --> tree
  cli -- "reads; writes with --judge or --evidence" --> record
  cli -- "creates and deletes, with --evidence" --> copy
  cli -- "runs, with --evidence" --> tools
  tools -- "run in" --> copy
  cli -- "asks, with --judge or --evidence" --> model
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
| Command surface | Parse the arguments, call the parts in order, choose the exit code | Loses `plan`, `calibrate`, `--stage`, `--intent` and `--task` |
| Scanner | List the project's files and pick out tags in code, tests and `.feature` files | Loses the AI-DLC file rules; walks the folders itself in place of asking Git; learns where a BDD scenario starts and where a nested project begins |
| Spec reader | Turn main specs and open changes into the effective specs | New. Replaces the reading of items from any Markdown file |
| Index | Join requirements and scenarios with the tags that name them | Loses the other item types and their link lines; gains scenarios |
| ID checks | Report missing, malformed, duplicate, mismatched and outdated IDs, and missing code or tests | Loses the plan rules; gains the spec and BDD rules |
| Judge | Ask the model whether the code does, and the tests check, what a requirement and its scenarios say | Reads the SHALL statement and the scenarios in place of one EARS sentence; loses calibration |
| Evidence | Break tagged code in a temporary copy and see whether the tests notice | Keeps mutation evidence; loses diff impact |
| Reporter | Write SARIF, the summary and the assessment record | Loses the stage, intent and unit fields |

The plan component and the EARS parser are removed.

## Layers

| Layer | Its one job | May call |
| --- | --- | --- |
| Command surface | Order the work of one run | Every layer below |
| Judge, Evidence | Add an opinion or a proof that needs a model or a test run | Index, Reporter's finding and record types, Scanner |
| ID checks | Decide findings from the index alone | Index, Reporter's finding types |
| Index | Hold the joined graph | Nothing |
| Spec reader | Turn the spec files into plain values | Index's value types, Scanner's folder walk |
| Scanner | Turn the code, test and `.feature` files into plain values | Index's value types |
| Reporter | Turn results into output | Nothing |

The command surface passes each part's result to the next. Evidence also calls the judge's helpers, as it does today.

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
  findings -- "open work of an unfinished change becomes a note" --> out
```

With `--judge`, the judge adds its findings from the same index. With `--evidence`, the evidence layer follows the judge.

## Interfaces

### Command line

| Command | Does | Exit code |
| --- | --- | --- |
| `earnest check` | The lint step: ID checks on the effective specs | 0 with no error, 1 with an error, 2 when it cannot run |
| `earnest check --judge` | The lint step, then the judge | the same |
| `earnest check --evidence` | The lint step, the judge, then mutation evidence | the same |

A folder with no `openspec/`, or with neither a main spec nor an open change in it, gives exit code 2 and a message that
says so ([SC6](../proposal.md#sc6)). An open change without deltas, such as a design change, is enough for the check to
run.

### Operations

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Scan the project | Scanner | Project folder | Tags, BDD scenarios and code regions | Reads the work tree |
| Read the specs | Spec reader | Main specs, open changes | Effective specs, and findings for what it cannot read | Reads the work tree |
| Build the index | Index | Effective specs, tags | The joined graph | Neither |
| Check the IDs | ID checks | Index | Findings | Neither |
| Judge the requirements | Judge | Index, record, model | Findings, levels, answers to keep | Reads code and tests; asks the model |
| Gather evidence | Evidence | Index, levels | Findings, evidence entries | Writes only its temporary copy |
| Report | Reporter | Findings, levels, run details | SARIF, summary, record | Writes the record in a `--judge` or `--evidence` run |

### How an ID is written

In a spec:

```markdown
### Requirement: Login
`earnest-req-12~1`

The system SHALL accept a valid password.

#### Scenario: Valid password
`earnest-scn-34~1`

- **WHEN** a valid password is sent
- **THEN** access is given
```

In code and unit tests: a comment that holds `[impl->earnest-req-12~1]` or `[utest->earnest-req-12~1]`.

In a `.feature` file:

```gherkin
@earnest-scn-34~1
Scenario: Valid password
```

### Findings of the lint step

| Problem | Level | Criteria |
| --- | --- | --- |
| A requirement or scenario has no ID line, or a malformed one | error | [SC5](../proposal.md#sc5) |
| A number is used twice for one kind in the effective specs, or an ID has another project name than the rest | error | [SC5](../proposal.md#sc5) |
| A requirement has no SHALL statement or no scenario, or a delta names a requirement that does not exist | error | [SC5](../proposal.md#sc5) |
| A delta drops or renumbers the ID of a requirement it modifies | error | [SC5](../proposal.md#sc5) |
| Two open changes touch one requirement | error | [SC5](../proposal.md#sc5) |
| A delta changes the text of a requirement or scenario and keeps its revision | error | [SC8](../proposal.md#sc8) |
| A requirement has no code or no test | error; note while its change is unfinished | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |
| A scenario has no BDD scenario | error; note while its change is unfinished | [SC9](../proposal.md#sc9) |
| A scenario has more than one BDD scenario | error | [SC9](../proposal.md#sc9) |
| A BDD scenario has no scenario ID, or several | error | [SC9](../proposal.md#sc9) |
| A tag names an older revision | error; note while the change that raised it is unfinished | [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |
| A tag names a removed requirement or scenario | error; note while the change that removed it is unfinished | [SC9](../proposal.md#sc9) |
| A tag names a newer revision, or an ID that no spec defines | error | [SC9](../proposal.md#sc9) |

### Assessment record

The record keeps the judge's answers and the evidence. The calibration result, the stage runs, the approved texts and the
coverage map are removed, and the version rises. An older record is read without the removed parts and written back in
the new form by the next run that writes it.

## Runtime and permissions

- The lint step is read-only. It needs no network, no model, no test run, no Git and no OpenSpec CLI.
- `--judge` sends requirement text, scenarios and tagged code and tests to the model that `EARNEST_JUDGE` names. Text
  from the repository is marked as untrusted data in the prompt, as it is today.
- `--evidence` runs the repository's tests in a temporary copy and deletes the copy at the end.
- Only `--judge` and `--evidence` write, and they write only the assessment record.
- Specs and changes are written by people, agents and the OpenSpec CLI. earnest reads them.

## Decisions

### D1

earnest reads the spec files itself. A test compares its reading with the pinned OpenSpec CLI's, so a format change shows up.

Alternatives it beat: calling `openspec show --json`: its spec output has no line numbers, which [SC1](../proposal.md#sc1) and [SC5](../proposal.md#sc5) need, and every lint run would need Node.

### D2

A scenario's ID is the same text in the spec and in the `.feature` file, where it is a plain tag.

Alternatives it beat: `@stest:` before the ID, today's tag form: longer, and the two IDs no longer look the same. Matching by title: a reworded title breaks the link.

### D3

`earnest check` without options is the linter, and both the pre-commit hook and CI run it.

Alternatives it beat: a custom markdownlint rule with a Gherkin linter: each checks one file at a time, so matching would still need a third tool, and the ID grammar would live in three places. A separate script: a second reader of the same files.

### D4

Work that an unfinished change still has to do is a note, and it becomes an error when every task is ticked.

Alternatives it beat: always an error: a pull request that only proposes a change fails CI. Always a note: a gap surfaces only after archiving, which breaks [SC2](../proposal.md#sc2). A `--change` option: the caller has to remember it.

### D5

When a delta changes the text of a requirement or scenario, its revision must rise. The check compares the delta with the main spec.

Alternatives it beat: trusting the author: an unchanged revision leaves old code and tests looking current, and [SC8](../proposal.md#sc8) catches nothing.

### D6

A folder below the root that has its own `openspec/` is a separate project, and the scan leaves it out. This keeps test fixtures out of this repository's lint run.

Alternatives it beat: a configuration file with exclusions: a new file format for one need.

### D7

The judge reads the statement and all scenarios of a requirement in one question, as untrusted text.

Alternatives it beat: one question per scenario: more model calls for the same code.

### D8

A BDD scenario counts as the test of its spec scenario only. The judge and the evidence use the tests tagged to the requirement.

Alternatives it beat: giving the `.feature` text to the judge: it repeats the spec's own words, so it proves nothing about the code.

### D9

earnest runs without Git. The scanner walks the project folder for code, tests and `.feature` files, because the tags
live there and only the specs live in `openspec/`. It leaves out the folders that pytest leaves out by default: hidden
folders, `node_modules`, `build`, `dist` and virtual environments. It also leaves out a top-level `mutants` folder, which
mutmut fills with copies of the code. The report no longer names a commit or says whether files changed.

The evidence runs the tests in a copy that holds more than the scanner reads, because a test may read `.github` or a fixture
with a hidden folder. The copy leaves out the other hidden folders at the project's top, checkouts inside the project, caches
marked with `CACHEDIR.TAG`, `node_modules`, `__pycache__`, virtual environments, a top-level `mutants` folder and `.env` files.

Alternatives it beat: asking Git for the file list, as today: every project then has to be a Git repository with a commit.
Reading `.gitignore` files: a new dependency for a list that fixed names already cover.

### D10

An override names a fingerprint of the code it was written for, in place of a commit:
`Override: earnest-req-12~1 implemented at <fingerprint>, <reason>`. The judge's finding prints the fingerprint to copy. When
the tagged code changes, the fingerprint no longer matches, and earnest asks the judge again and reports the override.

Alternatives it beat: an override that holds until the requirement's revision rises: later changes to the code would go
unjudged. A commit, as today: it needs Git.

### D11

An ID is the project name, the kind, a counter and the revision. The finding for a missing ID names the next free number,
one above the highest in the main specs, the open changes and the archive, so a removed requirement's number stays
retired. earnest learns the project name from the IDs already in the specs, and a person writes the first one.

Two branches can take the same number. Each is fine alone, and the lint step reports the duplicate once they are merged.
The change that is not archived yet then takes the next free number.

Messages show the heading beside the ID, because the ID alone does not say what it is about.

Alternatives it beat: a name in the ID, as today: names collide and read oddly, and go stale when the heading changes. A
random code: it avoids the clash between branches, and is harder to read, say and sort.

### D12

`earnest calibrate` is removed, with its saved result and the `judge-uncalibrated` warning. The judge runs with the model
that `EARNEST_JUDGE` names.

Alternatives it beat: keeping it: a second command, a fixture format and ten verdicts written by a person, for a check
that runs only when the model or the prompt changes.

## Risks

- **Nothing measures how often the judge is right.** A person who disagrees with a verdict records an override
  ([D10](#d10)).
- **The first judge run after the upgrade asks every question again.** The prompt changes, so saved answers no longer
  apply, and a real model costs money.
- **ID tags stop a strict pytest-bdd run.** pytest-bdd turns a tag into a pytest marker, and an unknown marker fails a run
  that treats warnings as errors. A `pytest_bdd_apply_tag` hook that accepts ID tags fixes it, as a trial run showed.
  This repository needs the hook, and the user guidance has to mention it.
- **A team can tick every box early or late.** [D4](#d4) trusts the task list. Archiving removes that trust, because the main
  specs are always checked in full.

## Open questions

| Question | Owner | Settled |
| --- | --- | --- |
| Which of the 19 remaining BDD scenarios need new wording? | User | In the specs of the build change that moves each one |
