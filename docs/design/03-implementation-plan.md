# 03 — Implementation Plan

Status: draft, derived from `02-structural-design.md`, September 2026.

This document orders the build of the `earnest` package that
`02-structural-design.md` lays out, as a graph of milestones in the shape of
[[structure-implementation-plans-as-sequential-foundation-then-parallel-branches]]:
a sequential foundation that freezes the contracts the rest reads, then
branches that run in parallel once it holds. The `iterative-build-loop` skill
executes it one milestone per loop, with context cleared between loops, so each
milestone names everything a fresh session loads.

## Milestone DAG

```mermaid
flowchart LR
  M1["M1 trace_check"] --> M2["M2 stage_status"]
  M2 --> M2b["M2b unit_status"]
  M2 --> M3["M3 task_change"]
  M2 --> M4["M4 judge_check"]
  M2b --> M5["M5 evidence_check"]
  M2b --> M7["M7 aidlc_fork"]
  M3 --> M5
  M4 --> M5
  M4 --> M6["M6 calibration_gate"]
  M5 --> M8["M8 typescript_evidence"]
  M5 --> M9["M9 openspec_host"]
  M8 -. shared Node toolchain .- M9
  M9 -. "Tasks 1 to 14 before M8 Tasks 2 to 6" .-> M8
  classDef done fill:#d4edda,stroke:#2e7d32
  class M1,M2,M2b,M3,M4,M5,M6 done
```

