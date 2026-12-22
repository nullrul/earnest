/**
 * Run the tests of a request with the project's own Jest and write one measured result for each.
 *
 * Usage: node jest_bridge.cjs REQUEST_JSON. It exits 0 once the result file is complete, also when tests failed, and
 * else gives the reason on stderr.
 */
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { stripVTControlCharacters } = require("node:util");
const source = require("./jest_source.cjs");

// Each package that decides what a measurement means, and the major version this module was written for.
const PACKAGES = {
  jest: "30", "jest-circus": "30", "jest-environment-node": "30", "babel-jest": "30",
  "@babel/core": "7", "@babel/parser": "7", "@babel/preset-typescript": "7",
  "@babel/plugin-transform-modules-commonjs": "7",
};
// babel-jest and Babel find these by themselves, so a second copy would run under a version that nobody recorded.
const SHARED = [["babel-jest", "@babel/core"], ["@babel/core", "@babel/parser"]];

let cache; // Jest's file map for this run alone

/** Return the versions in the project's modules directory. */
function versions(modules, load) {
  const found = {};
  for (const [name, major] of Object.entries(PACKAGES)) {
    const manifest = path.join(modules, name, "package.json");
    if (!fs.existsSync(manifest)) throw new Error(`${name} is not installed in ${modules}`);
    found[name] = JSON.parse(fs.readFileSync(manifest, "utf8")).version;
    if (String(found[name]).split(".")[0] !== major) throw new Error(`${name} ${found[name]} is not version ${major}`);
  }
  for (const [user, name] of SHARED) {
    if (createRequire(load.resolve(user)).resolve(name) !== load.resolve(name)) {
      throw new Error(`${user} uses another copy of ${name} than the one in ${modules}`);
    }
  }
  return found;
}

function config(request) {
  const escape = (text) => text.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&");
  return {
    rootDir: request.root,
    cacheDirectory: cache,
    modulePaths: [request.modules],
    testRegex: request.tests.map((name) => `^${escape(path.join(request.root, name))}$`),
    testPathIgnorePatterns: [],
    testRunner: source.run.load.resolve("jest-circus/runner"),
    testEnvironment: path.join(__dirname, "jest_environment.cjs"),
    transform: { "\\.([cm]?[jt]sx?|json)$": path.join(__dirname, "jest_source.cjs") },
    moduleFileExtensions: ["ts", "tsx", "mts", "cts", "js", "jsx", "mjs", "cjs", "json", "node"],
    // TypeScript lets an import name the JavaScript file that it will compile to.
    moduleNameMapper: { "^(\\.{1,2}/.*)\\.([cm]?)js$": ["$1.$2js", "$1.$2ts", "$1.tsx"] },
    reporters: [],
    injectGlobals: true,
  };
}

async function execute(request) {
  const { runCLI } = source.run.load("jest");
  const { results } = await runCLI(
    {
      _: request.tests.map((name) => path.join(request.root, name)), $0: "earnest",
      config: JSON.stringify(config(request)),
      cache: false, watchman: false, runInBand: true, runTestsByPath: true, randomize: false, silent: true,
      ci: true, // so a new snapshot fails and does not pass as a check
    },
    [request.root],
  );
  return results;
}

/** Match what the environment saw with Jest's own final results, one by one and in order. */
function reconcile(request, results) {
  const cases = [];
  const failures = [];
  const wanted = { pending: "skipped" };
  for (const file of request.tests) {
    const reports = results.testResults.filter((each) => source.relative(each.testFilePath) === file);
    const suites = source.run.suites.filter((suite) => suite.file === file);
    if (reports.length !== 1) throw new Error(`Jest gave ${reports.length} results for ${file} and not one`);
    if (suites.length !== 1) {
      throw new Error(`${file} did not run in Earnest's environment: remove its @jest-environment`);
    }
    const [{ testResults, testExecError, failureMessage }] = reports;
    const [{ cases: seen, statuses, loaded }] = suites;
    if (testExecError) failures.push({ file, message: reason(request, testExecError, failureMessage) });
    if (!testResults.length && testExecError) continue;
    const jest = testResults.map((each) => [each.fullName, wanted[each.status] ?? each.status]);
    if (JSON.stringify(jest) !== JSON.stringify(statuses)) {
      throw new Error(`${file}: Jest's results differ from the tests seen`);
    }
    cases.push(...seen.map((each) => ({ ...each, loaded: [...loaded].sort() })));
  }
  return { cases, failures };
}

/** Return the first line of why a file failed as a whole. */
function reason(request, { message, stack }, fallback) {
  const text = stripVTControlCharacters([message, stack, fallback].find((each) => each?.trim()) ?? "unknown failure");
  const line = text.split("\n").find((each) => each.trim());
  return line.trim().replaceAll(`${request.root}${path.sep}`, "").slice(0, 300);
}

async function main(file) {
  const request = JSON.parse(fs.readFileSync(file, "utf8"));
  request.root = fs.realpathSync(request.root);
  const load = createRequire(path.join(request.modules, "earnest.cjs"));
  const found = versions(request.modules, load);
  process.env.NODE_ENV ??= "test"; // as the `jest` command does
  source.configure(request, load);
  const { run } = source;

  let results = { testResults: [] };
  cache = fs.mkdtempSync(path.join(path.dirname(request.output), "jest-"));
  if (request.tests.length) results = await execute(request);
  if (run.fatal.length) throw new Error(run.fatal[0]);
  const { cases, failures } = reconcile(request, results);
  const { mutation } = request;
  if (mutation && !run.mutated) throw new Error(`no test loaded ${mutation.path}, so the mutation never ran`);
  const inventory = run.files.filter((each) => each.source).map((each) => [each.path, each.source.inventory]);
  const result = {
    binding: request.binding, mutation, versions: found, failures,
    inventory: Object.fromEntries(inventory.sort()), cases,
  };
  fs.writeFileSync(request.output, `${JSON.stringify(result)}\n`, { flag: "wx" });
}

let complete = false;
// A test can end the process with status 0, and that must not pass for a complete result.
process.on("exit", (code) => {
  if (cache) fs.rmSync(cache, { recursive: true, force: true });
  if (complete || code) return;
  process.stderr.write("The process ended before Jest was done\n");
  process.exitCode = 1;
});
main(process.argv[2]).then(
  () => {
    complete = true;
    process.exit(0); // a test can leave a server or a timer open
  },
  (error) => {
    process.stderr.write(`${stripVTControlCharacters(String(error?.message ?? error))}\n`);
    process.exit(1);
  },
);
