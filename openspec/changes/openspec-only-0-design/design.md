# Design

Earnest checks the main OpenSpec requirements from the project root, optionally with one selected open change.
Lint checks files. Check measures each required test before judging, reusing verdicts or mutating code.
A separate supervisor requires a timely run and independently validated outputs. The capacity example also
requires a validated contract, checked proof and passing behavioral tests.

Revised on 2026-12-07 (user decision): earnest never tags code. A requirement's code is the lines that its tests run, from
per-test coverage, which restores the decision of PR #41 ([D17](design/architecture.md#d17)). Change 9 becomes
`openspec-only-9-code-from-coverage` and comes before changes 5 to 8.

Revised on 2026-12-05 after the review of change 4: IDs lose the revision, `earnest lint` and `earnest check` are two
commands, the judge is part of `earnest check` and finds changed text itself, and the rule against two open changes on
one requirement is dropped, because earnest does not judge how changes depend on each other. The user made these
decisions the same day.

Revised on 2026-12-06 at the Layer review of change 4 (user decision): the judge calls the spec reader for old spec text,
the prompt of the change question lives in `judge/change.txt` and the comparison with the record entry in
`judge/change.py` (the build put the question itself in `judge/__init__.py`), a changed text with an unchanged verdict still
gets a new judgement when code or tests changed, the one Git call is a batched `git cat-file --batch` in `specs.py`, and
the assessment record is committed to the repository.

