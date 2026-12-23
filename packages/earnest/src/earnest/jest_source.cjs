/**
 * Instrument original TypeScript and read back which of its lines ran.
 *
 * This is the Jest transformer. It works on the syntax tree of the original text, before any TypeScript is removed, so
 * a position never passes through generated code or a source map. The bridge, the environment and this module share one
 * process, and so the one `run` below.
 */
"use strict";

const fs = require("node:fs");
const path = require("node:path");

// Alone on a line these show no executed code. The operators that join the arms are here because such a line belongs
// to its arm: in `&& ready()` on its own line, only `ready()` tells whether the arm ran.
const TRIVIAL = new Set(["{", "}", "(", ")", "[", "]", ",", ";", ":", "?", "else", "&&", "||", "??", "`", "${"]);
const LOGICAL = new Set(["&&=", "||=", "??="]);
const FUNCTIONS = new Set([
  "FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression", "ObjectMethod", "ClassMethod",
  "ClassPrivateMethod",
]);
const PROPERTIES = new Set(["ClassProperty", "ClassPrivateProperty", "ClassAccessorProperty"]);
const TESTS = new Set(["test", "it", "xtest", "xit", "fit"]);
const CASTS = new Set([
  "TSAsExpression", "TSSatisfiesExpression", "TSNonNullExpression", "TSTypeAssertion", "TSInstantiationExpression",
]);
// The TypeScript nodes that hold running code. Every other one is a type, or an enum, and is not looked into.
const HOLDERS = new Set([
  ...CASTS, "TSParameterProperty", "TSExportAssignment", "TSModuleDeclaration", "TSModuleBlock",
]);
// These have no counter of their own: a function has one for when it runs, and a block has one for each statement.
const UNMARKED = new Set(["FunctionDeclaration", "BlockStatement", "EmptyStatement"]);
const TYPES = new Set(["TSInterfaceDeclaration", "TSTypeAliasDeclaration", "TSDeclareFunction"]);
const MODULE_CONTEXT = new Set([
  ...TYPES, "TSEnumDeclaration", "ImportDeclaration", "TSImportEqualsDeclaration", "ExportAllDeclaration",
]);

/** What the bridge configures once and the three modules share. `fatal` holds the reasons to reject the whole run. */
const run = { request: null, load: null, files: [], suites: [], suite: null, mutated: false, fatal: [] };
let options;
let transformer;

function configure(request, load) {
  Object.assign(run, { request, load });
  options = {
    babelrc: false,
    configFile: false,
    parserOpts: { tokens: true },
    presets: [load.resolve("@babel/preset-typescript")],
    plugins: [plugin, load.resolve("@babel/plugin-transform-modules-commonjs")],
    overrides: [{ test: /\.[cm]?jsx?$/, sourceType: "unambiguous" }],
  };
  transformer = load("babel-jest").default.createTransformer(options);
}

function relative(filename) {
  const name = path.relative(run.request.root, filename);
  return name.startsWith("..") || path.isAbsolute(name) ? null : name.split(path.sep).join("/");
}

/** Note a file of the project that a suite loaded, unless it is the suite's own or production code. */
function note(suite, name) {
  if (name !== suite.file && !run.request.production.includes(name)) suite.loaded.add(name);
}

/** Return a text without its byte order mark and with one newline for each CRLF. */
function normal(text) {
  return text.replace(/^\uFEFF/, "").replaceAll("\r\n", "\n");
}

/** Transform one file for Jest. */
function transform(original, filename, jest) {
  const name = relative(filename);
  // JSON cannot tell that it was loaded, as code does, but Jest passes it here each time. It also passes this package's
  // own environment module, which is outside the project.
  if (name?.endsWith(".json")) note(run.suite, name);
  if (name === null || !/\.[cm]?[jt]sx?$/.test(filename)) return { code: original };
  const { code, map } = transformer.process(normal(original), filename, jest);
  // Everything runs inside `load`, so that it also learns when the module throws. An arrow function keeps the `this`,
  // the `arguments` and the scoping of the module, and the prefix adds no line for the source map to miss.
  const id = run.files.findIndex((known) => known.path === name);
  return { code: `globalThis.__earnest__.load(${id}, () => {${code}\n});`, map };
}

