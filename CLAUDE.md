# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**earnest**: requirements traceability and verification for LLM-written code: requirements in OpenSpec specs, traced to code and tests, judged for earnest implementation.

## Working model

- Act as an orchestrator. Decompose work, delegate each piece to a subagent, verify what comes back, then report. Do not write code or investigate at length yourself when a subagent can do it; read files only to verify.
- Pick each subagent's model by consequence if wrong, not task size: `haiku` for mechanical work with self-evident output (run a command, rename, reformat); `sonnet` for bounded work against a spec (implement a stub, write tests, draft docs); `opus` for design decisions, infra, adversarial review, or when the agent is the only check on a result. Always set the model explicitly.
- Spawn independent subagents in one message so they run in parallel. Give each a narrow scope, the paths it owns, and the evidence it must return.
- Track all work in the Task List: create a task per work item before dispatching, mark it in progress when its agent starts, and completed only after you have verified the agent's evidence. Keep the list current as scope changes; add follow-ups as new tasks.
- Never let a subagent `rm` a path it did not create. Say so in every delegation prompt.
- When an exit code is the evidence, run `rtk proxy <cmd>` and capture `$?` yourself; RTK filtering can make a red run look green.

## Ponytail and Poteto Mode

Both are working methods, not project rules. Where one differs from this file, the project instructions or a
person's words, those win. Neither one drops a requirement, a linked test, its `[utest->…]` or `[itest->…]` tag,
an evidence rule or a review. Neither one allows a live judge call, an install, a merge, a push, a deletion, a
message or other external action, or a settings change that nothing else allows.

- Ponytail: use it on code changes, to keep them small.
- Poteto Mode (the `pstack` plugin): only when a person asks for it. Never run `setup-pstack`, which writes to
  `~/.claude/rules/`.

`.claude/settings.json` pins both plugins. Project cloud threads do not load a repository's plugins, so load
them there with the `ponytail-poteto` skill.

## Build

`make` (install + build + lint + test), or one target: `install`, `build`, `lint`, `test`,
`package`, `clean`. `LINT_FILE=<path> make lint-file` lints one file. The only sub-project is
`packages/earnest` (Python 3.12+, `uv`); its settings live in its `pyproject.toml`.

After the suite, CI runs `scripts/idle_links.py`, which fails on a linked test that ran no implementation code, since
`earnest check` leaves its requirement untraced. A test of a constant or of the source text needs no tag. To run it
after `make test`: `uv run --project packages/earnest python scripts/idle_links.py packages/earnest/.coverage`.

`make lint` covers the Python package (ruff, ruff format, mypy, vulture) and, through `make lint-specs`,
runs `earnest lint` on this repository's own specs: main, or each open change with spec deltas applied
to it. Markdown and YAML
are linted by `LINT_FILE=<path> make lint-file`, one file at a time, and in CI by `lint-docs`
(`.github/workflows/ci.yml`). After editing docs, run `make lint-file` on each changed `.md` and
`.yml`. It needs pnpm and yamllint, pinned in the repo-root `mise.toml`; add a missing tool with
`mise use --path <repo>/mise.toml <tool>@<ver>`, never globally, and never fall back to npx or a
direct tool call. The root `package.json` pins prettier 3.10.1 for `.prettierrc`, which no make
target or CI step runs, and the Jest and Babel packages of the real-Jest tests.

Single test or scenario, from `packages/earnest`:

```bash
uv run pytest tests/unit/test_structural.py::<test_name>
uv run pytest tests/steps/test_spec_lint.py -k gives_the_id_to_write
```

Any warning fails a test (`filterwarnings = error`). Coverage runs only under `make test`.

## Architecture

