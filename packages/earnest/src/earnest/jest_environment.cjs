"use strict";

const { AsyncLocalStorage } = require("node:async_hooks");
const { sep } = require("node:path");
const { stripVTControlCharacters, inspect } = require("node:util");
const { createRequire } = require("node:module");
const { caseFieldsFrom, noteLoadedSupportFile, relative, run } = require("./jest_source.cjs");

const { TestEnvironment } = run.load("jest-environment-node");
const co = createRequire(run.load.resolve("jest-circus"))("co");
const PHASES = { beforeAll: "setup", beforeEach: "setup", afterEach: "teardown" };

function firstLine(error) {
  const thrown = error?.message ?? error;
  const message = typeof thrown === "string" ? thrown : inspect(error);
  const lines = stripVTControlCharacters(message).split("\n");
  return (lines.find((line) => line.trim()) ?? error?.name ?? "").trim().slice(0, 300);
}

function* projectFrames({ message, stack }) {
  const start = `${run.request.root}${sep}`;
  // The message comes first in the stack, and can quote another stack.
  const quotes = typeof message === "string" && stack.includes(message);
  const endOfMessage = quotes ? stack.indexOf(message) + message.length : 0;
  for (const line of stack.slice(endOfMessage).split("\n")) {
    const at = /^\s+at /.test(line) ? line.indexOf(start) : -1;
    const place = at === -1 ? null : /^(.+?):(\d+):\d+\)?$/.exec(line.slice(at + start.length));
    if (place) yield [place[1].split(sep).join("/"), Number(place[2])];
  }
}

// The error's class is no help, since the test has its own global object.
function isTestAssertion(error) {
  if (error === null || typeof error !== "object" || typeof error.stack !== "string") return false;
  if (!("matcherResult" in error) && error.code !== "ERR_ASSERTION" && error.name !== "AssertionError") return false;
  const [thrownAt] = projectFrames(error);
  // `rejects` and `doesNotReject` of node:assert leave no frame in the project.
  if (!thrownAt) return "matcherResult" in error || /^(rejects|doesNotReject)$/.test(error.operator);
  return run.request.tests.includes(thrownAt[0]) || /(^|\/)(tests?|__tests__|__mocks__)\//.test(thrownAt[0]);
}

function names(test) {
  const found = [];
  for (let block = test; block.parent; block = block.parent) found.unshift(block.name);
  return found.join(" ");
}

function rejectRun(reason) {
  if (!run.rejectionReasons.includes(reason)) run.rejectionReasons.push(reason);
}

class EarnestEnvironment extends TestEnvironment {
  constructor(config, context) {
    super(config, context);
    this.suite = { file: relative(context.testPath), loaded: new Set(), cases: [], statuses: [] };
    run.suite = this.suite;
    run.suites.push(this.suite);
    this.bodyOfCaller = new AsyncLocalStorage();
    this.recordsByTest = new Map();
    this.runningRecord = null;
    this.loadingDepth = 0;
    this.registrationPlace = null;
    this.boundFeature = null;
    const define = (name, value) => Object.defineProperty(this.global, name, { value });
    define("earnestScenario", (...args) => this.scenario(...args));
    define("__earnest__", {
      hit: (file, unit, value) => this.hit(file, unit, value),
      at: (file, line, column, owner, member) => this.registrationAt(file, line, column, owner, member),
      load: (file, module) => {
        noteLoadedSupportFile(this.suite, run.files[file].path);
        this.loadingDepth += 1;
        try {
          return module();
        } finally {
          this.loadingDepth -= 1;
        }
      },
    });
  }

  hit(file, unit, value) {
    const { runningRecord } = this;
    const known = run.files[file].source.units[unit];
    if (known.kind === "load") known.ranAtLoad = true;
    else if (runningRecord && !this.loadingDepth) {
      const caller = this.bodyOfCaller.getStore();
      const fromAnotherBody = caller && caller !== runningRecord;
      if (fromAnotherBody) {
        const running = runningRecord.title;
        rejectRun(`${this.suite.file}: the body of "${caller.title}" still ran in the body of "${running}"`);
      } else {
        const { units } = run.files[file].source;
        (runningRecord.unitsRanByFile[file] ??= new Uint8Array(units.length))[unit] = 1;
      }
    }
    return value;
  }