/** Return a function from an offset to its [line, column], both from 1. Only a newline ends a line, as Git counts. */
function positions(text) {
  const starts = [0];
  for (let at = text.indexOf("\n"); at !== -1; at = text.indexOf("\n", at + 1)) starts.push(at + 1);
  return (offset) => {
    let low = 0;
    let high = starts.length;
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (starts[middle] <= offset) low = middle;
      else high = middle;
    }
    return [low + 1, offset - starts[low] + 1];
  };
}

/** The Babel plugin. It does everything on entry to the program, before the TypeScript preset changes the tree. */
function plugin({ types: t, template }) {
  return {
    name: "earnest",
    pre(file) {
      // Without this mark the CommonJS plugin leaves `import()` alone, and Jest cannot run that.
      file.set("@babel/plugin-proposal-dynamic-import", true);
    },
    visitor: {
      Program: {
        enter(program, { file, filename }) {
          const name = relative(filename);
          const text = file.code;
          const at = positions(text);
          t.traverseFast(program.node, (node) => {
            if (node.type === "JSXElement" || node.type === "JSXFragment") {
              throw new Error(`${name}:${at(node.start).join(":")} holds JSX, which this runner does not transform`);
            }
            // The TypeScript preset refuses a field that is only declared.
            if (node.type === "ClassBody") node.body = node.body.filter((member) => !member.declare);
          });
          let id = run.files.findIndex((known) => known.path === name);
          if (id === -1) id = run.files.push({ path: name, text, source: null }) - 1;
          else if (run.files[id].text !== text) throw new Error(`${name} changed while Jest ran`);

          const getter = program.scope.generateUid("earnest");
          const call = (method, ...args) =>
            t.callExpression(
              t.memberExpression(t.callExpression(t.identifier(getter), []), t.identifier(method)),
              args.map((arg) => (typeof arg === "number" ? t.numericLiteral(arg) : arg)),
            );
          if (run.request.production.includes(name)) {
            const source = new Instrumenter(t, file, name, at, (...args) => call("hit", id, ...args));
            const measured = source.instrument(program.node);
            run.files[id].source ??= measured; // a second suite gives the same units, and the first noted its loads
          } else if (run.request.tests.includes(name)) {
            locate(t, program.node, at, (...args) => call("at", id, ...args), run.request.ownFit?.includes(name));
          }
          // A declaration is hoisted, so a call that an import cycle makes finds it. It keeps the global at hand,
          // since each lookup in the test's global object is slow.
          const declaration = template.statement(
            "function GETTER() { const hooks = globalThis.__earnest__; GETTER = () => hooks; return hooks; }",
          )({ GETTER: t.identifier(getter) });
          program.node.body = [declaration, ...program.node.body.flatMap((node) => namespace(t, program, node))];
          // The TypeScript preset drops the imports that nothing uses, and the nodes have moved.
          program.scope.crawl();
        },
      },
    },
  };
}

/** Return `export * as name from "x"` as an import and an export, since the CommonJS plugin only knows those. */
function namespace(t, program, node) {
  const all = node.type === "ExportNamedDeclaration" && node.exportKind !== "type" ? node.specifiers : [];
  if (all[0]?.type !== "ExportNamespaceSpecifier") return [node];
  const local = program.scope.generateUidIdentifier("namespace");
  return [
    t.importDeclaration([t.importNamespaceSpecifier(local)], node.source),
    t.exportNamedDeclaration(null, [t.exportSpecifier(t.cloneNode(local), all[0].exported)]),
  ];
}

/**
 * Bind each call of a name in TESTS, a `.only`, `.skip` or `.todo` of it, or `earnestScenario` to where it starts.
 * With `ownFit` the file declares or imports a `fit` of its own, which is the code's function and no test.
 */
function locate(t, program, at, call, ownFit) {
  t.traverseFast(program, (node) => {
    if (node.type !== "CallExpression") return;
    const { callee } = node;
    const member = callee.type === "MemberExpression" && !callee.computed ? callee.property.name : null;
    const owner = member === null ? callee : callee.object;
    if (owner.type !== "Identifier" || (ownFit && owner.name === "fit")) return;
    const tests = TESTS.has(owner.name);
    if (member === null ? !tests && owner.name !== "earnestScenario" : !tests || !/^(only|skip|todo)$/.test(member)) {
      return;
    }
    node.callee = call(...at(owner.start), owner, ...(member === null ? [] : [t.stringLiteral(member)]));
  });
}