M1 and M2 are the foundation. M1 fixes the index and the SARIF output that
every later milestone reads, and M2 adds the assessment record, the contract
that revision checks, the judge cache, the coverage-map commit, calibration and
the run header share. M2 also adds the Region rule, which M3 reads for
out-of-task and impact and M4 for the judge cache key and `override-drift`.
M3 and M4 then run in parallel, and M7 follows M2b. M2b adds per-unit stages,
units and team gates on routes with Units Generation; M5 and M7 wait on it,
because M5 shows a unit as done and M7 gates real intents of `classic`,
`enterprise`, `feature`, `mvp` and `workshop`. M5 joins M2b, M3 and M4:
evidence runs in `impact.py` beside impact, and `--evidence` implies `--judge`.
M6 continues the judge branch. Evidence has its own milestone so that M6 waits
on the judge alone, and the out-of-task check and impact have theirs so that M2
carries only the record, the stage engine and the Region rule. M8 follows M5
and adds TypeScript evidence through StrykerJS and Jest; it is part of v1.
M9 follows M5 too. Replanned on 2026-11-27, it adds `earnest-openspec`, a package that checks an
OpenSpec change for completion with no change to the user's specs, beside `earnest` and `ai-dlc`;
v1 includes M9's Tasks 1 to 14, which M8 builds on; only M9's Tasks 15 and 16 stay outside v1, though Tasks 4 to 11 build the `earnest-openspec` package inside it. M8 and M9 share one Node toolchain, which M8 creates once under
`packages/earnest/` (M8's decision 2), in `packages/earnest/package.json`. Replanned on
2026-11-28 (M9 plan decision 24), M8 takes TypeScript regions from per-test Jest coverage of
jest-cucumber scenarios bound by `.feature` title, with no tag, so it builds on M9's core
coverage, covered regions and BDD binding: M8's Task 1 (the toolchain) lands before M9's Task 4,
M8's Tasks 2 to 6 after M9's Task 14, and M9's Task 15, which deletes the tag grammar, after
M8's Task 6. M9's Tasks 1 to 14 include Tasks 4 to 11, because M9's Task 12 runs after Task 11.

M1 is the first runnable milestone, and no open question gates it or M2. The
rows of the Open questions sections that gate later milestones are named in
each milestone below. When a milestone's exit command runs green, its node
gains the `done` class, and the graph doubles as the loop's progress board.

## How a milestone runs

- Exit command: each milestone exits on one behavior feature,
  `tests/features/<slug>.feature`, bound by the pytest-bdd step module
  `tests/steps/test_<slug>.py`, as the Tests section and decision L5 of `02`
  fix. The exit command is `uv run pytest tests/steps/test_<slug>.py`, run in
  `packages/earnest/`; the milestone is done when it runs green.
- Scenarios: `04` writes each feature's scenarios before its code
  ([[write-gherkin-before-code-not-after]]).
- Task plans: task-level detail is written just in time, one plan per
  milestone, with the superpowers `writing-plans` skill when the milestone is
  next, at `docs/superpowers/plans/<date>-<slug-with-hyphens>.md`.
- Gating open questions: the rows of the Open questions sections of `01`, `02`
  and `04` that a milestone cannot exit without. Each closes by the resolution its
  row names.
- Goals: a milestone's goal and exit behavior hold for the whole loop, and
  change only through a revision of this document that the maintainer ratifies
  ([[goals-must-be-immutable-during-execution]]).

## Milestones

### M1 `trace_check`

- Goal: build the trace spine end to end over `broken-links`. It detects and
  reports orphaned and near-miss tags, and a finding that reaches no stage
  takes position `current`. The assessment record arrives with M2.
- Depends on: none.
- Exit behavior: two `earnest check` runs in `broken-links` give identical
  SARIF. The SARIF shows every seeded missing link, orphan, stale revision,
  malformed id and near-miss at file and line, each `req` at untraced or
  traced, the traced percentage, and a non-zero exit.
- Exit command: `uv run pytest tests/steps/test_trace_check.py`.
- Deliverable: `earnest check` through `cli.py`, `git.py`, the four
  `adapters/`, the grammar, index, Reference resolution and Near-miss table of
  `index.py` (the table validates `Override:` values too), the link rules of
  `structural.py`, and the SARIF output and
  summary of `reporter.py`; `tests/conftest.py`,
  `tests/fixtures/broken-links/`, `trace_check.feature` and its step module;
  the `earnest` script (L4), pytest-bdd and the fixture excludes (L5, L6).
- Spec coverage: UC1 and UC2 (links); SC1, SC2, SC3 (untraced and traced),
  SC10 (message text only); the Trace and Report capabilities.
- Context to load: `00`: Success criteria. `01`: Grammar, Near-miss, Item
  types, Edges, Default Needs, Findings, Trace levels, Frontier and position,
  Process vocabulary, Reference resolution, Command surface, SARIF 2.1.0,
  Runtime and permission model, D1, D13, D16. `02`: the
  File and directory tree; Package, Scanner, Index, `structural.py`, Reporter
  and Tests in Module boundaries; L4 to L6.
- Gating open questions: none.
- Task plan:
  [2026-09-26-trace-check.md](../superpowers/plans/2026-09-26-trace-check.md).

### M2 `stage_status`

- Goal: add the assessment record's writer, the route, approvals, frontier and
  position, computed status with `unplanned` and `cycle`, `earnest plan`,
  `--stage`, `unbumped-change` and outdated approvals.
- Depends on: M1.
- Exit behavior: in `seeded-change`, `earnest plan` prints the route, each
  stage's computed status, its approval and the frontier. `check --stage`
  prints the assessment hash and writes the run header. After the change
  commit, a check flags the tag, edge and approval left at the old revision,
  and a body edited without a bump. A route with `units-generation` is refused
  with exit 2; M2b replaces the refusal.
- Exit command: `uv run pytest tests/steps/test_stage_status.py`.
- Deliverable: the Region rule in `index.py`, with each item's body hash; the
  per-language code-line scan the Region rule needs in the comment adapters,
  `Source.code_lines` and `Source.digest`; `git.py` listing no path under
  `.earnest/` and reporting the changed paths; `plan.py` with the route,
  stages, approvals, frontier and position, computed status, the stale-approval
  note and the assessment document; the record's reader and writer in
  `reporter.py`, with the rule ids `earnest/unbumped-change`,
  `earnest/unplanned`, `earnest/cycle` and `earnest/route-mismatch` in `RULES`;
  the Revision lifecycle in `structural.py`, which also applies the route rule
  of Stages to the Default Needs and to parentless items; `earnest plan`,
  `--stage` and `--intent` in `cli.py`; the record-directory skips in
  `adapters/__init__.py`; `tests/fixtures/seeded-change/` with its `change/`
  overlay; `stage_status.feature` and its step module.
- Spec coverage: UC4, UC7, UC9 (engine); SC1, SC5, SC8 (stage and task
  status), SC9 (run header); the Revision propagation, Plan and stage status,
  and Stage approval capabilities.
- Context to load: `01`: Adopting AI-DLC, Stages, Findings, Frontier and
  position, Computed status, Process vocabulary, Revision lifecycle, Command surface,
  SARIF 2.1.0, Assessment record, Assessment hash, Runtime and permission model, Region rule,
  D6, D9, D10, D15. `02`: Scanner, Index, `git.py`, `plan.py`, `structural.py`,
  `reporter.py`, `conftest.py` and `fixtures/seeded-change/` in Module
  boundaries.
- Gating open questions: none.
- Task plan:
  [2026-10-10-stage-status.md](../superpowers/plans/2026-10-10-stage-status.md).

### M2b `unit_status`

- Goal: report per-unit stages, units and team gates on routes with Units
  Generation, from this repository alone.
- Depends on: M2.
- Exit behavior: in the future-format units variant of `seeded-change`,
  `earnest plan` prints each per-unit stage as
  `<phase>/<unit directory>/<slug>` with its computed status and approval, and
  each unit, in unit order, with its status, directory and frontier; an
  error at one unit's frontier fails the check whatever another unit's
  frontier; an unusable unit table fails the check and drops no need; `check --stage` for a per-unit stage
  prints the assessment hash and writes the run header; a gate row approves a
  unit's stage only through a `Unit` that the unit table joins to its
  directory, at the unit's latest `Attempt Generation`.
- Exit command: `uv run pytest tests/steps/test_unit_status.py`.
- Deliverable: in `plan.py` the unit table, per-unit stages, unit frontiers,
  unit-scoped gate rows and unit status; in `cli.py` per-unit `--stage` and no
  unsupported-route refusal; the unit lines in `reporter.py`; the `units/`
  overlay of `seeded-change`; `unit_status.feature` and its step module. The
  fork's per-unit work is M7's.
- Spec coverage: UC7, UC9 (per-unit approvals); SC1, SC8 (unit and per-unit
  stage status), SC9 (per-unit run header); the Plan and stage status
  capability.
- Context to load: `01`: Stages, Frontier and position, Per-unit stages and
  units, Computed status, Command surface. `02`: `plan.py`, `conftest.py`,
  `fixtures/seeded-change/`, L6.
- Gating open questions: none.
- Task plan:
  [2026-10-14-unit-status.md](../superpowers/plans/2026-10-14-unit-status.md).

### M3 `task_change`

- Goal: add the out-of-task check in `plan.py` and impact in `impact.py`.
- Depends on: M2.
- Exit behavior: with a current task and an approved stage check recorded,
  and no Git branch read, `earnest check` reports each changed region since
  that check that lies outside the task, with the three exits. It also prints an impact
  section of requirements, features and tests to run, with `impact-degraded`
  for a line that has no coverage data.
- Exit command: `uv run pytest tests/steps/test_task_change.py`.
- Deliverable: the Out-of-task rule in `plan.py`; the Impact rule in
  `impact.py`, over pytest-cov's per-test contexts; the `seeded-change` cases
  its feature reads; `task_change.feature` and its step module.
- Spec coverage: UC3, UC6; SC6, SC7; the Out-of-task check and Impact
  capabilities.
- Context to load: `01`: Out-of-task rule, Impact rule, Region rule, D11, D12.
  `02`: `git.py`, `index.py`, `plan.py`, `impact.py` and
  `fixtures/seeded-change/change/` in Module boundaries.
- Gating open questions: none left. The change baseline, the current task
  and the coverage map timing are settled in `01` (the Out-of-task and Impact
  rules), with no Git branch read; how M3's overlay changes meet M2's exact
  findings tables is settled in `04`.
- Task plan:
  [2026-10-20-task-change.md](../superpowers/plans/2026-10-20-task-change.md).

### M4 `judge_check`

- Goal: add the EARS parse, judge questions from its spans, the judge cache
  and the Override rule.
- Depends on: M2.
- Exit behavior: against a stub model, `check --judge` reports `req-not-ears`,
  a `judge-not-satisfied` verdict with reasoning and location,
  `judge-uncalibrated`, the judged percentage, and an override as the
  observation of record. After the change commit it reports `override-expired`
  and `override-drift`.
- Exit command: `uv run pytest tests/steps/test_judge_check.py`.
- Deliverable: `ears.py`; `judge/__init__.py` and `judge/prompt.txt` with the
  questions, the cache and the Override rule; `--judge` in `cli.py`; the
  `seeded-change` cases its feature reads; `judge_check.feature` and its step
  module.
- Spec coverage: UC2 (weak verdicts), UC5; SC3 (judged), SC4 (warning), SC11;
  the Judge and Overrides capabilities.
- Context to load: `01`: Grammar, Override rule, Process vocabulary,
  Region rule, D2, D3, D14. `02`: `ears.py` and `judge/` in Module boundaries;
  L4.
- Gating open questions: none left. The stub judge model is the
  canned-verdict file that `EARNEST_JUDGE` names, settled in `01` (Runtime
  and permission model). The judge model choice and prompt row of `01`
  settles at M6.
- Task plan:
  [2026-10-21-judge-check.md](../superpowers/plans/2026-10-21-judge-check.md).

### M5 `evidence_check`

- Goal: run the tagged tests and mutmut, with results filtered to tagged
  regions.
- Depends on: M2b, M3 and M4.
- Exit behavior: `check --evidence` raises `evidence-failed` for a surviving
  mutant in a tagged region, puts every requirement at exactly one of the four
  levels with three separate percentages, and shows the evidenced task and its
  unit as done.
- Exit command: `uv run pytest tests/steps/test_evidence_check.py`.
- Deliverable: the Evidence rule in `impact.py`, with the mutmut and StrykerJS
  report readers, the StrykerJS one covered by unit tests only; `--evidence` in
  `cli.py`; the
  record's `evidence` key in `reporter.py`; the evidenced raise reading it in `check` and
  `plan`, without running a test; the `seeded-change` cases its
  feature reads; `evidence_check.feature` and its step module.
- Spec coverage: SC3 (in full), SC8 (done); the Evidence capability.
- Context to load: `01`: Evidence rule, Trace levels, Computed status, D4,
  Assessment record, Frontier and position, Process vocabulary, Command
  surface, Runtime and permission model. `02`:
  `impact.py`, `reporter.py`, `plan.py`, `structural.py`, `cli.py` and
  `judge/__init__.py` in Module boundaries; L4.
- Gating open questions: none left. The evidence result is the record's
  `evidence` key, and the TypeScript evidence fixture moves to M8, both
  settled in `01` by the maintainer's decision of 2026-10-25 (E1 and E2 of
  the task plan).
