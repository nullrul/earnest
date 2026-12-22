# Proposal

## Why

A maintainer needs to know whether a proposed change meets its requirements before it enters the main specs.
A check can give a misleading answer if it ignores an open change, includes unrelated proposals or accepts stale
evidence. The result should identify the requirements and scenarios in scope and show which tests support them.

## What Changes

- Earnest checks the main specs by default. A maintainer can select one open change by name. Both `earnest lint` and
  `earnest check` apply only that change to the main specs. A selected addition works before the first main spec exists.
- Extend the selected change's additions and modifications to support renames and removals. Preserve IDs when
  wording or headings change. Report conflicts, missing targets and lost IDs at their source. An invalid
  selection cannot produce an empty success.
- The existing checks run on those requirements: links to tests, missing tests, tests that run no code, the model's
  judgement, and evidence from deliberately broken code.
- The check on how a requirement is worded follows OpenSpec's form: a SHALL statement with scenarios.
- earnest's requirement ID stays, because OpenSpec identifies a requirement only by its heading. Each OpenSpec
  requirement carries its ID line, for example `earnest-req-12`: the project name, the kind and a counter.
  Tests point to that ID, for example `[utest->earnest-req-12]`.
- **BREAKING**: code carries no ID. A requirement's code is the lines that its tests run, which `earnest check` measures
  with per-test coverage. The `[impl->...]` tag is removed, and so is the `impl` entry of a `Needs:` line.
- **BREAKING**: this form replaces today's `req~login~1`, where a person had to invent a name that nobody else used.
- Each spec scenario and its corresponding BDD scenario carry the same stable ID. Their link is one to one.
  The BDD run contributes coverage to its requirement. Each required unit or integration test remains mandatory.
- **BREAKING**: IDs lose the revision that change 3 gave them. `earnest-req-12~1` becomes `earnest-req-12`, in specs,
  tags and overrides.
- `earnest lint` runs the ID checks: it reads files only, with no model and no test run, so it fits an editor hook, a
  pre-commit hook and CI.
- `earnest check` runs lint and measures the current tests before judging or reusing verdicts. If mandatory
  evidence is missing or a required case fails to pass, the check stops with a nonzero exit before judgment, verdict
  reuse or mutation testing. After mandatory evidence passes, Earnest reuses valid verdicts for unchanged inputs
  without a model call. The judge evaluates the statement and all its scenarios together when a new verdict
  is needed. The mutation check then measures whether the tests notice deliberately broken code.