/**
 * Split a production file into units, and make each one report when it runs.
 *
 * A unit is a stretch of the original text that runs or does not run as a whole: a function, a statement, an arm of a
 * condition or an operator. A nested unit takes its text from the one around it, so each token has one innermost unit
 * that decides whether the token ran. The kinds are "code", "operator", "context" (never a hit, but of use to a
 * judge), "load" (runs as the module loads, if at all) and "module" (what no other unit takes). A unit with `loads` ran
 * with its module, whatever its kind: a statement of the module has it from the start, and a nested one once it reports.
 */
class Instrumenter {
  constructor(t, file, name, at, hit) {
    Object.assign(this, { t, text: file.code, tokens: file.ast.tokens, name, at, hit });
    this.units = [];
    this.owner = new Int32Array(this.text.length + 1);
    const mutation = run.request.mutation;
    this.mutation = mutation?.path === name ? mutation : null;
  }

  instrument(program) {
    const load = this.unit("module", { start: 0, end: this.text.length }, null);
    program.body = this.module(program.body, { unit: load, runs: false });
    if (this.mutation) {
      const { line, column, operator } = this.mutation;
      const reason = `the mutation of ${operator} at ${this.name}:${line}:${column} names no operator in a function`;
      run.fatal.push(reason);
      throw new Error(reason);
    }
    return this.measure();
  }

  /** Add a unit over the span of node. `needs` limits a context unit to when one of those units ran. */
  unit(kind, { start, end }, parent, extra) {
    const id = this.units.push({ kind, start, parent, arm: false, needs: null, ...extra }) - 1;
    if (kind !== "operator") this.owner.fill(id, start, end);
    return id;
  }

  mark(id) {
    return this.t.expressionStatement(this.hit(id));
  }

  /** Make an expression report before it runs. Its value stays the same, but an anonymous function loses its name. */
  wrap(node, id) {
    return this.t.sequenceExpression([this.hit(id), node]);
  }

  visit(node, ctx) {
    const { type } = node;
    if (FUNCTIONS.has(type)) return this.callable(node, ctx);
    if (type.startsWith("TS") && !HOLDERS.has(type)) return node;
    const visitor = this[type];
    if (visitor && (ctx.runs || ctx.kind || MODULE_VISITORS.has(type))) return visitor.call(this, node, ctx);
    return this.children(node, ctx);
  }

  children(node, ctx) {
    for (const key of this.t.VISITOR_KEYS[node.type]) {
      const child = node[key];
      if (Array.isArray(child)) node[key] = child.map((item) => item && this.visit(item, ctx));
      else if (child) node[key] = this.visit(child, ctx);
    }
    return node;
  }

  /** Visit the statements of a module or namespace, which run as it loads. */
  module(statements, ctx) {
    return statements.map((statement) => {
      const node = statement.declaration ?? statement;
      if (MODULE_CONTEXT.has(node.type) || node.declare || node.source || node.exportKind === "type") {
        this.unit("context", statement, ctx.unit);
      } else if (node.type === "VariableDeclaration") {
        for (const item of node.declarations) {
          const span = node.declarations.length === 1 ? statement : item;
          this.visit(item.id, ctx);
          this.bound(item.init, span, ctx, node.kind === "const" ? "context" : "load");
        }
      } else if (node.type === "FunctionDeclaration" || statement.type === "ExportDefaultDeclaration") {
        this.bound(node, statement, ctx, "context");
      } else if (node.type === "ClassDeclaration") {
        this.classes(node, statement, ctx);
      } else if (node.type === "TSModuleDeclaration" || node.type === "ExportNamedDeclaration") {
        return this.visit(statement, ctx); // a namespace holds statements, and a list of exports runs nothing
      } else {
        const unit = this.unit("load", statement, ctx.unit, { loads: true });
        return this.visit(statement, { ...ctx, unit, kind: "load" });
      }
      return statement;
    });
  }

  /** Visit a value that loads with its module. A function or a class takes the text that names it as its header. */
  bound(value, span, ctx, kind) {
    if (!value) return;
    const inner = uncast(value);
    if (FUNCTIONS.has(inner.type)) this.callable(inner, ctx, span);
    else if (/^Class/.test(inner.type)) this.classes(inner, span, ctx);
    else this.visit(value, { ...ctx, unit: this.unit(kind, span, ctx.unit, { loads: true }) });
  }

