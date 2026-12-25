"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { stripVTControlCharacters } = require("node:util");
const source = require("./jest_source.cjs");

// babel-jest and Babel resolve these by themselves, so they can find a second copy.
const SHARED = [["babel-jest", "@babel/core"], ["@babel/core", "@babel/parser"]];

let cacheDirOfThisRun;

function requirePackages({ modules, packages }, load) {
  for (const [name, major] of Object.entries(packages)) {
    const manifest = path.join(modules, name, "package.json");
    if (!fs.existsSync(manifest)) throw new Error(`${name} is not installed in ${modules}`);
    const { version } = JSON.parse(fs.readFileSync(manifest, "utf8"));
    if (String(version).split(".")[0] !== String(major)) throw new Error(`${name} ${version} is not version ${major}`);
  }
  for (const [user, name] of SHARED) {
    if (createRequire(load.resolve(user)).resolve(name) !== load.resolve(name)) {
      throw new Error(`${user} uses another copy of ${name} than the one in ${modules}`);
    }
  }
}

function config(request) {
  const escape = (text) => text.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&");
  return {
    rootDir: request.root,
    cacheDirectory: cacheDirOfThisRun,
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
      ci: true, // Jest then fails a new snapshot instead of writing it
    },
    [request.root],
  );
  return results;
}

function matchSeenWithJestResults(request, results) {
  const cases = [];
  const failures = [];
  const seenStatusOfJestStatus = { pending: "skipped" };
  for (const file of request.tests) {
    const reports = results.testResults.filter((each) => source.relative(each.testFilePath) === file);
    const suites = source.run.suites.filter((suite) => suite.file === file);
    if (reports.length !== 1) throw new Error(`Jest gave ${reports.length} results for ${file} and not one`);
    if (suites.length !== 1) {
      throw new Error(`${file} did not run in Earnest's environment: remove its @jest-environment`);
    }
    const [{ testResults, testExecError, failureMessage }] = reports;
    const [{ cases: seen, statuses, loaded }] = suites;
    if (testExecError) failures.push({ file, message: firstReasonLine(request, testExecError, failureMessage) });
    if (!testResults.length && testExecError) continue;
    const jest = testResults.map((each) => [each.fullName, seenStatusOfJestStatus[each.status] ?? each.status]);
    if (JSON.stringify(jest) !== JSON.stringify(statuses)) {
      throw new Error(`${file}: Jest's results differ from the tests seen`);
    }
    cases.push(...seen.map((each) => ({ ...each, loaded: [...loaded].sort() })));
  }
  return { cases, failures };
}

function firstReasonLine(request, { message, stack }, fallback) {
  const text = stripVTControlCharacters([message, stack, fallback].find((each) => each?.trim()) ?? "unknown failure");
  const line = text.split("\n").find((each) => each.trim());
  return line.trim().replaceAll(`${request.root}${path.sep}`, "").slice(0, 300);
}

async function main(file) {
  const request = JSON.parse(fs.readFileSync(file, "utf8"));
  request.root = fs.realpathSync(request.root);
  const load = createRequire(path.join(request.modules, "earnest.cjs"));
  requirePackages(request, load);
  process.env.NODE_ENV ??= "test"; // as the `jest` command does
  source.configure(request, load);
  const { run } = source;

  let results = { testResults: [] };
  cacheDirOfThisRun = fs.mkdtempSync(path.join(path.dirname(request.output), "jest-"));
  if (request.tests.length) results = await execute(request);
  if (run.rejectionReasons.length) throw new Error(run.rejectionReasons[0]);
  const { cases, failures } = matchSeenWithJestResults(request, results);
  const { mutation, selected } = request;
  if (mutation && !run.mutated) throw new Error(`no test loaded ${mutation.path}, so the mutation never ran`);
  const inventory = run.files.filter((each) => each.source).map((each) => [each.path, each.source.inventory]);
  const result = {
    binding: request.binding, mutation, failures,
    inventory: Object.fromEntries(inventory.sort()), cases,
  };
  if (!mutation && !selected) {
    result.sources = Object.fromEntries(
      source.executableLinesWithoutRunning().map(([name, { error, ...lines }]) => {
        return [name, error ? { error: firstReasonLine(request, error) } : lines];
      }),
    );
  }
  fs.writeFileSync(request.output, `${JSON.stringify(result)}\n`, { flag: "wx" });
}

let complete = false;
// A test can end the process with status 0, and that must not pass for a complete result.
process.on("exit", (code) => {
  if (cacheDirOfThisRun) fs.rmSync(cacheDirOfThisRun, { recursive: true, force: true });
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
