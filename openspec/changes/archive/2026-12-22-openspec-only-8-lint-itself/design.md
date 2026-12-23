# Run Earnest on this repository

## Maps to

[Lint as the linter](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d3) and
[lint from the top folder](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#l4). This change adds one
point to the first: the repository lints [an open change applied to main](#decisions). It adds the script to the
[file tree](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree). An editor hook stays a future
direction.

## Structure

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Lint the repository | `scripts/lint-specs.sh` (new) | Folders `openspec/changes/*/specs` that hold a `spec.md` | Summary and findings on stderr, exit 0 or 1 | Reads |
| `make lint-specs` (new) | `Makefile` | None | The script's output, nonzero on failure | Reads |
| `make lint` | `Makefile` | None | Gains `lint-specs` | Reads |
| Hook `earnest-lint` (new) | `.pre-commit-config.yaml` | Every commit | Runs `make lint-specs` | Reads |
| Step in the job `lint-python` | `.github/workflows/ci.yml` | Every push and pull request | Runs `make lint-specs` | Reads |

Tests, under `packages/earnest/tests/`: `features/self_lint.feature`, `steps/test_self_lint.py`,
`integration/test_self_lint.py` and `self_lint_support.py` (all new). Docs: `README.md` and the `verify-earnest` skill.

## Runtime

### Lint main, or each open change

[earnest-scn-152](specs/self-lint/spec.md#scenario-earnest-lint-passes-on-this-repository-and-fails-on-a-copy-with-a-broken-id),
[earnest-scn-153](specs/self-lint/spec.md#scenario-each-kind-of-broken-link-fails-at-its-file-and-line),
[earnest-scn-154](specs/self-lint/spec.md#scenario-a-commit-that-breaks-a-link-is-stopped),
[earnest-scn-155](specs/self-lint/spec.md#scenario-the-ci-workflow-fails-on-a-broken-id) and
[earnest-scn-156](specs/self-lint/spec.md#scenario-a-finished-change-passes-before-its-archive-and-a-broken-one-fails).

```mermaid
sequenceDiagram
    participant X as "make lint, pre-commit or CI"
    participant M as "make lint-specs"
    participant S as "scripts/lint-specs.sh"
    participant E as "earnest.cli.main"
    X->>M: run
    M->>S: run
    alt Open changes have spec deltas
        loop Each of them
            S->>E: lint --change=NAME
            E-->>S: summary on stderr, exit code
        end
        S->>E: lint
        E-->>S: summary on stderr, of which only the ID and block errors on main count
    else None
        S->>E: lint
        E-->>S: summary on stderr, exit code
    end
    S-->>M: 1 if any lint failed, else 0
    M-->>X: nonzero on failure
```

## Layer review

Approved (Claude under owner delegation, 2026-12-22)

| Layer crossed | What it adds |
| --- | --- |
| Hook or CI step to `make lint-specs` | One name for the command, so that no caller can drift from the others |
| Make to the script | The choice of scope, a loop too long for a recipe |
| Script to `earnest lint` | The process boundary. The script drops the SARIF log and joins the exit codes |

## Decisions

- **Apply each open change.** Linting main alone was tried on this change: with its tests written, `earnest lint` gives
  11 `earnest/orphaned` errors until the archive. Every build change would block its own commits and turn CI red
  before it can meet the definition of done. The selection is by folder, so nobody has to name a change. It beat a
  `CHANGE` variable, which CI could not set.
- **With an open change, main is linted alone too.** A `MODIFIED` block replaces main's block in memory, so a broken ID
  or statement on main would pass. Only `near-miss`, `no-id`, `duplicate`, `other-project`, `no-statement` and
  `no-scenario` errors under `openspec/specs/` count from this run, because the change's tests are orphaned in it.
- **Several open changes are linted one at a time**, because `--change` takes one. The tests of one are errors in the
  run of the other. That matches the rule to propose one build change at a time.
- **The hook always runs.** pre-commit hands a hook no deleted file, so a filter on file type would skip a commit that
  only deletes a test.
- **The step sits in `lint-python`**, the job that already installs the package. A job of its own would install it again.
- **Drop the SARIF log.** The summary has the rule, file and line of each finding. A log on stdout would bury them.
- **Tests use copies.** They run the real Make target, hook and CI step in copies of the repository, with the installed
  environment and no network. The CI step runs from the parsed workflow, not on GitHub's runner.

## Risks

- A finding that depends on a requirement the open change replaces shows only in the changed text. The archive
  replaces that text in main too.
- An open change with an unticked task may leave links pending, which exits 0. Archiving or finishing it ends that.
- A person who has not installed the pre-commit hook, or commits with `--no-verify`, meets the error in CI.
- Two open changes that both have tests fail each other. Only one change at a time can have tests.
- A tag that names a pending or planned ID can pass while a change is open.
- The hook lints the working tree, not the staged files, so a commit can differ from what it checked. CI is the backstop.
- There are no open questions.
