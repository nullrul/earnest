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
M9 also follows M5. It runs trace, judge and evidence over a repository that
OpenSpec drives, so OpenSpec becomes a second host method beside AI-DLC. M9 is
proposed, and its first gating row decides whether it joins v1.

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
  maintainer's fixture, and the SC4 real-model run is unrun.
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
- Gating open questions: from `01`, whether the gate or the approve transition
  refuses a run header with `dirty` true; the Fork-delta path that holds the
  gate presentation, and the path of the record the approve transition reads;
  and the Fork-delta path that holds the check on an artifact that changes
  during a sensor run. From `02`: the fork repository's name and owner; how the
  sensor script finds the `earnest` command; the upstream tools that
  read `source-manifest.json`; the upstream artifacts the mapping table leaves
  unnamed; the User Stories requirement ids; holding the sensor on through the
  sensors-off switches; the upstream tests that pin sensor ids and routes.
  From M2b: authority to create and push the fork repository, a fork checkout
  with Bun, and the per-unit row of `01`.
- Task plan: the integration gate at
  `docs/superpowers/plans/<date>-aidlc-fork.md`, written when M7 is next; the
  delta's plan lives in the fork's repository.

### M8 `typescript_evidence`

- Goal: evidence for TypeScript through StrykerJS and Jest, end to end, in v1.
- Depends on: M5.
- Exit behavior: on a TypeScript fixture, `check --evidence` raises
  `evidence-failed` for a surviving StrykerJS mutant in a tagged region and
  none for one outside every region, and gives the requirement its level.
- Exit command: `uv run pytest tests/steps/test_typescript_evidence.py`.
- Deliverable: the StrykerJS run in `impact.py`, beside the report reader M5
  writes; a TypeScript fixture with Jest and StrykerJS;
  `typescript_evidence.feature` and its step module.
- Spec coverage: SC3 for TypeScript; the Evidence capability.
- Context to load: `01`: Evidence rule, D4. `02`: `impact.py`; L1, L4, L5.
- Gating open questions: where the fixture's Node, Jest and StrykerJS come
  from in `make test` and CI, which L5 of `02` kept out of the package's
  tests; to be added to `01` or `02` when M8 is next.
- Task plan: `docs/superpowers/plans/<date>-typescript-evidence.md`, written
  when M8 is next.

### M9 `openspec_host`

- Status: proposed 2026-11-20 at the maintainer's request. It waits for
  ratification, for the rows it adds to `00`, `01` and `02`, and for the
  scenarios `04` writes.
- Goal: run trace, judge and evidence over a repository that OpenSpec drives.
  Their findings back OpenSpec's verify step, and OpenSpec itself stays
  unmodified.
- Fit: what each tool supplies, as of OpenSpec 2.1.1 (2026-11-19).
  - OpenSpec authors requirements (`### Requirement:` headings) and their
    WHEN/THEN scenarios.
  - It proposes changes as ADDED, MODIFIED, REMOVED and RENAMED deltas under
    `openspec/changes/<id>/`, and archives them into `openspec/specs/`.
  - It counts the typed checkboxes in `tasks.md` and validates spec structure.
  - Its verify step, the `openspec-verify-change` skill, is an agent prompt.
    It looks for implementation by "keyword search, file path analysis,
    reasonable inference", so the agent that wrote the code also judges it.
  - Earnest supplies what sits behind that step: links from each requirement
    to code and tests, a calibrated judge, test and mutation evidence,
    revision propagation and computed status.
  - So OpenSpec is a host method, a peer of AI-DLC. Earnest reads its files and
    leaves OpenSpec's own workflow in place.
- Depends on: M5.
- Exit behavior: the `openspec-change` fixture is a repository at the pinned
  OpenSpec version. It holds main specs, one change in flight and one archived
  change, and its code and tests are tagged.
  - `openspec validate --all --strict` passes, so earnest's syntax leaves
    OpenSpec's own checks clean.
  - Two `earnest check` runs give identical SARIF.
  - Each requirement of the main specs and the change's delta lands at exactly
    one level, with a located reason for each level it missed.
  - A tag naming a missing requirement, and a requirement that no tag reaches,
    appear as findings at file and line.
  - A MODIFIED requirement whose text changed without a new revision raises
    `unbumped-change`. This check reads the assessment record that a stage
    check writes, so this bullet waits on the Changes and Stages rows.
  - A requirement of more than one sentence raises `req-not-ears` at its file
    and line.
  - The feature runs the `openspec` CLI. If the CLI or Node is missing, the
    feature fails.