- Measure individual pytest and Jest tests and report uncovered code, including coverage lost when a scenario
  is removed ([SC12](#sc12) and [SC13](#sc13)).
- Validate a Lean contract and generate a mechanically checked proof for one example ([SC15](#sc15) and
  [SC16](#sc16)).
- A selected change with an unticked task in `tasks.md` can report missing links as pending during authoring.
  Pending findings guide the author. They cannot supply evidence or turn an unfinished or incorrect run into
  a completed one. A finished change receives the same checks as its archived requirements.
- Run Earnest from the project root containing `openspec/`. It checks the files as they are and runs without Git.
  When available, Git supplies only the previous text of an edited spec. Reports omit commits and working-tree status.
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

With one open change selected, its requirements and unaffected main requirements get checked together.
Other open changes and archived deltas contribute nothing to that selection. A renamed requirement keeps its
ID. A removed requirement leaves the selection. Archiving a finished change with code and tests unchanged
preserves the findings, apart from source locations that move into the main specs.

Select an addition directly from the open change when the main specs are empty. An invalid selection, a missing
target or a conflicting operation reports the problem at its source and cannot pass as an empty selection.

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

Every spec scenario has exactly one BDD scenario with the same ID. Earnest reports missing, duplicate,
ambiguous and unmatched links in both directions with the affected file and line.

### SC10

The ID checks ([SC5](#sc5), [SC8](#sc8) and [SC9](#sc9)) run in `earnest lint` without a model or test run.
An error in any of these checks fails lint. The project runs the command through Make, pre-commit and CI.
The completed repository passes. A copy with a broken ID fails and identifies its location.

### SC11

A wording-only edit preserves valid verdicts when the code and tests are unchanged. A change in required behavior
makes `earnest check` judge the code and tests against the new text. Both paths require current test evidence.

### SC12

For both Python with pytest and TypeScript with Jest, run two tests that share a line and take different branches.
Each test gets credit for the shared line and only its own branch. Show the original TypeScript file and lines.
A suite-wide total alone cannot establish which test ran a line.

### SC13

Report by file and line the executable code no measured test runs, including a file no test loads. Remove a
scenario that covered one unique region and one shared region. Flag the surviving unique region as newly
uncovered. The shared region stays covered while any remaining test runs it. Leave the source untouched.

Compare recorded coverage for the removed scenario with current measurements of the same source regions.
Without a reliable comparison, report current gaps and mark the comparison unavailable. Distinguish missing
measurements from measured zero coverage.

### SC14

A required case must run and pass. A missing, skipped, deselected or failing required case stops `earnest check`
with a nonzero exit before judgment, verdict reuse or mutation testing. An optional skip stays optional.
A stale or unrelated report cannot supply current evidence.

An unfinished run or missing output remains incomplete. A finished run with incorrect output fails independent
validation. A correct run with fresh, validated output and all mandatory evidence can complete. An unchanged
rerun measures the tests again and makes zero new judge calls.

### SC15

For the [capacity counter](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots),
independent checks must reject a weak contract allowing any value from zero through capacity. With five slots
and two occupied it admits zero when only three is valid. Also reject a contract that requires a positive result
when the counter is full. Resolve ambiguous requirements with the maintainer before freezing a contract.

### SC16

Generate a proof for the frozen contract and have Lean check it against the same executable counter the
behavioral tests exercise. Reject missing, invalid, unfinished or unrelated proofs. Change the requirement,
contract and implementation one at a time. Each change makes the old proof stale, even if a judge verdict
can be reused. Withhold a required behavioral test and verify that a checked proof alone cannot pass the run.

## Scope

- One project, checked from its top folder. Each run uses the main specs alone or together with one selected
  open change. Archived requirements enter through the main specs.
- Preserve the languages and test formats Earnest already reads. Use each linked test's measured coverage.
  Support pytest for Python and Jest as the first TypeScript runner in this release.
- Report uncovered code and coverage lost after scenario removal for review. Earnest never deletes code in response.
- The judge and its overrides, and the mutation evidence, working from OpenSpec requirements.
- The project's own guidance and test fixtures, updated to describe and use OpenSpec.
- Supervision covers local runs. Remote supervision and production cancellation are out of scope
  (owner decision, 2026-12-22). They are not verified, and local completion checks establish neither.

### Lean contract validation and proof generation

Release requires one complete demonstration using the
[remaining-capacity specification](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md) (new)
in a separate example project. OpenSpec remains the source of truth.

1. Derive a candidate Lean contract from the requirement and its scenarios, retaining their stable IDs.
2. An independent checker derives positive, negative and boundary cases from the same OpenSpec text alone,
   before seeing the candidate contract, implementation or proof. Use Lean and counterexamples or mutations to
   expose contracts that permit forbidden results or exclude valid ones.
3. Correct translation mistakes and repeat validation. Refer missing or ambiguous rules to the maintainer.
   Never silently strengthen the requirement to exclude a counterexample.
4. After review and validation, freeze and version the contract with its evidence. Generate a proof candidate
   against the actual Lean implementation. If Lean rejects the proof, revisit the proof or implementation.
   A contract change requires fresh validation.
5. Report contract validation, the mechanically checked proof and executable test results separately. Bind
   the evidence to the exact requirement and scenarios, contract and implementation versions. Identify the proof
   Lean checked. A proof about a separate model requires an established connection to the actual implementation.

The release covers this one non-cryptographic example. Proving arbitrary programs and generating application
code are outside its scope.

## Future directions

- A future settings file such as `.earnest.yaml` could identify the project root and an alternate location for
  specs. Mandatory evidence rules stay fixed.
- Run the judge and the mutation evidence on this repository in CI.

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
