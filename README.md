# earnest

Requirements traceability and verification for LLM-written code: requirements in OpenSpec specs, traced to code and tests, judged for earnest implementation

## Getting Started

```bash
make install  # install all dependencies
make          # full build: install + build + lint + test
```

## Usage

```bash
uv run --project packages/earnest earnest check [--judge] [--evidence]
```

Run it in the project's top folder. It checks that folder.

earnest reads the requirements and scenarios of every `spec.md` below `openspec/specs/`. Each has an ID on the line under
its heading, such as `shop-req-12~1` for a requirement and `shop-scn-3~1` for a scenario. A requirement has a statement with
SHALL or MUST and at least one scenario. Code and tests name the requirement they serve:

```python
# [impl->shop-req-12~1]
def lock_out(member): ...

# [utest->shop-req-12~1]
def test_lock_out(): ...
```

A requirement needs code (`impl`) and a unit test (`utest`). A `Needs: impl, itest` line in its text lists other types.
A finding for a missing ID gives the ID to write. A folder with no main spec and no open change exits 2.

`check` writes SARIF 2.1.0 to stdout and a summary to stderr. It exits 0 when no finding is error-level, 1 when one
is, and 2 when it cannot run. `--judge` asks the model `EARNEST_JUDGE` names (`stub:<path>` or `anthropic:<model>`).
`--evidence` also runs the tests and mutmut on the tagged code, and implies `--judge`.

## Upgrading

- Put the requirements in `openspec/specs/<capability>/spec.md`.
- Give each requirement and scenario an ID line such as `shop-req-12~1`, and write each requirement as a statement with
  SHALL or MUST, with a scenario.
- Change tags such as `[impl->req~login~1]` to the new ID, and add a `utest` tag for each requirement.
- Move each `Override:` line into the requirement's text, above its first scenario. Give it the new ID and a new
  fingerprint, which a finding of `earnest check --judge` prints.
- ID lines in other Markdown files have no effect: delete them.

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