Run `uv run --project packages/earnest earnest lint` and
`EARNEST_JUDGE=stub:/path/to/verdicts.json uv run --project packages/earnest earnest check` at the project root
containing `openspec/`. Both default to main. Pass `--change NAME` once to apply one open change in memory.
In the [offline example](README.md#preview-one-open-change), run `earnest lint --change first` and
`EARNEST_JUDGE=stub:stub.json earnest check --change first` from the example root.

Both commands write SARIF to stdout and a summary to stderr. A selected report lists the scope, requirements,
scenario IDs and test tag locations. Findings identify conflicting edits, missing targets and lost IDs by file and line.
Use exit 1 for errors or blocked mandatory evidence. Use exit 2 for unavailable inputs, invalid or repeated selections
and folders without a main spec or open change. With zero requirements and no errors, lint exits 0 and check exits 2.

`earnest lint` reads files and compatible history only. It writes nothing and runs neither tests nor a judge.
`earnest check` validates the judge selector first. Without one it exits 2 with
`earnest: set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>`.
In `cli.py`, `_read` reads the specs, adapters and record and builds the index, trace levels and structural findings.
`_lint` adds recorded evidence levels. `_check` has `proof.prove` check each Lean model first, then remeasures the current
tests and requires passing mandatory evidence before any judge process, verdict reuse, override or mutation check. Then it
asks about each proved model. After judgement and mutation checks it writes
the version 4 assessment atomically. Keep main's `judge` and `evidence` at the top level and a separate pair
for each `change:<name>` under `changeScopes`. Never credit another scope's history, even during lint.

Non-obvious rules:

- Start with every `spec.md` below `openspec/specs/`. For a selection, apply renames, removals, modifications and
  additions from `openspec/changes/<name>/specs/` in that order. A first addition needs no main spec. Keep IDs
  on retained blocks. Other open changes and archived deltas count only toward the next free IDs.
- Only an unchecked task in the selected `tasks.md` permits `earnest/pending` notes for missing links on added
  or modified work and tags for removed requirements or scenarios. Count notes separately. Pure renames, unrelated
  gaps, conflicts, mismatched titles and ID errors keep their usual levels. Pending links never supply evidence.
- Each requirement and scenario has an ID on the first non-blank line
  under its heading, as `shop-req-12` or `shop-scn-3`: project, `req` or `scn`, number. Tests
  tag a requirement as `[utest->shop-req-12]` or `[itest->...]`. A requirement's code is the production lines its tests and linked BDD cases execute.
  A requirement needs a unit test by default. Its `Needs:` line can specify unit or integration tests.
  Each requirement also needs a statement with SHALL or MUST and a scenario.
- [Match each scenario](README.md#link-a-scenario-to-an-executable-case) by a unique direct tag such as
  `@shop-scn-3` and the same title. Keep feature tags and unrelated tags separate. Include each matched
  scenario's tag location in the preview. Lint reads the files without importing bindings.
- `earnest.toml` beside `openspec/` can name the one folder in which pytest and mutmut run, and set the `workers` and
  `time_limit` of a mutation run. Results name files and cases from the project root (`pytest_runner._at`, `evidence.within`). It never changes an evidence rule. The observer
  refuses a collected case outside the folder, whose name could equal one inside. `adapters.mutmut_folders` leaves out
  the `mutants/` of a hand-run, whose results mutmut would reuse.
- Keep pytest-bdd in the test environment. `pytest_observer.py` records the feature, binding and step
  sources of each execution. `pytest_runner.py` loads a private copy of it from outside the project under a random name,
  so that its own lines never count. Keep it free of imports from `earnest`. Match rendered titles and steps to individual rows before crediting full
  pytest node IDs. Every required test and example must pass with individual production hits. A helper
  contributes no production coverage. An edit to a feature,
  binding or step invalidates saved detection credit even if the judge can reuse the verdicts.
- A linked test of any requirement can catch a mutant, but each requirement needs one catch by its own tests
  (`Evidence.own`). So any linked test's change voids all saved detection credit: `pool` in the key holds a digest of them.
  Never credit a test without a link, and never read a saved catch in a check.
- An override is an `Override: <id> implemented at <fingerprint>, <reason>` line (`tested` for tests) in the requirement's
  text, above its first scenario. It names a fingerprint: 12 hex digits of a SHA-256 over the text of the implementation or test regions. A finding prints the one to copy.
- A mark of an equivalent mutant is an `**Equivalent**: <req-id> at <fingerprint>, <reason>` line in the same place, with or
  without the bold, which keeps it out of OpenSpec's 500 characters of requirement text. An override can be bold too. The error of a
  surviving mutant prints it. One mark counts for every requirement that measures the change, so read marks with
  `equivalent.fingerprints(index)`, never from one item. An `**Unmutable**` mark stays with its own requirement.
  `judge/equivalent.py` asks one question for each marked survivor, and only a confirmed answer takes that mutant out of
  the evidence. A failed or malformed answer leaves it counting and never stops the check. Different
  changes with one fingerprint all count. Each rejection, also of an `**Unmutable**` mark, goes into the `rejections` part of
  the scope's `judge` slot, by judge and question. That part only grows: never drop a judge and question, never ask that judge the question
  again and never count a confirmation of it. `equivalents` and `unmutable` hold confirmations, and in older records
  rejections too, so read rejections with `equivalent.rejections(slot)`. `write_record` adds the ones that another check
  saved meanwhile. Each saved answer holds a hash of the prompt and schema, which lint requires. Its sibling `**Unmutable**: <req-id> at
  <override fingerprint>, <reason>` clears only the nothing-to-mutate error, after the same judge confirmation.
- A supervised attempt stops if `.earnest/assessment.json`, which `input_version` leaves out, changed or became unreadable
  before the check. It puts the launch version back after the worker and after output validation, also when either is
  interrupted, because the next attempt would trust the edit. A failed or interrupted restore leaves a "not restored"
  reason. Nothing covers a machine stop or an unhandled signal (SIGKILL, SIGQUIT, and
  SIGTERM or SIGHUP when `supervise` runs off the main thread): the edit stays and no `result.json` is written.
- An override or mark that a reader might not see is a near-miss (`specs._obscured`). The rule is stricter than Markdown on
  purpose. Do not loosen it by emulating a parser.
- `mutmut_runner.py` replaces `mutmut run`, so that only measured mutants are tried: one run of all linked tests shows a
  survivor or the test to run alone, and only that test, or one requirement's tests, between runs on the unchanged code,
  counts a catch. One run covers all requirements. It leaves out a mutant only when each
  requirement that holds it has 20 survivors without a mark. Like the observers, it runs as a private copy and imports nothing of Earnest. One rule,
  `evidence._inside`, says what is tried, counted and credited. A mutant left out has the code `_UNTRIED`,
  which always fails its requirement. A missing result without the runner's `stopped` file is incomplete (exit 2).
  `--all-mutants` leaves out none. Nothing is cached across runs. The search for an own catch has no limit, or the
  option and the number of workers could turn a failure into a pass.
  The runner replaces private functions of mutmut 3.8, so `pyproject.toml` allows no later minor version. One that is
  missing must fail loudly. Check all of them before you raise the pin.
- A folder `proofs/<requirement ID>/` where pytest runs holds `Model.lean` and `Proof.lean`. `proof.py` and `rule.lean`
  use internals of Lean 4.37.0 alone, and refuse root. Earnest builds the rule as a term, never from text, and the kernel
  computes the answers. Nothing may say that code is proved, and every proved model still fails its requirement until
  something compares the code with it. A refused model goes into `rejections`, as a refused mark does.
- `tests/fixtures/lean-stand-in` proves nothing about Lean. A rule that `rule.lean` decides needs a scenario that runs
  with the real Lean, in `test-real-tools` (`EARNEST_TEST_REAL_LEAN=1`). Lean's scenarios skip as root: run them as another
  user.
- Count every survivor in measured code, also a default in a `def` line that only ran at import: a test can use it without
  a call that mutmut sees.
  Never add a mark on your own: a person decides on each one.
- Choose `EARNEST_JUDGE=stub:<path>` offline or `claude-code:<full-id>` live. The `anthropic:` selector is retired.
  Repository tests and automated verification use only offline fixtures (canned verdicts, recording doubles or an isolated fake CLI).
- Live requests require the installed Claude Code's existing subscription login. Confirm it with read-only
  `claude auth status` only when a request is needed. Leave login, policy and plan selection to Claude Code.
  Never look for, add, require or use an API key, switch accounts or fall back to another provider, the SDK or the stub.
- Send only the unresolved verdict questions for one requirement together in a bounded noninteractive call.
  Include its statement, all OpenSpec scenario steps, measured code and tagged unit or integration tests.
  Disable tools and session persistence.
  Validate all answers and their current citations together. On failure, stop without retry or assessment replacement.
  Keep the requested full model ID unchanged. Reported model identity is optional diagnostic information.
- Reuse valid verdicts for unchanged inputs, scope, selector, prompt and schema with no status or model call.
  SDK and stub verdicts cannot satisfy Claude Code requests. A separate change question compares verified old
  and current spec text when needed. A changed obligation requires full judgement. For the same obligation,
  show changed code and tests as diffs. A matching override suppresses its verdict question.
- A test fixture is a folder copied into `tmp_path`, with an overlay copied over it. `.claude/skills/verify-earnest/scripts/build-fixture.sh` mirrors that, so keep its exclude list and `_BESIDE` in `tests/conftest.py` in step.

## Planning

Plan work with OpenSpec. `openspec/config.yaml` holds the way of working: how a feature splits into changes,
where to stop for the user's approval, and the definition of done. The CLI is pinned in `mise.toml`; run it as
`mise exec -- openspec <command>`.

`docs/design/` and `docs/superpowers/plans/` are stale history. Take no facts or tasks from them, and leave them
unchanged. The code and `openspec/specs/` describe the system as it is.

## Project hooks

`.claude/settings.json` wires these hooks:

- PostToolUse on Edit/Write/MultiEdit: runs `LINT_FILE=<path> make lint-file`
  on any `.py`, `.md`, `.yml`/`.yaml`, or `.sh` file touched inside the repo.
  Paths outside the repo, or with characters outside `[A-Za-z0-9._/-]` or a
  `..`, are skipped. The path travels only through the environment, never as a
  make variable, so it cannot inject shell or make code. Symlinks are skipped.
  Bash heredoc writes bypass this hook; the git pre-commit hook still catches
  those. It fails with `pnpm: command not found` unless the `mise.toml` tools are installed.
- PreToolUse on Bash, pre-PR review gate: blocks `gh pr create`/`new`/`ready`
  (any path to `gh`, global flags such as `-R`, env prefixes, `bash -c`,
  subshells) and POSTs to `gh api .../pulls`, unless every checkout the command may run in
  (hook `cwd` plus the target of every `cd`/`pushd` anywhere in the text) holds its HEAD sha
  in `<git-dir>/pre-pr-review`. A cd target that is not a git checkout (`cd "$WT"`, `cd -`)
  blocks; use a literal absolute path (relative cd targets also block). Logic in `.claude/hooks/pre-pr-gate.sh`, tests in
  `.claude/hooks/test-pre-pr-gate.sh`, run by `make test` and the CI `lint-docs` job. Run the
  `/pre-pr-review` skill, then retry. It is a best-effort speed bump (GraphQL
  `createPullRequest`, `eval`, `git -C`, commands built at run time, or
  `gh pr create --head <other-branch>` / `-R <other-repo>` get past
  it); real enforcement would be a branch-protection required check.
- Stop: prints `git status --short` and `git diff --stat`.

The git `pre-commit` hook (config `.pre-commit-config.yaml`) is the real guard:
`ruff check`/`ruff format` and `mypy --strict` on the Python package, `vulture`
dead-code check, `markdownlint` on staged Markdown, `yamllint` on staged YAML, and `earnest-lint`
(`make lint-specs`) on every commit.
Install it once with `pip install pre-commit && pre-commit install` (see
README). Formatting hooks rewrite files in place and fail the commit on
purpose; re-stage and commit again.

## Docs and config

Markdown is linted with `markdownlint-cli2` (MD013 off, config
`.markdownlint-cli2.jsonc`), YAML with `yamllint` (config `.yamllint.yml`).

Every Markdown run goes through `scripts/markdownlint.sh` (Makefile, pre-commit, CI), the one place that pins
`markdownlint-cli2` and its two custom rules (needs Node >= 22): `relative-links` fails on a link to a missing file or
heading, and `search-replace` fails on a plain ID such as `SC1` or `D1`. `docs/design/` and `docs/superpowers/plans/`
switch only those two off, through a `.markdownlint-cli2.jsonc` in each folder.

In every Markdown document we write, an ID that refers to another place (a success criterion, decision, requirement
or scenario) is a link to the exact spot that defines it, such as `[SC1](proposal.md#sc1)`. Give each ID its own heading
where it is defined, so that the link has a target.

Never commit `.diff` or `.patch` files.

## CI/CD

GitHub Actions pipeline (`.github/workflows/ci.yml`) jobs: `lint-python` → `test-python` →
`build-earnest`. `lint-python` also runs `make lint-specs`. `lint-docs` runs `markdownlint-cli2` and `yamllint` over the whole repo as a backstop
for `git commit --no-verify`, then `make test-pre-pr-gate`. Nothing is published,
uploaded or deployed yet — add a `publish` stage once there is a package
worth releasing.

`.github/workflows/guard.yml` keeps the requirements in `.github/guarded-requirements.txt` passing, through
`scripts/guard.py`: [offline test evidence only](README.md#guard-a-passing-requirement). Never remove an entry. Retire it
with a reason, and only when a person decided so. The script calls private functions of `cli.py` and `evidence.py`, so
keep `tests/unit/test_guard.py` green when you change them.

The `test-real-tools` job runs the Jest tests with `EARNEST_TEST_REAL_JEST=1`, and the capacity proof and model proof
tests with `EARNEST_TEST_REAL_LEAN=1`, using pinned Node, root packages, Lean 4.19.0 and, for the models, Lean 4.37.0.
Keep the package versions in the root `package.json` and in `tests/jest_support.py` in step.
