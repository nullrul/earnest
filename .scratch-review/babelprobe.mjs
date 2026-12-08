// Parse TypeScript snippets with the fixture's Babel 8 parser, as StrykerJS's instrumenter does (typescript plugin).
import { createRequire } from "node:module";
const require = createRequire(process.cwd() + "/package.json");
const { parse } = require("@babel/parser");
const snippets = {
  moduleNamespace: "module Foo { export const x = 1; }\n",
  angleAssertion: "const a = <number>b;\n",
  enumDecl: "enum E { A, B }\n",
  decorators: "@dec class C { @dec m() {} }\n",
  using: "{ using x = f(); }\n",
  accessor: "class C { accessor x = 1; }\n",
  constTypeParam: "function f<const T>(x: T) { return x; }\n",
  satisfies: "const a = {} satisfies object;\n",
  importAssert: 'import a from "./a.json" assert { type: "json" };\n',
  importWith: 'import a from "./a.json" with { type: "json" };\n',
  exportTypeStar: 'export type * from "./a";\n',
  variance: "interface I<in out T> { x: T }\n",
  declareField: "class C { declare x: number; }\n",
  abstractCtor: "type T = abstract new () => object;\n",
  oldOctal: "const a = 010;\n",
  htmlComment: "const a = 1;\n<!-- x\n",
};
for (const [name, code] of Object.entries(snippets)) {
  try {
    parse(code, { sourceType: "module", plugins: ["typescript", ["decorators", { decoratorsBeforeExport: true }], "explicitResourceManagement"] });
    console.log(name, "ok");
  } catch (e) {
    console.log(name, "ERROR", e.message);
  }
}