- Task plan:
  [2026-10-25-evidence-check.md](../superpowers/plans/2026-10-25-evidence-check.md).

### M6 `calibration_gate`

- Goal: add `earnest calibrate` and the calibration fixture.
- Depends on: M4.
- Exit behavior: `earnest calibrate tests/fixtures/calibration` shows the
  judge's ten verdicts beside the maintainer's, the match count, and a pass at
  eight or more written to the record. After that, `--judge` stops raising
  `judge-uncalibrated`. The feature uses the stub model; the real-model run is
  the SC4 gate itself.
- Exit command: `uv run pytest tests/steps/test_calibration_gate.py`.
- Deliverable: `earnest calibrate` in `cli.py`; calibration in `judge/`;
  `tests/fixtures/calibration/`; `calibration_gate.feature` and its step
  module.
- Development fixture: the SYNTHETIC `tests/fixtures/calibration-dev/` (user
  decision 2026-10-27), agent-written and never used to claim SC4. The exit
  command and the demo run on it; `tests/fixtures/calibration/` waits for the
  maintainer's fixture, and the SC4 real-model run is unrun. Decided
  2026-11-25: the real run is approved; it uses no `ANTHROPIC_API_KEY`. The
  judge calls Claude through Claude Code (`claude -p`) on this host, where
  Claude Code authenticates to Amazon Bedrock, so the run bills the AWS account
  Claude Code is configured for. It goes through a new judge backend,
  `EARNEST_JUDGE=claude-code:<model>`, which spike G designed and Task 7b of the
  plan builds before the run; Task 7b's live one-call check comes before the
  20-call run. A passing `claude-code:` calibration satisfies SC4, and the
  calibration slot and the judge cache key record the `claude --version` output
  and a hash of the flags and system text, so a `claude` upgrade asks again.
  Calibrate keeps the answers already given when a call fails, so a rerun asks
  only the rest. The fixture pins apartment-twin `aff94e3`, an agent drafts its
  requirements, EARS rewrites and tags for the user to approve, and the user
  writes the twenty verdicts; the BDD gate stays on `calibration-dev`, and no
  paid `check --judge` runs.
