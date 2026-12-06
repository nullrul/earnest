# Architecture

The actors and the success criteria ([SC1](../proposal.md#sc1) to [SC11](../proposal.md#sc11)) are defined in [proposal.md](../proposal.md).

## Use cases

| Actor | Use case | Command | Criteria |
| --- | --- | --- | --- |
| Coding agent | Lint the IDs while building an open change, and fix what is reported | `earnest lint` | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2), [SC5](../proposal.md#sc5), [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |
| Repo maintainer | Decide whether a change is ready to archive | `earnest check` | [SC2](../proposal.md#sc2), [SC3](../proposal.md#sc3), [SC4](../proposal.md#sc4), [SC11](../proposal.md#sc11) |
| CI pipeline | Block a merge that breaks the link between specs, code and tests | `earnest lint` | [SC6](../proposal.md#sc6), [SC10](../proposal.md#sc10) |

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
| Tag | An ID written beside code or a test. It links them to a requirement or a scenario. |
| Finding | One reported problem: a rule, a level, a file and a line. An error fails the run; a warning or a note does not. |

Invariants:

1. A delta replaces the main-spec block with the same capability and heading, as OpenSpec's archive does. Renames apply
   first. A removed requirement leaves the effective specs. earnest applies open changes in folder-name order. When two open
   changes modify one requirement, the later one wins and earnest gives no finding ([D16](#d16)).
2. Archiving an open change leaves the effective specs the same, so it leaves the findings the same ([SC2](../proposal.md#sc2)).
3. A modified or renamed requirement keeps its ID number. A delta that drops or changes it is an error, because OpenSpec
   2.2.0 archives such a delta without a warning and the main spec loses the ID.
4. A requirement needs code and a unit test, as it does today, and a `Needs:` line can change that. A scenario needs
   exactly one BDD scenario. Every BDD scenario carries exactly one scenario ID.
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
    tools["pytest and mutmut"]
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
| Scanner | List the project's files and pick out tags in code, tests and `.feature` files | Loses the AI-DLC file rules; walks the folders itself in place of asking Git; learns where a BDD scenario starts and where a nested project begins |
| Spec reader | Turn main specs and open changes into the effective specs | New. Replaces the reading of items from any Markdown file |
| Index | Join requirements and scenarios with the tags that name them | Loses the other item types and their link lines; gains scenarios |
| ID checks | Report missing, malformed, duplicate and mismatched IDs, and missing code or tests | Loses the plan rules; gains the spec and BDD rules |
| Judge | Ask the model whether the code does, and the tests check, what a requirement and its scenarios say | Reads the SHALL statement and the scenarios in place of one EARS sentence; loses calibration; asks first whether changed text alters what the requirement demands ([D14](#d14)) |
| Evidence | Run the tests in a temporary copy, then break tagged code and see whether the tests notice | Keeps mutation evidence; loses diff impact |
| Reporter | Write SARIF, the summary and the assessment record | Loses the stage, intent and unit fields |

The plan component and the EARS parser are removed.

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
  findings -- "open work of an unfinished change is pending, D4" --> out
```

## Data flow: one check run

`earnest check` runs the lint step first. Then, for each requirement:

```mermaid
flowchart TD
  start["Requirement in the index"]
  same{"Text, code and tests the same as at the last judgement?"}
  text{"Text changed?"}
  ask{"Change question: does the new text alter what the requirement demands?"}
  keep["Keep the verdicts; record the digest of the new text"]
  judge["Judge code and tests against the current text"]
  cached["Keep the saved verdicts, with no model call"]
  tests{"Tagged tests pass?"}
  unmet["Requirement not met"]
  mutate["Mutation step"]
  start --> same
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
Git cannot give its old text. See [D13](#d13), [D14](#d14) and [D15](#d15). The evidence step works as it does today.

## Interfaces

### Command line

| Command | Does | Exit code |
| --- | --- | --- |
| `earnest lint` | The lint step: ID checks on the effective specs, from the files alone | 0 with no error, 1 with an error, 2 when it cannot run |
| `earnest check` | The lint step, then the judge, then the evidence. The evidence always runs | the same |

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
| Judge the requirements | Judge | Index, record, Spec reader, model | Findings, levels, answers, judged regions, and per requirement a commit and a digest to keep | Reads code and tests; gets old spec text from the Spec reader, which reads Git; asks the model |
| Gather evidence | Evidence | Index, levels | Findings, evidence entries | Writes only its temporary copy |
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

In code and unit tests: a comment that holds `[impl->earnest-req-12]` or `[utest->earnest-req-12]`.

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
| A requirement has no code or no test | error; in an unfinished change, see [D4](#d4) | [SC1](../proposal.md#sc1), [SC2](../proposal.md#sc2) |
| A scenario has no BDD scenario | error; in an unfinished change, see [D4](#d4) | [SC9](../proposal.md#sc9) |
| A scenario has more than one BDD scenario | error | [SC9](../proposal.md#sc9) |
| A BDD scenario has no scenario ID, or several | error | [SC9](../proposal.md#sc9) |
| A tag names a removed requirement or scenario | error; while the change that removed it is unfinished, see [D4](#d4) | [SC9](../proposal.md#sc9) |
| A tag names an ID that no spec defines | error | [SC8](../proposal.md#sc8), [SC9](../proposal.md#sc9) |

### Assessment record

The record keeps the judge's answers, the text of each code and test region it judged, per requirement a commit and the
digest of the text it last judged ([D15](#d15)), and the evidence.
The calibration result, the stage runs, the approved texts and the
coverage map are removed, and the version rises. An older record is read without the removed parts and written back in
the new form by the next run that writes it.

## Runtime and permissions

- The lint step is read-only. It needs no network, no model, no test run, no Git and no OpenSpec CLI.
- `earnest check` sends requirement text, scenarios and tagged code and tests to the model that `EARNEST_JUDGE` names.
  The change question sends only the old and the new text. Text from the repository is marked as untrusted data in the
  prompt, as it is today.
- `earnest check` reads the old text of an edited spec from Git, in `src/earnest/specs.py`: one batched
  `git cat-file --batch` process for the whole check and one `git rev-parse --verify HEAD`, through `subprocess`. It calls Git for
  nothing else. Without Git it
  judges a changed requirement in full ([D9](#d9)).
- `earnest check` runs the repository's tests in a temporary copy and deletes the copy at the end.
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
`earnest check` runs on demand: the lint step, then the judge, then the evidence. The judge is part of `earnest check`,
with no `--judge` option.

Alternatives it beat: `earnest check` without options as the linter, with `--judge` to add the judge: one command with two
jobs, and a check run that leaves out the judge, which is the part a person asks for. a custom markdownlint rule with a Gherkin linter: each checks one file at a time, so matching would still need a third tool, and the ID grammar would live in three places. A separate script: a second reader of the same files.

### D4

While an open change has an unticked box in its `tasks.md` (OpenSpec's own task checkboxes), a requirement that it adds
or modifies and that lacks code or a test is **pending**, not an error. The same holds for a scenario with no BDD
scenario and for a tag that names a requirement the change removes. Once every box is ticked, each of these is an error.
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

A BDD scenario counts as the test of its spec scenario only. The judge and the evidence use the tests tagged to the requirement.

Alternatives it beat: giving the `.feature` text to the judge: it repeats the spec's own words, so it proves nothing about the code.

### D9

earnest runs without Git. The scanner walks the project folder for code, tests and `.feature` files, because the tags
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
`Override: earnest-req-12 implemented at <fingerprint>, <reason>`. The judge's finding prints the fingerprint to copy. When
the tagged code changes, the fingerprint no longer matches, and earnest asks the judge again and reports the override.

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

## Open questions

| Question | Owner | Settled |
| --- | --- | --- |
| Which of the 19 remaining BDD scenarios need new wording? | User | In the specs of the build change that moves each one |
