# Proposal

Part of [openspec-only-0-design](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md), as change 2 of its
[Change sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

Depends on: openspec-only-1-remove-ai-dlc

## Why

earnest asks Git which files to read, which commit it is on and what changed since an override was written. So a project
has to be a Git repository with a commit before earnest can check it, and whoever writes an override has to look up a
commit first. The files on disk answer all of this.

## What Changes

- **BREAKING**: earnest checks the folder it runs in. Today it finds the top of the Git repository from any subfolder.
- **BREAKING**: earnest walks that folder itself and leaves out fixed folders, such as `node_modules`. Today it leaves out
  what Git ignores.
- **BREAKING**: an override names a fingerprint of the code or tests it was written for, in place of a commit. The judge's
  finding prints the fingerprint to copy.
- **BREAKING**: the report and the saved evidence no longer name a commit or say whether files changed.

## Who it is for

The repo maintainer, the coding agent and the CI pipeline, as the
[design change](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) defines them.

## Success criteria

This change is a removal and serves none of the design change's criteria by itself. It is done when the checks give their
results from the files on disk, and an override still holds until its code or tests change.

## Scope

- The folder walk, for the check and for the temporary copy that the evidence run uses.
- Overrides with a fingerprint, in the present form of requirement IDs.
- The tests, fixtures and guidance that mention commits.

## Future directions

Change 3 reads the requirements from `openspec/`, and then earnest says so when the folder it runs in holds no specs. Until
then it checks whatever folder it is started in.

## Exit scenario

"An override whose code has changed is reported, and both verdicts show", in the capability `judge-check`. From
`packages/earnest`:

```bash
uv run pytest tests/steps/test_judge_check.py -k an_override_whose_code_has_changed
```

Specs approved (user, 2026-12-03)

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `trace-check`: which files of the project folder the check reads
- `judge-check`: an override holds for a fingerprint, which the judge's finding prints

## Impact

- **Code**: in `packages/earnest/src/earnest/`, `git.py` is deleted. `adapters/__init__.py` walks the folder. `judge/` and
  `index.py` read fingerprints, `evidence.py` copies the walked files, and `cli.py` and `reporter.py` lose the commit.
- **Tests**: the fixtures are plain folders, without commits. `test_git.py` is deleted.
- **Guidance**: `CLAUDE.md` and the `verify-earnest` skill drop the steps about commits.
- **Users**: an override that names a commit no longer holds, and is reported. The judge's finding prints the fingerprint to
  put in its place. A script that reads the commit from the report, or starts earnest in a subfolder, has to change.
