/**
 * Watch each Jest test and record which production code ran in its body, and only there.
 *
 * Counting is on only between the entry and the exit of a body, so imports, hooks and teardown never reach a case, and
 * a module that is loaded again changes nothing. The async context of each call tells whose body it belongs to.
 */
"use strict";

const { AsyncLocalStorage } = require("node:async_hooks");
const { stripVTControlCharacters, inspect } = require("node:util");
const { createRequire } = require("node:module");
const { attribute, note, relative, run } = require("./jest_source.cjs");

const { TestEnvironment } = run.load("jest-environment-node");
const co = createRequire(run.load.resolve("jest-circus"))("co");
const PHASES = { beforeAll: "setup", beforeEach: "setup", afterEach: "teardown" };

/** Return the first line of what a test threw, at most 300 characters. */
function firstLine(error) {
  const thrown = error?.message ?? error;
  const message = typeof thrown === "string" ? thrown : inspect(error);
  const lines = stripVTControlCharacters(message).split("\n");
  return (lines.find((line) => line.trim()) ?? error?.name ?? "").trim().slice(0, 300);
}

/** Return whether `expect` or `node:assert` threw this. Its class is no help: the test has its own global object. */
function isAssertion(error) {
  if (error === null || typeof error !== "object") return false;
  return "matcherResult" in error || error.code === "ERR_ASSERTION" || error.name === "AssertionError";
}

function names(test) {
  const found = [];
  for (let block = test; block.parent; block = block.parent) found.unshift(block.name);
  return found.join(" ");
}

function fatal(reason) {
  if (!run.fatal.includes(reason)) run.fatal.push(reason);
}

class EarnestEnvironment extends TestEnvironment {
  constructor(config, context) {
    super(config, context);
    this.suite = { file: relative(context.testPath), loaded: new Set(), cases: [], statuses: [] };
    run.suite = this.suite;
    run.suites.push(this.suite);
    this.bodies = new AsyncLocalStorage();
    this.records = new Map(); // from Jest's test object
    this.active = null; // the record whose body runs now
    this.loading = 0; // how many modules are being loaded now
    this.place = null; // where the current registration call starts
    this.feature = null; // what the current `earnestScenario` call binds
    const define = (name, value) => Object.defineProperty(this.global, name, { value });
    define("earnestScenario", (...args) => this.scenario(...args));
    define("__earnest__", {
      hit: (file, unit, value) => this.hit(file, unit, value),
      at: (file, line, column, owner, member) => this.at(file, line, column, owner, member),
      enter: (file) => {
        note(this.suite, run.files[file].path);
        this.loading += 1;
        // Loading is synchronous, so by the next microtask it is over, also when a module threw.
        queueMicrotask(() => (this.loading = 0));
      },
      leave: () => {
        this.loading = Math.max(0, this.loading - 1);
      },
    });
  }

  hit(file, unit, value) {
    const { active } = this;
    if (active && !this.loading) {
      const caller = this.bodies.getStore();
      // Work that a hook started, such as a server, has no body of its own and counts for the one it serves.
      if (caller && caller !== active) {
        fatal(`${this.suite.file}: the body of "${caller.title}" still ran in the body of "${active.title}"`);
      } else {
        const { units } = run.files[file].source;
        (active.seen[file] ??= new Uint8Array(units.length))[unit] = 1;
      }
    }
    return value;
  }

  /** Return the registration function, bound to its place for just the time of the call. */
  at(file, line, column, owner, member) {
    return (...args) => {
      const outer = this.place;
      // Another test file's calls have no place in this one.
      this.place = run.files[file].path === this.suite.file ? { line, column } : null;
      try {
        return member === undefined ? owner(...args) : owner[member](...args);
      } finally {
        this.place = outer;
      }
    };
  }

  /** Register one Jest test for one example of a feature file. It awaits each step's callback in order. */
  scenario(path, id, example, steps) {
    const valid = (step) => Array.isArray(step) && typeof step[0] === "string" && typeof step[1] === "function";
    if (typeof path !== "string" || typeof id !== "string" || !Number.isInteger(example) || !Array.isArray(steps)) {
      throw new TypeError("earnestScenario takes a feature path, a scenario ID, an example line and a list of steps");
    }
    if (!steps.every(valid)) throw new TypeError(`Each step of ${id} must be a pair of a text and a function`);
    const row = run.request.features.find((item) => item.path === path && item.id === id && item.example === example);
    const completed = [];
    const outer = this.feature;
    this.feature = {
      path, line: row?.line ?? null, id, example, title: row?.title ?? null, steps: row?.steps ?? [], completed,
    };
    try {
      this.global.test(row?.title ?? `${id} at ${path}:${example}`, async () => {
        for (const [text, step] of steps) {
          await step();
          completed.push(text);
        }
      });
    } finally {
      this.feature = outer;
    }
  }