Revised again on 2026-12-05: the old text of an edited spec comes from Git, and the record keeps no spec text. The
record keeps the judged code and test regions and, per requirement, the commit of the spec it judged. The user decided
this the same day.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | What has to work and for whom? | approved (user, 2026-12-20) |
| [design/architecture.md](design/architecture.md) | Which components make each decision? | approved (user, 2026-12-20) |
| [design/structure.md](design/structure.md) | Where does each responsibility live? | approved (user, 2026-12-20) |
| [Change sequence](#change-sequence) | What must each change prove before the next? | approved (Astra under owner delegation, 2026-12-21 UTC) |

The first three decisions cover the agreed product and structure. The sequence records a delegated engineering
decision. Implementation evidence, independent review and release authorization are separate.

## Key decisions

- [Read the specs](design/architecture.md#d1) and [apply one selected change](design/architecture.md#d16).
  Keep [IDs stable](design/architecture.md#d5) and [allocate them once](design/architecture.md#d11).
- [Match both sides of a scenario](design/architecture.md#d2) and [keep required tests mandatory](design/architecture.md#d8).
  [Pending links](design/architecture.md#d4) guide authors without satisfying an obligation.
- [Separate lint from execution](design/architecture.md#d3). [Measure the lines each test runs](design/architecture.md#d17).
  [Skip nested projects](design/architecture.md#d6) and [use Git for prior spec text only](design/architecture.md#d9).
- [Judge a requirement with its scenarios](design/architecture.md#d7) using the [configured judge](design/architecture.md#d12).
  Check [compatible verdicts](design/architecture.md#d13), [changed obligations](design/architecture.md#d14)
  and [override fingerprints](design/architecture.md#d10) against [saved inputs](design/architecture.md#d15).
- [Validate outputs independently](design/architecture.md#independent-completion) and
  [check the capacity counter](design/architecture.md#capacity-counter) on the actual definition.

## Change sequence

Propose one eligible build change at a time. Arrows require dated archives. The final node combines the terminal
branches on the same revision. Green marks archived changes. A passing exit is one of the
[seven completion conditions](/openspec/config.yaml).

```mermaid
flowchart TB
  c1["1 · Retire AI-DLC"]
  c2["2 · Optional Git"]
  c3["3 · Main specs"]
  c4["4 · Lint and check"]
  c5["5 · One open change"]
  c6["6 · BDD links"]
  c7["7 · Judge scenarios"]
  c8["8 · Self-lint"]
  c9["9 · Coverage baseline"]
  c10["10 · Fresh evidence"]
  c11["11 · Jest attribution"]
  c12["12 · Coverage losses"]
  c13["13 · Claude Code"]
  c14["14 · Local completion"]
  c15["15 · Remote cancellation"]
  c16["16 · Contract validation"]
  c17["17 · Checked proof"]
  finish["Whole-project verification"]
  c1 --> c2
  c1 --> c3
  c3 --> c4
  c9 --> c5
  c10 --> c5
  c5 --> c6
  c9 --> c7
  c10 --> c7
  c2 --> c8
  c6 --> c8
  c9 --> c8
  c4 --> c9
  c9 --> c10
  c10 --> c11
  c6 --> c12
  c11 --> c12
  c7 --> c13
  c6 --> c14
  c7 --> c14
  c14 --> c15
  c4 --> c16
  c16 --> c17
  c14 --> c17
  c8 --> finish
  c12 --> finish
  c13 --> finish
  c15 --> finish
  c17 --> finish
  classDef archived fill:#dcfce7,stroke:#15803d,color:#14532d
  class c1,c2,c3,c4,c5,c6,c7,c8,c9,c10,c11,c12,c13,c14,c16,c17 archived
```

Change 8 runs `earnest lint` on this repository through Make, pre-commit and CI. An open change is linted applied
to main, because its tests name IDs that main lacks until the archive. The CI step ran in tests from the workflow file.
Change 9 verified coverage discovery and per-requirement mutation checks. Change 10 established the
shared evidence check for changes 5, 7 and 11. Each required case must pass with current measurements
before judgement, verdict reuse or mutation. Change 7 added all current scenarios to the judge’s
questions. When an override expires, the judge’s verdict determines the requirement’s trace level.
Change 11 measured each Jest case against original TypeScript lines and challenged each requirement with
its own cases. The exit ran with real Jest packages, which CI does not have.
Change 12 reported untested code and the coverage lost with a removed scenario, apart from other gaps.
Neither finding changes the exit code, and the judge in its exit scenario was an offline stub.
Change 14 checked fresh local attempts against the independent asset validator with an offline judge.
The repeated correct delivery measured the tests again and made no new judge request.

Change 16 validated and froze the capacity contract. In change 17, Lean checked the actual counter.
Withholding a required test left completion unverified even with a valid proof.
Change 15 must independently verify remote termination.
Recheck the integrated candidate after all branches join and archive this design last.

| Change | Exit scenario | Criteria | Depends on |
| --- | --- | --- | --- |
| `openspec-only-1-remove-ai-dlc` | Every seeded broken link is a finding at its file and line | [Scope](proposal.md#scope) | none |
| `openspec-only-2-no-git` | An override whose code has changed is reported, and both verdicts show | [Scope](proposal.md#scope) | 1 |
| `openspec-only-3-main-specs` | Every broken ID and every gap in the main specs is a finding at its file and line | [SC1](proposal.md#sc1), [SC4](proposal.md#sc4), [SC5](proposal.md#sc5), [SC6](proposal.md#sc6), [SC8](proposal.md#sc8) | 1 |
| `openspec-only-4-lint-and-check` | A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again | [SC10](proposal.md#sc10), [SC11](proposal.md#sc11) | 3 |
| `openspec-only-9-code-from-coverage` | The code that a requirement's tests run is judged and broken | [SC1](proposal.md#sc1), [SC4](proposal.md#sc4) | 4 |
| `openspec-only-10-current-evidence` | Missing mandatory evidence blocks both fresh and cached judgement | [SC1](proposal.md#sc1), [SC12](proposal.md#sc12), [SC14](proposal.md#sc14) | 9 |
| `openspec-only-7-judge-scenarios` | Code that meets the SHALL statement and breaks a scenario is reported | [SC3](proposal.md#sc3), [SC11](proposal.md#sc11) | 9, 10 |
| `openspec-only-13-subscription-judge` | One valid CLI response supplies both verdicts and an unchanged repeat makes no call | [SC3](proposal.md#sc3), [SC11](proposal.md#sc11), [SC14](proposal.md#sc14) | 7 |
| `openspec-only-5-open-changes` | Archiving a finished change leaves the findings the same | [SC2](proposal.md#sc2), [SC5](proposal.md#sc5), [SC6](proposal.md#sc6), [SC14](proposal.md#sc14) | 9, 10 |
| `openspec-only-6-bdd-scenarios` | Every spec scenario and BDD scenario without its match is a finding | [SC8](proposal.md#sc8), [SC9](proposal.md#sc9), [SC12](proposal.md#sc12), [SC14](proposal.md#sc14) | 5 |
| `openspec-only-14-local-completion` | An unfinished atlas stays incomplete, a wrong one fails and a fresh correct one completes | [SC2](proposal.md#sc2), [SC14](proposal.md#sc14) | 6, 7 |
| `openspec-only-11-jest-coverage` | Two Jest cases share one original TypeScript line and each owns only its branch | [SC4](proposal.md#sc4), [SC12](proposal.md#sc12), [SC14](proposal.md#sc14) | 10 |
| `openspec-only-12-coverage-gaps` | Removing a scenario exposes only the lines that lost their final test | [SC12](proposal.md#sc12), [SC13](proposal.md#sc13) | 6, 11 |
| `openspec-only-16-capacity-contract` | Independent checks reject both permissive and overstrict counter contracts | [SC15](proposal.md#sc15) | 4 |
| `openspec-only-17-capacity-proof` | Lean verifies the actual executable counter while missing behavior evidence still blocks completion | [SC14](proposal.md#sc14), [SC16](proposal.md#sc16) | 16, 14 |
| `openspec-only-8-lint-itself` | `earnest lint` passes on this repository and fails on a copy with a broken ID | [SC5](proposal.md#sc5), [SC8](proposal.md#sc8), [SC9](proposal.md#sc9), [SC10](proposal.md#sc10) | 2, 6, 9 |
| `openspec-only-15-production-cancellation` | A restarted supervisor enforces the original deadline and confirms one cancellation | [SC14](proposal.md#sc14) and [production scope](proposal.md#scope) | 14 |

Read the change's own documents, this index, the proposal and both linked designs in a fresh session.
Paths below start at the repository root. A build proposal names the full prerequisite names, capability,
exit command and expected outcome.

| Change | Delivers | Read first |
| --- | --- | --- |
| 1 | Retired AI-DLC, calibration and their reports. Keep the trace diagnostics. | `openspec/specs/trace-check/spec.md`, `packages/earnest/tests/features/trace_check.feature` |
| 2 | Kept project reads independent of Git and tied overrides to measured content. | `openspec/specs/trace-check/spec.md`, `openspec/specs/judge-check/spec.md`, `packages/earnest/src/earnest/adapters/__init__.py` |
| 3 | Moved requirement and scenario identity into OpenSpec and located broken links at their source. | `openspec/specs/spec-lint/spec.md`, `packages/earnest/src/earnest/specs.py`, `packages/earnest/src/earnest/structural.py` |
| 4 | Separated file checks from execution and removed revision suffixes from IDs. | `packages/earnest/src/earnest/cli.py`, `openspec/specs/judge-check/spec.md`, `packages/earnest/src/earnest/judge/change.py` |
| 9 | Compare merged behavior with the named exit. Show tagged pytest tests reaching untagged production lines. Locate missing tests and no-code gaps at the requirement and a surviving mutation at its line. An expected CLI exit 1 can make a negative BDD test pass. | `openspec/specs/evidence-check/spec.md`, `packages/earnest/tests/features/evidence_check.feature`, `packages/earnest/src/earnest/coverage.py`, `packages/earnest/src/earnest/evidence.py` |
| 10 | Bind required cases independently of reported outcomes. Confirm shared and distinct Python lines. Detect a passing case with no production hits even when a sibling reaches the code. Stop before fresh judgement, reuse and mutation when mandatory evidence fails. Migrate compatible history atomically. | `packages/earnest/src/earnest/cli.py`, `packages/earnest/src/earnest/reporter.py`, `packages/earnest/src/earnest/evidence.py`, `packages/earnest/src/earnest/coverage.py` |
| 7 | Evaluate the statement and every scenario together. Retain verdicts for wording alone with unchanged code and tests. Judge new demands in full and changed regions by diff. Check overrides by fingerprint. Show both verdicts when a changed fingerprint invalidates an override. Removing scenario text alone can preserve a verdict. Removing its matching test changes the inputs. | `openspec/specs/judge-check/spec.md`, `packages/earnest/src/earnest/judge/__init__.py`, `packages/earnest/src/earnest/judge/change.py`, `packages/earnest/src/earnest/judge/prompt.txt` |
| 13 | Retire the SDK route and align the package and lockfile. Use an offline CLI process fixture through Earnest’s real entry point. Require one validated verdict pair and no automatic retry on refusal, timeout or malformed response. Missing or different reported model identity alone cannot invalidate a valid pair. | `CLAUDE.md`, `packages/earnest/src/earnest/judge/__init__.py`, `packages/earnest/tests/features/judge_check.feature`, `packages/earnest/pyproject.toml` |
| 5 | At the project root, `earnest lint` and `earnest check` gain `--change <name>` (new). Apply one change to main. Preserve IDs and unaffected requirements. Verify first additions without a baseline. Invalid selections, missing targets, conflicting edits and lost IDs must return nonzero with source diagnostics. | `openspec/specs/spec-lint/spec.md`, `packages/earnest/src/earnest/specs.py`, `packages/earnest/src/earnest/structural.py`, `packages/earnest/tests/integration/test_openspec_cli.py` |
| 6 | Match each spec scenario to exactly one BDD scenario by stable ID and matching title. Locate missing, duplicate, ambiguous and orphan links in both directions at the file and line. Credit BDD coverage to the parent requirement. Required unit and integration tests remain mandatory. | `openspec/specs/spec-lint/spec.md`, `packages/earnest/src/earnest/adapters/__init__.py`, `packages/earnest/src/earnest/index.py`, `packages/earnest/src/earnest/structural.py` |
| 14 | Combine the selected Stake change, measured tests and a deadline. Bind worker, inputs, outputs and evidence to one attempt. A separate validator must reject a real fixture defect even if the worker reports success. | `packages/earnest/src/earnest/cli.py`, `packages/earnest/tests/integration/test_check.py`, `packages/earnest/src/earnest/reporter.py`, `.pi/workflows/milestone.workflow.ts` |
| 11 | Prove original TypeScript attribution before choosing Jest instrumentation. Reject missing measurements, aggregate-only reports and a real wrong branch. A surviving mutation is a finding. Compilation and runner errors cannot count as detected mutations. | `packages/earnest/src/earnest/adapters/typescript.py`, `packages/earnest/src/earnest/coverage.py`, `packages/earnest/tests/integration/test_coverage_regions.py`, `openspec/specs/evidence-check/spec.md` |
| 12 | Report gaps in both languages, including unloaded files. Remove a scenario and its BDD test in a real delta. Subtract every remaining test’s hits from comparable prior regions. Keep shared lines covered, existing gaps distinct and source unchanged. In this delta, update the change 9 exit scenario and its BDD assertion. Keep the unused function outside the notice judgement and mutation findings. Require a separate [coverage gap](proposal.md#sc13) at its file and line in every affected report. | `packages/earnest/src/earnest/coverage.py`, `packages/earnest/src/earnest/reporter.py`, `openspec/specs/evidence-check/spec.md`, `packages/earnest/tests/integration/test_coverage_regions.py` |
| 16 | Derive a candidate Lean contract. Independently record permitted, forbidden and boundary cases from the same OpenSpec text before disclosing the candidate, implementation or proof. Refer ambiguity to the maintainer. Review, validate and freeze the corrected version. | `examples/capacity-counter/openspec/specs/remaining-capacity/spec.md`, `packages/earnest/src/earnest/specs.py` |
| 17 | Generate a proof for the frozen contract. Have Lean check the theorem against the same definition the behavior tests call. Verify [each executable case](design/architecture.md#capacity-counter) and withhold one to show that a checked proof alone cannot pass. Reject missing, invalid, unfinished, unrelated and stale proofs. Record contract validation, checked proof and test execution separately. | `examples/capacity-counter/openspec/specs/remaining-capacity/spec.md`, `packages/earnest/src/earnest/reporter.py`, `packages/earnest/tests/integration/test_check.py`, `examples/capacity-counter/frozen-v1/Contract.lean`, `examples/capacity-counter/frozen-v1/validation.json`, `examples/capacity-counter/validate.py` and `packages/earnest/src/earnest/outputs.py` |
| 8 | Run file-only lint via Make, pre-commit and CI on the repository and a broken copy. For missing, malformed, duplicate or unreadable IDs and unmatched test tags, require nonzero exits with file and line. Align README, agent guidance and the verification skill. Repeat on the final tree. | `Makefile`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `.claude/skills/verify-earnest/SKILL.md` |
| 15 | Verify authenticated wake, status and idempotent cancellation on an authorized isolated worker. Require an independent terminal receipt for the same run, attempt and worker. Replayed or late events from another attempt cannot decide the result. | `.pi/workflows/milestone.workflow.ts`, `.pi/workflows/milestone.test.mjs`, `packages/earnest/src/earnest/cli.py`, `packages/earnest/src/earnest/supervisor.py` and `packages/earnest/src/earnest/outputs.py` |