- Spec coverage: UC8; SC4; the Calibration capability.
- Context to load: `00`: SC4. `01`: UC8, G10, Process vocabulary, Command
  surface. `02`: `judge/` and `fixtures/calibration/` in Module boundaries.
- Gating open questions: the file format of `tests/fixtures/calibration/`
  (`02`); calibration source repository, and judge model choice and prompt
  (`01`). All three were answered on 2026-10-25 (answer 2, the fixture source,
  revised to 3d-pipe on 2026-10-26) in the task plan; the judge model is the
  candidate the SC4 run tests.
- Task plan:
  [2026-10-25-calibration-gate.md](../superpowers/plans/2026-10-25-calibration-gate.md),
  its gating answers approved by the maintainer on 2026-10-25.
- Demo: [m6-calibrate.md](../demo/m6-calibrate.md), run by
  `docs/demo/m6-calibrate.sh` on the synthetic fixture.

### M7 `aidlc_fork`

- Goal: gate the AI-DLC fork from this repository. The fork applies the Fork
  delta of `02` under its own plan, in its own repository; this milestone is
  the integration gate.
- Depends on: M2b.
- Exit behavior: the feature runs against a local fork checkout with Bun on
  the PATH, and fails rather than skips if either is missing. The fork's
  sensor prints `{pass, findings_count}` with exit 0 for a `seeded-change`
  stage, with pass false while an error sits behind or current. Approve writes
  `GATE_APPROVED` with `Assessment Hash`, `Items` and `Approved By`.
  For a per-unit stage of the units variant the sensor passes
  `<phase>/<unit directory>/<slug>`, and approve writes `Unit` with them.