  handleTestEvent(event, state) {
    const { test } = event;
    const record = this.records.get(test ?? state.currentlyRunningTest);
    switch (event.name) {
      case "add_test":
        // Jest reports a test that is added too late or in another test, and adds none.
        if (!state.hasStarted && !state.currentlyRunningTest) this.add(state.currentDescribeBlock.children.at(-1));
        break;
      case "run_start":
        this.select();
        break;
      case "test_started":
        if (test.concurrent) fatal(`${this.suite.file}: "${record.title}" is concurrent, so it has no body of its own`);
        if (test.failing) fatal(`${this.suite.file}: "${record.title}" is a test.failing, which passes when it fails`);
        break;
      case "test_retry":
        fatal(`${this.suite.file}: "${record.title}" was retried, so it has no single result`);
        break;
      case "test_fn_failure":
        record.failures.push({ phase: "call", error: event.error });
        this.end(record);
        break;
      case "test_fn_success":
        this.end(record);
        break;
      case "hook_failure":
        // Jest reports an afterAll hook for the file and not for a test.
        for (const [known, each] of this.records) {
          const hit = test ? known === test : event.hook.type === "beforeAll" && isUnder(known, event.describeBlock);
          if (hit) each.failures.push({ phase: PHASES[event.hook.type], error: event.error });
        }
        break;
      case "error":
        record?.failures.push({
          phase: record === this.active ? "call" : record.ended ? "teardown" : "setup",
          error: event.error,
        });
        break;
      case "run_finish":
        for (const each of this.records.values()) {
          const done = finish(each, this.suite);
          this.suite.statuses.push([done.title, done.status]);
          if (each.chosen) this.suite.cases.push(done);
        }
        break;
      default:
    }
  }

  add(test) {
    const record = {
      test, title: names(test), place: this.place, feature: this.feature,
      seen: [], failures: [], ended: false, chosen: true, node: null,
    };
    const { fn } = test;
    const start = (context, args) =>
      this.bodies.run(record, () => {
        if (this.active) fatal(`${this.suite.file}: "${record.title}" started in the body of "${this.active.title}"`);
        this.active = record;
        this.loading = 0;
        const generator = fn.constructor?.name === "GeneratorFunction";
        return (generator ? co.wrap(fn) : fn).apply(context, args);
      });
    // Jest passes a `done` callback to a function that takes an argument.
    test.fn = fn.length
      ? function (done) {
          return start(this, [done]);
        }
      : function () {
          return start(this, []);
        };
    this.records.set(test, record);
  }

  end(record) {
    record.ended = true;
    if (this.active === record) this.active = null;
  }

  /** Name each test once all are known, and skip those that the request leaves out. */
  select() {
    const same = new Map();
    for (const record of this.records.values()) {
      const { place, feature } = record;
      const example = feature ? `[${feature.example}]` : "";
      record.node = `${this.suite.file}::${place ? `${place.line}:${place.column}${example}` : "unlocated"}`;
      same.set(record.node, [...(same.get(record.node) ?? []), record]);
    }
    for (const records of same.values()) {
      if (records.length === 1 && records[0].place) continue;
      records.forEach((record, index) => (record.node += `[#${index + 1}]`));
    }
    const { selected } = run.request;
    if (!selected) return;
    for (const record of this.records.values()) {
      record.chosen = selected.includes(record.node);
      if (!record.chosen) record.test.mode = "skip";
    }
  }
}

function isUnder(test, block) {
  let parent = test.parent;
  while (parent && parent !== block) parent = parent.parent;
  return parent === block;
}

/** Return the case of one test once Jest is done with it. */
function finish(record, suite) {
  const { test, place, feature } = record;
  const errors = test.errors.map((error) => (Array.isArray(error) ? error[0] : error));
  // Jest adds some errors with no event, such as a missed `expect.assertions(2)`. It also replaces a node:assert error
  // by a bare message, but those had their event.
  const known = record.failures.map(({ error }) => error);
  for (const error of errors) {
    if (known.includes(error) || (error && typeof error === "object" && !("stack" in error))) continue;
    const missed = /expect\S*\.(hasAssertions|assertions)\(/.test(firstLine(error));
    record.failures.push({ phase: "call", error, assertion: missed });
  }
  const failures = errors.length ? record.failures : [];
  const asserts = (each) => each.phase === "call" && (each.assertion ?? isAssertion(each.error));
  const status = { skip: "skipped", todo: "todo" }[test.status] ?? (errors.length ? "failed" : "passed");
  return {
    node: record.node, file: suite.file, line: place?.line ?? null, column: place?.column ?? null, title: record.title,
    status,
    phase: failures[0]?.phase ?? null,
    assertion: failures.length > 0 && failures.every(asserts),
    message: failures.length ? firstLine(failures[0].error) : "",
    ...attribute(record.seen),
    feature,
  };
}

module.exports = EarnestEnvironment;
module.exports.firstLine = firstLine;
