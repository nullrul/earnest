# OpenSpec package, `ai-dlc` package and a method-agnostic `earnest` core: Implementation Plan

Status: DRAFT for user review, 2026-11-27, revised the same day with the user's answers to Q1 to Q5 (decisions 8 to
11), to Q6 to Q9 (decisions 12 to 15), to Q10 to Q13 (decisions 16 to 19) and to the three Task 1 gate items
(decisions 20 to 22), and revised on 2026-11-28 with the user's answers to Q14 to Q17 (decisions 23 to 26), of
which Q15 (decision 24) replans M8 ([2026-11-25-typescript-evidence.md](2026-11-25-typescript-evidence.md)) into this plan's
order. It supersedes
[2026-11-25-openspec-host.md](2026-11-25-openspec-host.md), whose "Spike facts", "Real-world run" and
"Interface contract with OpenSpec 2.1.1" sections stay as reference. Task 1 ends at a user review gate, and no
implementation task starts before the gate passes.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** an OpenSpec user runs one command, `earnest check <change>`, that says, deterministically, whether an
OpenSpec change is complete: every scenario of every ADDED or MODIFIED requirement has a bound, passing pytest-bdd
scenario, every line the change touched is run by some bound BDD scenario, no `.feature` binds to nothing, to a
REMOVED requirement or to a RENAMED requirement's old header, `tasks.md` is fully ticked and `openspec validate
--strict` passes. The user's spec files and OpenSpec workflow stay exactly as they are, and nothing is tagged: not
code, not tests.

**Architecture:** three uv packages under `packages/`. `earnest` becomes the method-agnostic core (git
access, the Markdown scanner, the id grammar, the per-test coverage map, findings and SARIF, the judge) and
owns the one console script, `earnest`, which detects the method of the repository and hands the command to that
method's package. `ai-dlc` takes today's AI-DLC-specific code (the plan and stage engine, the AI-DLC bookkeeping skip
and today's command surface) out of the core. A new OpenSpec package, `earnest-openspec` (import
`earnest_openspec`), reads OpenSpec specs and deltas in Python, binds a requirement's scenarios to pytest-bdd
scenarios by folder and title (the `.feature`'s folder names the capability, its `Feature:` title is that
capability's `### Requirement:` header, its `Scenario:` title the `#### Scenario:` title), binds code to those BDD scenarios by per-test line coverage (LOBSTER-style: nothing is
tagged), and uses the pinned `@fission-ai/openspec` 2.1.1 CLI for `validate` and as a test-tier oracle. The `.feature`
scan, the pytest-bdd item map and the per-test coverage collection live in the core (`earnest.features`,
`earnest.bdd_items`, `earnest.coverage`), so both method packages bind tests through one mechanism (decision 15).
After the OpenSpec tasks, `ai-dlc` also derives its code regions from coverage, so its `[impl->...]` tags go away
(Tasks 12 and 13), and its requirements bind to BDD scenarios, so its test tags go too (Task 14). With no method
reading a tag, Task 15 deletes the core's comment-tag grammar and the comment scanners (decision 19).

**Tech Stack:** Python 3.12+, uv (one project per package, path dependencies on `earnest`), pytest, pytest-cov
`--cov-context=test`, coverage.py JSON reports, pytest-bdd 8.1 (its own Gherkin parser,
`pytest_bdd.parser.FeatureParser`, over `gherkin-official` 29, both already locked in `packages/earnest/uv.lock`),
Node 22.20.0 or later with `@fission-ai/openspec` 2.1.1 from `packages/earnest/package.json`. The OpenSpec package is
Python only: JavaScript test runners (Jest, Cucumber.js) are out of its scope. `ai-dlc` gains per-test Jest coverage
of TypeScript through the replanned M8 (decision 24), which adds a Jest half to the core's `coverage.collect` behind a
`jest` flag only `ai-dlc` sets.

**Spec:** the user decisions of 2026-11-27 recorded below; `docs/design/01-logic-design.md` (Impact rule,
lines 903 to 964, the coverage map this plan reuses); `docs/design/03-implementation-plan.md` (M9).

## Decisions this plan implements

DECIDED (user, 2026-11-27, and for decisions 23 to 26, 2026-11-28). These are not reopened here; no question is
left open.

1. **Transparent to OpenSpec users.** They keep their OpenSpec workflow and spec files unchanged and learn no new
   concept in specs. No earnest ids, `Covers:` or `Delivers:` lines, `docs/intent.md`, stages, approvals,
   routes or frontier, revisions, `unbumped-change`, `untracked-box`, or `Host` abstraction (YAGNI).
2. **LOBSTER-like traceability, with no tags** (decision 8 refines it): requirement to test by BDD binding, test to
   implementation by per-test line coverage. A requirement's code region is the set of lines covered by its bound
   BDD scenarios, from earnest's per-test coverage contexts (`impact.take_map` and `impact.read_map`,
   `packages/earnest/src/earnest/impact.py:64` and `:161`).
3. **A deterministic completion check for one OpenSpec change**, exiting 1 when any of these holds: a scenario of
   an ADDED or MODIFIED requirement has no bound, passing BDD scenario; a line changed by the change is covered by no
   bound BDD scenario; a `.feature` feature or scenario binds to no OpenSpec requirement or scenario, to a REMOVED
   requirement, or uses a RENAMED requirement's old header; `tasks.md` is not fully ticked; `openspec validate`
   fails. The same inputs give byte-identical SARIF (CLI JSON
   is normalized: `durationMs` and `lastModified` dropped, paths relativized, `--sort name`). The keywords are
   whatever OpenSpec accepts, `SHALL` and `MUST`. Spec Markdown is parsed in Python, because the CLI gives no line
   numbers and collapses body text; the pinned CLI runs `validate` and is a test-tier oracle (`show --json`,
   `list --sort name --json`, `instructions apply --json` `tasks[]`).
4. **Packages.** `earnest` is the method-agnostic reusable core; `ai-dlc` is the AI-DLC package, which takes
   today's AI-DLC-specific code and must not be called earnest; the OpenSpec package is separate. Reuse only where
   it falls out naturally.
5. **Design first.** Task 1 is a high-level design task (interfaces, cross-cutting concerns, call sequences, module
   dependency graph), with diagrams and sequences in `01-logic-design.md`, file layout only in
   `02-structural-design.md`, and a user review gate before any implementation task.
6. **Tasks** for extracting the core and creating `ai-dlc` (with `make test` green throughout and tests moving with
   their code), and for the OpenSpec package, with a committed fixture repository and the seeded-defect cases
   inlined in this plan. Each task names its oracle case and exit command.
7. **Known costs are stated**, below.
8. **Q1/Q2, DECIDED (user, 2026-11-27): BDD binding, option D, no tags anywhere.** No LOBSTER-style trace comment,
   no other comment tag, no pytest marker, in code or in tests. A pytest-bdd `.feature` scenario whose `Scenario:`
   title equals an OpenSpec `#### Scenario:` title binds to that scenario; the link is per scenario. The `.feature`'s `Feature:` title equals the OpenSpec
   `### Requirement:` header of the capability its folder names (decision 20; OpenSpec scenario titles are not
   globally unique, measured on apartment-twin, where 30 titles repeat across origins because MODIFIED copies main
   and one repeats inside a change). Gherkin step text need not match WHEN/THEN. Test
   to implementation is per-test line coverage (`--cov-context=test`), where each pytest-bdd scenario item is one
   test context. Python and pytest-bdd only; JavaScript is out of scope.
9. **Q3, DECIDED (user, 2026-11-27): the package** is distribution `earnest-openspec`, import `earnest_openspec`, directory
   `packages/earnest-openspec`.
10. **Q4, DECIDED (user, 2026-11-27): one command, `earnest`, from the core package.** It detects the method: `openspec/` at the repository root
    selects the OpenSpec package; an `aidlc-state.md` in the work tree selects `ai-dlc`; both exit 2 with a clear
    message; neither keeps today's no-intent behaviour. Minimum dispatch only, no general `Host` plugin framework
    (YAGNI); the core never imports a method package statically.
11. **Q5, DECIDED (user, 2026-11-27): `ai-dlc` moves to coverage-derived implementation regions too.** Its `[impl->req~...]` tags go away; its
    requirement-to-test link is decision 15. Tasks 12 and 13 do it, after the OpenSpec tasks.
12. **Q6, DECIDED (user, 2026-11-27): a `dsn` item's implementation** is the union of the coverage-derived regions of
    the `req`s its `Drivers:` line names (a `dsn` has no tests of its own). Task 13.
13. **Q7, DECIDED (user, 2026-11-27): no coverage map means `earnest check` takes one now.** When the commit has no
    map under `.earnest/coverage/`, the check runs the test suite through the existing `impact.take_map` machinery
    (core `coverage.collect`, Task 8), then checks. It never takes a map of a dirty tree. For OpenSpec, a dirty tree
    with no map of `HEAD` exits 2 with one stderr line naming the dirty paths, sorted (`the work tree differs from
HEAD: <path>, ...: commit or stash them first`); for `ai-dlc` it checks without coverage (decision 23). "Dirty" is the definition each method already has: for `ai-dlc`,
    `plan.dirty(changes, intents)` (`plan.py:1357`: a changed path in the evaluated tree, AI-DLC's bookkeeping
    excluded), the rule today's post-check map already follows (`cli.py:424`, "coverage map: not taken, the work
    tree is dirty"); for OpenSpec, `git.changes(root) != []`. A dirty tree with a cached map of `HEAD` is decision 16. Task 8 (the core rule), Task 12 (`ai-dlc`), Task 10 (OpenSpec).
14. **Q8, DECIDED (user, 2026-11-27): both methods in one repository exit 2**, with no `--method` flag. Task 3.
15. **Q9, DECIDED (user, 2026-11-27): `ai-dlc` requirements link to tests through BDD scenarios too**, replacing
    `[utest->...]`, `[itest->...]` and `@stest:...`. The mechanism is the core's: `features.scan` gives the
    `.feature` scenarios, the `bdd_items` plugin maps each pytest-bdd node id to its `(path, line)`, and
    `features.tests_of` gives a scenario's node ids. Only the title rule is per method, because the shapes differ:
    an OpenSpec requirement has a header and titled scenarios; an AI-DLC `req` or `feat` has an id
    (`req~rate-limit~1`), an EARS body and optional `Needs:`/`Covers:` lines, and no scenarios (the
    `requirements.md` fixtures under `packages/earnest/tests/fixtures/`; `01`, Item types table, line 351). The
    AI-DLC rule (decision 17): a `.feature` whose stripped `Feature:` title is an AI-DLC id of a `req` or a
    `feat`, written as in its spec (`Feature: req~rate-limit~1`), binds that item, and every scenario under it is
    one test of the item; no scenario title is matched, since AI-DLC items carry none. Each bound scenario that ran
    becomes the index `Link` its tag gives today (owner none, the id as target, the `Scenario:` line as its place),
    so resolution, `earnest/outdated`, `earnest/near-miss`, the id-format findings, trace levels, the judge and the
    evidence read it unchanged. Task 14.
16. **Q10, DECIDED (user, 2026-11-27): a dirty tree with a cached map of `HEAD` checks, for both methods, by one
    core rule.** It replaces OpenSpec's former refusal of any dirty tree. `coverage.collect(root, head, dirty)` reads
    `HEAD`'s map as recorded and follows each line of a dirty path back to `HEAD` through `git.old_line`, as
    `impact.select` already does for its baseline map, so every reader sees work-tree line numbers; a line added
    since `HEAD` carries no context and is no statement of the map. The summary of either method gains the line
    `coverage map of HEAD, the work tree differs` (`coverage.note`). A dirty tree with no map of `HEAD` still exits 2
    naming the dirty paths for OpenSpec (decision 13) and checks without coverage for `ai-dlc` (decision 23). The rule lives in the core once (Task 8); `ai_dlc.cli._read` (Task 12) and
    `earnest_openspec.cli.main` (Task 10) only pass their own "dirty" paths.
17. **Q11, DECIDED (user, 2026-11-27): an AI-DLC `Feature:` title is the item's full id**, as written in its spec
    (`Feature: req~rate-limit~1`, `Feature: feat~sign-in~1`), so the index's resolution gives `earnest/outdated` for
    an old revision, `earnest/near-miss` for a typo and the id-format findings (`01`, line 1092) for a malformed id,
    at the `Feature:` line; every scenario under it is a test of the item; a title that is no id binds nothing.
    Task 14.
18. **Q12, DECIDED (user, 2026-11-27): the test tier comes from the item type.** A bound scenario of a `req` gives
    one link of each test tier the `req`'s `Needs:` names (`utest` by default); one of a `feat` gives an `stest`
    link. `Needs:` keeps the tier names, which no longer tell tests apart. Task 14.
19. **Q13, DECIDED (user, 2026-11-27): the comment-tag grammar is deleted now.** Once Tasks 13 and 14 leave no
    method reading a tag, Task 15 deletes the core's tag grammar (`index._TAG_FORMS`, `_TAG_CANDIDATES`, `_tags`,
    the tag regions, the `COMMENT` and `GHERKIN` surfaces) and the comment scanners (`adapters/python.py`,
    `typescript.py`, `gherkin.py`, which exist only to feed it), with their tests, and updates `01`, the README and
    the `verify-earnest` skill. Cost: a tag left in code or in a `.feature` is silently ignored (Known costs).
20. **Task 1 gate item, DECIDED (user, 2026-11-27): a `.feature`'s OpenSpec capability is named by its folder.** It
    replaces decision 8's former unique-header rule and its `ambiguous-binding` error for a header two capabilities
    hold. The capabilities are the `capability` values of the requirements `specs.load` reads: the directory names
    under `openspec/specs/` and under each active change's `specs/`. A `.feature`'s capability is the name of its
    nearest ancestor directory (its repository-relative path's parent, then that one's parent, up to but not
    including the root) that is a capability; the convention is `tests/**/<capability>/*.feature`, and
    `tests/features/lockout/lockout_reset.feature` has capability `lockout`. Its `Feature:` title is then matched
    against the requirement headers of that capability only, and its `Scenario:` titles as before. A `.feature` with
    no such ancestor, so one under no folder or under folders none of which names a capability, is
    `openspec/unscoped-binding` at its `Feature:` line and binds nothing. Task 10 (rule 1), the Fixture section
    (every `.feature` under `tests/features/lockout/`) and `c12-no-capability-folder`.
21. **Task 1 gate item, DECIDED (user, 2026-11-27): the dirty-tree cost of decision 16 is accepted.** A line added
    since `HEAD` is invisible with `HEAD`'s map, and the summary note is the only signal (Known costs); no rule is
    added for it. Task 10's `test_dirty_added_lines_wait_for_the_commit` pins it.
22. **Task 1 gate item, DECIDED (user, 2026-11-27): dispatch is a fixed import of the two known module names**, with
    no entry-point group: `earnest.command.METHODS` names `earnest_openspec.cli` and `ai_dlc.cli`, and a third method
    edits `METHODS`. Task 3.
23. **Q14, DECIDED (user, 2026-11-28): for `ai-dlc`, M7's row 1 wins over decision 13.** `2026-11-20-aidlc-fork.md`
    row 1 (DECIDED (user, 2026-11-25): neither the gate nor approve refuses a dirty tree, because AI-DLC writes a
    stage's artifacts before anything commits them) stands, with one exception: the no-map result that decision 26
    (amended) makes error-level under `--stage`, so the gate of the stage `plan._locate` places that result at (normally
    `code-generation`, the stage that produces a skipped need) exits 1 on a dirty tree with no map. Decision 26 supersedes row 1 for that case and for the cached-map case below, and Task 13, which ships the behaviour, updates the M7 plan's row 1
    and its Known limits to say so. An `ai-dlc` check of a dirty tree with no map of `HEAD`
    takes no map, does not exit 2, and checks without coverage: every coverage-derived input is empty (no covered
    region, no bound scenario that ran), and the summary carries `coverage map: not taken, the work tree is dirty`,
    the note `cli.py:424` prints today. Its coverage-derived needs are skipped, each with one
    `earnest/coverage-untaken` result, note-level on a plain check and error-level under `--stage` (decision 26,
    amended, in the `--stage` run of the stage `plan._locate` places it at only). OpenSpec keeps decision 13's exit 2. The method's choice is one parameter of
    the core rule, `coverage.collect(..., refuse_dirty=...)`, `True` by default and `False` from `ai_dlc.cli._read`;
    no `Host` framework (decision 1). A dirty tree with a cached map of `HEAD` takes that map (decision 16, both
    methods), and for `ai-dlc` its coverage does not speak for the lines added since `HEAD`: a new requirement's
    `impl` region and its new bound scenario are empty in `HEAD`'s map, so the same skip applies when the summary
    carries `coverage map of HEAD, the work tree differs`: a coverage-derived need that is unmet is skipped and named
    by `earnest/coverage-untaken`, at the levels of decision 26, where it would otherwise be a false `earnest/gap` (an
    extension by review, 2026-11-28, not yet confirmed by the user). A met need stays checked. Tasks 8, 12 and 13.
24. **Q15, DECIDED (user, 2026-11-28): M8 is replanned onto coverage-derived regions in this change.**
    `2026-11-25-typescript-evidence.md` (part of v1) now takes a TypeScript requirement's implementation region from
    per-test Jest coverage of its bound scenarios (a Jest half of `coverage.collect`, M8 Task 3) and binds
    requirements to tests by decision 15's `.feature` titles, so no M8 task reads a tag. Order: M8 Task 1 (the shared
    Node toolchain and test helpers) before Task 4 here; M8 Tasks 2 to 6 in one run after Task 14 here; Task 15 here
    after M8 Task 6, when M8's feature is green. The Node manifest stays `packages/earnest/package.json` (M8's decision 2). Task order, Tasks 4 and 15.