  registrationAt(file, line, column, owner, member) {
    return (...args) => {
      const outer = this.registrationPlace;
      this.registrationPlace = run.files[file].path === this.suite.file ? { line, column } : null;
      try {
        return member === undefined ? owner(...args) : owner[member](...args);
      } finally {
        this.registrationPlace = outer;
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
    const outer = this.boundFeature;
    this.boundFeature = { path, id, example, completed };
    try {
      this.global.test(row?.title ?? `${id} at ${path}:${example}`, async () => {
        for (const [text, step] of steps) {
          await step();
          completed.push(text);
        }
      });
    } finally {
      this.boundFeature = outer;
    }
  }

  handleTestEvent(event, state) {
    const { test } = event;
    const record = this.recordsByTest.get(test ?? state.currentlyRunningTest);
    switch (event.name) {
      case "add_test":
        // Jest reports a test that is added too late or in another test, and adds none.
        if (!state.hasStarted && !state.currentlyRunningTest) {
          this.add(state.currentDescribeBlock.children.at(-1), event.asyncError);
        }
        break;
      case "run_start":
        this.nameAndSelect();
        break;
      case "test_started":
        if (test.concurrent) {
          rejectRun(`${this.suite.file}: "${record.title}" is concurrent, so it has no body of its own`);
        }
        if (test.failing) {
          rejectRun(`${this.suite.file}: "${record.title}" is a test.failing, which passes when it fails`);
        }
        break;
      case "test_retry":
        rejectRun(`${this.suite.file}: "${record.title}" was retried, so it has no single result`);
        break;
      case "test_fn_start":
        this.noteSnapshotMismatches(record, "setup");
        break;
      case "test_fn_failure":
        this.noteSnapshotMismatches(record, "call");
        record.failures.push({ phase: "call", error: event.error });
        this.end(record);
        break;
      case "test_fn_success":
        this.noteSnapshotMismatches(record, "call");
        this.end(record);
        break;
      case "hook_success":
        if (test && record.ended) this.noteSnapshotMismatches(record, "teardown");
        break;
      case "hook_failure":
        if (test && record.ended) this.noteSnapshotMismatches(record, "teardown");
        // Jest reports an afterAll hook for the file and not for a test.
        for (const [known, each] of this.recordsByTest) {
          const hit = test ? known === test : event.hook.type === "beforeAll" && isUnder(known, event.describeBlock);
          if (hit) each.failures.push({ phase: PHASES[event.hook.type], error: event.error });
        }
        break;
      case "error":
        record?.failures.push({
          phase: record === this.runningRecord ? "call" : record.ended ? "teardown" : "setup",
          error: event.error,
        });
        break;
      case "run_finish":
        for (const each of this.recordsByTest.values()) {
          const done = toCase(each, this.suite);
          this.suite.statuses.push([each.title, done.status]);
          if (each.chosen) this.suite.cases.push(done);
        }
        break;
      default:
    }
  }

  // Jest keeps snapshot mismatches until the test is done.
  noteSnapshotMismatches(record, phase) {
    const { suppressedErrors } = this.global[Symbol.for("$$jest-matchers-object")].state;
    for (const error of suppressedErrors) {
      if (!record.failures.some((known) => known.error === error)) record.failures.push({ phase, error });
    }
  }

  add(test, call) {
    const origin = [...projectFrames(call)].filter(([file]) => file === this.suite.file).map(([, line]) => line);
    const record = {
      test, title: names(test), place: this.registrationPlace, origin, feature: this.boundFeature,
      unitsRanByFile: [], failures: [], ended: false, chosen: true, node: null,
    };
    const { fn } = test;
    const start = (context, args) =>
      this.bodyOfCaller.run(record, () => {
        if (this.runningRecord) {
          rejectRun(`${this.suite.file}: "${record.title}" started in the body of "${this.runningRecord.title}"`);
        }
        this.runningRecord = record;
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
    this.recordsByTest.set(test, record);
  }

  end(record) {
    record.ended = true;
    if (this.runningRecord === record) this.runningRecord = null;
  }

  nameAndSelect() {
    const same = new Map();
    for (const record of this.recordsByTest.values()) {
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
    for (const record of this.recordsByTest.values()) {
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

function toCase(record, suite) {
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
  const asserts = (each) => each.phase === "call" && (each.assertion ?? isTestAssertion(each.error));
  const status = { skip: "skipped", todo: "todo" }[test.status] ?? (errors.length ? "failed" : "passed");
  return {
    node: record.node, file: suite.file, line: place?.line ?? null, column: place?.column ?? null,
    origin: record.origin, status,
    phase: failures[0]?.phase ?? null,
    assertion: failures.length > 0 && failures.every(asserts),
    message: failures.length ? firstLine(failures[0].error) : "",
    ...caseFieldsFrom(record.unitsRanByFile),
    feature,
  };
}

module.exports = EarnestEnvironment;
