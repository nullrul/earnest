# earnest

Requirements traceability and verification for LLM-written code: requirements in OpenSpec specs, traced to code and tests, judged for earnest implementation

## Getting Started

```bash
make install  # install all dependencies
make          # full build: install + build + lint + test
```

## Usage

```bash
uv run --project packages/earnest earnest lint
uv run --project packages/earnest earnest check
```

Run a command in the project's top folder. It checks that folder.

earnest reads the requirements and scenarios of every `spec.md` below `openspec/specs/`. Each has an ID on the line under
its heading, such as `shop-req-12` for a requirement and `shop-scn-3` for a scenario. A requirement has a statement with
SHALL or MUST and at least one scenario. A test names the requirement it checks. Earnest finds the implementation from the lines that test executes.

```python
# [utest->shop-req-12]
def test_lock_out(): ...
```

A requirement needs a unit test (`utest`) by default. For a requirement covered by an integration test, write `Needs: itest`.
A finding for a missing ID gives the ID to write. A folder with no main spec and no open change exits 2.

`earnest lint` checks the files. It needs no model and writes no file. Set `EARNEST_JUDGE` to `stub:<path>` or `anthropic:<model>` for `earnest check`.
The check runs tests with per-test coverage and supplies the code each requirement's tests exercise to the judge and mutation checks.

The judge asks only about what changed. `earnest check` keeps one entry for each requirement in the record,
`.earnest/assessment.json`: its commit, a digest of its text, the code and test regions it judged, and its verdicts. Then:

- A requirement with the same text, code and tests keeps its verdicts. The judge asks nothing.
- When code or a test changed, the judge asks `implemented` and `tested` again. It shows each changed region as a diff.
- When the text changed, the change question comes first: did the demand of the requirement change? "no" keeps the
  verdicts of the regions that did not change. "yes" judges the requirement in full.
- A requirement with no usable entry is judged in full. So is a requirement whose old text Git cannot give.

The old text of a spec comes from Git, at the commit of the entry. Code and tests never come from Git. A folder that is
not a Git repository has no commit to keep, so each requirement whose text changed is judged in full.

Commit the record with the specs. A CI run then keeps the committed verdicts and asks only about what changed. earnest
writes no `.earnest/.gitignore`. Delete by hand a `.earnest/.gitignore` that an earlier release wrote, or Git ignores the
record.

Both commands write SARIF 2.1.0 to stdout and a summary to stderr. They exit 0 when no finding is error-level, 1 when
one is, and 2 when they cannot run. `earnest check` also exits 2 when `EARNEST_JUDGE` is not set.

## Upgrading

- Put the requirements in `openspec/specs/<capability>/spec.md`.
- Give each requirement and scenario an ID line such as `shop-req-12`, and write each requirement as a statement with
  SHALL or MUST, with a scenario.
- Remove implementation tags from source and the `impl` entry from any `Needs:` lines. Update test tags to the new IDs.
- Move each `Override:` line into the requirement's text, above its first scenario. Give it the new ID and a new
  fingerprint, which a finding of `earnest check` prints.
- ID lines in other Markdown files have no effect: delete them.
- Remove `~N` from every ID, test tag and override. For example, `[utest->shop-req-12~1]` becomes `[utest->shop-req-12]`.
- Delete a `.earnest/.gitignore` that an earlier release wrote, and commit the record (see [Usage](#usage)).
- The first `earnest check` after the upgrade asks every question again. It reads no answer of an earlier record, and it
  writes the record again in the new form.

## Structure

```text
packages/     # all sub-projects
docs/         # documentation
```

## Development

| Command | Description |
| --- | --- |
| `make` | Full build (install + build + lint + test) |
| `make lint` | Lint all sub-projects |
| `make test` | Test all sub-projects |
| `make -C packages/<name> <target>` | Run target for single sub-project |
| `make package` | Package all distributable artifacts |

## Pre-commit Hooks

```bash
pip install pre-commit
pre-commit install
```