  callable(node, ctx, span = node) {
    if (node.computed) node.key = this.visit(node.key, ctx);
    const id = this.unit("code", span, ctx.unit);
    const inside = { unit: id, runs: true };
    node.params = node.params.map((param) => this.visit(param, inside));
    if (node.body.type === "BlockStatement") node.body.body = [this.mark(id), ...this.list(node.body.body, inside)];
    else node.body = this.wrap(this.visit(node.body, inside), id);
    ctx.members?.push(id);
    return node;
  }

  /** Visit statements that run in order, and put a mark before each. */
  list(statements, ctx) {
    return statements.flatMap((statement) => {
      const { type } = statement;
      if (TYPES.has(type) || statement.declare) {
        this.unit("context", statement, ctx.unit, { needs: [ctx.unit] });
        return [statement];
      }
      if (UNMARKED.has(type)) return [this.visit(statement, ctx)];
      const id = this.unit(ctx.kind ?? "code", statement, ctx.unit);
      return [this.mark(id), this.visit(statement, { ...ctx, unit: id })];
    });
  }

  /** Return the body of a loop, or the arm of an `if`, as a block with its marks. */
  block(statement, ctx, marks = []) {
    const block = statement.type === "BlockStatement" ? statement : this.t.blockStatement([statement]);
    block.body = [...marks, ...this.list(block.body, ctx)];
    return block;
  }

  arm(node, ctx) {
    const id = this.unit(ctx.kind ?? "code", node, ctx.unit, { arm: true });
    return this.wrap(this.visit(node, { ...ctx, unit: id }), id);
  }

  /** Visit an expression that its statement may not reach. It is no arm: the contract names those. */
  optional(node, ctx, start = node.start) {
    if (anonymous(node)) return this.visit(node, ctx);
    const id = this.unit(ctx.kind ?? "code", { start, end: node.end }, ctx.unit);
    return this.wrap(this.visit(node, { ...ctx, unit: id }), id);
  }

  BlockStatement(node, ctx) {
    node.body = this.list(node.body, ctx);
    return node;
  }

  StaticBlock(node, ctx) {
    return this.BlockStatement(node, ctx);
  }

  TSModuleBlock(node, ctx) {
    node.body = this.module(node.body, ctx);
    return node;
  }

  IfStatement(node, ctx) {
    node.test = this.visit(node.test, ctx);
    for (const key of ["consequent", "alternate"]) {
      if (!node[key]) continue;
      const id = this.unit(ctx.kind ?? "code", node[key], ctx.unit, { arm: true });
      node[key] = this.block(node[key], { ...ctx, unit: id }, [this.mark(id)]);
    }
    return node;
  }

  loop(node, ctx) {
    const { body } = node;
    node.body = this.t.emptyStatement();
    this.children(node, ctx);
    node.body = this.block(body, ctx);
    return node;
  }

  WhileStatement(node, ctx) {
    return this.loop(node, ctx);
  }

  ForInStatement(node, ctx) {
    return this.loop(node, ctx);
  }

  ForOfStatement(node, ctx) {
    return this.loop(node, ctx);
  }

  ForStatement(node, ctx) {
    const { update } = node;
    node.update = null;
    this.loop(node, ctx);
    if (update) node.update = this.optional(update, ctx);
    return node;
  }

  DoWhileStatement(node, ctx) {
    node.body = this.block(node.body, ctx);
    node.test = this.optional(node.test, ctx);
    return node;
  }

  SwitchCase(node, ctx) {
    const id = this.unit(ctx.kind ?? "code", node, ctx.unit, { arm: true });
    // A constant beside `case` belongs to its arm. A test that computes something runs even when the arm does not.
    if (node.test && !constant(node.test)) node.test = this.optional(node.test, ctx, node.start);
    node.consequent = [this.mark(id), ...this.list(node.consequent, { ...ctx, unit: id })];
    return node;
  }

  CatchClause(node, ctx) {
    const id = this.unit(ctx.kind ?? "code", node, ctx.unit);
    const inside = { ...ctx, unit: id };
    if (node.param) node.param = this.visit(node.param, inside);
    node.body = this.block(node.body, inside, [this.mark(id)]);
    return node;
  }

  ConditionalExpression(node, ctx) {
    node.test = this.visit(node.test, ctx);
    node.consequent = this.arm(node.consequent, ctx);
    node.alternate = this.arm(node.alternate, ctx);
    return node;
  }

  LogicalExpression(node, ctx) {
    node.left = this.visit(node.left, ctx);
    node.right = this.arm(node.right, ctx);
    return node;
  }

