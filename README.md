# earnest

Requirements traceability and verification for LLM-written code: EARS requirements in Markdown, traced to code and tests, judged for earnest implementation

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

`check` writes SARIF 2.1.0 to stdout and a summary to stderr. It exits 0 when no finding is error-level, 1 when one
is, and 2 when it cannot run. `--judge` asks the model `EARNEST_JUDGE` names (`stub:<path>` or `anthropic:<model>`).
`--evidence` also runs the tests and mutmut on the tagged code, and implies `--judge`.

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