- Exit command: `uv run pytest tests/steps/test_openspec_host.py`.
- Deliverable:
  - `ears.py` accepts `SHALL` as well as `shall`. Under `--strict`, OpenSpec's
    validator requires the uppercase keyword. All 318 requirements in OpenSpec's
    own specs write `SHALL`, and 246 of them parse as EARS once the keyword's
    case is ignored.
  - The OpenSpec layout in `adapters/__init__.py` and `plan.py`, as the change
    rows below settle it.
  - The OpenSpec-side guidance, in the form the Hook row settles. It has the
    agent write earnest's id lines, key lines and tags, and run
    `earnest check --judge --evidence` before a change is archived.
  - `tests/fixtures/openspec-change/`, and `openspec_host.feature` with its
    step module.
- Spec coverage: SC1, SC2, SC3 and SC5 on an OpenSpec repository; T8; the
  Trace, Judge, Evidence and Revision propagation capabilities.
- Context to load:
  - `00`: T8 and SC1 to SC5.
  - `01`: Grammar, Revision lifecycle, Trace levels, Evidence rule and D2,
    plus the OpenSpec section that the gating rows add.
  - `02`: Scanner, Index, `ears.py` and `plan.py` in Module boundaries, plus
    the OpenSpec layout rows.
  - The pinned OpenSpec checkout: `docs/writing-specs.md`,
    `docs/agent-contract.md`, `docs/customization.md` and
    `src/core/templates/workflows/verify-change.ts`.
- Gating open questions, to be added to `00`, `01` and `02` when M9 is next:
  - Scope: whether T8 and the Scope of `00`, which name one delivery
    lifecycle, widen to a second host method. The maintainer ratifies this in
    `00`.
  - EARS keyword: accepting `SHALL` changes the grammar of D2 in `01`, which
    the maintainer ratifies there.
  - Ids and revisions. Earnest can either read an id line written under each
    `### Requirement:` heading, or derive ids from requirement names.
    - The id line works with today's grammar. A probe on 2026-11-20 put a
      `req` id line under a `### Requirement:` heading, with WHEN/THEN
      scenario bullets after it and no intent marker. The requirement reached
      traced, and the headings and bullets raised no `near-miss`.
    - The same probe raised `orphaned`, because the `req` covers no `feat`.
      Each capability's `spec.md` therefore needs a `feat` id line, and each
      requirement a `Covers:` line naming it.
    - A name carries no revision, so a derived id leaves `unbumped-change`
      with nothing to compare. Renaming a scenario already breaks OpenSpec's
      MODIFIED merge (OpenSpec issue #1697).
    - OpenSpec issue #2167 proposes stable ids upstream.
    - `openspec show --json` carries no line numbers, so earnest reads the
      files itself, which SC2's file and line need.
  - Changes: how `openspec/changes/<id>/` maps onto earnest. Possible maps:
    - the change as an intent;
    - its `tasks.md` items as tasks, with earnest computing done-status beside
      the typed checkbox;
    - a rule for how the MODIFIED delta's copy of a requirement, and the
      copies under `openspec/changes/archive/`, sit beside the main spec's
      definition.
  - Stages and approvals: whether the schema's artifact graph (proposal,
    specs, design, tasks) becomes a route. OpenSpec records approvals nowhere,
    so SC9 stays with AI-DLC unless the maintainer adds a record.
  - Toolchain:
    - the OpenSpec version the fixture pins. Version 2.0.0 of 2026-11-11
      renamed every slash command.
    - where `openspec` and its Node runtime come from in `make test` and CI,
      beside M8's Node question.
  - Hook: how OpenSpec's workflow calls earnest. `config.yaml` operation
    guidance reaches apply and archive. Verify is a workflow skill that has
    no config hook. A custom schema can add a verify artifact, as the
    community `anvil` schema does. The answer also fixes where the guidance
    lives and how a project installs it.
- Scenarios: `04` writes `openspec_host.feature` before its code.
- Task plan: `docs/superpowers/plans/<date>-openspec-host.md`, written when M9
  is next.

## Future directions

- A coverage threshold for the package, when the maintainer sets one.
- Milestones for the Future directions of `02`: an editor language server,
  further host adapters, and a `publish` stage so the fork installs a released
  `earnest`.