- Exit command: `uv run pytest tests/steps/test_aidlc_fork.py`.
- Deliverable: `aidlc_fork.feature` and its step module here; the Fork delta
  in the fork's repository, which must include the per-unit work M2b leaves to
  it: the sensor script deriving the unit directory from `output_path`, the
  three fields and `Unit` at the team gates' emit sites in `aidlc-state.ts` and
  `aidlc-unit.ts`, and `Unit` on the solo approve path.
- Spec coverage: UC9; SC9; the Stage approval capability; G13.
- Context to load: `01`: Adopting AI-DLC, including "The `earnest` sensor and
  the approval gate"; Command surface; Runtime and permission model. `02`: Fork
  delta; L3. The fork's own plan.
- Gating open questions: all seventeen DECIDED (user, 2026-11-25); see the
  task plan. Row 4 keeps `nullrul/aidlc-workflows` as the fork's repository,
  which needs an upstream sync first and revises L3 of `02`.
- Task plan: the integration gate at
  `docs/superpowers/plans/<date>-aidlc-fork.md`, written when M7 is next; the
  delta's plan lives in the fork's repository.

### M8 `typescript_evidence`

- Goal: evidence for TypeScript through StrykerJS and Jest, end to end, in v1.
- Status: REPLANNED 2026-11-28 onto coverage-derived regions and BDD binding
  (M9 plan decision 24, DECIDED (user, 2026-11-28)): no tag anywhere.
- Depends on: M5; M9 plan Tasks 8, 12 and 14 (the core coverage map, covered
  regions, BDD binding), so M8's Tasks 2 to 6 run after M9's Task 14. M8's
  Task 1 (the shared Node toolchain) has no such need and lands before M9's
  Task 4.
