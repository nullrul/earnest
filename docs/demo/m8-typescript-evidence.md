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
- Only Jest is supported as the test runner. A StrykerJS configuration with another `testRunner`, or with a `timeoutMS` or `timeoutFactor` under StrykerJS's defaults (5000 and 1.5), exits 2, since it would count mutants as killed that no test kills.
- A StrykerJS configuration that sets `plugins` other than the default `["@stryker-mutator/*"]`, any `appendPlugins`, or `checkers` other than none or `["typescript"]` exits 2, since a local plugin could forge each mutant's status. The run assumes the packages under `@stryker-mutator/` are StrykerJS's own jest runner and checker, and trusts code that `testRunnerNodeArgs` or the Jest configuration loads as part of the tests; it does not verify either. It trusts the StrykerJS configuration the same way: a JavaScript one (`stryker.config.mjs` and its kin) runs in StrykerJS's own process and could rewrite the report, and a `buildCommand` runs as a shell command; neither is checked.
- A StrykerJS configuration that sets `mutator.excludedMutations`, `ignorers`, `ignoreStatic` or `ignorePatterns`, or a `tempDirName`, `incrementalFile`, `htmlReporter.fileName` or `jsonReporter.fileName` other than StrykerJS's default, exits 2: StrykerJS ignores each of the last four as a pattern too, and one without a slash drops every file of that name from the run. A tagged TypeScript file under a directory StrykerJS always ignores (`node_modules`, `.git`, `.next`, `.nuxt`, `.svelte-kit` or `.stryker-tmp`, at any depth, ignoring case) exits 2 before the run.
- A survivor is judged by position: a mutant counts only when it lies inside a tagged region.
