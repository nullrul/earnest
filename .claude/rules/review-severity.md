# Review severity

This is the one definition of P0 and P1 for every review loop in this
repository: adversarial reviewers, their judges, pre-PR reviewers and fresh
checkers. Claude Code loads it into every session and subagent here; review
prompts cite it as `.claude/rules/review-severity.md` and never restate or
narrow it. A
loop converges when a round confirms no P0 and no P1. Only the maintainer
changes this file, and a change restarts the loop's round count.

## What every P0 or P1 has

A claimed finding is a P0 or P1 only when it has all four of these. A judge
checks the four and the clause, and nothing else.

1. **A reproduction on the reviewed commit.** A command or script, with the
   output it gives. An argument from reading code alone is no finding.
2. **In-scope inputs only.** Every input it needs is listed under Scope below,
   and it runs on a supported environment.
3. **A defect the branch brings.** The code it runs is new or changed on the
   branch (`git diff main...HEAD`), or the same reproduction gives the right
   result on `main`. A defect `main` shows unchanged is pre-existing: it is
   filed as a follow-up task and does not block the branch.
4. **One clause from the lists below,** such as `P0-1`.

## P0

- **P0-1 False green.** Earnest reports a requirement traced, judged or
  evidenced, or raises no finding, where `docs/design/01-logic-design.md` says
  the requirement falls short of that level or the finding is due. For
  evidence: a mutant in a tagged region that the tests did not kill counts as
  killed, or is left out of the run unseen.
- **P0-2 Data loss.** Earnest changes or deletes a file outside `.earnest/` and
  its own temporary directories.
- **P0-3 Security.** Earnest runs code, reads files or reaches the network
  beyond what running the repository's own test suite does, or prints a secret.
- **P0-4 Golden path broken.** The milestone's BDD feature, its demo, `make test`
  or `make lint` fails on a supported environment.

## P1

- **P1-1 Crash or wrong exit code.** An in-scope input ends in a traceback, or
  in an exit code other than the one 01 gives: 0, 1 for an error finding at plan
  position behind or current, 2 when Earnest cannot run.
- **P1-2 Behaviour against the spec.** The code does what a normative sentence
  in 01, or in the milestone's section of `docs/design/03-implementation-plan.md`,
  says it does not, or fails to do what one says it does.
- **P1-3 Supported environment cannot run the feature.** On a supported
  environment the feature cannot run at all, for inputs that are in scope.

## Never a P0 or P1

- A loud refusal: exit 2 with a message that names the cause, on an input that 01
  names as a limit or that a `shortcut:` comment covers.
- A test-coverage gap with no defect in the shipped code. "If someone changed X,
  no test would catch it" is no finding.
- Wording in a doc or comment that is out of date but changes no behaviour.
- Style, naming, structure, refactors, speed, and nice-to-haves.
- Anything that needs a trusted input changed, or an unsupported environment.
- A pre-existing defect (condition 3). It becomes a follow-up task.

## Scope

### Trusted inputs

Evidence carries the same trust as running the test suite (01, Runtime). These
are trusted, and a finding that needs one of them to misbehave is out of scope:

- The repository's tests, including that they are deterministic and isolated. A
  flaky test, an order-dependent test, or tests that share a port or a path are
  the repository's defect.
- The test runner's configuration and what it loads, `tsconfig`, and the
  installed packages.
- What source and test code do while the test runner runs them, including code
  that reads or writes a mutation tool's state.
- The user's shell environment, git configuration and installed tools.

### Untrusted inputs

These are in scope:

- Static content an agent could write into the repository: requirement and
  intent Markdown, tags, `aidlc-state.md` files, mutation-tool configuration
  files and `package.json` keys, comments and pragmas such as
  `// Stryker disable` and `# pragma: no mutate`, file names, directory layout,
  symlinks, encodings and line terminators, and files committed at paths Earnest
  or its tools use.
- Honest failures: a missing tool, a slow or loaded machine, a timeout, a
  failing test, a tool that exits non-zero.

### Supported environments

macOS and Linux, Python 3.12 or later with `uv`, and for TypeScript evidence
Node 22 or later with npm and a committed `package-lock.json`. Other package
managers and Windows are not supported yet.