- Exit behavior: on a TypeScript fixture whose requirements bind to
  jest-cucumber scenarios by `.feature` title, `check --evidence` raises
  `evidence-failed` for a surviving StrykerJS mutant in a covered region (the
  lines a requirement's bound scenarios run, one Jest run per scenario) and
  none for one outside every region, and gives the requirement its level; a
  check with a cached coverage map needs no Node tool, and one with no map and
  no Jest exits 2 naming Jest.
- Exit command: `uv run pytest tests/steps/test_typescript_evidence.py` in
  `packages/ai-dlc`.
- Deliverable: the Jest half of the core's `coverage.collect`; the StrykerJS
  run in `impact.py`, beside the report reader M5 writes; the shared Node
  toolchain under `packages/earnest/` with `tests/node.py` and `tests/tools.py`;
  a TypeScript fixture with Jest, jest-cucumber and StrykerJS;
  `typescript_evidence.feature` and its step module in `packages/ai-dlc`.
- Spec coverage: SC3 for TypeScript; the Evidence capability, its
  surviving-mutant half (a failing Jest test exits 2 in v1).
- Context to load: `01`: Evidence rule, D4, Region rule. `02`: `impact.py`;
  L1, L4, L5. The M9 plan's decisions 13, 15 to 18, 23 and 24.
- Gating open questions: where the fixture's Node, Jest and StrykerJS come
  from in `make test` and CI, which L5 of `02` kept out of the package's
  tests. DECIDED (user, 2026-11-25), six answers in the task plan, all kept by
  the replan: pnpm with `pnpm-lock.yaml`; the manifest in `packages/earnest/`
  (`packages/earnest/package.json`); `.nvmrc` 24 with `engines` `>=22.20.0`
  and `lint-docs` left on Node 20; the OpenSpec CLI pinned at 2.1.1; ts-jest
  29.4.15 with typescript 6.0.3; the feature fails, never skips, when the Node
  tools are missing. The task plan's Q1, the TypeScript BDD runner, is DECIDED
  (user, 2026-11-28): jest-cucumber.
- Task plan:
  [2026-11-25-typescript-evidence.md](../superpowers/plans/2026-11-25-typescript-evidence.md).
- Built first to the 2026-11-04 task plan
  [2026-11-04-typescript-evidence.md](../superpowers/plans/2026-11-04-typescript-evidence.md),
  on tagged regions in `packages/earnest`. Its gating answer: the fixture's
  Node, Jest and StrykerJS come from its committed `package.json` and
  `package-lock.json`, installed with `npm ci` by `make test` and by CI after
  `actions/setup-node`, and the feature fails rather than skips without them,
  settled in L5 of `02` by the maintainer's decision of 2026-11-04 (N1 of
  that task plan).

### M9 `openspec_host`