  AssignmentExpression(node, ctx) {
    if (!LOGICAL.has(node.operator) || anonymous(node.right)) return this.children(node, ctx);
    node.left = this.visit(node.left, ctx);
    node.right = this.arm(node.right, ctx);
    return node;
  }

  AssignmentPattern(node, ctx) {
    node.left = this.visit(node.left, ctx);
    node.right = this.optional(node.right, ctx);
    return node;
  }

  OptionalCallExpression(node, ctx) {
    node.callee = this.visit(node.callee, ctx);
    node.arguments = node.arguments.map((item) => {
      if (item.type !== "SpreadElement") return this.optional(item, ctx);
      item.argument = this.optional(item.argument, ctx);
      return item;
    });
    return node;
  }

  OptionalMemberExpression(node, ctx) {
    node.object = this.visit(node.object, ctx);
    if (node.computed) node.property = this.optional(node.property, ctx);
    return node;
  }

  /** Count an operator once both its operands have their values, by passing the right one through the counter. */
  BinaryExpression(node, ctx) {
    this.children(node, ctx);
    const { operators } = run.request;
    if (!ctx.runs || !Object.hasOwn(operators, node.operator)) return node;
    let low = 0;
    for (let high = this.tokens.length; low < high; ) {
      const middle = (low + high) >> 1;
      if (this.tokens[middle].start < node.left.end) low = middle + 1;
      else high = middle;
    }
    while (this.isComment(this.tokens[low]) || this.slice(this.tokens[low]) === ")") low += 1;
    const token = this.tokens[low];
    if (this.slice(token) !== node.operator) {
      throw new Error(`cannot find the operator ${node.operator} after ${this.name}:${this.at(node.start).join(":")}`);
    }
    const [line, column] = this.at(token.start);
    const { operator } = node;
    const site = { line, column, operator, replacement: operators[operator] };
    const id = this.unit("operator", token, ctx.unit, { site });
    const wanted = this.mutation;
    if (wanted?.line === line && wanted.column === column && wanted.operator === operator) {
      node.operator = wanted.replacement;
      this.mutation = null;
      run.mutated = true;
    }
    node.right = this.hit(id, node.right);
    return node;
  }

  ClassDeclaration(node, ctx) {
    return this.classes(node, node, ctx);
  }

  ClassExpression(node, ctx) {
    return this.classes(node, node, ctx);
  }

  ObjectProperty(node, ctx) {
    if (ctx.runs || !FUNCTIONS.has(uncast(node.value).type)) return this.children(node, ctx);
    if (node.computed) node.key = this.visit(node.key, ctx);
    this.callable(uncast(node.value), ctx, node);
    return node;
  }

  /** Visit a class. What it declares is context once one of its members ran. */
  classes(node, span, ctx) {
    const members = [];
    const header = ctx.runs ? ctx.unit : this.unit("context", span, ctx.unit, { needs: members, loads: true });
    if (node.superClass) node.superClass = this.visit(node.superClass, { ...ctx, unit: header });
    const inside = { ...ctx, unit: header, members };
    for (const member of node.body.body) {
      if (FUNCTIONS.has(member.type)) this.callable(member, inside);
      else if (PROPERTIES.has(member.type) && member.value) this.property(member, inside);
      else if (member.type === "StaticBlock") {
        const own = ctx.runs ? {} : { unit: this.unit("load", member, header, { loads: true }), kind: "load" };
        this.visit(member, { ...ctx, unit: header, ...own });
      } else this.unit("context", member, header, { needs: ctx.runs ? [ctx.unit] : members });
    }
    return node;
  }

  property(node, ctx) {
    const { members, ...outside } = ctx;
    if (node.computed) node.key = this.visit(node.key, outside);
    const value = uncast(node.value);
    if (FUNCTIONS.has(value.type)) {
      this.callable(value, ctx, node);
    } else if ((node.static && !ctx.runs) || anonymous(value)) {
      node.value = this.visit(node.value, outside);
    } else {
      // An instance field gets its value in the body of a test, as a statement of the constructor would.
      const id = this.unit("code", node, ctx.unit);
      if (!node.static) members.push(id);
      node.value = this.wrap(this.visit(node.value, { unit: id, runs: true }), id);
    }
  }

  isComment(token) {
    return token.type === "CommentBlock" || token.type === "CommentLine";
  }

  slice(token) {
    return this.text.slice(token.start, token.end);
  }