25. **Q16, DECIDED (user, 2026-11-28): the exact pin stays.** `openspec_cli.check_version` exits 2 unless `openspec
--version` prints exactly `2.1.1` (`PIN`); no tested range, no warning path. Task 9, Known costs.
26. **Q17, DECIDED (user, 2026-11-28): an `ai-dlc` check of a dirty tree with no map skips its coverage-derived
    needs and names each one.** `structural.check` does not check the `impl`, `utest`, `itest` and `stest` needs
    while the coverage is untaken (decision 23), and raises one SARIF result per skipped need, rule
    `earnest/coverage-untaken`, so the gate's findings and approve show what went unchecked. **Amended, DECIDED
    (user, 2026-11-28):** the result is note-level on a plain `earnest check` (exit 0), and error-level when the check
    runs as a stage or approve gate, `earnest check --stage` (M7's sensor run and its approve re-run), so it exits 1
    and the stage `plan._locate` places the result at, and its approve re-run, cannot pass on a dirty tree with no
    coverage map. That is normally the stage that produces the skipped need (`code-generation`, for every
    coverage-derived need, through `_gap_stage`), otherwise the stage from `_file_stage` or `_delivered_stage`; results
    placed at no stage stay note (Placement, below).
    **Extended to a dirty tree with a cached map of `HEAD` (review, 2026-11-28, not yet confirmed by the user):**
    `structural.check` skips an unmet coverage-derived need, and raises its `earnest/coverage-untaken` result at the
    same levels and placement, whenever the check's coverage does not speak for the work tree: no map (decision 23) or
    a map of `HEAD` read for a dirty tree (`coverage.note(coverage)` is not None). In the normal AI-DLC flow
    `code-generation` writes new code before anything commits it, and an earlier check has cached `HEAD`'s map, which
    holds none of it; checking that need would raise `earnest/gap` errors falsely stating that the impl or tests are
    missing. A need the map does meet stays checked. The gate of the producing stage still exits 1 on such a tree, as
    with no map, so M7's row 1 is superseded for both dirty-tree cases.
    Tasks 13 and 14.
    **Placement and level (Tasks 13 and 14):** each result is placed at the stage `_gap_stage` gives the gap the
    skipped need would have raised (the stage that produces its child type), so "a stage or approve gate" is the gate
    of that stage: `plan.scoped` drops it from every `--stage` run but the producing stage's, so any other stage's gate
    on the same dirty tree, earlier or later (an inception gate, build-and-test), does not see it and exits 0 on it.
    A result `_gap_stage` cannot place falls through `plan._locate` as any finding does: the stage of the file it is in
    (`_file_stage`), then the stage of the task that delivers its requirement (`_delivered_stage`), and takes the
    first it finds; it is then escalated and fails that stage's gate, and `plan.scoped` drops it from other stages'
    runs. Only a result every step leaves without a stage (its file owned by no intent and its requirement delivered by
    no task) has none, so `plan.scoped` keeps it in every `--stage` run; no stage's gate answers for it, so it stays
    note-level and fails none.
    In the producing stage's own gate, its position comes from the plan's frontier (`plan._position`): `ahead` when
    the frontier has not yet reached that stage, so note-level, else `current` or `behind`, so error. The level is not in
    `reporter.RULES`, which stays `note`: `cli._analyse`, when the check runs under `--stage`, sets a new
    `Finding.escalate` flag on each such result that has a stage, before `plan.statuses` counts a stage's errors, so the
    stage's status, `reasons.errors` and the run header count it. `Finding.level` returns `error` for a flagged one at
    any position but `ahead`.

## Global Constraints

- Python `>=3.12`; every package is a uv project with its own `pyproject.toml`, `uv.lock` and `Makefile` exposing
  `install`, `build`, `lint`, `test`, `package`, `clean`, listed in the root `Makefile`'s `SUBPROJECTS`.
- Lint and test only through `make` targets: `make lint`, `make test`, `make build`, `LINT_FILE=<path> make
lint-file`. A target that fails on a missing tool stops the task; no `npx` or direct tool fallback.
- `make test` stays green after every task. A test moves with the code it exercises; no test is deleted to make a
  move pass.
- `earnest` (the core) has no `import` or `from` statement naming `ai_dlc` or `earnest_openspec`; its one reach
  into them is `earnest.command`'s `importlib.import_module` of a fixed module name (Task 3). No import cycles
  between packages; `ai_dlc` and `earnest_openspec` never import each other.
- No tag in OpenSpec code or tests: `earnest_openspec` reads no comment, marker or docstring of the user's code.
- Every test inherits `filterwarnings = error`; `tests/conftest.py`'s pinned git identity and dates keep fixture
  shas stable in every package.
- **pytest-bdd 8.1 under pytest 9.1 warns.** Measured (2026-11-27): it emits 6 `PytestRemovedIn10Warning`s per
  run ("Passing nodeid/baseid to ..."), which fail any in-process run under `filterwarnings = error`. The repository
  already handles it, and every package does the same: `packages/earnest/pyproject.toml` pins `pytest>=9,<10` (its
  comment at line 21) and carries the filter `"ignore:Passing (nodeid|baseid) to:pytest.PytestRemovedIn10Warning"`
  (line 87). `ai-dlc` and `earnest-openspec` copy that `filterwarnings` list and the pin verbatim (Tasks 2 and 4);
  no task adds a broader filter, a `-W` option or `-p no:warnings`. The core moves `pytest`, `pytest-cov` and
  `pytest-bdd` from its `dev` group to its runtime `dependencies` with the same bounds (Task 7), since
  `features.scan` and the map run need them at run time. The suites `take_map` runs (fixtures, a user's repository)
  run under their own configuration, not this filter: a fixture that sets `filterwarnings = error` and uses
  pytest-bdd carries the same `ignore` line in its own `pytest.ini` (Known costs).
- The OpenSpec CLI is `@fission-ai/openspec` exactly `2.1.1` (exact at run time too, decision 25), from `packages/earnest/package.json` and its `pnpm-lock.yaml` (M8's decision 2);
  Node `22.20.0` or later (M8 spike S4: the package's `engines` field); every call sets `OPENSPEC_TELEMETRY=0` and
  `NO_COLOR=1`, runs with `cwd` at the repository root, and passes `--json` (and `--sort name` for `list`).
- No raw CLI JSON reaches SARIF: `durationMs` and `lastModified` are dropped and absolute paths are relativized
  before any field is read.
- SARIF 2.1.0 on stdout, the summary on stderr; exit 0 clean, 1 for any error-level result, 2 when the check cannot
  run.
- No `.diff` or `.patch` files are committed. No subagent `rm`s a path it did not create.
- Inclusive language in all code, comments and docs.

## Review Focus

The five inputs no seeded case covers that are most likely to bite a user, most likely first. Each line names the
task whose tests pin it.

1. **Lines run only at import.** With `--cov-context=test`, module-level lines (imports, constants, `def` and
   `class` lines) run during collection under the empty context, which `read_map` drops. A changed constant or
   signature must not be reported as covered by no test just because it ran at import: such a line counts as run when
   some bound scenario ran another line of the same file, and is `uncovered-line` when none did.
   Pinned in Task 8 (`test_import_only_line_is_not_uncovered`).
2. **A bound BDD scenario that fails, or one no step module loads.** A `.feature` scenario binds by title alone, so
   it binds even when no `scenarios(...)` call collects it; then it has no test context and the OpenSpec scenario is
   `untested-scenario` with "no test ran it"; a Scenario Outline is one binding whose every Examples row must pass.
   The message names the failing node ids. Pinned in Task 10 (`test_failing_bound_scenario_is_untested`,
   `test_uncollected_feature_is_untested`).
3. **Two scenarios with one title inside one requirement**, or one `### Requirement:` header written twice in one
   delta section. The first makes every `.feature` scenario of that title `ambiguous-binding`; the second makes the
   parse refuse the repository with exit 2, naming both lines. Pinned in Task 5 (`test_duplicate_header_refuses`)
   and Task 10 (`test_duplicate_scenario_title_is_ambiguous`).
4. **A dirty work tree.** A coverage map is taken only of a commit (`01`, Impact rule), so on OpenSpec a dirty tree
   with no map of `HEAD` exits 2 naming the dirty paths and "commit or stash them first" (decision 13), and on
   `ai-dlc` it checks without coverage, with the note `coverage map: not taken, the work tree is dirty` (decision
   23), and raises no coverage-derived `earnest/gap`, only one `earnest/coverage-untaken` per skipped need,
   note-level on a plain check and error-level (exit 1) in the `--stage` run of the stage `plan._locate` places the
   result at: normally the producing stage (`code-generation`) through `_gap_stage`, otherwise the stage from
   `_file_stage` or `_delivered_stage` (decision 26, amended); results placed at no stage stay note. With a map of `HEAD`
   cached, both methods check the work tree against it, each edited line followed back through `git.old_line`, and
   the summary says `coverage map of HEAD, the work tree differs` (decision 16); a line added since `HEAD` is no
   statement of that map, so no rule sees it until it is committed (Known costs). Pinned in Task 8
   (`test_dirty_with_cached_map_reads_head`), Task 10 (`test_dirty_tree_without_map_exits_2`,
   `test_dirty_tree_with_cached_map_checks`), Task 12 (`test_dirty_tree_without_map_checks_without_coverage`,
   `test_dirty_tree_with_cached_map_checks`) and Tasks 13 and 14 (`test_untaken_coverage_raises_no_impl_gap`,
   `test_untaken_coverage_raises_no_test_gap`).
5. **Titles that differ only in spacing or case.** Binding compares the titles after `str.strip()` and nothing else:
   `Lock after failures` does not bind `lock after failures` or `Lock  after failures`; the miss is reported as
   `unbound-binding` with a `did you mean` suggestion. Pinned in Task 10 (`test_title_match_is_exact`).

---

## Measured facts this plan rests on

From the 2026-11-26 CLI spike and minimal-path check of `@fission-ai/openspec` 2.1.1, run on the old plan's fixture
and on a blobless clone of `nullrul/apartment-twin` (counts only; that repository is private). The raw outputs are
not inputs to this plan; each fact is restated here.

- **Determinism.** 56 command pairs ran twice: 44 byte-identical, the other 12 differ only in `durationMs`, which
  every `validate --json` carries. Across machines, every JSON output carries absolute paths (`root.path`,
  `sourcePath`, `changeRoot`), `list --json` carries `lastModified` (file mtime), and the default `list --sort
recent` orders by mtime (backdating one change's files flipped the order); `--sort name` fixes it.
- **Requirement extraction.** `show <spec> --type spec --json` gives `requirements[].name`, `.text` and
  `.scenarios[].rawText`, no file line for any item, and its `text` loses blank lines. `requirementCount` matched
  (fixture 2; apartment-twin 125 main requirements over 7 specs, 2 changes).
- **Deltas.** `show <change> --json` gives `deltas[]` with `spec`, `operation`, `requirements[]`, REMOVED `text`
  and RENAMED `rename.{from,to}`, in the fixed order ADDED, MODIFIED, REMOVED, RENAMED, not file order; no line
  numbers. RENAMED is written `- FROM: \`### Requirement: Old\``and`- TO: \`### Requirement: New\``.
- **Validation.** `validate --all --strict --json` gives `items[].{id,type,valid,issues[].{level,message,path}}`;
  `path` is a file (`lockout/spec.md`) or a JSON path (`requirements[1]`), never a line. A requirement without
  `SHALL`/`MUST` is a WARNING that fails `--strict` (rc 1; rc 0 without `--strict`); a requirement without a
  scenario is an ERROR (rc 1). It accepts `MUST`: 0 of 176 and 0 of 318 bodies measured use it, but OpenSpec does,
  so this package does too.
- **MODIFIED of a missing requirement** raises only an INFO, "Archive would refuse this delta: ... not found", and
  rc stays 0 even under `--strict`; `archive` later refuses with rc 1 and writes nothing. So the completion check
  detects it from its own delta parse (`openspec/missing-target`), not from `validate`'s exit code.
- **What the CLI never catches:** a REMOVED requirement a test still targets, two changes MODIFYing one requirement
  (3 of 3 valid, no issue), a mistyped name in a test. The trace sees the first and third; it has no rule for the
  second (Known costs, "Stacked MODIFIED").
- **Scenario titles repeat.** On apartment-twin, 30 scenario titles repeat across origins (main and a change's
  MODIFIED copy) and one repeats inside a change, so a scenario title alone does not name a scenario; the
  `.feature`'s capability folder and the requirement header do the disambiguation (decisions 8 and 20).
- **pytest-bdd 8.1 already parses Gherkin** (read from the installed `pytest_bdd/parser.py` and `scenario.py`,
  2026-11-27): `FeatureParser(basedir, filename).parse()` gives a `Feature` with `name`, `line_number` and
  `scenarios` of `ScenarioTemplate`s, each with `name` and `line_number`; every generated test function carries
  `__scenario__`, the `ScenarioTemplate`, whose `feature.filename` is absolute. `earnest.adapters.gherkin` reads
  only `@` tag lines, so it is not the parser to reuse.
- **Archive.** `show` and `validate --all` skip `openspec/changes/archive/**` (archived changes:
  `openspec/changes/archive/YYYY-MM-DD-<id>/`), and so does this package.
- **Tasks.** `instructions apply --change <id> --json` gives `tasks[]` with `id`, `description`, `done`,
  `sourcePath` (absolute) and `line`, 82 of 82 and 0 of 6 boxes on apartment-twin; the upstream task-line rule
  (`TASK_LINE_PATTERN`, `src/utils/task-progress.ts`: any list marker, one non-space marker in the box, only `x`
  or `X` is done, `[x](...)` and `[x][...]` are links) matched 2,633 tasks with 0 mismatches.
- **Cost.** An approximate observation of the one spike (run count, host and Node version not recorded): each CLI
  call costs 140 to 220 ms wall time, mostly Node start-up; `validate --all --strict --json`
  178 to 220 ms. The check makes one call at run time.
- **Coverage contexts.** `impact.take_map` runs `python -m pytest --cov=. --cov-context=test` with the repository's
  `addopts` and coverage configuration cleared, a 900 s timeout and no writes outside `.earnest/`, and keeps a map
  only from a clean tree (`01`, Impact rule). `read_map` drops the empty collection context and strips the phase
  suffix (`|run`, `|setup`) from every other one, so a context id is the pytest node id. Earnest has no Jest
  per-test context reader today: `grep -rni jest packages/earnest/src` gives 0 hits, so this plan's package reads
  pytest coverage only. M8's replan (decision 24) adds a Jest half to the core for `ai-dlc` only; none of it is
  measured yet (M8 Task 2 Step 3 measures it).

## Inventory: today's `packages/earnest` modules, core or `ai-dlc`

Input to Task 1, which may move a row; line counts from `wc -l` on 2026-11-27.

| Module (`packages/earnest/src/earnest/`)                                                                                        | Lines         | Goes to                      | Why (evidence)                                                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------- | ------------- | ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `git.py`                                                                                                                        | 223           | core                         | repository root, listed files, `changes`, `changed_lines` with `Hunk`; no AI-DLC concept                                                             |
| `adapters/python.py`, `typescript.py`, `gherkin.py`                                                                             | 42, 77, 59    | core, then deleted (Task 15) | comment and `@` tag scanners and their `code_lines`, read only by the tag grammar and its Region rule (`index._tags`, `index._regions`; decision 19) |
| `adapters/markdown.py`                                                                                                          | 29            | core                         | Markdown lines with fences marked; generic                                                                                                           |
| `adapters/__init__.py` `scan`, `source`, `reads`                                                                                | 107           | core                         | suffix dispatch; `scan` gains a `skip` predicate (Task 2)                                                                                            |
| `adapters/__init__.py` `STATE`, `record_directories`, `skipped`, `_is_bookkeeping`, `_STAGE_DEPTH`                              | (lines 10-63) | `ai-dlc`                     | `aidlc-state.md`, `audit/`, `.aidlc-*` bookkeeping (docstring, line 45)                                                                              |
| `index.py`                                                                                                                      | 466           | core                         | the id grammar, `Item`, `Link`, `Region`, `build_index`; read by `judge` and `structural`, both core; its tag grammar is deleted in Task 15          |
| `ears.py`                                                                                                                       | 75            | core                         | the EARS parse of a `req` body (D2); the OpenSpec package does not use it (decision 3 leaves keywords to OpenSpec)                                   |
| `structural.py`                                                                                                                 | 171           | core                         | trace levels and link findings over the index; `produces` is a parameter, supplied by `ai_dlc.plan`                                                  |
| `impact.py`                                                                                                                     | 794           | core                         | `take_map`, `read_map`, `select`, test node ids, mutmut evidence; `select`'s task-change use stays a core function called by `ai-dlc`                |
| `judge/__init__.py`                                                                                                             | 728           | core                         | judge questions, cache in the record, calibration                                                                                                    |
| `reporter.py` `Finding`, `sarif`, `summary`, `location`, `uri`, `Record`, `read_record`, `write_record`, `canonical`            | 512           | core                         | SARIF and the assessment record, read by `judge`                                                                                                     |
| `reporter.py` `RuleId` members `route-mismatch`, `unbumped-change`, `unplanned`, `predated`; `Position`; `RunHeader`, `run_key` | (in 512)      | core for now                 | they are data in one dict and one record slot; moving them buys nothing until a second method needs them (decision 4: reuse where it falls out)      |
| `plan.py`                                                                                                                       | 1597          | `ai-dlc`                     | the state file's Stage Progress, audit shards, stages, approvals, frontier (docstring, line 1)                                                       |
| `cli.py`                                                                                                                        | 432           | `ai-dlc`                     | `earnest check`/`plan`/`calibrate`: reads intents through `plan.load` (line 161) and places findings on the plan                                     |
| `__init__.py`                                                                                                                   | 3             | core                         | `__version__`                                                                                                                                        |
| `command.py` (new, Task 3)                                                                                                      | -             | core                         | the `earnest` console script: method detection and dispatch (decision 10)                                                                            |
| `features.py`, `bdd_items.py`, `coverage.py` (new, Tasks 7 and 8)                                                               | -             | core                         | the `.feature` scan, the pytest-bdd item map and the per-test coverage collection both methods bind through (decision 15)                            |

Tests move with their code (Task 2): `tests/unit/test_plan.py`, `test_cli.py`, every `tests/steps/*`,
`tests/features/*`, `tests/integration/*` and the fixtures `seeded-change`, `broken-links`, `calibration-dev` go to
`ai-dlc` (they drive `cli.main`); `test_git`, `test_index`, `test_ears`, `test_structural`, `test_judge`,
`test_judge_anthropic`, `test_adapters` (less its `skipped`/`record_directories` cases), `tests/unit/adapters/*`,
`test_reporter`, `test_impact` and `test_init` stay in core (Task 15 deletes the Python, TypeScript and Gherkin
cases of `tests/unit/adapters/` with their modules). `test_impact.py` and `test_reporter.py` reference
`plan` or `cli` (a grep of `earnest.plan|earnest.cli|from earnest import cli` hits both): the cases that do move
to `ai-dlc`, the rest stay.

## Known costs

- **Only bound BDD scenarios count.** A changed line run only by plain unit tests (no `.feature` behind them) is
  `uncovered-line`, and a requirement scenario with only unit tests is `untested-scenario`. A team whose tests are
  plain pytest must write a `.feature` scenario per OpenSpec scenario, with step definitions, before the check
  passes; existing unit tests still run (and still fail the suite if red) but earn no credit.
- **Stacked MODIFIED.** A MODIFIED requirement that keeps its scenario titles binds the tests written for the
  previous body: the title is the only link, so `c7-stacked`'s `lockout-email` (a new body, "and email the member",
  same `Third failure` title) passes with no email code or test, and no rule reports two active changes MODIFYing one
  requirement. A reviewer reads the body change; the check cannot.
- **Titles are the link.** Editing an OpenSpec `### Requirement:` header or `#### Scenario:` title unbinds every
  `.feature` written against the old text (`unbound-binding`, with a suggestion), and a RENAMED requirement needs
  its `Feature:` line edited (`renamed-binding`). OpenSpec's own RENAMED delta is the only rename the check follows.
- **The core's runtime is no longer the standard library alone (L4 amended, Tasks 1 and 7).** `pytest`,
  `pytest-cov` and `pytest-bdd` are runtime dependencies, so installing `earnest` pins `pytest>=9,<10` and
  `pytest-bdd>=8.1.0,<9` into the user's own environment. The alternative, an optional extra that keeps
  `features.scan` off `pytest_bdd` at import time, was not taken: both methods bind through `features.scan`.
- **Shared helpers are attributed to many requirements.** A line covered by several bound scenarios is in each of
  their regions; a utility every test runs is in every region. The check stays correct (the line is covered by some
  bound scenario) but region size is no signal of focus.
- **The check runs the test suite** to collect per-test coverage: the suite's full wall time, capped at 900 s, once
  per commit. A map run that fails still exits 2 on both methods (a timeout, a pytest interruption, internal or usage
  error, no coverage data), where today `ai-dlc` only adds a note; a suite with no tests (pytest exit 5) is an empty
  map and does not. The map, the JUnit report and the BDD item map are cached under `.earnest/coverage/<commit>`, so a
  second check of the same commit runs no test.
- **Coverage shows a test ran a line, not intent.** A bound scenario that runs the code but asserts nothing
  satisfies the check. Judge or mutation evidence on the covered regions (the core's `judge` and
  `impact.evidence`) is a follow-up, out of this plan's scope.
- **The OpenSpec package is Python and pytest-bdd only.** JavaScript is out of its scope: `earnest_openspec.cli`
  calls `coverage.collect` without the `jest` flag M8 adds (decision 24), so an OpenSpec scenario whose only tests
  are JavaScript is untested by this check.
- **`ai-dlc` loses implementation regions outside test reach** (Tasks 12 to 14). Code run by no bound BDD scenario
  has no region, so its requirement's `impl` need is unmet. TypeScript code gets regions back once M8 Task 3 lands,
  but only when run by a jest-cucumber scenario in a repository with a root `jest.config.*` (M8's plan);
  `broken-links/web/login.ts` has neither, so it keeps no region.
- **`ai-dlc`'s check now runs the test suite** (decision 13). Today it runs no test; it now needs a coverage map of
  `HEAD` for its `impl` needs, its judge's `implemented` question, its out-of-task check and its test bindings, so
  the first check of each commit pays the suite's full wall time under pytest-cov with `--cov-context=test` (capped
  at `impact.MAP_TIMEOUT`, 900 s), and every new commit, amend included, pays it again; a second check of one commit
  reads the cache under `.earnest/coverage/<commit>` and runs no test. A dirty tree with no map checks, as today,
  but without coverage (decision 23). `make test` slows by one fixture-suite run per fixture commit its `ai-dlc`
  integration and step tests check.
- **An `ai-dlc` check of a dirty tree with a cached map of `HEAD` skips its unmet coverage-derived needs** (decision
  26, extended). `HEAD`'s map holds none of the lines added since, so a new requirement's `impl` need and a new
  scenario's test need are unmet there; they are named by `earnest/coverage-untaken`, not `earnest/gap`, and the
  producing stage's gate exits 1 until the tree is committed and checked against its own map. A genuine gap that
  `HEAD`'s map also leaves unmet is reported the same way, as `earnest/coverage-untaken`, until the commit.
- **An `ai-dlc` check of a dirty tree with no map sees no coverage** (decision 23). Every coverage-derived input is
  empty once Tasks 12 to 14 land: no `impl` region, so each `req`'s and `dsn`'s `impl` need is unmet and the judge's
  `implemented` question has no region; no bound scenario ran, so every test need is unmet. Checked, those needs
  would give `earnest/gap` findings that are error-level at the current stage (`plan._gap_stage` places a gap at the
  stage that produces the missing child; `reporter.py` maps `earnest/gap` to error), so the run would exit 1 and
  M7's sensor would fail: a refusal through false findings. Decision 26 skips them instead: `structural.check` does
  not check those needs while the coverage is untaken (Tasks 13 and 14) and raises one SARIF result per skipped
  need, rule `earnest/coverage-untaken`, so the gate's findings and approve name what went unchecked. It is
  note-level on a plain `earnest check` and error-level in the `--stage` run of the stage `plan._locate` places the
  result at (decision 26, amended: normally the producing stage, `code-generation`, through `_gap_stage`, otherwise the
  stage from `_file_stage` or `_delivered_stage`; results placed at no stage stay note), so that stage's gate, and its
  approve re-run, cannot pass with no evidence. The cost: that
  stage's gate on a dirty tree with no map now fails (exit 1) until the tree is committed or a map of `HEAD` exists,
  though AI-DLC writes a stage's artifacts before anything commits them (decision 23, where decision 26 supersedes M7's
  row 1 for this case). Every coverage-derived need comes from `code-generation` (`plan.PRODUCES`), so `_gap_stage` places
  its results there and `plan.scoped` drops them from every other stage's gate: the gates of stages before and after
  it, such as build-and-test, pass on such a tree with no coverage evidence, and a `ahead` position (the frontier not yet at `code-generation`)
  keeps its own gate note-level. A result `plan._locate` cannot place at all (its file owned by no intent, its requirement delivered by no task) has
  no stage, stays note-level, and fails no gate; one it places through `_file_stage` or `_delivered_stage` is gated there.
- **v1 includes M9's Tasks 1 to 14, which M8 builds on; only M9's Tasks 15 and 16 stay outside v1, though Tasks 4 to 11 build the `earnest-openspec` package inside it** (decision 24). M8 is part of v1 and its Tasks 2 to 7 build on
  Task 8's core coverage, Task 12's covered regions and Task 14's BDD binding, and Task 12 runs after Task 11, so the
  core extraction, the `ai-dlc` package and Tasks 4 to 11 all land before M8's exit command can turn green.
- **`ai-dlc` tests must be BDD scenarios** (decision 15). A plain pytest test, tagged today, earns no credit once the
  tags go: each requirement needs a `.feature` titled with its id and step definitions. The test tiers no longer
  tell tests apart: one bound scenario meets every test tier a `req` needs (decision 18), so `Needs: utest, itest` asks for
  nothing more than `Needs: utest`. The judge's `tested` region is the bound `.feature`'s Gherkin, not the step
  definitions that assert, so it sees less of the test than a tagged test function showed it.
- **Suites with `filterwarnings = error` and pytest-bdd.** The 6 `PytestRemovedIn10Warning`s per pytest-bdd 8.1 run
  under pytest 9.1 (Global Constraints) fail such a suite unless it carries the repository's `ignore` filter; `take_map`
  does not add one, so a user's repository that sets `error` without it gives no map and the check exits 2 with
  `take_map`'s reason.
- **A `.feature` must sit in its capability's folder** (decision 20). Every `.feature` bound to an OpenSpec
  requirement lives under a directory named for that requirement's capability (`tests/**/<capability>/*.feature`,
  the nearest such ancestor wins); one under no capability folder is `unscoped-binding` and earns no credit, so a
  team with flat `tests/features/*.feature` files moves each one before the check passes. Renaming a capability
  directory under `openspec/specs/` means moving its `.feature` folder too.
- **A dirty tree is checked against `HEAD`'s map** (decision 16), a cost accepted: DECIDED (user, 2026-11-27), decision 21. An edited line is seen through the `HEAD` line
  `git.old_line` pairs it with, so a line edited in place keeps the contexts it had at `HEAD`, though the edit may
  change what runs it; a line added since `HEAD` is no statement of the map, so neither `uncovered-line` nor an
  `ai-dlc` region sees it until it is committed and the next check takes that commit's map; outcomes (`failed`,
  `ran`) are `HEAD`'s. The summary note `coverage map of HEAD, the work tree differs` is the only signal.
- **A leftover tag is silently ignored** (decision 19). From Task 14, which is in v1, `ai_dlc.cli._read` hands
  `adapters.scan` Markdown only, so `[impl->...]`, `[utest->...]`, `@stest:...` or a malformed tag in code or a
  `.feature` gives no link and no finding, where today it gives a link or a near-miss (Task 14's
  `test_leftover_tag_is_ignored`); a user who still writes tags gets no warning that they do nothing. Task 15
  (outside v1) then deletes the dead grammar and scanners, changing no behaviour. TypeScript and Python files are no
  longer scanned at all.
- **A new module is checked only once committed.** `uncovered` reads a changed `.py` file no test imported from the
  work tree, but `git.changed_files` lists tracked paths only, so an untracked new module is not asked for when the
  tree is dirty and `HEAD`'s map is cached (decision 16); committed, it is `uncovered-line`.
- **One change per branch.** "Lines changed by the change" are the lines changed from the merge base with `--base`
  to `HEAD`; two changes on one branch share that diff.
- **Exact CLI version at run time.** `check_version` (Task 9) raises `CliError`, which exits 2, unless `openspec
--version` prints exactly `PIN` (2.1.1), and `main` calls it before any check. The pin is only a `devDependencies`
  entry in this repo, so a user must have Node and `@fission-ai/openspec` 2.1.1 on `PATH`; any other version, including
  2.2.0, cannot run `earnest check`. 03 defers a bump past 2.1.1, so the block lasts until that lands. Decision 25
  keeps it.

## Open questions for the user

None. Q1 to Q13 are decisions 8 to 19, the three Task 1 gate items are decisions 20 to 22, and Q14 to Q17 are
decisions 23 to 26 (2026-11-28). The replanned M8's one question, its Q1 (the TypeScript BDD runner), is DECIDED
(user, 2026-11-28): jest-cucumber.

## File Structure

After Task 16 (Task 1 may revise it; the structural doc `02` records the final layout):

```text
packages/
  earnest/                          core, dist `earnest`, console script `earnest` (decision 10)
    src/earnest/{__init__,command,git,index,ears,structural,impact,reporter}.py
    src/earnest/features.py         `.feature` scan through pytest-bdd's parser; `tests_of`, `suggest` (decision 15)
    src/earnest/bdd_items.py        pytest plugin: each pytest-bdd item's node id, `.feature` path and line
    src/earnest/coverage.py         the per-test map, BDD items, statement lines, JUnit outcomes
    src/earnest/adapters/{__init__,markdown}.py   python, typescript, gherkin deleted (Task 15, decision 19)
    src/earnest/judge/__init__.py
    src/earnest/py.typed            so the other packages type-check against the core
    tests/sarif.py                  `sarif_run`, `git_output`, `write` only, for the core's unit tests and `files_repo`
    tests/unit/...                  the core's unit tests (Inventory), plus test_command.py, test_features.py
  ai-dlc/                           dist `ai-dlc`, import `ai_dlc`, no console script
    pyproject.toml, uv.lock, Makefile
    src/ai_dlc/{__init__,plan,cli,bookkeeping}.py
    tests/{conftest.py,sarif.py,unit,integration,steps,features,fixtures}/
    tests/fixtures/*/tests/features/*.feature, tests/fixtures/*/tests/test_*_steps.py   bound scenarios (Task 14)
  earnest-openspec/                 dist `earnest-openspec`, import `earnest_openspec`, no console script
    pyproject.toml, uv.lock, Makefile
    src/earnest_openspec/__init__.py
    src/earnest_openspec/specs.py         spec and delta parse: requirements, scenarios, archive skip
    src/earnest_openspec/tasks.py         `tasks.md` boxes
    src/earnest_openspec/openspec_cli.py  the pinned CLI: version, `validate`, JSON normalization
    src/earnest_openspec/check.py         binding and the completion rules, a pure function of the inputs
    src/earnest_openspec/sarif.py         the SARIF log and the summary
    src/earnest_openspec/cli.py           `main(argv)` for `earnest check <change> [--base REF]`
    tests/conftest.py, tests/unit/, tests/integration/, tests/features/, tests/steps/
    tests/fixtures/openspec-repo/{main,change,cases/<case>}/
    tests/fixtures/openspec-repo/*/tests/features/lockout/*.feature   in the capability's folder (decision 20)
```

`bookkeeping.py` holds `STATE`, `record_directories`, `skipped` and `_is_bookkeeping`, moved from
`earnest/adapters/__init__.py`. No other module is split. Tasks 12 to 14 add to `earnest/impact.py`,
`earnest/index.py`, `earnest/judge/__init__.py`, `earnest/structural.py`, `ai_dlc/plan.py` and `ai_dlc/cli.py` and
create no module; Task 14 adds `.feature` files and step modules to the `ai-dlc` fixtures. Task 15 deletes
`earnest/adapters/{python,typescript,gherkin}.py` and their tests under `tests/unit/adapters/`, whose only reader is
the tag grammar it deletes from `index.py`.

## Fixture: `packages/earnest-openspec/tests/fixtures/openspec-repo/`

A synthetic lockout repository, plain files, committed at test time (L6 of `02`). Nothing in it comes from
apartment-twin. The builder `openspec_repo(case: str | None) -> Path` in `tests/conftest.py` copies `main/` and
commits it (tagged `base`), writes `change/` over it and commits, then, for a case, writes `cases/<case>/` over that
and commits a third time. Every overlay overwrites or adds whole files; none deletes. Every check runs as
`earnest check lockout-window --base base` on that clean tree, unless the case says otherwise. No file of the
fixture carries a tag of any kind (decision 8). Every `.feature` sits in its capability's folder,
`tests/features/lockout/` (decision 20), except the one `c12-no-capability-folder` adds.

### `main/` (the base commit)

`main/openspec/config.yaml`:

```yaml
schema: spec-driven
```

`main/openspec/specs/lockout/spec.md`:

```markdown
# lockout Specification

## Purpose

Lock an account that sees repeated failed logins, and tell its member.

## Requirements

### Requirement: Lock after failures

When a member fails to log in three times, the system SHALL lock the account.

#### Scenario: Third failure

- **WHEN** a member fails to log in three times
- **THEN** the account is locked

### Requirement: Lockout message

When an account is locked, the system SHALL send the member a notice.

#### Scenario: Notice sent

- **WHEN** an account is locked
- **THEN** the member receives a notice
```

`main/pytest.ini`:

```ini
[pytest]
pythonpath = src
testpaths = tests
```

`main/src/lockout.py` (21 lines; line 21 is the one the change edits):

```python
"""Account lockout."""

LIMIT = 3


class Account:
    """A member's account."""

    def __init__(self) -> None:
        self.failures = 0
        self.locked_at: int | None = None
        self.notices: list[str] = []

    def fail(self, now: int) -> None:
        self.failures += 1
        if self.failures >= LIMIT:
            self.locked_at = now
            self.notices.append("locked")

    def locked(self, now: int) -> bool:
        return self.locked_at is not None
```

`main/tests/features/lockout/lock_after_failures.feature` (`Feature:` at line 1, `Scenario:` at line 3; the titles are the
main spec's header and scenario title, the steps are free text):

```gherkin
Feature: Lock after failures

  Scenario: Third failure
    Given a member's account
    When the member fails to log in 3 times at minute 0
    Then the account is locked at minute 0
```

`main/tests/features/lockout/lockout_message.feature` (`Feature:` at line 1, `Scenario:` at line 3):

```gherkin
Feature: Lockout message

  Scenario: Notice sent
    Given a member's account
    When the member fails to log in 3 times at minute 0
    Then the member has the notice "locked"
```

`main/tests/test_lockout.py`, the step module; `scenarios("features")` collects every `.feature` under
`tests/features/`, subfolders included (pytest-bdd 8.1's `get_features` globs `**/*.feature` recursively), and
pytest-bdd names its items `test_third_failure` and `test_notice_sent`:

```python
from pytest_bdd import given, parsers, scenarios, then, when

from lockout import Account


scenarios("features")


@given("a member's account", target_fixture="account")
def _account():
    return Account()


@when(parsers.parse("the member fails to log in {count:d} times at minute {now:d}"))
def _fail(account, count, now):
    for _ in range(count):
        account.fail(now=now)


@then(parsers.parse("the account is locked at minute {now:d}"))
def _locked(account, now):
    assert account.locked(now=now)


@then(parsers.parse('the member has the notice "{notice}"'))
def _notice(account, notice):
    assert account.notices == [notice]
```

### `change/` (the head commit: change `lockout-window` in flight)

`change/openspec/changes/lockout-window/.openspec.yaml`:

```yaml
schema: spec-driven
```

`change/openspec/changes/lockout-window/proposal.md`:

```markdown
## Why

A locked account stays locked forever today, so a member who forgets a password must call support to get back in.

## What Changes

- An account locks for a fifteen-minute window instead of forever.
- The account unlocks when the window ends.
```

`change/openspec/changes/lockout-window/tasks.md` (boxes at lines 5 and 6):

```markdown
# Tasks

## 1. Lock window

- [x] 1.1 Lock the account for the window
- [x] 1.2 Unlock the account when the window ends
```

`change/openspec/changes/lockout-window/specs/lockout/spec.md` (the delta; MODIFIED header at line 3, ADDED header
at line 14):

```markdown
## MODIFIED Requirements

### Requirement: Lock after failures

When a member fails to log in three times, the system SHALL lock the account for the lockout window.

#### Scenario: Third failure

- **WHEN** a member fails to log in three times
- **THEN** the account is locked for the window

## ADDED Requirements

### Requirement: Lockout reset

When the lockout window ends, the system SHALL unlock the account.

#### Scenario: Window ends

- **WHEN** the lockout window ends
- **THEN** the account is unlocked
```

`change/src/lockout.py` is `main/src/lockout.py` with `WINDOW = 15  # minutes` inserted as line 4 (after
`LIMIT = 3`) and the last line, now line 22, replaced by:

```python
        return self.locked_at is not None and now - self.locked_at < WINDOW
```

The change's changed lines are therefore line 4 (run only at import: excluded, Review Focus 1) and line 22 (run by
the BDD items `tests/test_lockout.py::test_third_failure` and `tests/test_lockout.py::test_window_ends`).

`change/tests/features/lockout/lockout_reset.feature` (new; `Feature:` at line 1, `Scenario:` at line 3):

```gherkin
Feature: Lockout reset

  Scenario: Window ends
    Given a member's account
    When the member fails to log in 3 times at minute 0
    Then the account is unlocked at minute 15
```

`change/tests/test_lockout.py` is `main/tests/test_lockout.py` plus, after two blank lines:

```python
@then(parsers.parse("the account is unlocked at minute {now:d}"))
def _unlocked(account, now):
    assert not account.locked(now=now)
```

The head commit's bindings: `lock_after_failures.feature:3` binds `Lock after failures` / `Third failure` (the
delta's MODIFIED copy at `D:7`, and main's), `lockout_message.feature:3` binds main's `Lockout message` / `Notice
sent`, `lockout_reset.feature:3` binds the ADDED `Lockout reset` / `Window ends` (`D:18`).

### Seeded-defect cases (`cases/<case>/`, written over `change/`)

Each row names the files its overlay holds, the expected exit code, and the exact set of `(rule, path:line)`
results. Paths are relative to the fixture repository; `D` is
`openspec/changes/lockout-window/specs/lockout/spec.md` (21 lines at the head commit: MODIFIED header line 3, its
scenario line 7, ADDED header line 14, its scenario line 18), `FM` is `tests/features/lockout/lockout_message.feature` and
`FR` is `tests/features/lockout/lockout_reset.feature`.

| Case                       | Overlay                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | Exit | Results                                                                                                                                                                                  |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `c0-clean`                 | none (the head commit itself)                                                                                                                                                                                                                                                                                                                                                                                                                                                            | 0    | none                                                                                                                                                                                     |
| `c1-no-keyword`            | `D`: line 16 reads `When the lockout window ends, the system unlocks the account.`                                                                                                                                                                                                                                                                                                                                                                                                       | 1    | `openspec/invalid` for the strict WARNING "should contain SHALL or MUST", at the location Task 9 pins                                                                                    |
| `c2-no-scenario`           | `D`: lines 17 to 21 (the blank line and the `Window ends` scenario) removed                                                                                                                                                                                                                                                                                                                                                                                                              | 1    | `openspec/invalid` for the ERROR "must include at least one scenario", at the location Task 9 pins; `openspec/unbound-binding` at `FR:3` (`Lockout reset` has no scenario `Window ends`) |
| `c3-modified-missing`      | `D`: after line 10, a blank line and the block `### Requirement: Lockout audit` / blank / `When an account is locked, the system SHALL record the lock in the audit log.` / blank / `#### Scenario: Lock recorded` / blank / `- **WHEN** an account is locked` / `- **THEN** the audit log holds the lock`, so its header is line 12, its scenario line 16, and `## ADDED Requirements` moves to line 21                                                                                 | 1    | `openspec/missing-target` at `D:12`; `openspec/untested-scenario` at `D:16`                                                                                                              |
| `c4-removed-bound`         | `D`: appended, a blank line, `## REMOVED Requirements` (line 23), blank, `### Requirement: Lockout message` (line 25), blank, `**Reason**: the window replaces the notice`, blank, `**Migration**: none`                                                                                                                                                                                                                                                                                 | 1    | `openspec/removed-binding` at `FM:1`                                                                                                                                                     |
| `c5-open-task`             | `openspec/changes/lockout-window/tasks.md`: line 6 reads `- [ ] 1.2 Unlock the account when the window ends`                                                                                                                                                                                                                                                                                                                                                                             | 1    | `openspec/open-task` at `openspec/changes/lockout-window/tasks.md:6`                                                                                                                     |
| `c6-archived`              | adds `openspec/changes/archive/2026-11-20-lockout-intro/` with `.openspec.yaml` (`schema: spec-driven`), a `proposal.md` like the change's, a `tasks.md` holding `- [ ] 1.1 Write the audit`, and `specs/lockout/spec.md` holding `## ADDED Requirements` with `Lock after failures` (as in main) and `Lockout audit` (as in `c3`)                                                                                                                                                       | 0    | none; and `check 2026-11-20-lockout-intro` exits 2 naming no active change                                                                                                               |
| `c7-stacked`               | adds `openspec/changes/lockout-email/` with `.openspec.yaml`, a `proposal.md` (Why: members want an email when locked out; What Changes: the lock also emails the member), a `tasks.md` holding `- [x] 1.1 Email the member`, and `specs/lockout/spec.md` holding `## MODIFIED Requirements` with `### Requirement: Lock after failures`, the body `When a member fails to log in three times, the system SHALL lock the account and email the member.` and the scenario `Third failure` | 0    | none, for `check lockout-window` and for `check lockout-email`; one header of one capability across main and two changes binds the one `.feature` in `tests/features/lockout/`           |
| `c8-untested-scenario`     | `D`: appended, a blank line (22), `#### Scenario: Failures reset` (23), blank, `- **WHEN** the lockout window ends`, `- **THEN** the member may fail three more times before the next lock`                                                                                                                                                                                                                                                                                              | 1    | `openspec/untested-scenario` at `D:23` (no `.feature` scenario binds it)                                                                                                                 |
| `c9-uncovered-line`        | `src/lockout.py`: appended, a blank line (23), `def reset(self) -> None:` (24), `self.failures = 0` (25), `self.locked_at = None` (26)                                                                                                                                                                                                                                                                                                                                                   | 1    | `openspec/uncovered-line` at `src/lockout.py:25` and at `src/lockout.py:26` (line 24 runs only at import)                                                                                |
| `c10-renamed-old-header`   | `D`: appended, a blank line, `## RENAMED Requirements` (line 23), blank, ``- FROM: `### Requirement: Lockout message` ``, ``- TO: `### Requirement: Lockout notice` ``                                                                                                                                                                                                                                                                                                                   | 1    | `openspec/renamed-binding` at `FM:1`, message naming `Lockout notice`                                                                                                                    |
| `c10b-renamed-new-header`  | `c10`'s `D`, and `FM` with line 1 reading `Feature: Lockout notice`                                                                                                                                                                                                                                                                                                                                                                                                                      | 0    | none                                                                                                                                                                                     |
| `c11-unit-only`            | `c9`'s `src/lockout.py`, and a new `tests/test_reset_unit.py`: `from lockout import Account`, two blank lines, `def test_reset():`, `account = Account()`, `account.reset()`, `assert account.failures == 0` (it passes and runs lines 25 and 26, but binds to no OpenSpec scenario)                                                                                                                                                                                                     | 1    | `openspec/uncovered-line` at `src/lockout.py:25` and at `src/lockout.py:26`                                                                                                              |
| `c12-no-capability-folder` | adds `tests/features/session/lockout_reset.feature`, a copy of `FR` (`Feature: Lockout reset` at line 1, `Scenario: Window ends` at line 3) in a folder that names no capability: neither `tests`, `features` nor `session` is a directory under `openspec/specs/` or a change's `specs/`; pytest-bdd collects it as `test_window_ends_1`, which passes                                                                                                                                  | 1    | `openspec/unscoped-binding` at `tests/features/session/lockout_reset.feature:1`, message naming the capability `lockout`; `FR` still binds, so no `untested-scenario`                    |
| `c13-unimported-module`    | a new `src/reset.py`: `def reset(failures):` (1), `return 0` (2); no file imports it, so coverage never lists it                                                                                                                                                                                                                                                                                                                                                                         | 1    | `openspec/uncovered-line` at `src/reset.py:1` and at `src/reset.py:2`                                                                                                                    |

Two runs of every case give byte-identical stdout (decision 3).

## Task order

Task 1 (design, then the user review gate) blocks everything. Task 2 (`ai-dlc` extraction), Task 3 (the one
`earnest` command) and Task 4 (the OpenSpec package scaffold and fixture) all edit `pyproject.toml` script entries,
the root `Makefile`, CI or `.markdownlint-cli2.jsonc`, so they run in sequence, 2, 3, 4. Tasks 5, 6, 7 and 9 each
own one module and run in parallel after Task 4; Task 7 is the only one of them that edits the core (its
`pyproject.toml` and `uv.lock`). Task 8 needs Task 7's `FeatureScenario`. Task 10 needs 5 to 9. Task 11 needs 10.
Task 12 (core coverage regions for `ai-dlc`, and the map taken when missing) needs Task 8's core changes and runs
after Task 11; Task 13 needs 12; Task 14 (`ai-dlc` BDD binding, test tags out) needs 13, since both rewrite the same
fixtures and expectations and Task 14's `covered_regions` input is Task 12's. Task 15 (delete the tag grammar and
the comment scanners) needs 14, since only then does no method read a tag, and M8 Task 6 (decision 24): M8 Task 3
makes TypeScript regions come from Jest coverage before `adapters/typescript.py` goes, and M8's feature, committed
red in its Task 2 (fail, never skip), is green again only at its Task 6, so `make test` is green when Task 15 starts.
Task 16 is last.

M8 interleaves (decision 24; its plan's Task order): M8 Task 1, the shared Node toolchain and the test helpers
`tests/tools.py` and `tests/node.py` under `packages/earnest/`, lands before Task 4 here, which uses them; M8 Tasks 2
to 6 run in one sequence after Task 14 here, with no task of this plan between them; Task 15 here waits for M8 Task
6, and M8 Task 7 (its exit gate and pull request) may run before or after Task 15.
The whole order:

| Step | Work                                        | Needs                          |
| ---- | ------------------------------------------- | ------------------------------ |
| 1    | this plan's Task 1 and its user review gate | -                              |
| 2    | M8 Task 0 (docs) and Task 1 (toolchain)     | M8's decisions; may precede 1  |
| 3    | this plan's Tasks 2 to 14                   | 1; Task 4 also needs M8 Task 1 |
| 4    | M8 Tasks 2 to 6 (fixture to evidence keys)  | 3                              |
| 5    | this plan's Task 15, then Task 16           | 4                              |
| 6    | M8 Task 7 (M8's exit gate)                  | 4; independent of 5            |

No task waits on an open question: Q17 is decision 26 (Tasks 13 and 14), and M8's Q1 (the TypeScript BDD runner) is DECIDED (jest-cucumber, 2026-11-28).

## Tasks

### Task 1: High-level design of the three packages, then the user review gate

Model: `opus` (design; the only check before the code moves).

**Files:**

- Modify: `docs/design/01-logic-design.md`: a new section `## Packages and methods` after `## Runtime data flow`
  (line 1426), and a container diagram added under `### Container` (line 1363).
- Modify: `docs/design/02-structural-design.md`: `## File and directory tree` (line 21) and `## Module boundaries`
  (line 218) gain the three packages; a new decision `### L8 Three packages: a core and one per method` after L7
  (line 628). File and module layout only, no diagrams. `### L4 Standard library first` is amended in the same
  edit: its Decision says the runtime is the standard library plus `anthropic`, `pytest`, `pytest-cov` and
  `pytest-bdd`, with the reason (`features.scan` imports pytest-bdd's parser and `coverage.collect` runs pytest at
  run time, decision 15, Task 7) and the cost (installing the core pins `pytest>=9,<10` and `pytest-bdd>=8.1.0,<9`
  into the user's environment, Known costs).
- Modify: `docs/superpowers/plans/2026-11-25-typescript-evidence.md`: its Tech Stack line 33 ("Python 3.12 standard
  library at runtime (L4), unchanged. Nothing new is imported.") and its Layout line 486 ("The runtime is the
  standard library alone (L4)") say the runtime is the standard library plus the L4 amendment above, since M8 now
  builds on this core.
- Modify: this plan, if the design moves an Inventory row or an interface; every changed signature is changed in
  the task that names it.

**Interfaces:**

- Consumes: the Inventory, Known costs and Open questions above; the decisions.
- Produces: the interface names used by Tasks 2 to 13, exactly as below unless the gate changes them.

The design must define, and the doc text must state:

1. **Package interfaces.** What `ai_dlc` and `earnest_openspec` import from `earnest`, by module and name:
   - `ai_dlc`: everything it imports today, with `adapters.scan(root, paths, skip=...)` as the one new seam, plus
     Task 12's `impact.covered`, `impact.covered_regions`, `coverage.collect` and `coverage.note`, and Task 14's `features.scan`,
     `features.tests_of` and `index.build_index(..., scenarios=...)`.
   - `earnest_openspec`: `git.repo_root`, `git.head_commit`, `git.work_tree_files`, `git.changes`,
     `git.changed_lines`, `git.merge_base` (new, Task 8), `git.GitError`, `git.Hunk`; `adapters.markdown.scan`;
     `index.Line`; `impact.take_map`, `impact.read_map`, `impact.report_file`, `impact.junit_file`,
     `impact.failures`, `impact.covered`, `impact.CoverageMap`, `impact.MAP_TIMEOUT` (`report_file`, `junit_file`,
     `covered` and `take_map(..., junit=True, options=...)` are new public names, Task 8); the core's BDD binding
     modules, new in Tasks 7 and 8 (decision 15): `features.FeatureScenario`, `features.FeatureError`,
     `features.scan`, `features.tests_of`, `features.suggest`, `coverage.Coverage`, `coverage.CoverageError`,
     `coverage.collect`, `coverage.uncovered`, `coverage.note`, and the plugin module `earnest.bdd_items`; `reporter.location`,
     `reporter.uri`. Only `earnest.features` imports `pytest_bdd.parser.FeatureParser`.
   - **The one command** (decision 10). `earnest.command.main(argv: Sequence[str] | None = None) -> int` is the
     console script `earnest`, declared in the core's `pyproject.toml` only. It finds the Git root of the working
     directory (`git.repo_root`; outside a repository it hands over to `ai-dlc`, as today), then detects the method:
     `openspec/` a directory at the root gives `openspec`; any path of `git.work_tree_files(root)` whose name is
     `aidlc-state.md` gives `ai-dlc`; both exit 2 with "this repository holds both an OpenSpec `openspec/` and an
     AI-DLC `aidlc-state.md` (`{path}`): earnest checks one method per repository", with no `--method` flag
     (decision 14);
     neither gives `ai-dlc`, whose no-intent path is today's behaviour. It then calls
     `importlib.import_module(METHODS[method]).main(argv)`, `METHODS = {"openspec": "earnest_openspec.cli",
"ai-dlc": "ai_dlc.cli"}`, and returns its exit code unchanged; a `ModuleNotFoundError` for that module exits 2
     with "this is an `{method}` repository: install the `{dist}` package". Discovery is that fixed import, not an
     entry-point group (decision 22): two names, no registry, and the core names its method packages only as
     strings, so no import edge and no cycle; a third method edits `METHODS`. `argv` passes through untouched, so `earnest check <change> [--base REF]` reaches
     `earnest_openspec.cli.main` and `earnest check|plan|calibrate ...` reaches `ai_dlc.cli.main`.
   - **BDD binding** (decisions 8, 15 and 20), in the core. Define `features.scan`, the binding resolution of Task 10's
     rule 1 and of Task 14's AI-DLC rule, and how a coverage context maps back to a `.feature` scenario: the context
     id is the pytest node id (`read_map` strips the phase), and a node id is a BDD item exactly when the
     `bdd_items` plugin, loaded into the map run with `-p earnest.bdd_items`, recorded it from
     `item.obj.__scenario__` as `(feature path relative to the root, ScenarioTemplate.line_number)`. The binding key
     is that `(path, line)` pair, the same one `features.scan` gives, so title matching happens once per method (in
     `earnest_openspec.check`, and in `index.build_index` for `ai-dlc`) and coverage never matches titles. State
     the OpenSpec capability-folder rule (decision 20: the nearest ancestor directory of the `.feature` that names a
     capability, else `unscoped-binding`), the AI-DLC title rule (decision 17) and tier rule (decision 18).
   - **`ai-dlc` regions and tests** (decisions 11, 13 and 15): which of `judge.regions`, `impact._impl_regions`,
     `structural`'s `impl` need, `plan.delivered`/task-done and `plan.out_of_task` read `[impl->...]` today, and
     the one function each reads instead (Tasks 12 and 13); which of `structural`'s test needs, `judge.KINDS["tested"]`,
     `impact.tagged_tests`/`_test_tags`/`_node_ids`, `impact.evidence` and `impact.select`'s tag-region fallback
     read a test tag today, and what each reads instead (Task 14's table); where `ai_dlc.cli._read` takes the map
     when it is missing, and the dirty-tree exit (decision 13).
   - The OpenSpec package does not use `reporter.Finding` or `reporter.sarif`: their `stage`, `position`, plan,
     assessment and trace-level properties are AI-DLC's run model, and an OpenSpec finding would print as
     `in scope: ...`. It writes its own 2.1.0 log with the same serialization (`json.dumps(..., sort_keys=True,
separators=(",", ":"))` plus a newline). This is the reuse line of decision 4: share what fits unchanged.
2. **Cross-cutting concerns**, one paragraph each:
   - _Determinism_: inputs are the work tree, the commit's map, the base commit and the pinned CLI version; results sorted by
     `(path, line, rule, message)`; no timestamp, duration, absolute path or mtime in the log; CLI JSON normalized
     before use.
   - _Git access_: only through `earnest.git`; on OpenSpec only a missing map makes a dirty tree exit 2
     (decision 13), on `ai-dlc` a missing map makes it check without coverage (decision 23), and a dirty tree with a cached map of `HEAD` is checked by the core's rule (decision 16); the
     base is `git merge-base <--base> HEAD`, `--base` defaulting to `origin/HEAD`.
   - _SARIF, summary and exit codes_: SARIF on stdout, summary on stderr; 0, 1, 2 as in Global Constraints; every
     rule is `error` level.
   - _Errors_: each module raises one exception type (`specs.SpecError`, `openspec_cli.CliError`,
     `coverage.CoverageError`) plus `git.GitError` and `OSError`; `cli.main` maps all of them to exit 2 with one
     stderr line.
   - _Config discovery_: none. The root is the Git root; `openspec/` is at the root; the test interpreter is the
     one that runs the check (`sys.executable`, as `take_map` does today); `openspec` is found on `PATH`.
   - _Caching_: the map, report, JUnit file and BDD item map of a commit under
     `.earnest/coverage/<commit>{,.json,.xml,.bdd.json}` are reused when all four exist; nothing else is cached.
   - _Coverage-map lifecycle and the dirty-tree rule_ (decision 13): both methods' `earnest check` take the map of
     `HEAD` when none is cached, through `coverage.collect` and so `take_map`, before checking; taken only of a clean
     tree at `HEAD` (each method's own "dirty", decision 13), so a dirty tree with no map exits 2 naming the dirty
     paths on OpenSpec and checks without coverage, with the note `coverage.NO_MAP`, on `ai-dlc` (the
     `refuse_dirty` parameter, decision 23); a dirty tree with a cached map of `HEAD` reads it with each dirty path's lines followed back through
     `git.old_line`, and the summary carries `coverage.note`'s line (decision 16); a run that gives no map
     (timeout, pytest exit 2 to 4, no data) exits 2 with `take_map`'s reason; failing tests still give a map, and
     pytest exit 5 (no tests collected, the state of every intent before its first test) gives the empty, taken map, so
     the check reports its gaps instead of exiting 2.
   - _Node and CLI dependency_: `openspec --version` must print `2.1.1`, else exit 2 naming the found version; Node
     22.20.0 or later is the CLI's own requirement; tests run the real CLI from `packages/earnest/node_modules/.bin` and
     fail, not skip, when it is missing.
   - _Logging_: none beyond the summary; no `logging` configuration.
3. **Call sequences** (Mermaid `sequenceDiagram`, in `01`): `earnest` detection and dispatch (`command.main`,
   `git.repo_root`, the two probes, `import_module`, the method's `main(argv)`); `earnest check <change>` on an
   OpenSpec repository end to end (git clean check, `specs.load`, `tasks.read`, `openspec_cli.validate`,
   `features.scan`, `coverage.collect` with `take_map(..., options=bdd_items)` on a miss, `git.merge_base` and
   `git.changed_lines`, `check.findings`, `sarif.log`/`sarif.summary`); and `earnest check` on an AI-DLC repository
   (today's `cli._read` then `cli._analyse`, `cli.py:156-206`, with the core calls marked and Task 12's
   `coverage.collect`, its dirty-tree exit and Task 14's `features.scan` added).
4. **Module dependency graph** (Mermaid `flowchart`, in `01`): core modules depend only on each other and the
   standard library plus `anthropic`, `pytest`, `pytest-cov` and `pytest-bdd` (decision 15); `earnest.command`
   reaches `ai_dlc.cli` and `earnest_openspec.cli` by `import_module` only (drawn dashed); `ai_dlc` and
   `earnest_openspec` depend on core and never on each other; no static cycle. State the check that enforces it:
   Task 2's, Task 3's and Task 16's grep commands.
5. **Containers** (C4 level 2, in `01`): the user's OpenSpec repository, `openspec` CLI (Node), the `earnest`
   command (core), `earnest-openspec`, `ai-dlc`, pytest with pytest-cov and pytest-bdd, `.earnest/coverage/`.

- [ ] **Step 1: Write the `01` section and diagrams, and the `02` layout and L8**, as specified above.
- [ ] **Step 2: Lint each changed doc**

Run: `LINT_FILE=docs/design/01-logic-design.md make lint-file; echo $?` and the same for `02` and this plan.
Expected: `0` for each.

- [ ] **Step 3: Commit**

```bash
git add docs/design/01-logic-design.md docs/design/02-structural-design.md docs/superpowers/plans/2026-11-27-openspec-package.md
git commit -m "docs: design the earnest core, ai-dlc and OpenSpec packages"
```

- [ ] **Step 4: USER REVIEW GATE.** Stop. Present `01`'s new section, `02`'s L8 and the one rule the decisions did
      not list, `openspec/missing-target` (Self-review), to the user; the capability rule, the dirty-tree cost and
      dispatch discovery are already decided (decisions 20 to 22). Record each answer in this plan as `DECIDED (user, <date>)` and update the task it names.
      No later task starts until the user approves the design.

Oracle: the user's approval. Exit command: `LINT_FILE=<each changed doc> make lint-file` exits 0.

### Task 2: Extract the core; create the `ai-dlc` package

Model: `sonnet`. Keep `make test` green; this task moves code and adds no behavior.

**Files:**

- Create: `packages/ai-dlc/{pyproject.toml,Makefile,uv.lock}`, `packages/ai-dlc/src/ai_dlc/__init__.py`,
  `packages/ai-dlc/src/ai_dlc/bookkeeping.py`, `packages/earnest/src/earnest/py.typed`.
- Move (`git mv`): `packages/earnest/src/earnest/plan.py` and `cli.py` to `packages/ai-dlc/src/ai_dlc/`;
  `packages/earnest/tests/{steps,features,integration,fixtures,sarif.py}` and `tests/unit/test_plan.py`,
  `tests/unit/test_cli.py`, `tests/unit/test_conftest.py` to `packages/ai-dlc/tests/`. `tests/sarif.py` is split, not
  only moved: the whole file goes to `ai-dlc`, and a new `packages/earnest/tests/sarif.py` keeps the three helpers the
  core's remaining tests and `files_repo` (it calls `write`) import, `sarif_run`, `git_output` and `write` (copied, as
  `_isolated_git` is in Step 3). `units_repo` (it uses `RECORD`) is used only by tests that move, so it goes to `ai-dlc`.
- Modify: `packages/earnest/src/earnest/adapters/__init__.py` (bookkeeping out, `skip` in),
  `packages/earnest/pyproject.toml` (no `[project.scripts]`), `packages/earnest/tests/conftest.py` (its
  `from tests.sarif import (...)` list shrinks to what its remaining fixtures use; the `earnest`-command, audit and
  record helpers go with the steps),
  `packages/earnest/tests/unit/test_adapters.py`, `test_impact.py`, `test_reporter.py` (cases that use `plan` or
  `cli` move to `packages/ai-dlc/tests/unit/`), `test_git.py` and `test_judge.py` (their
  `from tests.sarif import git_output` keeps resolving against the core's trimmed `tests/sarif.py`; check, change
  nothing unless it fails), `Makefile`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml`,
  `.markdownlint-cli2.jsonc`, `.claude/skills/verify-earnest/` (paths), `CLAUDE.md` (Build and Architecture
  paths).

**Interfaces:**

- Produces: `earnest.adapters.scan(root: Path, paths: Iterable[str], skip: Callable[[str], bool] | None = None) ->
list[Source]` (a path for which `skip` returns true is not read; `None` skips nothing);
  `ai_dlc.bookkeeping.STATE`, `record_directories(paths: Iterable[str]) -> frozenset[str]`, `skipped(path: str,
directories: Collection[str]) -> bool`, unchanged from today; `ai_dlc.plan`, `ai_dlc.cli` with today's
  contents, imports rewritten from `earnest.plan`/`earnest.cli` to `ai_dlc.plan`/`ai_dlc.cli`.
- `ai_dlc.cli._read` calls `adapters.scan(root, files, skip=partial(bookkeeping.skipped,
directories=bookkeeping.record_directories(files)))`; `ai_dlc.plan` imports `STATE` and `record_directories`
  from `ai_dlc.bookkeeping` wherever it reads them from `earnest.adapters` today.

`packages/ai-dlc/pyproject.toml` keeps `packages/earnest/pyproject.toml`'s ruff, mypy, vulture, pytest and
coverage sections verbatim (so its `filterwarnings` keeps the pytest-bdd `PytestRemovedIn10Warning` ignore line,
Global Constraints), and its `dev` group with the `pytest>=9,<10` pin and its comment, with these differences:

```toml
[project]
name = "ai-dlc"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["earnest"]

[project.scripts]
earnest = "ai_dlc.cli:main"  # until Task 3 moves the script to the core's earnest.command

[tool.uv.sources]
earnest = { path = "../earnest", editable = true }

[tool.hatch.build.targets.wheel]
packages = ["src/ai_dlc"]

[tool.ruff.lint.isort]
known-first-party = ["ai_dlc", "earnest"]
force-single-line = false
lines-after-imports = 2

[tool.coverage.run]
branch = true
source = ["ai_dlc"]
```

`packages/ai-dlc/Makefile` is a copy of `packages/earnest/Makefile`. The root `Makefile` gets
`SUBPROJECTS := packages/earnest packages/ai-dlc`, and `package:` loops over `SUBPROJECTS` like `build`.
`.markdownlint-cli2.jsonc`'s ignore entry `packages/earnest/tests/fixtures/**` becomes `packages/*/tests/fixtures/**`.
CI's three Python jobs run their `make -C packages/<name> ...` step for each of `earnest` and `ai-dlc` (a
`strategy.matrix.package` list). `.pre-commit-config.yaml`'s Python hooks run once per package.

- [ ] **Step 1: Record the baseline.** Run `rtk proxy make test; echo $?` at the repository root and
      `cd packages/earnest && uv run pytest --collect-only -q | tail -1`. Expected: exit `0`; note the collected count
      `N`.
- [ ] **Step 2: Write the failing seam test** in `packages/earnest/tests/unit/test_adapters.py`:

```python
def test_scan_skips_what_skip_names(tmp_path):
    (tmp_path / "a.md").write_text("# a\n")
    (tmp_path / "b.md").write_text("# b\n")
    found = adapters.scan(tmp_path, ["a.md", "b.md"], skip=lambda path: path == "b.md")
    assert [each.path for each in found] == ["a.md"]


def test_scan_without_skip_reads_aidlc_state(tmp_path):
    (tmp_path / "aidlc-state.md").write_text("# state\n")
    assert [each.path for each in adapters.scan(tmp_path, ["aidlc-state.md"])] == ["aidlc-state.md"]
```

Run: `cd packages/earnest && uv run pytest tests/unit/test_adapters.py -k "skip or aidlc_state" -v`.
Expected: FAIL (`unexpected keyword argument 'skip'`; the state file is skipped today).

- [ ] **Step 3: Add `skip` to `adapters.scan`, move the bookkeeping functions to `ai_dlc/bookkeeping.py`** (their
      tests in `test_adapters.py` move to `packages/ai-dlc/tests/unit/test_bookkeeping.py`), then `git mv` `plan.py`,
      `cli.py` and the tests listed under Files, rewriting imports and `monkeypatch` target strings
      (`"earnest.cli.` to `"ai_dlc.cli.`, `"earnest.plan.` to `"ai_dlc.plan.`). Each `tests/conftest.py` fixture goes to
      the package whose tests use it; `_isolated_git`, the pinned identity and `sarif.py`'s `sarif_run`, `git_output` and `write`
      are copied into both, since each package runs its own pytest. Both callers of `adapters.scan` in the moved `cli.py` (`_read`, line 160, and `_calibrate`,
      line 306) pass the bookkeeping `skip`, so no AI-DLC result changes.
- [ ] **Step 4: Verify no core module imports a method package**

Run: `grep -rnE "ai_dlc|earnest_openspec|from earnest import .*(plan|cli)" packages/earnest/src; echo $?`
Expected: no output, `1`.

- [ ] **Step 5: Run the gate.** `rtk proxy make install lint test build; echo $?` at the root, then the collected
      counts of both packages (`uv run pytest --collect-only -q | tail -1` in each). Expected: exit `0`; the two counts
      sum to `N + 2` (the two new seam tests).
- [ ] **Step 6: Commit**

```bash
git add -A packages/earnest packages/ai-dlc Makefile .github/workflows/ci.yml .pre-commit-config.yaml .markdownlint-cli2.jsonc .claude/skills/verify-earnest CLAUDE.md
git commit -m "refactor: move the AI-DLC plan, bookkeeping and command surface into the ai-dlc package"
```

Oracle: the baseline count `N` and exit 0 of Step 1, reproduced in Step 5. Exit command: `rtk proxy make test; echo $?`
prints `0`.

### Task 3: One `earnest` command: detect the method and dispatch

Model: `sonnet`; its review on `opus` (the core's only reach into the method packages).

**Files:**

- Create: `packages/earnest/src/earnest/command.py`, `packages/earnest/tests/unit/test_command.py`.
- Modify: `packages/earnest/pyproject.toml` (`[project.scripts] earnest = "earnest.command:main"`),
  `packages/ai-dlc/pyproject.toml` (its `[project.scripts]` removed), `.claude/skills/verify-earnest/` (it runs
  `uv run earnest ...` from `packages/ai-dlc`, whose environment holds both the core's script and `ai_dlc`).

**Interfaces:**

- Produces: `earnest.command.METHODS: Mapping[str, str]` (`{"openspec": "earnest_openspec.cli", "ai-dlc":
"ai_dlc.cli"}`; a fixed import, no entry-point group, decision 22), `DISTRIBUTIONS` (`{"openspec": "earnest-openspec", "ai-dlc": "ai-dlc"}`), `detect(root: Path |
None) -> str` (raises `MethodError` for both), `main(argv: Sequence[str] | None = None) -> int`, exactly as Task 1
  item 1 "The one command" defines them. A `ModuleNotFoundError` counts as a missing package only when its `name` is
  the method module's top-level package; any other one propagates (a bug inside the package is not "install it").
- Consumes: `git.repo_root` (`GitError` outside a repository gives `root = None`, which detects `ai-dlc`),
  `git.work_tree_files`.

- [ ] **Step 1: Write the failing tests** `packages/earnest/tests/unit/test_command.py`. A `committed(tmp_path,
*paths)` helper writes and commits empty files; a `methods` fixture monkeypatches `command.importlib.import_module`
      to return a namespace whose `main` records `(name, argv)` and returns `7`:

```python
def test_openspec_directory_selects_openspec(tmp_path, monkeypatch, methods):
    monkeypatch.chdir(committed(tmp_path, "openspec/config.yaml"))
    assert command.main(["check", "lockout-window"]) == 7
    assert methods == [("earnest_openspec.cli", ["check", "lockout-window"])]


def test_state_file_selects_ai_dlc(tmp_path, monkeypatch, methods):
    monkeypatch.chdir(committed(tmp_path, "docs/aidlc-docs/aidlc-state.md"))
    assert command.main(["check"]) == 7
    assert methods == [("ai_dlc.cli", ["check"])]


def test_both_exit_2(tmp_path, monkeypatch, methods, capsys):
    monkeypatch.chdir(committed(tmp_path, "openspec/config.yaml", "aidlc-state.md"))
    assert command.main(["check"]) == 2
    assert "both" in capsys.readouterr().err
    assert methods == []


def test_neither_selects_ai_dlc(tmp_path, monkeypatch, methods):
    monkeypatch.chdir(committed(tmp_path, "README.md"))
    command.main(["check"])
    assert methods == [("ai_dlc.cli", ["check"])]


def test_outside_a_repository_selects_ai_dlc(tmp_path, monkeypatch, methods):
    monkeypatch.chdir(tmp_path)
    command.main(["check"])
    assert methods == [("ai_dlc.cli", ["check"])]


def test_missing_package_exits_2(tmp_path, monkeypatch, capsys):
    def missing(name):
        raise ModuleNotFoundError(name="earnest_openspec")

    monkeypatch.setattr(command.importlib, "import_module", missing)
    monkeypatch.chdir(committed(tmp_path, "openspec/config.yaml"))
    assert command.main(["check", "x"]) == 2
    assert "install the `earnest-openspec` package" in capsys.readouterr().err


def test_other_import_error_propagates(tmp_path, monkeypatch):
    def broken(name):
        raise ModuleNotFoundError(name="yaml")

    monkeypatch.setattr(command.importlib, "import_module", broken)
    monkeypatch.chdir(committed(tmp_path, "openspec/config.yaml"))
    with pytest.raises(ModuleNotFoundError):
        command.main(["check", "x"])
```

- [ ] **Step 2: Run to see them fail**: `cd packages/earnest && uv run pytest tests/unit/test_command.py -v`.
      Expected: FAIL (`cannot import name 'command'`).
- [ ] **Step 3: Implement `command.py`, move the script entry** from `ai-dlc` to the core, and update the skill's
      paths.
- [ ] **Step 4: Verify the core has no static import of a method package**

Run: `grep -rnE "^\s*(from|import) (ai_dlc|earnest_openspec)" packages/earnest/src; echo $?`
Expected: no output, `1`.

- [ ] **Step 5: Run the gate and the real command.** `rtk proxy make install lint test build; echo $?` at the
      root, then the `verify-earnest` skill's `check` feature from `packages/ai-dlc`. Expected: `0`; the skill's exit
      code, SARIF and summary equal those it recorded before Task 2.
- [ ] **Step 6: Commit** with `feat: one earnest command that detects the method and dispatches to its package`.

Oracle: the seven unit cases, and `earnest check` on the `seeded-change` fixture giving today's SARIF byte for
byte. Exit command: `rtk proxy make test; echo $?` prints `0`.

### Task 4: Scaffold `earnest-openspec`, use the CLI M8 pinned, commit the fixture

Model: `sonnet`.

**Files:**

- Create: `packages/earnest-openspec/{pyproject.toml,Makefile,uv.lock}`,
  `packages/earnest-openspec/src/earnest_openspec/__init__.py`, `packages/earnest-openspec/tests/conftest.py`,
  `packages/earnest-openspec/tests/integration/test_fixture_cli.py`, every file of the Fixture section under
  `packages/earnest-openspec/tests/fixtures/openspec-repo/`.
- Preconditions, all met by M8 Task 1 ("Shared with M9": M8 Task 1 lands before this task and creates them; M9
  edits none of them, and this task creates none; decision 24): `packages/earnest/package.json` with `"@fission-ai/openspec": "2.1.1"` in
  `devDependencies`, its `pnpm-lock.yaml`, `.nvmrc` (24) and `.npmrc`, with `engines` in the manifest as the Node pin (M8 rules out mise for Node); the
  Node setup steps of the CI `test-python` job; the `node-install` and `node-check` targets of `packages/earnest/Makefile` (`node-check`
  covers `openspec` with no line of its own); `packages/earnest/tests/node.py`. If `packages/earnest/package.json` is
  missing, stop and wait for M8 Task 1: `pnpm add` in a directory without a manifest writes into the nearest ancestor
  one, the root `earnest-repo-tools`, outside `scope.paths`.
- Modify: `Makefile` (`SUBPROJECTS` gains `packages/earnest-openspec`), `.github/workflows/ci.yml` (the matrix gains
  `earnest-openspec`; its test job reuses M8's Node setup steps and `node-install`, adding no install line of its own),
  `.pre-commit-config.yaml`.
- Modify `packages/earnest/tests/unit/test_tools.py`, as M8 Task 1 Step 5 directs ("Add this plan's files to its
  list; do not write a second guard"): the one never-skips guard also scans this package's `tests/conftest.py`, step
  modules, `.feature` files and integration modules.

**Interfaces:**

- Produces, in `tests/conftest.py`: the `openspec_repo` fixture, `Callable[[str | None], Path]` (Fixture section;
  a case name or `None` for `c0-clean`); the `openspec_bin` fixture, `Path` to `<repo root>/packages/earnest/node_modules/.bin/openspec`,
  which calls M8's `node.require_tools("openspec", package=<repo root>/packages/earnest)` first (it fails the test,
  never skips, with `run make node-install`) and defines no missing-binary check of its own. `node.py` begins with
  `from tests.tools import require`, and in this package's pytest process `tests` is this package's own directory, not
  the core's, so the conftest first loads `packages/earnest/tests/tools.py` by path with
  `importlib.util.spec_from_file_location` and registers it as `sys.modules["tests.tools"]`, then loads `node.py` the
  same way (the core's `tests` directory is not an installed package). Without the first load, `node.py` raises
  `ModuleNotFoundError: No module named 'tests.tools'` and every `openspec_bin` test errors; the autouse `_isolated_git` copied from the core's conftest; `collect_ignore = ["fixtures"]`.
- The package's `pyproject.toml` is the core's with: `name = "earnest-openspec"`, `dependencies = ["earnest"]`
  (pytest, pytest-cov and pytest-bdd arrive through the core's runtime dependencies once Task 7 moves them there;
  until then this package lists `"pytest>=9,<10", "pytest-cov", "pytest-bdd>=8.1.0,<9"` itself, and Task 7 drops
  them), the core's `[tool.pytest.ini_options]` `filterwarnings` list verbatim, its pytest-bdd ignore line included
  (Global Constraints), no `[project.scripts]` (the core's
  `earnest` dispatches here, Task 3), `[tool.uv.sources] earnest = { path =
"../earnest", editable = true }`, wheel `packages = ["src/earnest_openspec"]`, isort `known-first-party =
["earnest_openspec", "earnest"]`, coverage `source = ["earnest_openspec"]`, `mutmut` and `anthropic` not listed.
  Its `Makefile` is the core's with `install: uv sync` unchanged and `test` gaining `$(MAKE) -C ../earnest node-install node-check` as a prerequisite: M8's stamp target is the one Node install path.

- [ ] **Step 1: Write the fixture oracle test** `tests/integration/test_fixture_cli.py`:

```python
import os
import subprocess
import sys

import pytest

CASES = {
    None: 0,
    "c1-no-keyword": 1,
    "c2-no-scenario": 1,
    "c3-modified-missing": 0,  # measured: only an INFO, rc 0 under --strict
    "c4-removed-bound": 0,
    "c5-open-task": 0,
    "c6-archived": 0,
    "c7-stacked": 0,
    "c8-untested-scenario": 0,
    "c9-uncovered-line": 0,
    "c10-renamed-old-header": 0,
    "c10b-renamed-new-header": 0,
    "c11-unit-only": 0,
    "c12-no-capability-folder": 0,  # a .feature outside a capability folder; only the binding cares
    "c13-unimported-module": 0,
}


@pytest.mark.parametrize(("case", "code"), CASES.items())
def test_validate_strict_exit(openspec_repo, openspec_bin, case, code):
    repo = openspec_repo(case)
    env = os.environ | {"OPENSPEC_TELEMETRY": "0", "NO_COLOR": "1"}
    run = subprocess.run(
        [str(openspec_bin), "validate", "--all", "--strict", "--json"], cwd=repo, env=env, capture_output=True, check=False
    )
    assert run.returncode == code, run.stdout


def test_fixture_commit_is_stable(openspec_repo):
    first = subprocess.run(["git", "rev-parse", "HEAD"], cwd=openspec_repo(None), capture_output=True, text=True, check=True)
    second = subprocess.run(["git", "rev-parse", "HEAD"], cwd=openspec_repo(None), capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout


def test_fixture_suite_passes(openspec_repo):
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=openspec_repo(None), check=False)
    assert run.returncode == 0
```

- [ ] **Step 2: Run it to see it fail.** `cd packages/earnest-openspec && uv run pytest tests/integration -v`.
      Expected: FAIL (`fixture 'openspec_repo' not found`).
- [ ] **Step 3: Write the fixture files, the conftest builder and the package scaffold.** If OpenSpec rejects the
      fixture's `proposal.md` or `.openspec.yaml` for `c0-clean`, fix those
      files, never a case's defect; record the fix in this plan's Fixture section.
- [ ] **Step 4: Run it to see it pass.** Same command. Expected: PASS, 17 tests (15 cases, the commit and the
      fixture's own BDD suite, whose three scenarios pass).
- [ ] **Step 5: Run the gate.** `rtk proxy make install lint test; echo $?` at the root. Expected: `0`.
- [ ] **Step 6: Commit** (`git add` the paths under Files) with `feat: scaffold earnest-openspec with its fixture and
M8's pinned openspec CLI`.

Oracle: `c0-clean` validates (rc 0); `c1` and `c2` fail validation (rc 1), as measured for d1 and d2; `c3` stays rc 0,
as measured for d3. Exit command: `uv run pytest tests/integration/test_fixture_cli.py` in `packages/earnest-openspec`.

### Task 5: Parse specs and deltas: requirements and their scenarios; skip the archive

Model: `sonnet`.

**Files:**

- Create: `packages/earnest-openspec/src/earnest_openspec/specs.py`, `tests/unit/test_specs.py`,
  `tests/integration/test_specs_oracle.py`.

**Interfaces:**

- Consumes: `earnest.adapters.markdown.scan(text) -> tuple[tuple[Line, ...], frozenset[int]]` (lines, and the line
  numbers inside code fences), `earnest.git.work_tree_files(root) -> list[str]`.
- Produces:

```python
Operation = Literal["ADDED", "MODIFIED", "REMOVED", "RENAMED"]


class SpecError(Exception): ...


@dataclass(frozen=True, order=True)
class Scenario:
    name: str  # the header text after "#### Scenario:", stripped
    line: int


@dataclass(frozen=True, order=True)
class Requirement:
    capability: str  # the directory name above spec.md
    name: str  # the header text after "### Requirement:", stripped; the binding key, never slugged
    path: str  # repository-relative file
    line: int  # the header line; for RENAMED, the FROM line
    scenarios: tuple[Scenario, ...] = ()  # file order; () for REMOVED and RENAMED, whose bodies carry none


@dataclass(frozen=True, order=True)
class Delta:
    operation: Operation
    requirement: Requirement
    renamed_to: str | None = None  # RENAMED only: the TO header


@dataclass(frozen=True)
class Change:
    name: str  # the directory name under openspec/changes/
    directory: str  # "openspec/changes/<name>"
    deltas: tuple[Delta, ...]  # sorted


@dataclass(frozen=True)
class Store:
    main: Mapping[tuple[str, str], Requirement]  # by (capability, name), from openspec/specs/<capability>/spec.md
    changes: Mapping[str, Change]  # active changes by name, in name order


def parse_spec(path: str, text: str) -> tuple[Requirement, ...]: ...
def parse_delta(path: str, text: str) -> tuple[Delta, ...]: ...  # sorted
def load(root: Path, files: Sequence[str]) -> Store: ...
```

Pinned values: the capability is the directory name above `spec.md`. `load` reads `openspec/specs/*/spec.md` and
`openspec/changes/<name>/specs/*/spec.md` from `files`, and nothing under `openspec/changes/archive/`. Lines inside
code fences are never headers. Header patterns, each a `fullmatch` on a line's text:

```python
_SECTION = re.compile(r"##[ \t]+(ADDED|MODIFIED|REMOVED|RENAMED)[ \t]+Requirements[ \t]*", re.IGNORECASE)
_H2 = re.compile(r"##[ \t].*")  # any other level-2 header ends a delta section
_REQUIREMENT = re.compile(r"###[ \t]+Requirement:[ \t]*(\S.*?)[ \t]*")
_SCENARIO = re.compile(r"####[ \t]+Scenario:[ \t]*(\S.*?)[ \t]*")
_FROM = re.compile(r"[ \t]*-[ \t]*FROM:[ \t]*`###[ \t]+Requirement:[ \t]*(\S.*?)[ \t]*`[ \t]*")
_TO = re.compile(r"[ \t]*-[ \t]*TO:[ \t]*`###[ \t]+Requirement:[ \t]*(\S.*?)[ \t]*`[ \t]*")
```

In a main spec every `_REQUIREMENT` header counts. In a delta, a header counts in the section it sits under; a
`_FROM` line pairs with the next `_TO` line. A `_SCENARIO` header belongs to the nearest `_REQUIREMENT` above it in
the same section. Two requirement headers of one file and section with one name raise `SpecError` naming the file,
both lines and the name. Two scenarios of one requirement with one title are both kept: the binding reports them
(Task 10).

- [ ] **Step 1: Write the failing unit tests** (`tests/unit/test_specs.py`; `FIXTURE` is the fixture directory, and
      `D`, `MAIN` the delta and main spec paths):

````python
def test_main_requirements():
    text = (FIXTURE / "main" / MAIN).read_text()
    assert parse_spec(MAIN, text) == (
        Requirement("lockout", "Lock after failures", MAIN, 9, (Scenario("Third failure", 13),)),
        Requirement("lockout", "Lockout message", MAIN, 18, (Scenario("Notice sent", 22),)),
    )


def test_delta_added_and_modified():
    text = (FIXTURE / "change" / D).read_text()
    assert parse_delta(D, text) == (
        Delta("ADDED", Requirement("lockout", "Lockout reset", D, 14, (Scenario("Window ends", 18),))),
        Delta("MODIFIED", Requirement("lockout", "Lock after failures", D, 3, (Scenario("Third failure", 7),))),
    )


def test_delta_removed():
    deltas = parse_delta(D, (FIXTURE / "cases" / "c4-removed-bound" / D).read_text())
    assert Delta("REMOVED", Requirement("lockout", "Lockout message", D, 25)) in deltas


def test_delta_renamed():
    deltas = parse_delta(D, (FIXTURE / "cases" / "c10-renamed-old-header" / D).read_text())
    renamed = Requirement("lockout", "Lockout message", D, 25)
    assert Delta("RENAMED", renamed, renamed_to="Lockout notice") in deltas


def test_fenced_header_is_not_a_requirement():
    text = "## Requirements\n\n```markdown\n### Requirement: Not real\n#### Scenario: Not real\n```\n"
    assert parse_spec("openspec/specs/x/spec.md", text) == ()


def test_duplicate_header_refuses():
    text = "## ADDED Requirements\n\n### Requirement: Lock\n\n### Requirement: Lock\n"
    with pytest.raises(SpecError, match=r"lines 3 and 5.*Lock"):
        parse_delta("openspec/changes/c/specs/x/spec.md", text)


def test_duplicate_scenario_titles_are_kept():
    text = "## Requirements\n\n### Requirement: Lock\n\n#### Scenario: Same\n\n#### Scenario: Same\n"
    (requirement,) = parse_spec("openspec/specs/x/spec.md", text)
    assert requirement.scenarios == (Scenario("Same", 5), Scenario("Same", 7))


def test_archive_is_not_read(openspec_repo):
    repo = openspec_repo("c6-archived")
    store = load(repo, git.work_tree_files(repo))
    assert list(store.changes) == ["lockout-window"]
    assert sorted(store.main) == [("lockout", "Lock after failures"), ("lockout", "Lockout message")]


def test_stacked_changes_share_the_requirement(openspec_repo):
    repo = openspec_repo("c7-stacked")
    store = load(repo, git.work_tree_files(repo))
    modified = {
        name: [(d.requirement.capability, d.requirement.name) for d in change.deltas if d.operation == "MODIFIED"]
        for name, change in store.changes.items()
    }
    assert modified == {
        "lockout-email": [("lockout", "Lock after failures")],
        "lockout-window": [("lockout", "Lock after failures")],
    }


def test_second_capability_is_read(tmp_path):
    spec = "openspec/specs/session/spec.md"
    (tmp_path / spec).parent.mkdir(parents=True)
    (tmp_path / spec).write_text("## Requirements\n\n### Requirement: Lockout reset\n\n#### Scenario: Window ends\n")
    assert ("session", "Lockout reset") in load(tmp_path, [spec]).main
````

- [ ] **Step 2: Write the CLI oracle test** `tests/integration/test_specs_oracle.py`, parametrized over every case
      that `test_fixture_cli.py` validates with rc 0: for each main spec, the `(name, len(scenarios))` pairs of
      `openspec show <capability> --type spec --json` `requirements[]`, in order, equal `[(r.name, len(r.scenarios))
for r in parse_spec(...)]`; for each active change, the sorted `(operation, name)` pairs of `openspec show
<change> --type change --json` `deltas[]` (RENAMED as `rename.from`) equal the sorted pairs from
      `store.changes[change].deltas`; the names of `openspec list --sort name --json` `changes[]` equal
      `list(store.changes)`.
- [ ] **Step 3: Run both to see them fail.** `uv run pytest tests/unit/test_specs.py
tests/integration/test_specs_oracle.py -v`. Expected: FAIL (`No module named 'earnest_openspec.specs'`).
- [ ] **Step 4: Implement `specs.py`.**
- [ ] **Step 5: Run both to see them pass.** Same command. Expected: PASS.
- [ ] **Step 6: Commit** with `feat: parse OpenSpec specs and deltas into requirements and scenarios`.

Oracle: `c6-archived` (the archive is not read), `c7-stacked` (one requirement across two changes), `c4`, `c10`,
and the CLI's `show --json` (names and scenario counts) and `list --sort name --json`. Exit command: `uv run
pytest tests/unit/test_specs.py tests/integration/test_specs_oracle.py`.

### Task 6: Read `tasks.md` boxes

Model: `sonnet`.

**Files:**

- Create: `packages/earnest-openspec/src/earnest_openspec/tasks.py`, `tests/unit/test_tasks.py`,
  `tests/integration/test_tasks_oracle.py`.

**Interfaces:**

- Consumes: `earnest.adapters.markdown.scan`; `specs.Change` (Task 5).
- Produces:

```python
@dataclass(frozen=True, order=True)
class Box:
    path: str  # "<change.directory>/tasks.md"
    line: int
    done: bool
    text: str  # the line after the box, stripped


def read(root: Path, change: Change) -> tuple[Box, ...]: ...  # a missing tasks.md gives ()
```

The box pattern ports the upstream task line (Measured facts, Tasks), as a `match` on each unfenced line; a box is
done when its mark is `x` or `X`:

```python
_BOX = re.compile(r"[ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+\[([^\]])\](?![(\[])[ \t]*(.*)")
```

- [ ] **Step 1: Write the failing unit tests** (`read` over a `Change("x", "c", ())` whose `c/tasks.md` is written in
      `tmp_path`):

````python
@pytest.mark.parametrize(
    ("line", "done"),
    [("- [x] a", True), ("- [X] a", True), ("- [ ] a", False), ("- [~] a", False), ("* [x] a", True), ("1. [ ] a", False)],
)
def test_box_marks(tmp_path, line, done):
    assert [box.done for box in boxes(tmp_path, line + "\n")] == [done]


@pytest.mark.parametrize("line", ["- [x](https://example.com) a", "- [x][ref] a", "text [x] a", "- [xx] a"])
def test_not_a_box(tmp_path, line):
    assert boxes(tmp_path, line + "\n") == ()


def test_fenced_box_is_not_read(tmp_path):
    assert boxes(tmp_path, "```\n- [ ] a\n```\n") == ()


def test_missing_tasks_file(tmp_path):
    assert read(tmp_path, Change("x", "c", ())) == ()
````

- [ ] **Step 2: Write the CLI oracle test** `tests/integration/test_tasks_oracle.py`: for `c0-clean` and
      `c5-open-task`, `[(t["line"], t["done"]) for t in tasks]` of `openspec instructions apply --change
lockout-window --json` equals `[(b.line, b.done) for b in read(...)]`, which is `[(5, True), (6, True)]` and
      `[(5, True), (6, False)]`.
- [ ] **Step 3: Run both to see them fail**, then **Step 4: implement `tasks.py`**, then **Step 5: run both to see
      them pass**: `uv run pytest tests/unit/test_tasks.py tests/integration/test_tasks_oracle.py -v`.
- [ ] **Step 6: Commit** with `feat: read OpenSpec task boxes`.

Oracle: `c5-open-task` and the CLI's `instructions apply --json` `tasks[]`. Exit command: `uv run pytest
tests/unit/test_tasks.py tests/integration/test_tasks_oracle.py`.

### Task 7: Scan `.feature` files with pytest-bdd's parser

Model: `sonnet`.

No Gherkin parser is written: pytest-bdd 8.1's own `FeatureParser` (over `gherkin-official` 29) is the one pytest-bdd
binds steps with, so the scan and the test run read a `.feature` identically. `earnest.adapters.gherkin` reads only
`@` tag lines and is not reused here. The module is the core's (decision 15), since `ai-dlc` binds through it in
Task 14.

**Files:**

- Create: `packages/earnest/src/earnest/features.py`, `packages/earnest/tests/unit/test_features.py` (the
  `tmp_path` cases), `packages/earnest-openspec/tests/integration/test_features.py` (`test_fixture_features`, which
  needs the `openspec_repo` fixture).
- Modify: `packages/earnest/pyproject.toml` and `uv.lock` (`pytest>=9,<10` with its comment, `pytest-cov` and
  `pytest-bdd>=8.1.0,<9` move from the `dev` group to `dependencies`; `filterwarnings` unchanged),
  `packages/earnest-openspec/pyproject.toml` and `uv.lock` (the three lines Task 4 listed go).

**Interfaces:**

- Consumes: `pytest_bdd.parser.FeatureParser(basedir, filename).parse() -> Feature` (`name`, `line_number`,
  `scenarios: OrderedDict[str, ScenarioTemplate]`, each template with `name` and `line_number`; Measured facts).
- Produces, in `earnest.features`:

```python
class FeatureError(Exception): ...  # a .feature pytest-bdd cannot parse; each method's cli exits 2


@dataclass(frozen=True, order=True)
class FeatureScenario:
    path: str  # repository-relative .feature file
    line: int  # its `Scenario:` or `Scenario Outline:` line: the binding key, with path
    name: str  # the `Scenario:` title, stripped
    feature: str  # the `Feature:` title, stripped ("" when absent)
    feature_line: int


def scan(root: Path, files: Sequence[str]) -> tuple[FeatureScenario, ...]: ...  # every `*.feature` of files, sorted
def suggest(title: str, known: Iterable[str]) -> str | None: ...  # difflib.get_close_matches(title, sorted(known), n=1, cutoff=0.8)
```

`tests_of(coverage, scenario)` joins this module in Task 8, once `Coverage` exists: the sorted keys of
`coverage.bdd` whose value is `(scenario.path, scenario.line)`. Both methods' unbound-title messages use `suggest`.

A Scenario Outline is one `FeatureScenario` whatever its Examples; scenarios under a `Rule:` count as the feature's;
a feature with no scenario gives nothing, so it binds and is reported as nothing. Tags (`@...`) on a feature or
scenario are ignored (decision 8).

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_features.py`; files are written into `tmp_path`):

```python
FL, FM, FR = (f"tests/features/lockout/{name}.feature" for name in ("lock_after_failures", "lockout_message", "lockout_reset"))


def test_fixture_features(openspec_repo):
    repo = openspec_repo(None)
    assert scan(repo, git.work_tree_files(repo)) == (
        FeatureScenario(FL, 3, "Third failure", "Lock after failures", 1),
        FeatureScenario(FM, 3, "Notice sent", "Lockout message", 1),
        FeatureScenario(FR, 3, "Window ends", "Lockout reset", 1),
    )


def test_outline_is_one_scenario(tmp_path):
    (tmp_path / "a.feature").write_text(
        "Feature: R\n\n  Scenario Outline: S\n    Given <x>\n\n    Examples:\n      | x |\n      | 1 |\n      | 2 |\n"
    )
    assert scan(tmp_path, ["a.feature"]) == (FeatureScenario("a.feature", 3, "S", "R", 1),)


def test_rule_scenarios_count(tmp_path):
    (tmp_path / "a.feature").write_text("Feature: R\n\n  Rule: r\n\n    Scenario: S\n      Given x\n")
    assert [s.name for s in scan(tmp_path, ["a.feature"])] == ["S"]


def test_tags_are_ignored(tmp_path):
    (tmp_path / "a.feature").write_text("@x\nFeature: R\n\n  @y\n  Scenario: S\n    Given x\n")
    assert scan(tmp_path, ["a.feature"]) == (FeatureScenario("a.feature", 5, "S", "R", 2),)


def test_unparsable_feature_raises(tmp_path):
    (tmp_path / "a.feature").write_text("Scenario: no feature\n  Given x\n")
    with pytest.raises(FeatureError, match="a.feature"):
        scan(tmp_path, ["a.feature"])


def test_only_feature_files_are_read(tmp_path):
    (tmp_path / "a.py").write_text("Feature: R\n")
    assert scan(tmp_path, ["a.py"]) == ()


def test_suggest():
    assert suggest("Lockout rest", ["Lockout reset", "Lock after failures"]) == "Lockout reset"
    assert suggest("Unrelated", ["Lockout reset"]) is None
```

`test_fixture_features` goes to `packages/earnest-openspec/tests/integration/test_features.py`; every other case,
`test_suggest` included, to `packages/earnest/tests/unit/test_features.py`.

- [ ] **Step 2: Run to see them fail**, **Step 3: implement `features.py` and move the three dependencies**,
      **Step 4: run to see them pass**: `uv run pytest tests/unit/test_features.py -v` in `packages/earnest` and `uv
run pytest tests/integration/test_features.py -v` in `packages/earnest-openspec`, then `rtk proxy make test; echo
$?` at the root prints `0` (the moved dependencies change no other package's run). If `FeatureParser` accepts the
      `test_unparsable_feature_raises` input, replace it with an input it rejects and record which in this plan.
- [ ] **Step 5: Commit** with `feat: scan pytest-bdd feature files in the core for BDD binding`.

Oracle: the head fixture's three feature scenarios, keyed by `(path, line)` exactly as Task 8's BDD item map keys
them. Exit command: `rtk proxy make test; echo $?` prints `0`.

### Task 8: Per-test coverage, the BDD item map, and the changed lines no bound scenario runs

Model: `sonnet`.

**Files:**

- Create, in the core (decision 15): `packages/earnest/src/earnest/coverage.py`,
  `packages/earnest/src/earnest/bdd_items.py`; and `packages/earnest-openspec/tests/integration/test_coverage.py`
  (it drives the core modules over the OpenSpec fixture).
- Modify: `packages/earnest/src/earnest/impact.py` (`_report` becomes `report_file`; new `junit_file` and `covered`;
  `take_map` gains `junit` and `options`), `packages/earnest/src/earnest/git.py` (`merge_base`),
  `packages/earnest/src/earnest/features.py` (`tests_of`), `packages/earnest/tests/unit/test_impact.py`,
  `packages/earnest/tests/unit/test_git.py`, `packages/earnest/tests/unit/test_features.py`.

**Interfaces:**

- Produces in the core:
  - `impact.report_file(root: Path, commit: str) -> Path`, today's `_report`, renamed with its callers.
  - `impact.junit_file(root: Path, commit: str) -> Path`: `root / COVERAGE / f"{commit}.xml"`.
  - `impact.take_map(root: Path, commit: str, python: str = sys.executable, *, junit: bool = False, options:
Sequence[str] = ()) -> str | None`: with `junit`, the map run adds `--junitxml=<tmp>` and `-o
junit_family=xunit1` (the format `failures` reads), and the report moves into place with the map and the JSON
    report, or not at all; `options` are appended to the pytest arguments verbatim (the core gives them no meaning).
    With neither, unchanged.
  - `impact.covered(contexts: CoverageMap, tests: Collection[str]) -> dict[str, frozenset[int]]`: per file, the
    lines whose contexts meet `tests`. Task 12 reuses it for `ai-dlc`.
  - `git.merge_base(root: Path, ref: str) -> str`: the full sha of `git merge-base <ref> HEAD`; `GitError` naming
    `ref` when Git cannot resolve it.
- Produces `earnest.bdd_items`, a pytest plugin, loaded only by `-p earnest.bdd_items`: it adds
  the option `--earnest-bdd-items=PATH` and, in `pytest_collection_finish`, writes to `PATH`
  `json.dumps({item.nodeid: [feature path, line]}, sort_keys=True)` for each collected item whose
  `getattr(item, "obj", None)` carries `__scenario__`, where the feature path is
  `__scenario__.feature.filename` relative to the working directory (`take_map` runs at the repository root), as a
  POSIX path, and the line is `__scenario__.line_number`. Every item of one Scenario Outline gets the same pair.
- **How a context id maps back to a `.feature` scenario.** pytest-cov's context is `<node id>|<phase>`; `read_map`
  strips the phase, so a context id is `item.nodeid`. A context id is a BDD scenario run exactly when it is a key of
  the plugin's map, and its value `(path, line)` equals the `FeatureScenario.path` and `.line` Task 7's scan gives
  for that scenario. No title is matched here. `features.tests_of(coverage: Coverage, scenario: FeatureScenario) ->
tuple[str, ...]` is that lookup, the one both methods call.
- Produces in `earnest.coverage` (core, decision 15):

```python
class CoverageError(Exception): ...  # carries take_map's reason


@dataclass(frozen=True)
class Coverage:
    contexts: CoverageMap  # impact.read_map: (path, line) -> sorted node ids
    statements: Mapping[str, frozenset[int]]  # per measured file: executed_lines | missing_lines
    import_only: Mapping[str, frozenset[int]]  # executed lines whose only context is "" (collection)
    failed: frozenset[str]  # impact.failures(junit_file(...))
    ran: frozenset[str]  # every node id in contexts
    test_files: frozenset[str]  # the file part of every node id in ran
    bdd: Mapping[str, tuple[str, int]]  # the plugin's map: BDD node id -> (feature path, scenario line)
    dirty: tuple[str, ...] = ()  # sorted dirty paths when the work tree differs from HEAD (decisions 16 and 23)
    taken: bool = True  # False only for a dirty tree with no map and refuse_dirty=False: every mapping is empty


NOTE = "coverage map of HEAD, the work tree differs"
NO_MAP = "coverage map: not taken, the work tree is dirty"  # today's cli.py:424 note (decision 23)


def bdd_file(root: Path, commit: str) -> Path: ...  # root / COVERAGE / f"{commit}.bdd.json"
def collect(root: Path, commit: str, dirty: Sequence[str] = (), *, refuse_dirty: bool = True) -> Coverage: ...
def note(coverage: Coverage) -> str | None: ...  # NO_MAP when not taken, NOTE when dirty, else None; both summaries print it
def uncovered(root: Path, coverage: Coverage, tests: Collection[str], changed: Mapping[str, Sequence[Hunk]]) -> list[tuple[str, int]]: ...
```

`collect` reuses the commit's map when `map_file`, `report_file`, `junit_file` and `bdd_file` all exist. With a
cached map and a non-empty `dirty` (the caller's dirty paths), it applies the one dirty-tree rule both methods share
(decision 16): with `since = git.changed_lines(root, commit, dirty, keep_deletions=True)`, for each path of `since`
and each work-tree line `new` of it (none for a deleted file), `old = git.old_line(since[path], new)`; the entries of
`contexts`, `statements` and `import_only` at `(path, old)`, and each `bdd` value `(path, old)`, move to `(path,
new)`; a `new` whose `old` is None (added since `HEAD`) carries nothing, and a `HEAD` line no `new` maps to is
dropped. Paths outside `since` keep their entries; `failed`, `ran` and `test_files` are `HEAD`'s as recorded; and
`dirty` is set to the sorted paths, so every reader (`uncovered`, `impact.covered`, `features.tests_of`) sees
work-tree lines with no second code path. Without a cached map, when `dirty` is non-empty, it runs nothing and
follows the method's choice (decision 23): with `refuse_dirty` (the default, OpenSpec's decision 13) it raises
`CoverageError("the work tree differs from HEAD: <sorted paths, comma-separated>: commit or stash them first")`;
without it (`ai-dlc`) it returns a `Coverage` whose every mapping and set is empty, with `dirty` the sorted paths
and `taken=False`, so `note` gives `NO_MAP` and every reader sees no context. Otherwise it calls
`take_map(root, commit, junit=True, options=("-p", "earnest.bdd_items",
f"--earnest-bdd-items={tmp}"))`, `tmp` being `bdd_file` plus `.tmp`, moves `tmp` into place when it returns `None`,
and raises `CoverageError(reason)` (removing `tmp`) when it returns a reason, except `impact.NO_TESTS` (the reason
for pytest exit 5, no tests collected; `take_map` builds it from `_NO_MAP[5]`): that returns the empty `Coverage`
with `taken=True`, nothing written or cached, so a repository with no tests yet is checked, not refused; it reads `executed_lines`,
`missing_lines` and `contexts` from `report_file`'s JSON. `uncovered` returns, sorted, each new line of `changed` in
a file that is not in `test_files`, whose line is a statement and is run by none of `tests`, where an import-only line counts as run when some of `tests` ran any other line of the same file. A file's
statements are its entry in `statements`; a `.py` file with no entry (no test imported it, and coverage lists a file
it never ran only inside a package directory) has as statements the first line of every `ast.stmt` of
`root / path`, none of them import-only, and all of its changed lines when that file does not parse. Task 10 passes as `tests` only the node ids of bound BDD scenarios, so a plain unit test never covers a
line (Known costs).

- [ ] **Step 1: Write the failing core tests**: in `test_impact.py`, `test_take_map_writes_junit_when_asked` (beside
      the existing `take_map` tests and with their repository helper: a suite of one passing and one failing test;
      after `take_map(root, sha, junit=True)`, `failures(junit_file(root, sha))` is the failing node id, and
      `report_file(root, sha)` exists), `test_take_map_without_junit_writes_no_xml`,
      `test_take_map_passes_options` (`options=("-k", "passing")` gives a map whose contexts hold only the passing
      test), `test_take_map_no_tests_reason` (a committed repository with one empty test file: the reason is
      `impact.NO_TESTS`, which holds "pytest exited 5"; exit 4 gives another reason) and `test_covered` (a hand-built `CoverageMap`); in `test_git.py`, `test_merge_base` (a branch off a
      two-commit history gives the first commit's full sha) and `test_merge_base_unknown_ref` (`GitError` matching
      `nope`); in `test_features.py`, `test_tests_of` (a hand-built `Coverage` whose `bdd` maps two Outline rows and one
      other node id to two `(path, line)` pairs: `tests_of` gives the two rows, sorted, for the Outline's scenario and
      `()` for a scenario no key names).
- [ ] **Step 2: Write the failing package tests** `packages/earnest-openspec/tests/integration/test_coverage.py`
      (imports `from earnest import git, impact` and `from earnest.coverage import CoverageError, collect, note, uncovered`):

```python
SRC, STEPS = "src/lockout.py", "tests/test_lockout.py"
THIRD, NOTICE, WINDOW = (f"{STEPS}::test_{name}" for name in ("third_failure", "notice_sent", "window_ends"))
FL, FM, FR = (f"tests/features/lockout/{name}.feature" for name in ("lock_after_failures", "lockout_message", "lockout_reset"))


NEW = "src/reset.py"


def changed(repo, path=SRC):
    return git.changed_lines(repo, git.merge_base(repo, "base"), [path])


def test_collect_head(openspec_repo):
    repo = openspec_repo(None)
    found = collect(repo, git.head_commit(repo))
    assert {THIRD, WINDOW} <= set(found.contexts[(SRC, 22)])
    assert {3, 4} <= found.import_only[SRC]
    assert found.test_files == {STEPS}
    assert found.failed == frozenset()


def test_context_ids_map_back_to_feature_scenarios(openspec_repo):
    repo = openspec_repo(None)
    found = collect(repo, git.head_commit(repo))
    assert found.bdd == {THIRD: (FL, 3), NOTICE: (FM, 3), WINDOW: (FR, 3)}
    assert set(found.bdd) == found.ran


def test_import_only_line_is_not_uncovered(openspec_repo):
    repo = openspec_repo(None)
    found = collect(repo, git.head_commit(repo))
    assert 4 in {line for hunk in changed(repo)[SRC] for line in hunk.new_lines}
    assert uncovered(repo, found, {THIRD, WINDOW}, changed(repo)) == []


def test_import_only_line_is_uncovered_when_no_scenario_ran_its_file(openspec_repo):
    repo = openspec_repo(None)
    found = collect(repo, git.head_commit(repo))
    assert (SRC, 4) in uncovered(repo, found, set(), changed(repo))  # no scenario ran the file


def test_uncovered_lines(openspec_repo):
    repo = openspec_repo("c9-uncovered-line")
    found = collect(repo, git.head_commit(repo))
    assert uncovered(repo, found, set(found.bdd), changed(repo)) == [(SRC, 25), (SRC, 26)]


def test_unimported_module_is_uncovered(openspec_repo):
    repo = openspec_repo("c13-unimported-module")
    found = collect(repo, git.head_commit(repo))
    assert NEW not in found.statements  # no test imports it, so coverage never lists it
    assert uncovered(repo, found, set(found.bdd), changed(repo, NEW)) == [(NEW, 1), (NEW, 2)]


def test_unbound_unit_test_does_not_cover(openspec_repo):
    repo = openspec_repo("c11-unit-only")
    found = collect(repo, git.head_commit(repo))
    unit = "tests/test_reset_unit.py::test_reset"
    assert unit in found.ran and unit not in found.bdd
    assert uncovered(repo, found, set(found.bdd), changed(repo)) == [(SRC, 25), (SRC, 26)]


def test_region_of_a_scenario(openspec_repo):
    repo = openspec_repo(None)
    found = collect(repo, git.head_commit(repo))
    assert 22 in impact.covered(found.contexts, {WINDOW})[SRC]


def test_cached_map_runs_no_test(openspec_repo, monkeypatch):
    repo = openspec_repo(None)
    first = collect(repo, git.head_commit(repo))
    monkeypatch.setattr(impact, "take_map", lambda *a, **k: pytest.fail("ran the suite again"))
    assert collect(repo, git.head_commit(repo)) == first


def test_dirty_without_map_refuses(openspec_repo, monkeypatch):
    repo = openspec_repo(None)
    monkeypatch.setattr(impact, "take_map", lambda *a, **k: pytest.fail("took a map of a dirty tree"))
    with pytest.raises(CoverageError, match="differs from HEAD: b.txt, src/lockout.py: commit or stash them first"):
        collect(repo, git.head_commit(repo), dirty=["src/lockout.py", "b.txt"])


def test_dirty_without_map_is_empty_when_not_refused(openspec_repo, monkeypatch):
    repo = openspec_repo(None)
    monkeypatch.setattr(impact, "take_map", lambda *a, **k: pytest.fail("took a map of a dirty tree"))
    found = collect(repo, git.head_commit(repo), dirty=["src/lockout.py", "b.txt"], refuse_dirty=False)
    assert not found.taken and not found.contexts and not found.bdd and not found.ran
    assert found.dirty == ("b.txt", "src/lockout.py") and note(found) == "coverage map: not taken, the work tree is dirty"
    assert not (repo / impact.COVERAGE).exists()


def test_dirty_with_cached_map_reads_head(openspec_repo, monkeypatch):
    repo = openspec_repo(None)
    first = collect(repo, git.head_commit(repo))
    (repo / SRC).write_text("\n" + (repo / SRC).read_text())  # one blank line above, uncommitted
    monkeypatch.setattr(impact, "take_map", lambda *a, **k: pytest.fail("took a map of a dirty tree"))
    found = collect(repo, git.head_commit(repo), dirty=[SRC])
    assert found.contexts[(SRC, 23)] == first.contexts[(SRC, 22)]
    assert (SRC, 1) not in found.contexts and 1 not in found.statements[SRC]
    assert found.dirty == (SRC,) and note(found) == "coverage map of HEAD, the work tree differs"
    assert note(first) is None


def test_no_tests_is_an_empty_map(tmp_path):
    ...  # a committed repository with one empty test file (pytest exit 5): collect returns taken=True with
    # empty contexts, statements, bdd and ran, and writes nothing under impact.COVERAGE


def test_failed_map_run_is_an_error(openspec_repo, monkeypatch):
    repo = openspec_repo(None)
    monkeypatch.setattr(impact, "take_map", lambda *a, **k: "the test run timed out after 900 s")
    with pytest.raises(CoverageError, match="timed out after 900 s"):
        collect(repo, git.head_commit(repo))
```

- [ ] **Step 3: Measure the context mapping before relying on it.** With the plugin written first, run the
      fixture's map once by hand (`openspec_repo(None)`, then `collect`) and print `sorted(found.ran)` and `found.bdd`.
      Expected: the three node ids above, each a key of `found.bdd` with the pairs above. If pytest-bdd names the items
      otherwise, or a context id is not a plugin key, record the observed values in this plan's Fixture section and
      change `THIRD`, `NOTICE`, `WINDOW` (or the mapping rule above) before Step 4; never edit an expectation to pass.
- [ ] **Step 4: Run to see the tests fail**, **Step 5: implement**, **Step 6: run to see them pass**:
      `rtk proxy make -C packages/earnest test; echo $?` prints `0`, and `uv run pytest
tests/integration/test_coverage.py -v` in `packages/earnest-openspec` passes.
- [ ] **Step 7: Commit** with `feat: per-test coverage with the pytest-bdd item map`.

Oracle: the measured mapping of Step 3, `c9-uncovered-line` and `c11-unit-only` (lines 25 and 26),
`c13-unimported-module` (lines 1 and 2 of a file coverage never lists), `c0-clean`
(line 4 import-only, line 22 covered), `HEAD`'s line 22 read as work-tree line 23 on a dirty tree (decision 16), and
the empty, untaken `Coverage` of a dirty tree with no map when `refuse_dirty` is off (decision 23). Exit command: `uv run pytest tests/integration/test_coverage.py`.

### Task 9: The pinned OpenSpec CLI: version, `validate`, normalized JSON

Model: `sonnet`.

**Files:**

- Create: `packages/earnest-openspec/src/earnest_openspec/openspec_cli.py`, `tests/unit/test_openspec_cli.py`,
  `tests/integration/test_validate.py`.

**Interfaces:**

- Produces:

```python
PIN = "2.1.1"
TIMEOUT = 120  # seconds per call
_VOLATILE = frozenset({"durationMs", "lastModified"})


class CliError(Exception): ...


@dataclass(frozen=True, order=True)
class Issue:
    item: str  # the validated item's id: a capability or a change name
    kind: str  # "spec" or "change"
    level: str  # "ERROR" or "WARNING"
    path: str  # the CLI's issue path, verbatim after normalization
    message: str


def normalized(value: object, root: Path) -> object: ...
def run(root: Path, *args: str) -> tuple[int, object]: ...
def check_version(root: Path) -> None: ...
def validate(root: Path) -> tuple[Issue, ...]: ...
```

`run` finds `openspec` with `shutil.which`, runs it with `cwd=root`, `stdin=DEVNULL`, `TIMEOUT`, and
`os.environ | {"OPENSPEC_TELEMETRY": "0", "NO_COLOR": "1"}`, and returns the exit code and the normalized JSON of
stdout; `CliError` when the binary is missing ("needs the openspec CLI 2.1.1 on PATH"), on timeout, or when stdout
is not JSON. `normalized` drops every `_VOLATILE` key at any depth and rewrites every string that starts with the
resolved root and a separator as the POSIX path relative to the root (the root itself as `.`). `check_version`
raises `CliError` naming the found version unless `openspec --version` prints `PIN`. `validate` runs `validate --all
--strict --json` and returns the ERROR and WARNING issues of items whose `valid` is false, sorted; INFO issues are
dropped (the `c3` case is the check's own rule, `missing-target`).

- [ ] **Step 1: Write the failing unit tests**:

```python
def test_normalized_drops_volatile_and_relativizes(tmp_path):
    raw = {"durationMs": 3, "items": [{"lastModified": "x", "path": f"{tmp_path.resolve()}/openspec/a.md"}], "root": str(tmp_path.resolve())}
    assert normalized(raw, tmp_path) == {"items": [{"path": "openspec/a.md"}], "root": "."}


def test_missing_binary(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(CliError, match="openspec CLI 2.1.1"):
        run(tmp_path, "--version")


def test_wrong_version(tmp_path, monkeypatch):
    fake = tmp_path / "bin" / "openspec"
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\necho 2.2.0\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(fake.parent))
    with pytest.raises(CliError, match="2.2.0"):
        check_version(tmp_path)
```

- [ ] **Step 2: Write the integration tests** `tests/integration/test_validate.py` (the real CLI, `openspec_bin`'s
      directory prepended to `PATH`): `validate` of `c0-clean` is `()`; of `c1-no-keyword` is one WARNING whose
      message contains `SHALL or MUST`; of `c2-no-scenario` holds one ERROR whose message contains `scenario`; two
      `run(repo, "validate", "--all", "--strict", "--json")` calls on `c1` return equal values. Write the observed
      `item`, `kind` and `path` of the `c1` and `c2` issues into these tests as literals: they pin the location rule of
      Task 10.
- [ ] **Step 3: Run to see them fail**, **Step 4: implement**, **Step 5: run to see them pass**: `uv run pytest
tests/unit/test_openspec_cli.py tests/integration/test_validate.py -v`.
- [ ] **Step 6: Commit** with `feat: run the pinned openspec validate with normalized JSON`.

Oracle: `c1-no-keyword` (strict WARNING), `c2-no-scenario` (ERROR), measured as d1 and d2; determinism after
normalization. Exit command: `uv run pytest tests/unit/test_openspec_cli.py tests/integration/test_validate.py`.

### Task 10: Binding, the completion rules, the SARIF log and the command

Model: `sonnet` for the code; its review on `opus` (it is the only check on the rules' wording and order).

**Files:**

- Create: `packages/earnest-openspec/src/earnest_openspec/{check,sarif,cli}.py`, `tests/unit/test_check.py`,
  `tests/unit/test_sarif.py`, `tests/integration/test_cli.py`.

**Interfaces:**

- Consumes: Tasks 5 to 9 as declared, the core's `earnest.features` (`scan`, `tests_of`, `suggest`) and
  `earnest.coverage` (`collect`, `uncovered`, `note`); `earnest.reporter.location(path, line)`; `earnest.git`; Task 3's
  `earnest.command`, which calls `earnest_openspec.cli.main(argv)`.
- Produces:

```python
# check.py
RULES = (
    "openspec/ambiguous-binding",  # two scenarios of one title in one requirement copy
    "openspec/invalid",
    "openspec/missing-target",
    "openspec/open-task",
    "openspec/removed-binding",
    "openspec/renamed-binding",
    "openspec/unbound-binding",
    "openspec/uncovered-line",
    "openspec/unscoped-binding",
    "openspec/untested-scenario",
)


@dataclass(frozen=True, order=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str


@dataclass(frozen=True)
class Inputs:
    store: Store
    change: str
    boxes: tuple[Box, ...]
    issues: tuple[Issue, ...]
    scenarios: tuple[FeatureScenario, ...]
    coverage: Coverage
    changed: Mapping[str, tuple[Hunk, ...]]


@dataclass(frozen=True, order=True)
class Binding:
    feature: FeatureScenario
    capability: str
    requirement: str  # the `### Requirement:` header
    scenario: str  # the `#### Scenario:` title
    tests: tuple[str, ...]  # sorted keys of coverage.bdd whose value is (feature.path, feature.line)


@dataclass(frozen=True)
class Outcome:
    findings: tuple[Finding, ...]  # sorted
    bindings: tuple[Binding, ...]  # sorted
    tested: Mapping[str, tuple[str, ...]]  # "<capability>/<requirement>/<scenario>" of each scenario of an ADDED or
    # MODIFIED requirement of the change -> the node ids of its bound, passing BDD scenarios


def bind(inputs: Inputs) -> tuple[tuple[Binding, ...], tuple[Finding, ...]]: ...
def findings(inputs: Inputs) -> Outcome: ...
def locate(issue: Issue, store: Store) -> tuple[str, int]: ...

# sarif.py
def log(outcome: Outcome, change: str, commit: str, base: str) -> str: ...
def summary(outcome: Outcome, change: str, note: str | None = None) -> str: ...

# cli.py
def main(argv: Sequence[str] | None = None) -> int: ...
```

The rules, which decide what Task 11's table expects. `C` is the checked change. A requirement is a `(capability,
header)` pair; titles compare after `str.strip()` and nothing else (Review Focus 5). `K`, the known requirements,
with the scenario titles each holds: every main requirement; every ADDED and MODIFIED requirement of every active
change; and every active change's RENAMED `renamed_to`, holding its FROM requirement's main titles. A requirement
`C` ADDs or MODIFIES holds the titles of `C`'s copy only (the state `C` leaves); any other holds the union of main's
and every other active change's copies. `R` is `C`'s REMOVED requirements; `N` maps `C`'s RENAMED FROM requirements
to their `renamed_to`. `R` and `N` are tested before `K`, since main still holds those headers.

1. **Binding** (`bind`, decisions 8 and 20). The capabilities are every `capability` of a requirement of
   `store.main` and of a delta of an active change. Each feature (the `FeatureScenario`s of one path with one
   `feature_line`) gives at most one feature-level finding, at its `feature_line`, the first that applies. Its
   capability `P` is the name of the nearest ancestor directory of its `path` (parent first, the root excluded)
   that is a capability; with none, `unscoped-binding`, "`<path>` is in no capability folder: move it under a
   directory named for its capability, `tests/**/<capability>/` (capabilities: {sorted capabilities})". Otherwise,
   with `T` its title, every test is against `P` only: `(P, T)` is in `R`, `removed-binding`, "`Feature: T` binds
   requirement `T` of `P`, which `<C>` REMOVES: delete the feature or retitle it to the requirement that replaces
   it"; `(P, T)` is in `N`, `renamed-binding`, "`<C>` renames `T` to `<new>`: retitle the feature `Feature:
<new>`"; `(P, T)` is not in `K`, `unbound-binding`, "`Feature: T` names no requirement of `P`", plus " (did you
   mean `<m>`?)" when `features.suggest(T, headers of P in K)` gives `m`. A header another capability holds never
   binds. A feature with such a finding binds none of its scenarios. Otherwise it binds requirement `(P, T)`, and
   each of its scenarios, title `S`, at its `line`: `S` is a title the requirement holds once in every copy, a
   `Binding` whose `tests` are `features.tests_of(coverage, scenario)`; `S` is held twice by one copy,
   `ambiguous-binding`, "requirement `T` has two scenarios titled `S`"; `S` is not held, `unbound-binding`,
   "requirement `T` has no scenario `S`", with the same suggestion over its titles.
2. **Untested scenarios.** A binding passes when its `tests` are non-empty, all in `coverage.ran` and none in
   `coverage.failed` (every row of an Outline). Each scenario of each ADDED or MODIFIED requirement of `C` with no
   passing binding gives `untested-scenario` at its OpenSpec `#### Scenario:` line: "no `.feature` scenario binds
   `Feature: T` / `Scenario: S`" when nothing binds it; "its bound BDD scenario did not run: no step module collects
   `<path>:<line>`" when every binding has no tests; else "its bound BDD scenarios do not pass: {sorted failing
   node ids}".
3. Each MODIFIED, REMOVED and RENAMED delta of `C` whose `(capability, name)` is not in `store.main` gives
   `missing-target` at its line: "`<name>` is not a requirement of the `<capability>` main spec, so archive would
   refuse this delta".
4. `coverage.uncovered(root, coverage, {test for binding in bindings for test in binding.tests}, changed)` gives
   `uncovered-line` per line: "no bound BDD scenario runs this changed line: run it from a `.feature` scenario
   bound to an OpenSpec scenario (plain unit tests do not count)".
5. Each box not done gives `open-task` at its line: "task `<text>` is not ticked".
6. Each issue gives `invalid` at `locate(issue, store)`: "openspec validate --strict: {level} {message}".
   `locate` maps the paths Task 9 pinned: a spec item's `requirements[<n>]` to the line of the n-th requirement of
   `openspec/specs/<item>/spec.md`; a change item's `<capability>/spec.md` to line 1 of
   `openspec/changes/<item>/specs/<capability>/spec.md`; anything else to line 1 of the item's `spec.md` or
   `proposal.md`.

`log` writes one SARIF 2.1.0 run: driver `earnest` with `rules` `[{"id": r} for r in RULES]`; one invocation,
`executionSuccessful: true`, properties `{"method": "openspec", "change", "commit", "base"}`; one result per
finding (`ruleId`, `level: "error"`, `message.text`, `locations: [reporter.location(path, line)]`), in finding
order; run properties `{"scenarios": {key: {"tests": [...]}}}` from `tested`; `json.dumps(..., sort_keys=True,
separators=(",", ":")) + "\n"`. `summary` opens with "`{C}`: {t} of {n} scenarios tested, {k} errors", then
`note` on its own line when given, and gives one `path:line: rule: message` line per finding.

`main(argv)` is what `earnest.command` calls on an OpenSpec repository. It parses `check <change> [--base REF]`
(`--base` defaults to `origin/HEAD`); any other subcommand exits 2 with "`earnest <x>` is an AI-DLC command; this
is an OpenSpec repository". Then: `git.repo_root(cwd)`; `dirty = git.changes(root)`, OpenSpec's "dirty" (decision
13), which this function only passes on: the dirty-tree rule is the core's (decision 16), with no check of its own
here; `specs.load`; an unknown
change exits 2 with "no active change `<x>` under openspec/changes/ (active: {names})"; `tasks.read`;
`openspec_cli.check_version`, `validate`; `features.scan`; `coverage.collect(root, head, dirty=dirty)`, with
`refuse_dirty` at its default `True` (decision 23 leaves OpenSpec's exit 2) and no `jest` flag (decision 24), which takes
the map now when none is cached and the tree is clean, raises `CoverageError` naming the dirty paths when none is
cached and the tree is dirty (decision 13), and reads `HEAD`'s map onto the work tree when one is cached (decision
16); `git.changed_lines(root, merge, sorted(coverage.statements.keys() | {p for p in git.changed_files(root, merge) if p.endswith(".py")}))`, `merge` being `git.merge_base(root, base)`, so a changed `.py` file no test imported is asked for too; `check.findings`; SARIF to
stdout, `sarif.summary(outcome, change, note(coverage))` (`note` from `earnest.coverage`) to stderr; exit 1 when any finding, else 0. `SpecError`, `FeatureError`, `CliError`, `CoverageError`, `GitError` and `OSError` exit 2 with their message on
stderr.

- [ ] **Step 1: Write the failing unit tests** `tests/unit/test_check.py`, over hand-built `Inputs` (a local
      `inputs(**overrides)` helper builds the head fixture's store, two done boxes, no issues, the three head
      `FeatureScenario`s, a `Coverage` whose `bdd` maps each of the three node ids to its `(path, 3)`, in which all three
      ran and passed and line 22 is run by them, and no changed line): `test_clean_inputs_give_nothing` (`findings ==
()`, `tested` maps `lockout/Lock after failures/Third failure` and `lockout/Lockout reset/Window ends` to one node
      id each); `test_removed_binding`, `test_renamed_binding`, `test_capability_is_the_folder` (a second capability `session`
      holding `Lockout reset`: `FR` binds `lockout`'s, and a copy at `tests/features/session/lockout_reset.feature`
      binds `session`'s), `test_nearest_capability_folder_wins` (`tests/lockout/session/a.feature` binds `session`),
      `test_feature_outside_capability_folder` (`tests/features/lockout_reset.feature` is `unscoped-binding` at line
      1), `test_other_capability_header_is_unbound` (a capability `session` holding only `Session end`: `Feature:
Lockout reset` under `tests/features/session/` is `unbound-binding`, though `lockout` holds that header), `test_duplicate_scenario_title_is_ambiguous`, `test_unbound_feature_suggests` (`Feature:
Lockout rest`: message ends ``did you mean `Lockout reset`?``), `test_unbound_scenario`,
      `test_title_match_is_exact` (`Feature: lockout reset` is `unbound-binding`), `test_change_copy_titles_win` (a
      `.feature` scenario naming a title main holds but `C`'s MODIFIED copy dropped is `unbound-binding`),
      `test_other_changes_bind` (a feature for another active change's ADDED requirement gives no finding),
      `test_missing_target`, `test_untested_without_binding`, `test_failing_bound_scenario_is_untested` (the reset
      node id in `coverage.failed`: message "its bound BDD scenarios do not pass:
      tests/test_lockout.py::test_window_ends"), `test_uncollected_feature_is_untested` (a binding with no `bdd` key),
      `test_outline_rows_must_all_pass`, `test_open_task`, `test_issue_is_located`, `test_only_bound_scenarios_cover` (a
      changed line run only by a node id that is no `bdd` key is `uncovered-line`), `test_findings_are_sorted`. Each
      asserts the exact `Finding`.
- [ ] **Step 2: Write the failing SARIF tests** `tests/unit/test_sarif.py`: `test_log_is_valid_shape` (keys
      `$schema`, `version == "2.1.0"`, one run, driver name `earnest`, ten rules); `test_log_has_no_volatile_field` (no
      `timestamp`, `durationMs` or `/` at the start of any `uri`); `test_log_bytes_are_stable` (two calls equal).
- [ ] **Step 3: Write the failing command tests** `tests/integration/test_cli.py`: `test_clean_exits_0`
      (`c0-clean`); `test_dispatch_reaches_openspec` (`earnest.command.main(["check", "lockout-window", "--base",
"base"])` in `c0-clean` returns `0` with the same stdout as `cli.main`); `test_dirty_tree_without_map_exits_2` (no
      `.earnest/coverage/` and an untracked file `notes.txt` in the fixture: exit 2, stderr contains "differs from HEAD:
      notes.txt: commit or stash them first", nothing on stdout, and no file under `.earnest/coverage/`);
      `test_dirty_tree_with_cached_map_checks` (`c0-clean` checked once, then an untracked `notes.txt` and one blank line
      added above `src/lockout.py`'s first line, uncommitted, `take_map` monkeypatched to fail the test: exit 0, no
      SARIF result, stderr's second line `coverage map of HEAD, the work tree differs`);
      `test_dirty_added_lines_wait_for_the_commit` (`c0-clean` checked once, then `c9-uncovered-line`'s three lines
      appended to `src/lockout.py`, uncommitted: exit 0 with the note, where the committed `c9` exits 1, pinning Known
      costs' dirty-tree row); `test_no_tests_reports_untested_scenarios` (`c0-clean` with `tests/` removed and committed: pytest exits 5, the
      exit code is 1, not 2, and every scenario is `untested-scenario`); `test_missing_map_is_taken` (`c0-clean`
      with no `.earnest/coverage/`: exit 0, and afterwards the map, report, JUnit and BDD item files of `HEAD` exist);
      `test_unknown_change_exits_2`; `test_missing_cli_exits_2` (`PATH` without `openspec`); `test_bad_base_exits_2`
      (`--base nope`); `test_ai_dlc_subcommand_exits_2` (`plan`).
- [ ] **Step 4: Run to see them fail**, **Step 5: implement**, **Step 6: run to see them pass**: `uv run pytest
tests/unit/test_check.py tests/unit/test_sarif.py tests/integration/test_cli.py -v`.
- [ ] **Step 7: Commit** with `feat: the OpenSpec change completion check over pytest-bdd bindings`.

Oracle: the unit table of rules above, `c0-clean` end to end through `earnest.command`. Exit command: `uv run pytest
tests/unit/test_check.py tests/unit/test_sarif.py tests/integration/test_cli.py`.

### Task 11: The seeded-defect feature

Model: `sonnet`.

**Files:**

- Create: `packages/earnest-openspec/tests/features/openspec_check.feature`,
  `packages/earnest-openspec/tests/steps/test_openspec_check.py`.

**Interfaces:**

- Consumes: `openspec_repo`, `openspec_bin`; `earnest_openspec.cli.main`, run in process with the fixture as the
  working directory and `openspec_bin`'s directory on `PATH`.

```gherkin
Feature: An OpenSpec change is complete

  Scenario Outline: A seeded case gives its exit code and its results
    Given the OpenSpec fixture with case "<case>"
    When I run earnest check "<change>" against base
    Then the exit code is <exit>
    And the results are "<results>"
    And a second run prints byte-identical SARIF

    Examples:
      | case                    | change         | exit | results |
      | c0-clean                | lockout-window | 0    |         |
      | c1-no-keyword           | lockout-window | 1    | openspec/invalid@<Task 9 location> |
      | c2-no-scenario          | lockout-window | 1    | openspec/invalid@<Task 9 location>; openspec/unbound-binding@FR:3 |
      | c3-modified-missing     | lockout-window | 1    | openspec/missing-target@D:12; openspec/untested-scenario@D:16 |
      | c4-removed-bound        | lockout-window | 1    | openspec/removed-binding@FM:1 |
      | c5-open-task            | lockout-window | 1    | openspec/open-task@openspec/changes/lockout-window/tasks.md:6 |
      | c6-archived             | lockout-window | 0    |         |
      | c7-stacked              | lockout-window | 0    |         |
      | c7-stacked              | lockout-email  | 0    |         |
      | c8-untested-scenario    | lockout-window | 1    | openspec/untested-scenario@D:23 |
      | c9-uncovered-line       | lockout-window | 1    | openspec/uncovered-line@src/lockout.py:25; openspec/uncovered-line@src/lockout.py:26 |
      | c10-renamed-old-header  | lockout-window | 1    | openspec/renamed-binding@FM:1 |
      | c10b-renamed-new-header | lockout-window | 0    |         |
      | c11-unit-only           | lockout-window | 1    | openspec/uncovered-line@src/lockout.py:25; openspec/uncovered-line@src/lockout.py:26 |
      | c12-no-capability-folder | lockout-window | 1   | openspec/unscoped-binding@tests/features/session/lockout_reset.feature:1 |
      | c13-unimported-module   | lockout-window | 1    | openspec/uncovered-line@src/reset.py:1; openspec/uncovered-line@src/reset.py:2 |

  Scenario: An archived change cannot be checked
    Given the OpenSpec fixture with case "c6-archived"
    When I run earnest check "2026-11-20-lockout-intro" against base
    Then the exit code is 2
    And stderr names no active change
```

The `When` step runs `earnest.command.main` in process, so every row also proves the method detection. The step
module expands `D`, `FM` and `FR` (Fixture section) and compares the set of `ruleId@uri:startLine` of the SARIF
results with the row; the Task 9 locations are written into the two `invalid` rows when Task 9 pins them.

- [ ] **Step 1: Write the feature and the step module.**
- [ ] **Step 2: Run it.** `uv run pytest tests/steps/test_openspec_check.py -v`. Expected: 17 scenarios pass (16 Outline rows and the archived-change scenario). A
      failing row is a bug in Tasks 5 to 10, fixed there with a unit test, never by editing the row; a row whose
      expectation is wrong is a plan change, raised with the user.
- [ ] **Step 3: Commit** with `test: the OpenSpec seeded-defect feature`.

Oracle: every row of the seeded-defect table. Exit command: `uv run pytest tests/steps/test_openspec_check.py`.

### Task 12: `ai-dlc` code regions from coverage, in the core

Model: `sonnet` for the code; its review on `opus` (the judge's cache key and the mutation evidence change source).

Decision 11. Today `ai-dlc`'s code regions come from `[impl->...]` tags: `judge.regions(index, item,
KINDS["implemented"])` (`judge/__init__.py:388`, `KINDS` at line 25) feeds the judge's `implemented` question and
its cache key (`region_hash`, line 131), and `impact._impl_regions` (`impact.py:402`) feeds mutmut's file choice
(line 397), the evidence key (line 651) and killed-mutant attribution (lines 687, 696, 739). This task gives each of
them one coverage-derived source instead, while the tags still exist, so `make test` stays green; Task 13 removes
the `impl` tags and Task 14 the test tags. Decision 13: the map exists when the check analyses, because `_read`
takes it when it is missing, except for a dirty tree with no map of `HEAD`, which decision 23 checks without
coverage (M7's row 1: no gate refuses a dirty tree; decision 26 supersedes it once Task 13 lands).

**Files:**

- Modify: `packages/earnest/src/earnest/impact.py` (new `covered_regions`; `_impl_regions` reads it),
  `packages/earnest/src/earnest/judge/__init__.py` (`implemented` regions from `covered_regions`),
  `packages/ai-dlc/src/ai_dlc/cli.py` (`_read` collects the map of `HEAD`, taking it when missing; the post-check
  `take_map` of a stage check, `cli.py:424`, goes, since the map already exists), the tests of each, and the
  `seeded-change`, `calibration-dev` and `evidence*` fixtures' expected SARIF and judge cache keys where the regions
  change; every `ai-dlc` integration and step test that runs `check` or `calibrate` on a fixture whose scanned
  paths are uncommitted now checks it without coverage (decision 23): it commits them first when the case under
  test needs covered regions, else Step 3 re-derives its expectations; a fixture whose suite pytest cannot collect (exit 2 to 4, so no map and exit 2; exit 5, no tests, is an empty map
  and checks) gains what it needs to collect, such as the `pytest.ini` with `pythonpath = src` that `seeded-change` has.
- Modify (docs): `docs/design/01-logic-design.md` (the Impact rule, "A run that times out, that pytest ends with exit
  code 2 to 5 ..." paragraph, line 916) and `docs/design/04-bdd-test-plan.md` (the table row at line 926 with the
  same sentence). New text for both: a map run that fails exits the check 2, namely a timeout, pytest exit 2 to 4
  (interrupted, internal error, usage error) or no or empty coverage data, and the summary names the cause; pytest
  exit 5 (no tests collected) is an empty, taken map and checks; failing tests, exit 1, still give a map. The
  dirty-tree sentence stays, per decision 23. Run `LINT_FILE=<each doc> make lint-file` on both.

**Interfaces:**

- Produces: `impact.covered_regions(contexts: CoverageMap, tests: Collection[str], target: Id, test_files:
Collection[str]) -> tuple[Region, ...]`: Task 8's `impact.covered` over `tests`, less the files in `test_files`,
  each file's lines merged into maximal runs of consecutive covered statement lines, as `index.Region(target, path,
first, last)`, sorted. A requirement's tests are the node ids of its `[utest->...]`, `[itest->...]` and
  `@stest:...` tags that resolve (the same tags `judge.KINDS["tested"]` reads), turned into node ids by today's
  `impact._node_ids`; Task 14 replaces that source with its bound scenarios' `features.tests_of`, and this signature
  does not change.
- `judge.regions(index, item, KINDS["implemented"], coverage=...)` gains a required keyword `coverage: Coverage`
  (the core's `earnest.coverage.Coverage`): the `implemented` regions are `covered_regions(coverage.contexts, ...,
coverage.test_files)`. `_impl_regions` takes the same argument. Every caller passes a `Coverage`; on a dirty tree
  with no map it is the empty one (decision 23), so the regions are empty.
- `ai_dlc.cli._read` (shared by `check` and `calibrate`) calls `coverage.collect(root, head, dirty=dirty,
refuse_dirty=False)`, where `dirty` is the changed paths `plan.dirty` counts (a changed path in the evaluated tree,
  bookkeeping excluded; `plan.py:1357`): a cached map of `HEAD` is read; none is taken now through `take_map` (with
  the `bdd_items` plugin, so Task 14 needs no second run); a dirty tree with none takes no map and gets the empty,
  untaken `Coverage` (decision 23), so the check runs without coverage and the summary prints `coverage.NO_MAP`,
  the text of today's post-check note; it never exits 2 for that case. `CoverageError` (a map run that fails:
  timeout, pytest exit 2 to 4, no data) still exits 2 with its message on stderr and nothing on stdout; pytest exit 5
  (no tests collected) is not one: `collect` returns the empty, taken `Coverage`, so a repository at a stage before its
  first test checks and reports its gaps as it does today. A dirty tree with a cached map of
  `HEAD` checks through the core's rule (decision 16, Task 8): `_read` adds nothing of its own (Task 13 makes
  `structural.check` skip the unmet coverage-derived needs of such a tree, decision 26 extended), and the summary
  (`reporter.summary`'s caller in `ai_dlc.cli`) prints `coverage.note(coverage)` when it is not None. The stage
  check's record keeps `coverage: {"commit": head}` whenever a map of `HEAD` exists.

- [ ] **Step 1: Write the failing tests**: in `packages/earnest/tests/unit/test_impact.py`,
      `test_covered_regions_merge_runs` (lines 3, 4, 5 and 9 of one file give two regions) and
      `test_covered_regions_skip_test_files`; in `test_judge.py`, `test_implemented_regions_come_from_coverage` (an
      index with an `[impl->...]` tag on lines the tests do not cover, and a map in which the req's tagged test covers
      other lines: the regions are the covered lines, not the tag's); in `packages/ai-dlc/tests/unit/test_cli.py`,
      `test_missing_map_is_taken_then_checked` (a committed `seeded-change` with no `.earnest/coverage/`: `take_map`
      is called once, with `-p earnest.bdd_items` among its options, before any finding is computed, and the exit
      code is today's), `test_cached_map_runs_no_test` (a second `check` of the same commit: `take_map` monkeypatched
      to fail the test), `test_dirty_tree_without_map_checks_without_coverage` (decision 23: an edited
      `src/checkout/auth.py`, no map, `take_map` monkeypatched to fail the test: the exit code is not 2, stdout is a
      SARIF log, the summary holds the line `coverage map: not taken, the work tree is dirty`, the `implemented`
      regions are empty, and no file is written under `.earnest/coverage/`), `test_bookkeeping_only_change_takes_the_map` (only `aidlc-state.md` changed: the map is taken, per
      `plan.dirty`) and `test_no_tests_checks_without_exit_2` (a committed `seeded-change` with its `tests/` removed, no map: pytest
      exits 5, the exit code is not 2, stdout is a SARIF log and the gaps are reported as today),
      `test_dirty_tree_with_cached_map_checks` (decision 16: a committed `seeded-change` checked
      once, then a blank line added above `src/checkout/auth.py`'s first line, uncommitted, `take_map` monkeypatched to
      fail the test: the exit code and SARIF results of the clean check, with every `src/checkout/auth.py` line number,
      in results and in `implemented` regions, one greater (Task 13 turns each unmet coverage-derived `earnest/gap` of
      that clean check into `earnest/coverage-untaken`, and this test's expectation moves with it), and the summary line `coverage map of HEAD, the work tree differs`).
- [ ] **Step 2: Run to see them fail**: `cd packages/earnest && uv run pytest tests/unit/test_impact.py
tests/unit/test_judge.py -k "covered_regions or implemented_regions" -v` and `cd packages/ai-dlc && uv run pytest
tests/unit/test_cli.py -k "map or dirty or bookkeeping" -v`. Expected: FAIL.
- [ ] **Step 3: Implement, then re-derive the fixtures' expectations.** For each `ai-dlc` test whose expected SARIF,
      judge cache key or evidence entry changes, take the map of the fixture commit, compute the covered regions, and
      write the new expectation from that output with the reason in the commit body; a change the coverage cannot
      explain is a bug, not a new expectation.
- [ ] **Step 4: Run the gate.** `rtk proxy make test; echo $?` at the root. Expected: `0`.
- [ ] **Step 5: Commit** with `feat: derive ai-dlc implementation regions from per-test coverage`.

Oracle: `test_implemented_regions_come_from_coverage`; `test_missing_map_is_taken_then_checked` and
`test_dirty_tree_without_map_checks_without_coverage` (decision 23); `test_dirty_tree_with_cached_map_checks` (decision 16); and the `evidence` fixture's mutmut run still attributing each
killed mutant to its requirement. Exit command: `rtk proxy make test; echo $?` prints `0`.

### Task 13: `ai-dlc` without `[impl->...]` tags: needs, task-done, out-of-task, fixtures

Model: `sonnet` for the code; its review on `opus` (it changes what "implemented" means in every AI-DLC check).

What breaks when the tags go, and how each is re-derived from coverage (Task 12's `covered_regions`):

| What reads `impl` today            | Where                                                                                                                                                                                                                                                | Re-derived as                                                                                                                                                                                                                                                                               |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The `impl` need of `req` and `dsn` | `structural.DEFAULT_NEEDS`, `structural.py:13-14`; hint `_COVER_HINTS["impl"]`, line 24                                                                                                                                                              | a `req` has `impl` when its `covered_regions` is non-empty; a `dsn` has the union of the regions of the `req`s its `Drivers:` line names (decision 12); the hint becomes "no test tagged for it runs any code: tag a test that exercises its code" (Task 14 rewords it for bound scenarios) |
| Task done for a `dsn`              | `plan.py:893-904` (`("impl", delivered) not in covers`)                                                                                                                                                                                              | the `dsn`'s derived region is non-empty                                                                                                                                                                                                                                                     |
| Out-of-task check                  | `plan.out_of_task`, `plan.py:1488` (`changed_regions` and their tags)                                                                                                                                                                                | a changed line lies inside the task when a requirement the task (or a proposed task) delivers has it in its `covered_regions`; a changed line no requirement covers is out of task with "no tag" as today                                                                                   |
| Impact of the diff                 | `impact.select` over the map                                                                                                                                                                                                                         | unchanged: it already reads coverage                                                                                                                                                                                                                                                        |
| Evidence regions (judge, mutmut)   | Task 12                                                                                                                                                                                                                                              | already derived                                                                                                                                                                                                                                                                             |
| The `implemented at` override      | `index._OVERRIDE`, `index.py:33`                                                                                                                                                                                                                     | kept: it names a requirement and a commit, not a code line                                                                                                                                                                                                                                  |
| Stage item types                   | `plan.py:831` (`code-generation` allows `impl`)                                                                                                                                                                                                      | `impl` leaves the set; the tag grammar itself goes in Task 15 (decision 19)                                                                                                                                                                                                                 |
| Fixtures                           | `[impl->...]` in `broken-links/src/auth.py`, `broken-links/web/login.ts`, `calibration-dev/src/meter.py`, and `seeded-change/{,evidence,evidence-units,override-change,task}/src/checkout/auth.py`; 56 lines under `tests/features` and `tests/unit` | the tags are deleted from code; each expectation that named an `impl` region names the covered region instead, re-derived as in Task 12 Step 3; `login.ts` keeps no region (Known costs: no `jest.config.*` in `broken-links`, so M8's Jest half never runs)                                |

While the coverage does not speak for the tree (decision 23: a dirty tree with no map; decision 26 extended: a
dirty tree read through `HEAD`'s map, `coverage.note(coverage)` not None), an unmet `impl` need is not checked
(decision 26): `structural.check(..., coverage_taken=False)`, which `cli` passes as `coverage.note(coverage) is
None`, raises no `impl` gap for it, so that tree gets no false finding, and raises one `earnest/coverage-untaken`
result per skipped need instead (with no map every need is unmet, so every one is skipped; with `HEAD`'s map a met
need stays checked), a new rule in `reporter.RULES` at level
`note` on a plain check and `error` under `earnest check --stage`, so the gate of the stage `plan._locate` places the
result at (normally the producing stage, `code-generation`) exits 1 (decision 26, amended). Placement: `plan._gap_stage` places an `earnest/coverage-untaken` result as it
places the gap the skipped need would have raised, so its position is that stage's; a result it cannot place falls
through `plan._locate`'s other steps (`_file_stage`, `_delivered_stage`) and is gated at the stage they give; only a
result `_locate` leaves with no stage (file owned by no intent, requirement delivered by no task) is kept by
`plan.scoped` in every `--stage` run, and it stays `note`, so no gate fails on it.
`reporter.RULES` keeps the rule at `note`. `cli._analyse` takes a `gate` flag, which `_check` sets when `--stage` is
given, and with it sets a new `Finding.escalate` flag on each such result that has a stage, before `plan.statuses`
runs, so the stage's recorded status, `reasons.errors` and run header count the error. `Finding.level` turns the flag
into `error` at any position but `ahead`.

**Files:**

- Modify: `packages/earnest/src/earnest/structural.py` (a `Needs:` line still names `impl`; `index.py`'s tag
  grammar is left for Task 15 to delete whole), `packages/earnest/src/earnest/reporter.py` (the
  `earnest/coverage-untaken` rule, level `note`; `Finding.escalate`, `error` under `--stage`),
  `packages/earnest/src/earnest/plan.py` (`_gap_stage` also places `earnest/coverage-untaken`),
  `packages/earnest/src/earnest/cli.py` (`_analyse` takes a `gate` flag, set by `_check` under `--stage`, and sets `escalate` on each placed result before `plan.statuses`), `packages/ai-dlc/src/ai_dlc/plan.py`, the fixtures and tests in the table, `docs/design/01-logic-design.md`
  (the `impl` edge and the Out-of-task rule), `.claude/skills/verify-earnest/` (any `impl` example), and the three
  documents that state the behaviour this task ships, so v1 never holds code its docs contradict (Task 16 is outside v1):
  `docs/superpowers/plans/2026-11-20-aidlc-fork.md` (row 1 and its Known limits: a dirty tree with no map, or with a
  cached map of `HEAD` that its added lines are not in, fails the gate of the stage `plan._locate` places the result at, normally the stage that produces a skipped need, decision 26
  amended; results placed at no stage stay note), `CLAUDE.md` (Architecture: for `ai-dlc`, a dirty tree with no map
  checks without coverage, with a summary note and one `earnest/coverage-untaken` result per skipped need,
  note-level on a plain check and error-level (exit 1) in the `--stage` run of the stage `plan._locate` places the
  result at, normally the producing stage), and `docs/design/03-implementation-plan.md` (item 9 states that an
  `ai-dlc` dirty tree with no map skips its coverage-derived needs with one `earnest/coverage-untaken` result each,
  and its tail "error-level under `earnest check --stage` (item 19)" is unqualified: reword it to "error-level in
  the `--stage` run of the stage `plan._locate` places the result at, normally the producing stage (code-generation)
  through `_gap_stage`, otherwise the stage from `_file_stage` or `_delivered_stage`, so that stage's gate and its
  approve re-run cannot pass without coverage; results placed at no stage stay note (item 19)").

- [ ] **Step 1: Write the failing tests**: in `test_structural.py`, `test_req_implemented_by_coverage` and
      `test_req_without_covered_code_lacks_impl` and `test_untaken_coverage_raises_no_impl_gap` (the same index with
      `coverage_taken=False`: no `earnest/gap` with `child == "impl"` for an unmet need, and one
      `earnest/coverage-untaken` result for it, while a met `impl` need raises neither); in `packages/ai-dlc/tests/unit/test_cli.py`,
      `test_untaken_coverage_raises_no_impl_gap` (an uncommitted `seeded-change` edit, no map: no `earnest/gap` result
      for an `impl` need, one SARIF result with `ruleId` `earnest/coverage-untaken` and `level` `note` per `impl`
      need, and exit 0 on a plain check) and `test_dirty_new_requirement_with_cached_map_is_untaken` (decision 26 extended: a committed `seeded-change` checked
      once, then an uncommitted new requirement in its requirements file and new code under `src/`, `take_map`
      monkeypatched to fail the test: the summary holds `coverage map of HEAD, the work tree differs`, no
      `earnest/gap` result for the new requirement's `impl` need, one `earnest/coverage-untaken` result for it at
      `level` `note` and exit 0 on a plain check, and `level` `error` with exit 1 under `--stage code-generation`; a
      requirement whose `impl` need `HEAD`'s map meets raises no such result) and `test_untaken_coverage_fails_under_stage` (the same edit under
      `earnest check --stage code-generation`, the stage that produces `impl`: each `earnest/coverage-untaken` result has
      `level` `error`, the run exits 1, and the assessment's `reasons.errors` in the run header is non-zero, decision 26
      amended; and `test_untaken_coverage_scoped_to_producing_stage` (the
      same edit under `earnest check --stage requirements-analysis`: no `earnest/coverage-untaken` result is
      reported, `plan.scoped` having dropped it, and the run exits 0), and
      `test_untaken_coverage_unplaced_is_note` (an uncommitted edit of a requirement file no intent owns, whose
      requirement no task delivers, no map, under `--stage requirements-analysis`: `plan._locate` gives the
      `earnest/coverage-untaken` result no stage, so it is present, `plan.scoped` keeping a result with no stage, at
      `level` `note`, and the run exits 0), and `test_untaken_coverage_delivered_is_gated_at_task_stage` (the same
      unowned file, but a task's `Delivers:` names its requirement: `_delivered_stage` places the result at that
      task's stage, `code-generation`, so `--stage requirements-analysis` reports none and exits 0, and `--stage
code-generation` reports it at `level` `error` and exits 1), and
      `test_untaken_coverage_file_stage_is_gated` (two intents, A whose route has `code-generation` and B whose route has
      none; B's frontier is at or past `requirements-analysis`, so its position is not `ahead`; an uncommitted edit of
      a requirement in B's `requirements-analysis` file, no map, no task delivering it: `_gap_stage` finds no stage
      producing the child in B's route, so `_file_stage` places the `earnest/coverage-untaken` result at B's
      `requirements-analysis`. The runs name the intent, since `--stage` without `--intent` exits 2 with two intents:
      `--intent B --stage requirements-analysis` reports it at `level` `error` and exits 1, and `--intent A --stage
code-generation` reports no result with B's uri or subject, `plan.scoped` dropping it, while a plain `earnest
check` reports it at `level` `note`, so the absence is the scope, not an absent result. The untaken map applies
      to the whole check, so A's own coverage-derived needs are skipped too; the fixture gives A no requirement with
      a coverage-derived need, which makes A's run exit 0, and the test asserts that exit as well), and
      `test_untaken_coverage_ahead_is_note` (the same edit under `--stage code-generation` while the plan's frontier
      sits at an earlier stage: each result is present with `level` `note`, position `ahead`, and the run exits 0));
      in `packages/earnest/tests/unit/test_reporter.py`, `test_escalate_level` (an `earnest/coverage-untaken`
      `Finding` with `escalate` at position `current` has `level` `error`; at `ahead` it is `note`; unflagged it is `note`); in `packages/ai-dlc/tests/unit/test_plan.py`,
      `test_dsn_done_by_driver_coverage` (decision 12) and `test_out_of_task_by_coverage` (a changed line covered by
      a delivered requirement's test is in task; one covered only by another requirement's test is out of task).
- [ ] **Step 2: Run to see them fail**: the two `uv run pytest ... -k` commands, one per package. Expected: FAIL.
- [ ] **Step 3: Implement, delete the `[impl->...]` tags from the fixtures, and re-derive every changed
      expectation** as in Task 12 Step 3.
- [ ] **Step 4: Verify no `impl` tag is left**

Run: `grep -rn "impl->" packages/ai-dlc/tests/fixtures packages/earnest/src packages/ai-dlc/src; echo $?`
Expected: no output, `1`.

- [ ] **Step 5: Run the gate.** `rtk proxy make test; echo $?` at the root, and the `verify-earnest` skill's
      `check` feature. Expected: `0`; the skill's results differ from Task 3's only where the table above says.
- [ ] **Step 6: Update the three documents of Files** (M7 row 1 and Known limits, the `CLAUDE.md` Architecture note,
      `03` item 9), then run `LINT_FILE=<path> make lint-file; echo $?` for each. Expected: `0` each.
- [ ] **Step 7: Commit** with `refactor: ai-dlc derives implementation from coverage and drops impl tags`.

Oracle: the new unit cases; `seeded-change`'s SARIF re-derived from its coverage map. Exit command: `rtk proxy
make test; echo $?` prints `0`.

### Task 14: `ai-dlc` requirements bind to BDD scenarios; the test tags go

Model: `sonnet` for the code; its review on `opus` (it changes what "tested" means in every AI-DLC check, and it is
the only check on the re-derived expectations).

Decision 15. The binding is the core's: `features.scan`, the `bdd_items` map Task 12's `collect` already records,
and `features.tests_of`. The AI-DLC title rule (decision 17): a `.feature` whose stripped `Feature:` title is an
AI-DLC id of a `req` or `feat` (`Feature: req~rate-limit~1`) binds that item, and every scenario under it is one
test of it. `index.build_index(sources, scenarios=...)` turns each scenario it is given into the `Link`s the tag on
it gives today: owner none, the title's id as target, the `.feature` path and `Scenario:` line as its place, and as
its region the scenario's block (its line to the line before the next scenario of the file, or the file's last
line). The type is `stest` for a `feat`, and for a `req` one link per test tier its needs name, `utest` by default
(decision 18). The title is parsed by the id grammar of id lines and key lines (`index.ID_ENTRY`, near-miss place
`id`), which Task 15 keeps, so an old revision gives `earnest/outdated`,
a misspelt id `earnest/near-miss` and a malformed id its id-format finding (`01`, line 1092), each at the `Feature:`
line; a title that is no id binds nothing. `ai_dlc.cli._read` passes only scenarios that ran:
`[s for s in features.scan(root, files) if features.tests_of(coverage, s)]`, so a bound scenario no step module
collects gives no link and its item's test need is unmet (OpenSpec's Review Focus 2, the same rule). `utest`,
`itest` and `stest` tags are deleted from every fixture here, as `impl` tags were in Task 13; the tag grammar itself
goes in Task 15 (decision 19), which is outside v1. So that v1 does not ship two binding paths, `ai_dlc.cli._read`
also hands `adapters.scan` only the `.md` paths of `files`: no `.py`, `.ts` or `.feature` tag reaches the index, a
leftover tag gives no link and no finding, and a tagged line that no bound scenario runs is not implemented.
`Needs:` keeps the names.

What breaks when the test tags go, and how each is re-derived:

| What reads a test tag today   | Where                                                                                                                                                                                                                                                              | Re-derived as                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Test needs and trace levels   | `structural.DEFAULT_NEEDS` (`req`: `utest`; `feat`: `stest`), `structural.needs`, the trace levels (`structural.py:68`)                                                                                                                                            | unchanged code: the links now come from bound scenarios                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| Cover hints                   | `structural._COVER_HINTS["utest"/"itest"/"stest"]`, `structural.py:23-28`, and Task 13's `impl` hint                                                                                                                                                               | "write a `.feature` titled `Feature: {id}` with a scenario that verifies it" for each test tier; `impl`: "no bound scenario of it runs any code: bind a scenario that exercises its code"                                                                                                                                                                                                                                                                                                                                                        |
| The judge's `tested` question | `judge.KINDS["tested"]`, `judge.regions`, its cache key (`region_hash`)                                                                                                                                                                                            | the bound scenarios' blocks (Gherkin only; Known costs); every `tested` cache key changes                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Task 12's requirement tests   | `impact.covered_regions` input: tag node ids by `impact._node_ids`                                                                                                                                                                                                 | `features.tests_of` of the req's bound scenarios                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Evidence test selection       | `impact.tagged_tests`, `_test_tags`, `_req_keys` (`impact.py:269-287`), mutmut's per-requirement tests                                                                                                                                                             | `_test_tags` yields each binding `Link` with `features.tests_of` of its scenario, so `impact.evidence` gains a `coverage: Coverage` argument; `_node_ids` and its `ast` scan go                                                                                                                                                                                                                                                                                                                                                                  |
| Evidence findings             | `impact._test_findings` (failing tagged test at its tag), `evidence`'s "the untagged test ... fails"                                                                                                                                                               | at the failing scenario's `Scenario:` line; the message reads "the test ..., bound to no requirement, fails"                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Impact fallback               | `impact.select`: a line the baseline map never saw selects the tests whose tags name what its tag region names                                                                                                                                                     | no tag region is left after Task 13, so a line the baseline map never saw selects the tests whose contexts in the map of `HEAD` (decision 13) cover it, and the requirements whose `covered_regions` hold it; a line neither map saw selects the full suite, degraded, as today                                                                                                                                                                                                                                                                  |
| Stage counting and placement  | `plan.py:939-951` (`stest` links count as open tasks), `plan.py:1003` (`stest_lines` place a finding at Build and Test)                                                                                                                                            | unchanged code: the `stest` links are the bound `feat` scenarios, at their `Scenario:` lines                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Stage item types              | `plan.py:831` (`code-generation` allows `utest`, `itest`, `stest`)                                                                                                                                                                                                 | the three leave the set with `impl`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Tag grammar tests             | `packages/earnest/tests/unit/test_index.py`, `test_impact.py`, `test_judge.py`, `test_structural.py`, `test_adapters.py`, `tests/unit/adapters/test_{python,typescript,gherkin}.py` (12 to 22 tag occurrences each, grep of 2026-11-27, the `impl` ones Task 13's) | a case that asserts only what a scanner extracts is unchanged; a case that builds a test link from a tag builds it from `scenarios=`; a case that tests the tag grammar itself stays until Task 15 deletes it                                                                                                                                                                                                                                                                                                                                    |
| `ai-dlc` tests                | `tests/integration/test_seeded_change.py` (10), `test_check.py` (3), `tests/features/trace_check.feature` (3), `tests/unit/test_plan.py`, `test_cli.py`, `tests/steps/test_task_change.py`, `test_evidence_check.py`                                               | each expectation at a tag line moves to the binding's `Feature:` or `Scenario:` line, re-derived as in Task 12 Step 3                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Fixture `seeded-change`       | `tests/test_auth.py` (3 `[utest->...]`), and the `evidence/` and `evidence-units/` overlays' `tests/test_auth.py`                                                                                                                                                  | `tests/features/{rate_limit,lockout_notice,audit_log}.feature` (`Feature: req~rate-limit~1`, ...), one scenario each, and `tests/test_auth_steps.py` (`scenarios("features")`, steps making today's three assertions); the overlays write their own step modules; `change/` and `override-change/` bump `req~rate-limit~2`, so `Feature: req~rate-limit~1` is `earnest/outdated` as its tag was                                                                                                                                                  |
| Fixture `calibration-dev`     | `tests/test_meter.py` (10 `[utest->...]`)                                                                                                                                                                                                                          | ten `tests/features/<name>.feature`, one per `req`, and `tests/test_meter_steps.py`; `stub-pass.json` and `stub-fail.json` re-keyed where the `tested` cache key changes; `verdicts.json` unchanged                                                                                                                                                                                                                                                                                                                                              |
| Fixture `broken-links`        | `tests/test_auth.py` (`[utest->...]`, `[itest->...]` on `req~rate-limit~1`), `tests/sign_in.feature` (`@stest:feat~sign-in~1`, the malformed `@stest feat~sign-in~1`, `@stest:feat~Password-Reset~1`)                                                              | `tests/features/rate_limit.feature` (`Feature: req~rate-limit~1`, two scenarios) with a step module; `sign_in.feature` moves to `tests/features/`, retitled `Feature: feat~sign-in~1`, with no tag left; `password_reset.feature`, `Feature: feat~Password-Reset~1`, keeps the uppercase-name finding at its `Feature:` line; the malformed `@stest feat~sign-in~1` (`@` without `:`) has no title equivalent, so its near-miss expectation goes, the reason in the commit body (Task 15 adds the deliberate leftover tag that pins decision 19) |
| Design docs and skill         | `01`'s Item types rows `utest`/`itest`/`stest` ("tagged test", line 353), the Edges, D9; `.claude/skills/verify-earnest/`                                                                                                                                          | `01`: a bound `.feature` scenario is the test artifact; `verify-earnest`: any test-tag example becomes a bound feature                                                                                                                                                                                                                                                                                                                                                                                                                           |

**Files:**

- Modify: `packages/earnest/src/earnest/index.py` (`build_index(..., scenarios=...)`), `structural.py` (hints), `impact.py` (`_test_tags`, `tagged_tests`, `evidence`, `select`, `_node_ids`
  removed), `judge/__init__.py` (`tested` regions), `packages/ai-dlc/src/ai_dlc/{cli,plan}.py`, the tests and
  fixtures of the table, `docs/design/01-logic-design.md`, `.claude/skills/verify-earnest/`.

- [ ] **Step 1: Write the failing tests**: in `packages/earnest/tests/unit/test_index.py`,
      `test_feature_title_binds_req` (`Feature: req~a~1` over two scenarios, `scenarios=` both: two `utest` links to
      `req~a~1` at the two `Scenario:` lines, each region its scenario's block), `test_feat_title_gives_stest`,
      `test_link_tiers_follow_needs` (`Needs: impl, utest, itest`: a `utest` and an `itest` link per scenario),
      `test_old_revision_title_is_outdated`, `test_misspelt_title_is_near_miss`,
      `test_uppercase_title_gets_id_format_finding` and `test_plain_title_binds_nothing`; in `test_impact.py`, `test_evidence_tests_are_bound_scenarios`,
      `test_failing_bound_scenario_is_found_at_its_line` and `test_select_unseen_line_uses_head_map`; in
      `test_structural.py`, `test_untaken_coverage_raises_no_test_gap` (`coverage_taken=False`: no `earnest/gap` with
      `child` `utest`, `itest` or `stest`, Task 13's keyword now covering the test kinds too, and an `earnest/coverage-untaken` result for each, decision 26); in
      `packages/ai-dlc/tests/unit/test_cli.py`, `test_leftover_tag_is_ignored` (a committed `seeded-change`
      plus a plain test `tests/test_extra.py` under `# [utest->req~no-such~1]`, whose orphaned id gives a result at that
      line until `_read` filters: the SARIF results equal the clean check's and none is at `tests/test_extra.py`),
      `test_unrun_bound_scenario_leaves_the_need_unmet` (a `.feature` no step
      module collects: `earnest/gap` with the new hint) and `test_untaken_coverage_raises_no_test_gap` (decisions 23
      and 26: an uncommitted edit, no map: no test-need `earnest/gap`, one `earnest/coverage-untaken` SARIF
      result per test need, `level` `note` and exit 0 on a plain check, `level` `error` and exit 1 under
      `earnest check --stage` of the stage that produces that test need, decision 26 amended; and the same edit under
      an earlier stage's `--stage` exits 0; a new `.feature` scenario added uncommitted over a cached map of `HEAD`
      gives the same results, decision 26 extended).
- [ ] **Step 2: Run to see them fail**: `cd packages/earnest && uv run pytest tests/unit/test_index.py
tests/unit/test_impact.py tests/unit/test_structural.py -k "title or tier or bound or unseen or untaken" -v` and
      `cd packages/ai-dlc && uv run pytest tests/unit/test_cli.py -k "unrun or untaken or leftover_tag" -v`. Expected: FAIL.
- [ ] **Step 3: Implement (`_read` passes `adapters.scan` only `.md` paths), rewrite the fixtures as the table says,
      and re-derive every changed expectation** as in
      Task 12 Step 3, from the map of each rewritten fixture commit; an expectation the bindings cannot explain is a
      bug, not a new expectation.
- [ ] **Step 4: Verify no tag is left in the fixtures**

Run: `grep -rnE "\[(impl|utest|itest|stest)->|@stest" packages/ai-dlc/tests/fixtures packages/ai-dlc/src; echo $?`
Expected: no output, `1`.

- [ ] **Step 5: Run the gate.** `rtk proxy make test; echo $?` at the root, and the `verify-earnest` skill's
      `check` feature. Expected: `0`; the skill's results differ from Task 13's only where the table above says.
- [ ] **Step 6: Commit** with `refactor: ai-dlc binds requirements to BDD scenarios and drops test tags`.

Oracle: the fourteen new unit cases, `test_leftover_tag_is_ignored` pinning that v1 reads no tag, the two `untaken` ones asserting the `earnest/coverage-untaken` results (note on a plain check, error under
`--stage` of the stage that produces the need, exit 0 under an earlier stage's);
`seeded-change`'s and `broken-links`' SARIF re-derived from their bindings and coverage maps; the `evidence` fixture's mutmut run attributing each killed mutant to its requirement through its
bound scenario. Exit command: `rtk proxy make test; echo $?` prints `0`.

### Task 15: Delete the tag grammar and the comment scanners

Model: `sonnet` for the code; its review on `opus` (it deletes a grammar users may still write, and it is the only
check that nothing still reads it).

**Needs M8 Task 6 as well as Task 14 (decision 24).** M8 (part of v1) no longer reads a tag: its TypeScript regions
come from the Jest half of `coverage.collect` (M8 Task 3) and its requirement-to-test links from `.feature` titles
(Task 14), so nothing reads `adapters/typescript.py` and this task deletes it with the rest; it waits for M8 Task 6
because M8's feature is red from M8 Task 2 to Task 5 and this task's gate is `make test`. A worker checks first: `grep -rn "adapters.typescript\|adapters import .*typescript" packages/*/src`
prints only the `packages/earnest/src/earnest/adapters/__init__.py` import line, which this task removes.

Decision 19. After Task 14 no method reads a tag: `ai-dlc` binds through coverage and `.feature` titles, and
`earnest_openspec` reads none. What exists only to read tags, from a grep of `packages/earnest/src` (2026-11-27):

| What goes                                                                                                                                                                                                                                                                                                         | Where                                                       | Why only tags read it                                                                                                                                                                                                                                                |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `adapters/python.py`, `typescript.py`, `gherkin.py`, whole (`scan`, `code_lines`, their tokenizers)                                                                                                                                                                                                               | 42, 77 and 59 lines                                         | `scan` gives the comment and `@` tag lines `index._tags` parses; `code_lines` feeds only `index._regions` (`index.py:293`), the tag Region rule; no other module imports them, so the adapters are empty once the grammar goes and are deleted, not left for vulture |
| `adapters/__init__.py`: the `_SCANS` rows of `.feature`, `.py`, `.ts`, `.tsx`, `.mts`, `.cts`; `_unfenced`, `_Code`; the "code with no `~`" skip in `source`                                                                                                                                                      | lines 7 and 15 to 31, 95                                    | `adapters.scan` reads `.md` only; a `.feature` reaches both methods through `features.scan` (Task 7)                                                                                                                                                                 |
| `index.py`: `COMMENT`, `GHERKIN`, `MARKDOWN`, `_BRACKET`, `_TAG_FORMS`, `_TAG_CANDIDATES`, `_tags`, the tag `_regions`, the `GHERKIN` row of `_FIXES`, `_FORMS[COMMENT]` and `_FORMS[GHERKIN]`, `Source.surface`, `Source.code_lines`, `build_index`'s surface branch, and any helper vulture then reports unused | lines 12 to 14, 40 to 76, 92 to 104, 263 to 305, 455 to 466 | every source is Markdown; a `Region` comes only from `scenarios=` (Task 14); `TYPES`, `ID_ENTRY`, `_OVERRIDE` and the id-line and key-line grammar stay, since `Needs:`, overrides and Task 14's titles use them                                                     |

**Files:**

- Delete (`git rm`): `packages/earnest/src/earnest/adapters/{python,typescript,gherkin}.py`,
  `packages/earnest/tests/unit/adapters/test_{python,typescript,gherkin}.py` (they test only the deleted modules).
- Modify: `packages/earnest/src/earnest/adapters/__init__.py`, `packages/earnest/src/earnest/index.py`,
  `packages/earnest/tests/unit/test_adapters.py` (a case scanning a `.py`, `.ts` or `.feature` file asserts it gives
  no source; the Markdown cases are unchanged), `packages/earnest/tests/unit/test_index.py` (each tag-grammar case is
  deleted; one whose id-format assertion has no id-line, key-line or title twin is rewritten as one),
  `packages/ai-dlc/tests/fixtures/broken-links/tests/features/sign_in.feature`
  (one `@stest:feat~sign-in~1` above its first scenario: the deliberate leftover tag), `docs/design/01-logic-design.md`
  (`## Grammar` loses `comment_tag`, `gherkin_tag` and the Gherkin tag-line rules; `### Near-miss` loses its
  tag-surface rows, `@` tag without `:` among them; `### Region rule` and D10 give regions from bound scenarios'
  blocks and coverage; D1 is marked superseded by decision 19; UC2 and D4 stop naming tagged code),
  `docs/design/02-structural-design.md` (the three adapters leave the tree), `README.md` (today `grep -ci tag
README.md` gives `0`; re-grep, and edit any hit), `.claude/skills/verify-earnest/` (`SKILL.md`,
  `features/{README,check-stage,plan}.md` hold tag text today: each tag example goes or becomes a bound `.feature`).

- [ ] **Step 1: Write the failing tests**: in `packages/earnest/tests/unit/test_adapters.py`,
      `test_code_files_are_not_scanned` (`a.py` holding `# [impl->req~a~1]`, `b.ts` holding `// [utest->req~a~1]` and
      `c.feature` holding `@stest:feat~b~1` above a scenario: `adapters.scan(tmp_path, ["a.py", "b.ts", "c.feature"]) ==
[]`). `ai-dlc`'s `test_leftover_tag_is_ignored` is Task 14's and stays green.
- [ ] **Step 2: Run to see them fail**: `cd packages/earnest && uv run pytest tests/unit/test_adapters.py -k
code_files -v`. Expected: FAIL.
- [ ] **Step 3: Delete, then rewrite** the modules, tests, fixture and docs of Files. `broken-links`' expected SARIF
      does not change from Task 14's: the leftover tag gives no result, which is what pins decision 19.
- [ ] **Step 4: Verify no tag grammar is left**

Run: `grep -rnE "_TAG_FORMS|_TAG_CANDIDATES|\b(COMMENT|GHERKIN)\b|code_lines|adapters import .*(python|typescript|gherkin)|adapters\.(python|typescript|gherkin)" packages/earnest/src packages/ai-dlc/src packages/earnest-openspec/src; grep -nE "comment_tag|gherkin_tag" docs/design/01-logic-design.md; ls packages/earnest/src/earnest/adapters/*.py; echo $?`
Expected: only `packages/earnest/src/earnest/adapters/__init__.py` and `packages/earnest/src/earnest/adapters/markdown.py`,
then `0`.

- [ ] **Step 5: Run the gate.** `rtk proxy make lint test; echo $?` at the root (vulture, in `make lint`, fails on any
      helper the deletion left unused), and `LINT_FILE=<path> make lint-file; echo $?` for each changed `.md`.
      Expected: `0` each.
- [ ] **Step 6: Commit** with `refactor: delete the comment-tag grammar and the comment scanners`.

Oracle: `test_code_files_are_not_scanned`, Task 14's `test_leftover_tag_is_ignored` still green and `broken-links`' unchanged SARIF with
its leftover tag. Exit command: `rtk proxy make test; echo $?` prints `0`.

### Task 16: The exit gate

Model: `haiku` for the commands; the pre-PR review per its skill.

**Files:**

- Modify: `CLAUDE.md` (Build: three sub-projects and their commands; Architecture: one paragraph on the one
  `earnest` command and its method detection, one on the BDD binding both methods share, and the note that
  `earnest check` takes a coverage map when none is cached; on a dirty tree without one it exits 2 for OpenSpec, and
  it checks a dirty tree against `HEAD`'s map with the summary note; the `ai-dlc` no-map behaviour is already there
  from Task 13), `docs/design/03-implementation-plan.md` (M9 status; item 9's `earnest/coverage-untaken` wording
  is Task 13's), this plan (status line). The M7 plan's row 1 and Known limits are Task 13's too.

- [ ] **Step 1: Check the dependency graph, that no tag reaches OpenSpec and that the warning filter is in every
      package.**

Run: `grep -rnE "^\s*(from|import) (ai_dlc|earnest_openspec)" packages/earnest/src; grep -rnE "^\s*(from|import) earnest_openspec" packages/ai-dlc/src; grep -rnE "^\s*(from|import) ai_dlc" packages/earnest-openspec/src; grep -rnE "trace:|->req~" packages/earnest-openspec/tests/fixtures; grep -LF "PytestRemovedIn10Warning" packages/*/pyproject.toml; echo done`
Expected: only `done` (the `grep -L` lists any `pyproject.toml` without the pytest-bdd filter line).

- [ ] **Step 2: Run the whole gate.** `rtk proxy make install lint test build; echo $?` at the root. Expected: `0`.
- [ ] **Step 3: Lint the changed docs**: `LINT_FILE=<path> make lint-file; echo $?` for each changed `.md` and
      `.yml`. Expected: `0` each.
- [ ] **Step 4: Update `CLAUDE.md`, `03` (M9: DONE in code, with the date) and this plan's status line**, then
      commit with `docs: the OpenSpec package is done`.
- [ ] **Step 5: Run the `pre-pr-review` skill** on the branch, fix every critical and high finding, and report the
      findings before any push.

Oracle: the commands above. Exit command: `rtk proxy make test; echo $?` prints `0`.

## Scope paths

Copy into the milestone run's `scope.paths`:

```json
[
  "packages/earnest/",
  "packages/ai-dlc/",
  "packages/earnest-openspec/",
  "Makefile",
  ".github/workflows/ci.yml",
  ".pre-commit-config.yaml",
  ".markdownlint-cli2.jsonc",
  ".claude/skills/verify-earnest/",
  "CLAUDE.md",
  "README.md",
  "docs/design/01-logic-design.md",
  "docs/design/02-structural-design.md",
  "docs/design/03-implementation-plan.md",
  "docs/design/04-bdd-test-plan.md",
  "docs/superpowers/plans/2026-11-20-aidlc-fork.md",
  "docs/superpowers/plans/2026-11-25-typescript-evidence.md",
  "docs/superpowers/plans/2026-11-27-openspec-package.md"
]
```

## Self-review (2026-11-27, revised 2026-11-28)

- Spec coverage: decision 1 (no new concept in specs; the fixture's specs carry none), 2 and 8 (Tasks 7, 8 and 10:
  binding by title, coverage by BDD item), 3 (Tasks 5, 6, 9, 10; determinism in Tasks 9 to 11), 4 (Tasks 2 and 4),
  5 (Task 1 and its gate), 6 (the Fixture section, Task 11), 7 (Known costs), 9 (Task 4), 10 (Tasks 1 and 3; Task
  10's command tests and every Task 11 row run through `earnest.command`), 11 (Tasks 12 and 13), 12 (Task 13's
  `dsn` row and `test_dsn_done_by_driver_coverage`), 13 (`coverage.collect`'s `dirty` refusal, Task 8's
  `test_dirty_without_map_refuses`, Task 10's `test_dirty_tree_without_map_exits_2` and `test_missing_map_is_taken`,
  Task 12's map tests; runtime cost in Known costs; for `ai-dlc` narrowed by decision 23), 14 (Task 1's command definition, Task 3's `test_both_exit_2`), 15 (the
  core binding modules of Tasks 7 and 8, Task 14 and its breakage table), 16 (one rule in `coverage.collect`, Task
  8's `test_dirty_with_cached_map_reads_head`; Task 10 and Task 12 only pass their "dirty" paths and print
  `coverage.note`, pinned by each one's `test_dirty_tree_with_cached_map_checks`; Task 10's
  `test_dirty_added_lines_wait_for_the_commit` pins its cost), 17 and 18 (Task 14's title and tier rules and their
  unit cases), 19 (Task 14's `_read` filter and `test_leftover_tag_is_ignored`; Task 15, its deletion table,
  `test_code_files_are_not_scanned` and its grep exit check), 20 (Task 10's rule 1 and its capability-folder unit cases, the Fixture's
  `tests/features/lockout/` layout, `c12-no-capability-folder`, Known costs), 21 (Known costs' dirty-tree row, Task
  10's `test_dirty_added_lines_wait_for_the_commit`), 22 (Task 1's command definition, Task 3's `METHODS`), 23
  (`collect`'s `refuse_dirty`, Task 8's `test_dirty_without_map_is_empty_when_not_refused`, Task 12's `_read`
  passing `refuse_dirty=False` and `test_dirty_tree_without_map_checks_without_coverage`, Task 10 keeping the
  default; Known costs), 24 (Task order's interleaved table, Task 4's precondition on M8 Task 1, Task 15's need of M8
  Task 6, Known costs' v1 row; the M8 plan carries the rest), 25 (Task 9's `check_version`, Known costs), 26 (Task
  13's `reporter.RULES` entry and `test_untaken_coverage_raises_no_impl_gap` cases, Task 14's
  `test_untaken_coverage_raises_no_test_gap` cases, Known costs). Every seeded case
  is a row of Task 11; the user's six replacement cases are `c8-untested-scenario`, `c4-removed-bound`,
  `c10-renamed-old-header`, `c12-no-capability-folder` (it replaced the ambiguous-header case, decision 20), `c11-unit-only` and the clean control `c0-clean`.
- No tag anywhere: no rule, type or test of `earnest_openspec` reads a comment, marker or docstring; the
  trace-comment grammar, `tags.py`, `Tag`, `unbound-tag` and the core's `node_ids` rename are gone; Task 16 Step 1
  greps the fixture for any tag. `ai-dlc` reads no tag after Task 14 (its `_read` scans Markdown only, pinned by `test_leftover_tag_is_ignored`), and Task 15 deletes the core's tag grammar and
  the three comment scanners, so no tag is read anywhere; one deliberate leftover tag in `broken-links` pins that it
  is ignored (decision 19, Known costs).
- One mechanism, two title rules: `features.scan`, `bdd_items`, `coverage.collect` and `features.tests_of` are the
  core's and both packages call them; only the title rule differs (OpenSpec header and scenario titles, Task 10;
  AI-DLC id titles, Task 14), because an AI-DLC item has no title and no scenarios. Task 14 converts a binding into
  the `Link` a tag gave, so resolution, trace levels, judge and evidence need no second code path.
- pytest-bdd warnings: every package carries the core's `filterwarnings` ignore line and the `pytest>=9,<10` pin
  (Global Constraints; Tasks 2, 4 and 7), and Task 16 Step 1 checks it; no broader filter is added.
- One addition the decisions did not list: `openspec/missing-target`, because `validate --strict` exits 0 on a
  MODIFIED of a missing requirement (Measured facts), so "fails `openspec validate`" alone would pass `c3`. It is the
  one item Task 1 Step 4 still presents at the gate.
- Types: `Scenario`, `Requirement`, `Delta`, `Change`, `Store` (Task 5), `Box` (6), `FeatureScenario` (7),
  `Coverage` (8), `Issue` (9) and `Inputs`, `Binding`, `Outcome`, `Finding` (10) are used with the same names and
  fields throughout; `FeatureScenario` and `Coverage` live in the core (`earnest.features`, `earnest.coverage`);
  Task 8's `(path, line)` BDD key is Task 7's `FeatureScenario.path` and `.line`.
- Scope paths: unchanged by decisions 20 to 22 (the moved `.feature` files and `c12`'s overlay are under
  `packages/earnest-openspec/`); `README.md` added for Task 15; Tasks 3, 7, 8 and 12 to 15 otherwise touch only paths already listed
  (`packages/`, `.claude/skills/verify-earnest/`, `docs/design/01-logic-design.md`,
  `docs/design/02-structural-design.md`); Task 12 also edits `docs/design/04-bdd-test-plan.md`, now listed.
- Open: none; no task carries an unconfirmed answer. Q14 to Q17 are decisions 23 to 26 (2026-11-28), Q10 to
  Q13 decisions 16 to 19 and the Task 1 gate items decisions 20 to 22 (2026-11-27). The one question
  decision 24 raised, the TypeScript BDD runner, is the M8 plan's Q1, DECIDED (user, 2026-11-28): jest-cucumber; it
  holds nothing. The pin location is one file in both plans and `03`: `packages/earnest/package.json`. Decision 20 retired the header-ambiguity use of `ambiguous-binding`, which now
  covers only two scenarios of one title in one requirement copy (Review Focus 3), and added `unscoped-binding`, so
  `RULES` has ten names.