- Status: REPLANNED, DECIDED (user, 2026-11-27); the 2026-11-25 plan is
  superseded. v1 includes M9's Tasks 1 to 14, which M8 builds on; only M9's Tasks 15 and 16 stay
  outside v1, though Tasks 4 to 11 build the `earnest-openspec` package inside it. The list below summarises the task plan's
  decisions 1 to 26 under its own numbering; cite the plan's numbers (its
  "Decisions this plan implements"), not these. Each DECIDED (user,
  2026-11-27, or 2026-11-28 where marked):
  1. Transparent to OpenSpec users: their workflow and spec files stay
     unchanged and they learn no new concept in specs. No earnest ids,
     `Covers:` or `Delivers:` lines, `docs/intent.md`, stages, approvals,
     routes or frontier, revisions, `unbumped-change`, `untracked-box`, or
     `Host` abstraction.
  2. LOBSTER-like traceability with no tags anywhere, in code or tests:
     requirement to test by BDD binding (the `.feature`'s nearest ancestor
     folder named for a capability gives its capability, else it is an
     `unscoped-binding` error; its `Feature:` title equals a `### Requirement:`
     header of that capability, a `Scenario:` title equals the `####
Scenario:` title, per scenario), test to implementation by per-test line
     coverage (`impact.take_map`, `impact.read_map`). Python and pytest-bdd
     only.
  3. A deterministic completion check for one OpenSpec change, exiting 1 when a
     scenario of an ADDED or MODIFIED requirement has no bound, passing BDD
     scenario, a changed line is covered by no bound BDD scenario, a `.feature`
     binds to nothing, to a REMOVED requirement or by a RENAMED requirement's
     old header, `tasks.md` is not fully ticked, or `openspec validate` fails;
     the same inputs give byte-identical
     SARIF. Keywords are what OpenSpec accepts (`SHALL`, `MUST`). Spec Markdown
     is parsed in Python; the pinned `@fission-ai/openspec` 2.1.1 CLI runs
     `validate` and is a test-tier oracle.
  4. Three packages: `earnest`, the method-agnostic core; `ai-dlc`, which
     takes today's AI-DLC-specific code; a separate OpenSpec package. Reuse only
     where it falls out naturally.
  5. The plan opens with a high-level design task (interfaces, cross-cutting
     concerns, call sequences, module dependency graph; diagrams in `01`,
     layout in `02`) that ends at a user review gate.
  6. The OpenSpec package is `earnest-openspec` (import `earnest_openspec`).
  7. One command, `earnest`, owned by the core, detects the method
     (`openspec/` at the root, or an `aidlc-state.md`; both exit 2) and hands
     over to that package, with no `Host` framework.
  8. `ai-dlc` also derives its code regions from coverage; its `[impl->...]`
     tags go away. A `dsn`'s region is the union of the regions of the `req`s
     its `Drivers:` line names.
  9. With no coverage map of the commit, `earnest check` takes one by running
     the test suite, then checks; it never takes one of a dirty tree. On
     OpenSpec a dirty tree with no map exits 2 naming the dirty paths; on
     `ai-dlc` it checks without coverage, with the note "coverage map: not
     taken, the work tree is dirty" (item 16), and skips its coverage-derived
     `impl`, `utest`, `itest` and `stest` needs, each with one
     `earnest/coverage-untaken` result, note-level on a plain check and
     error-level under `earnest check --stage` (item 19).
  10. Both methods in one repository exit 2, with no `--method` flag.
  11. `ai-dlc` requirements link to tests through BDD scenarios too, replacing
      their `[utest->...]`, `[itest->...]` and `@stest:...` tags, through the
      core's binding that the OpenSpec package also uses.
  12. A dirty tree with a cached map of `HEAD` checks, for both methods, by one
      core rule: `HEAD`'s map, each edited line followed back through
      `git.old_line`, and the summary note "coverage map of HEAD, the work tree
      differs".
  13. An AI-DLC `Feature:` title is the item's full id
      (`Feature: req~rate-limit~1`).
  14. A bound scenario of a `req` gives one link of each test tier its `Needs:`
      names (`utest` by default); one of a `feat` gives an `stest` link.
  15. The comment-tag grammar and the comment scanners are deleted; a tag left
      in code or a `.feature` is silently ignored.
  16. (2026-11-28) For `ai-dlc`, M7's row 1 (no gate refuses a dirty tree)
      wins over item 9's exit 2, except for the case item 19 names; the core
      rule takes the method's choice as a parameter, with no `Host`
      framework.
  17. (2026-11-28) M8 is replanned onto coverage-derived regions in this
      change; the task order interleaves the two plans (see M8 and the
      critical path).
  18. (2026-11-28) The OpenSpec CLI pin is exact at run time: `earnest check`
      exits 2 unless `openspec --version` prints 2.1.1.
  19. (2026-11-28) An `ai-dlc` check of a dirty tree with no map skips the
      coverage-derived `impl`, `utest`, `itest` and `stest` needs and raises
      one `earnest/coverage-untaken` result per skipped need, visible in the
      SARIF and to the gate and approve. Amended (2026-11-28): it is
      note-level on a plain `earnest check` and error-level in the `--stage`
      run of the stage `plan._locate` places it at: normally the stage that
      produces the skipped need (code-generation for `impl` and the test
      needs, via `_gap_stage`), otherwise the stage of the file it is in
      (`_file_stage`) or of the task that delivers its requirement
      (`_delivered_stage`), which can be an earlier stage. That stage's gate
      and its approve re-run exit 1 on a dirty tree with no map until the
      tree is committed or a map exists.
      This is the one exception to M7's row 1.
- Goal: an OpenSpec user runs one command, `earnest check <change>`, that says
  whether a change is complete, with no change to their specs.