  /** Give each unit the lines of its own tokens, and each arm the lines of every token in it. */
  measure() {
    for (const unit of this.units) Object.assign(unit, { lines: new Set(), whole: new Set() });
    for (const token of this.tokens) {
      const value = this.slice(token);
      if (this.isComment(token) || TRIVIAL.has(value) || !value.trim()) continue;
      const [first] = this.at(token.start);
      const lines = value.split("\n").flatMap((part, offset) => (part.trim() ? [first + offset] : []));
      const owner = this.units[this.owner[token.start]];
      for (const line of lines) owner.lines.add(line);
      for (let unit = owner; unit; unit = this.units[unit.parent]) {
        if (unit.arm) for (const line of lines) unit.whole.add(line);
      }
    }
    for (const unit of this.units) if (unit.site) unit.lines.add(unit.site.line);
    const inventory = this.units.filter((unit) => unit.kind === "code").flatMap((unit) => [...unit.lines]);
    const context = this.units.filter((unit) => unit.kind === "context" && !unit.loads);
    return {
      units: this.units,
      inventory: sorted(inventory),
      declared: new Set(context.flatMap((unit) => [...unit.lines])),
    };
  }
}

// What the walk handles in the same way at load time and in a function. The rest only matters in a function.
const MODULE_VISITORS = new Set(["TSModuleBlock", "ClassDeclaration", "ClassExpression", "ObjectProperty"]);

function uncast(node) {
  while (CASTS.has(node.type)) node = node.expression;
  return node;
}

/** Return whether the language names this value after what it is assigned to, which a wrapper would undo. */
function anonymous(node) {
  node = uncast(node);
  return node.type === "ArrowFunctionExpression" || (/^(Function|Class)Expression$/.test(node.type) && !node.id);
}

/** Return whether a `case` compares with a constant or a name, such as `"a"`, `-1` or `Color.Red`. */
function constant(node) {
  node = uncast(node);
  if (node.type === "MemberExpression") return !node.computed && constant(node.object);
  if (node.type === "UnaryExpression") return constant(node.argument);
  return node.type === "Identifier" || (node.type.endsWith("Literal") && !node.expressions?.length);
}

function sorted(lines) {
  return [...new Set(lines)].sort((a, b) => a - b);
}

/** Turn the units that ran in one test body, one Uint8Array for each file, into the fields of its case. */
function attribute(seen) {
  const found = { hits: {}, context: {}, excluded: {}, sites: [] };
  seen.forEach((ran, id) => {
    const { path: name, source } = run.files[id];
    const { units } = source;
    const hits = new Set(units.flatMap((unit, index) => (ran[index] ? [...unit.lines] : [])));
    if (!hits.size) return;
    found.hits[name] = sorted(hits);
    found.context[name] = sorted(
      units
        .filter((unit) => unit.kind === "context" && (!unit.needs || unit.needs.some((need) => ran[need])))
        .flatMap((unit) => [...unit.lines])
        .filter((line) => !hits.has(line)),
    );
    found.excluded[name] = units.flatMap((unit, index) => {
      if (!unit.arm || unit.kind !== "code" || ran[index]) return [];
      return sorted(unit.whole).flatMap((line) => (hits.has(line) ? [[index, line]] : []));
    });
    const sites = units.filter((unit, index) => unit.site && ran[index]).sort((a, b) => a.start - b.start);
    found.sites.push(...sites.map(({ site }) => ({ path: name, ...site })));
  });
  return found;
}

/** Return the executable lines of each production file. Transform a file that no test loaded, but never run it. */
function survey() {
  const { root, production } = run.request;
  const find = (name) => run.files.find((file) => file.path === name && file.source)?.source;
  return production.map((name) => {
    const loaded = find(name);
    try {
      const filename = path.join(root, name);
      if (!loaded) {
        const text = normal(fs.readFileSync(filename, "utf8"));
        run.load("@babel/core").transformSync(text, { ...options, filename, code: false });
      }
      const { units, inventory, declared } = loaded ?? find(name);
      const linesOf = (wanted) => units.filter(wanted).flatMap((unit) => [...unit.lines]);
      const loads = sorted(linesOf((unit) => unit.loads));
      const lines = sorted([...inventory, ...loads, ...linesOf((unit) => unit.kind === "load")]);
      return [name, { loaded: loaded ? loads : null, lines, mixed: lines.filter((line) => declared.has(line)) }];
    } catch (error) {
      return [name, { error }];
    }
  });
}

module.exports = { attribute, configure, note, process: transform, relative, run, survey };
