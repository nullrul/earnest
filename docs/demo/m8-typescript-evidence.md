# M8 demo: TypeScript evidence

M8 lets `earnest check --evidence` gather level-3 evidence from a TypeScript repository: it runs StrykerJS over the Jest tests and raises `earnest/evidence-failed` for a surviving mutant inside a requirement-tagged region (SC3 for TypeScript).

> **Fixture and model.** The demo runs on `packages/earnest/tests/fixtures/ts-evidence/` and the stub model only. It never calls a real model. Node, Jest and StrykerJS come from the fixture's pinned `package-lock.json`.

## How to run

From the repository root, with `uv`, `git` and Node 22 or later installed, and the fixture's packages installed once (`make test` does this too):

```bash
(cd packages/earnest/tests/fixtures/ts-evidence && npm ci)
bash docs/demo/m8-typescript-evidence.sh
```

The script copies the fixture to a temporary directory, links the installed packages in, commits it there, runs the four steps below and deletes the directory. The output below is captured from a run.

## 1. The source the check mutates

Two functions carry a requirement tag. `label` carries none, so it lies outside every region.

```text
== 1. The source the check mutates
1:// Checkout cart totals.
2:
3:export function label(name: string): string {
4:  return name.trim().toUpperCase();
5:}
6:
7:// [impl->req~cart-total~1]
8:export function total(prices: number[]): number {
9:  return prices.reduce((sum, price) => sum + price, 0);
10:}
11:
12:// [impl->req~free-shipping~1]
13:export function freeShipping(amount: number): boolean {
14:  return amount >= 50;
15:}
```

## 2. The evidence check

StrykerJS mutates the code. `freeShipping` has a surviving mutant, the `EqualityOperator#9` mutant of `amount >= 50`, because no Jest test kills it. The check reports it as an `earnest/evidence-failed` error at line 14, inside the `req~free-shipping~1` region, and exits 1. `label` also has surviving mutants, but they lie outside every region, so the log holds no finding at `src/cart.ts` line 4. The `earnest/judge-uncalibrated` warning is the stub model's, as in M6.

```text
== 2. The evidence check over the TypeScript repository
check --evidence exit: 1
earnest/judge-uncalibrated .earnest/assessment.json:1 warning
earnest/evidence-failed src/cart.ts:14 error
```

## 3. The summary

Each requirement lands at one trace level. `req~cart-total~1` has no surviving mutant in its region and reaches `evidenced`. `req~free-shipping~1` stays at `judged`, and the summary line reports `evidenced 50%`.

```text
== 3. The summary
traced 100%, judged 100%, evidenced 50%; requirements: 2
record: absent, body-hash baseline unavailable
  req~cart-total~1: evidenced
  req~free-shipping~1: judged
.earnest/assessment.json:1: warning earnest/judge-uncalibrated: in scope: no passing calibration exists for the model stub:sha256:66f8b73a821bafb8e95c410b195681836bd1c2eede174ae7725cc30b8d5e69e9 and the prompt sha256:94db4a9d47417c69a26d450d6b74e0ab7dfff4d17288cbdaf76bf1c7ef9c20a6: run earnest calibrate <fixture> before relying on the judge's verdicts
src/cart.ts:14: error earnest/evidence-failed: in scope: `req~free-shipping~1` is not evidenced at src/cart.ts:14: the mutant EqualityOperator#9 survives the tests: add a test that kills it
findings: 2, errors: 1
```

## 4. Node is not on the PATH

With Node missing the check fails loudly: one line on stderr, exit 2 and an empty stdout. It does not skip the evidence.

```text
== 4. Node is not on the PATH
earnest: evidence: node is not on the PATH, so StrykerJS cannot run
check --evidence exit: 2
stdout bytes: 0
```

## Known limits

- The demo needs Node 22 or later and the fixture's `npm ci`; without them it exits 2 before running.
- Earnest runs StrykerJS on its own JSON configuration, written beside the copy: the `jest` runner on the whole suite (`jest.enableFindRelatedTests` off), its Jest runner as the one plugin, by name, no checker, no incremental file, a `timeoutMS` of 60000, the tagged TypeScript files as `mutate`, the JSON report beside the copy and a temporary directory with a random name. It never reads the repository's `stryker.config.*`, `stryker.conf.*` or their dotted variants, so the fixture's own `stryker.config.json` has no effect, and no repository setting passes through.
- StrykerJS's own process starts with a preload: its logging server listens on `localhost` alone, and Babel, which StrykerJS parses with, reads no Babel or browserslist configuration of the repository (`babelrc`, `configFile` and `browserslistConfigFile` off). The Jest it runs reads the repository's Babel configuration as Jest alone does.
- A repository where Git lists a path under a `node_modules` directory, committed or installed but not ignored, in any case and at any depth, exits 2 naming each such directory before StrykerJS starts, as a file there would pass for an installed package.
- Only Jest is supported as the test runner, and any failing Jest test on the unmutated code, tagged or not, exits 2, as Earnest runs Jest on the copy before StrykerJS and refuses any non-zero exit. StrykerJS's own initial test run would miss a test under a directory its sandbox leaves out, such as `.next`.
- A mutant StrykerJS reports `Ignored`, which a `// Stryker disable` comment gives, exits 2. So does a `RuntimeError` or `Timeout` mutant that changes a line of a tagged region, since no test gave it a verdict and a slow machine times out a mutant the tests let survive; a mutant that loops forever in a tagged region therefore exits 2 too. One outside every tagged region is passed over.
- A tagged TypeScript file the StrykerJS report gives no mutant of, such as one under a directory StrykerJS always ignores (`node_modules`, `.git`, `.next`, `.nuxt`, `.svelte-kit`), exits 2 after the run, and so does one StrykerJS makes no mutant of, such as a file of constants.
- The run carries the same trust as running the test suite: it trusts the repository's tests to be deterministic and isolated, its Jest configuration and what it loads, its tsconfig, the packages under `node_modules`, and what the source and tests do as they run (the Scope of `.claude/rules/review-severity.md`).
- A survivor is judged by position: a mutant counts only when it lies inside a tagged region.