- Depends on: M5 (the per-test coverage map) and M8 Task 1, which creates the
  Node manifest `packages/earnest/package.json`, its lockfile, `.nvmrc` and
  `.npmrc` (M8's decision 2, DECIDED (user, 2026-11-25)), pins the `openspec`
  CLI at 2.1.1 in that manifest and adds the Node targets and the helpers
  `tests/tools.py` and `tests/node.py`; M9's Task 4 uses them and stops until
  they have landed. Its Task 15 waits on M8's Task 6; see the critical path.
- Exit behavior: on the committed `openspec-repo` fixture of the OpenSpec
  package, each seeded-defect case gives its exit code and exactly its results,
  two runs give byte-identical SARIF, and `make test` stays green through the
  `ai-dlc` extraction.
- Exit command: `uv run pytest tests/steps/test_openspec_check.py` in
  `packages/earnest-openspec`, then `make test` after the `ai-dlc` region and
  binding tasks.
- Open questions: none. Q14 to Q17 are DECIDED (user, 2026-11-28) as the
  task plan's decisions 23 to 26. M8's Q1 (the TypeScript BDD runner) is
  DECIDED (user, 2026-11-28): jest-cucumber.
- Task plan:
  [2026-11-27-openspec-package.md](../superpowers/plans/2026-11-27-openspec-package.md),
  superseding
  [2026-11-25-openspec-host.md](../superpowers/plans/2026-11-25-openspec-host.md).

## Critical path (2026-11-28)

State today. M1 to M6 are done in code. M6 keeps two open issues, #28 (the
maintainer's SC4 fixture) and #29 (the real-model run), which gate nothing
else in the graph. Every gating question is answered; none is open. On
2026-11-25: M6's #29 is approved on this host's Claude Code, logged in to
Amazon Bedrock (no API key), through a new `claude-code:` judge backend, Task
7b, and M7's seventeen and M8's six are DECIDED. M9's seventeen are DECIDED
on 2026-11-27 and, for Q14 to Q17, 2026-11-28; M8's replan of 2026-11-28
raised one, its Q1 (the TypeScript BDD runner), DECIDED (user, 2026-11-28):
jest-cucumber. M7 row 4 keeps
`nullrul/aidlc-workflows`, so the fork needs an upstream sync before its
delta, and M7 still waits on fork work outside this repository. v1 includes
M9's Tasks 1 to 14, which M8 builds on; only M9's Tasks 15 and 16 stay outside v1, though Tasks 4 to 11 build the `earnest-openspec` package inside it. What is left is by hand: the user's twenty verdicts for #28 and
the logged-in Claude Code for #29, plus the work itself.

In the order of how much each item unblocks:

1. The shared Node toolchain (#36 and #26): one decision, made once and now
   made (2026-11-25; see M8's plan). M8's Task 1 builds it in
   `packages/earnest/package.json`; it unblocks M8 and the OpenSpec CLI pin
   M9's Tasks 4 and 9 use. Two milestones: the largest fan-out on the list.
2. M9's Tasks 1 to 14, in the order of the 2026-11-27 plan. Task 1, the
   high-level design, ends at a user review gate, and the rest waits for it.
   Then the core extraction (Tasks 2 and 3), the `earnest-openspec` package
   (Tasks 4 to 11, Task 4 after M8's Task 1), and the `ai-dlc` region and
   binding work (Tasks 12 to 14). M8, in v1, builds on them.
3. M8's Tasks 2 to 6, in one run after M9's Task 14 (M8's Q1 is
   decided: jest-cucumber): the fixture and the red feature, the Jest half of the core's
   coverage, the StrykerJS reader and run, and the evidence key. Then M9's
   Tasks 15 (delete the tag grammar) and 16 (its exit gate), and M8's Task 7
   (its exit gate), in either order.
4. M7's seventeen answers, all DECIDED 2026-11-25 (see its plan). They blocked
   all of M7 and nothing else in v1; row 4 adds the fork's upstream sync as the
   first fork-side step.

What to defer:

- Past v1: M9's Tasks 15 and 16 (the tag-grammar deletion and M9's exit gate).
  Tasks 1 to 14, including the `earnest-openspec` package of Tasks 4 to 11,
  are in v1.
- M9, outside its 2026-11-27 plan: JavaScript test runners for the OpenSpec
  package (M8 gives `ai-dlc` per-test Jest coverage; the OpenSpec package stays
  pytest-bdd only) and a bump of the OpenSpec CLI past 2.1.1, until a real
  repository needs them.
- M8: a TypeScript counterpart of M5's failing-test finding (its choice P4).
- M7: the per-unit fork work behind row 17, until the fork has its plan.
- M6: #29, until the fixture (#28) and the Claude Code judge backend (Task 7b)
  exist. It is approved, bills Bedrock usage on the AWS account Claude Code is
  configured for and unblocks no milestone, but SC4 stays the precondition to
  executing the first unit (`00`).

## Future directions

- A coverage threshold for the package, when the maintainer sets one.
- Milestones for the Future directions of `02`: an editor language server,
  further host adapters, and a `publish` stage so the fork installs a released
  `earnest`.
