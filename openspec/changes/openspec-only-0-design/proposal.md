# Proposal

## Why

earnest checks that code really does what its requirements say. Today it takes the plan for that work from AI-DLC
records and the requirements from its own notation. This project now plans with OpenSpec, and earnest passes over an
OpenSpec requirement without a word: no check runs on it and no problem is reported.

Supporting one planning method keeps the tool small and makes its answer easy to trust. The outcome is that a team
planning with OpenSpec runs earnest on its repository as it stands and learns which requirements are built, tested and
earnestly implemented, including those of a change that is still open.

## What Changes

- earnest reads its requirements, with their scenarios, from the OpenSpec main specs and from every open change.
- A requirement that an open change adds or modifies is checked before the change is archived.
- The existing checks run on those requirements: links to tests, missing tests, tests that run no code, the model's
  judgement, and evidence from deliberately broken code.
- The check on how a requirement is worded follows OpenSpec's form: a SHALL statement with scenarios.
- earnest's requirement ID stays, because OpenSpec identifies a requirement only by its heading. Each OpenSpec
  requirement carries its ID line, for example `earnest-req-12`: the project name, the kind and a counter.
  Tests point to that ID, for example `[utest->earnest-req-12]`.
- **BREAKING**: code carries no ID. A requirement's code is the lines that its tests run, which `earnest check` measures
  with per-test coverage. The `[impl->...]` tag is removed, and so is the `impl` entry of a `Needs:` line.
- **BREAKING**: this form replaces today's `req~login~1`, where a person had to invent a name that nobody else used.
- Every scenario in a spec carries an ID too, and the BDD scenario that tests it, in a `.feature` file, carries the same
  ID.
- **BREAKING**: IDs lose the revision that change 3 gave them. `earnest-req-12~1` becomes `earnest-req-12`, in specs,
  tags and overrides.
- `earnest lint` runs the ID checks: it reads files only, with no model and no test run, so it fits an editor hook, a
  pre-commit hook and CI.
- **BREAKING**: `earnest check` runs the lint step, then the tests, then the judge, then the mutation evidence, on
  demand. The `--judge` option is removed, and the evidence always runs. The judge asks the model only about a requirement whose text, code or tests changed since it last judged
  it, and a reworded requirement keeps its verdicts.
- A requirement that an unfinished open change adds or modifies, and that lacks code or a test, is shown as pending, not
  as an error. An unfinished change has an unticked box in its `tasks.md`.
- earnest works like a test runner: it runs in the folder that holds `openspec/`, reads the files as they are and reports
  what it finds. It runs without Git and reads only the old text of an edited spec from it. Its report no longer names a
  commit or says whether files changed.
- **BREAKING**: a judge override names a fingerprint of the code it was written for, in place of a commit.
- **BREAKING**: OpenSpec becomes the only place requirements are read from. An ID line counts inside an OpenSpec
  requirement; one in any other Markdown file has no effect.
- **BREAKING**: OpenSpec's own documents replace earnest's other item types: tenets, goals, features, designs and tasks.
- **BREAKING**: AI-DLC support is removed: its records, stages, units and approvals, the plan report, the check of a
  single stage, and every finding and report field that exists only for them. Their BDD scenarios, tests and fixtures
  are deleted with them.
- **BREAKING**: the three checks that start from an AI-DLC approval are removed: code changed outside the current task,
  the impact of a code change, and requirement text changed after approval.
- **BREAKING**: `earnest calibrate` is removed, with its saved result and the warning about an uncalibrated judge.

## Who it is for

- **The repo maintainer** owns the specs and decides whether a change is ready to archive or merge.
- **The coding agent** builds an open change and uses earnest's findings to correct its own work.
- **The CI pipeline** runs earnest without a person present and acts on its exit code and report.

## Success criteria

### SC1

Every requirement in the main specs that lacks code or a test is reported, with the file and line of the
requirement.

### SC2

Every requirement that an open change adds or modifies gets the same checks as one in the main specs.
Archiving the change, with code and tests untouched, leaves the result of those checks the same.

### SC3

The judgement of a requirement takes its scenarios into account: code that satisfies the SHALL statement and
breaks a scenario is reported.

### SC4

A requirement whose tests still pass when its code is deliberately broken is reported.

### SC5

A requirement or a spec scenario that has no ID, a malformed ID or an ID already in use, or that earnest
finds and cannot read, is reported with its file and line.

### SC6

In a folder with no OpenSpec specs or changes, earnest says so and exits with the code that means it could not run.

### SC8

A test whose tag names an ID that no requirement or scenario holds is reported with its file and line.

### SC9

Spec scenarios and BDD scenarios match one to one by ID. A spec scenario with no BDD scenario, a BDD scenario
with no ID, and a BDD scenario whose ID matches no spec scenario are each reported with file and line.

### SC10

The ID checks ([SC5](#sc5), [SC8](#sc8) and [SC9](#sc9)) run as one lint step, `earnest lint`, without a model or a test run, and
fail that step when they find a problem. This repository runs the step in its pre-commit hook and in CI.

### SC11

When the text of a requirement changes in words only, `earnest check` keeps its verdicts without judging the code and
tests again. When the change alters what the requirement demands, `earnest check` judges its code and tests against the
new text.

## Scope

- The main specs and all open changes of one project, read from its top folder. An archived change counts through the main specs it updated.
- The languages and test formats that earnest reads today. A requirement's code comes from the per-test coverage of
  Python tests that pytest runs.
- The judge and its overrides, and the mutation evidence, working from OpenSpec requirements.
- The project's own guidance and test fixtures, updated to describe and use OpenSpec.

## Future directions

- A settings file, such as `.earnest.yaml`, that marks the project's top folder and can name another place for the specs.
- Run the judge and the mutation evidence on this repository in CI.
- Per-test coverage of TypeScript tests, such as Jest's, so that a TypeScript requirement gets its code.
- Report code that no test runs, and code that stays behind when a scenario is removed.

## Capabilities

This change plans the feature and holds its design. The build changes that follow name the capabilities.

## Impact

- **Users**: a repository that keeps its requirements in other Markdown files moves them into OpenSpec
  specs before it upgrades. Its requirements, and the tags that point to them, get IDs in the
  new form. Its code loses its `[impl->...]` tags.
- **Command line**: the plan report, `earnest calibrate` and the options for stages, intents, tasks and `--judge` are
  removed. `earnest lint` is new.
- **Reports**: consumers of the stage, intent and unit fields lose those fields.
- **Saved results**: earnest's stored assessment changes shape, and the design settles how an existing one is treated.
- **This repository**: the Python package and its tests, the `verify-earnest` skill, the root `CLAUDE.md`, the lint
  steps, and the spec rules in `openspec/config.yaml`, which gain the ID rule. Change 4 edits only that rule, to drop `~N`. The BDD
  scenarios for AI-DLC, for calibration and for the three removed checks are deleted, and every one that stays gets a matching spec
  scenario.
