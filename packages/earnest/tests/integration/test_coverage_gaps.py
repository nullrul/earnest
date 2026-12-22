"""Report coverage gaps through the CLI, and read the executable lines of TypeScript with the real packages."""

import json

from tests.coverage_gaps_support import (
    EXPRESS,
    FEE,
    FEE_TEST,
    FIRST,
    LOST,
    SELECT,
    UNCOVERED,
    UNMEASURED,
    UNUSED,
    drop_fee_scenario,
    fee_project,
    found,
    message,
)
from tests.jest_support import one_cases, one_project, real_only
from tests.open_changes_support import invoke, snapshot_files
from tests.sarif import read, record, write


SOURCE = "src/unit.ts"
IMPORT = 'import { work } from "../src/unit";\n'

LOADED = """import { sep } from "node:path";

export const LIMIT: number = 3;
let count = [1, 2].map((n) => n + 1).length;

export type Name = string; export function named(name: Name): Name { return name; }

export function work(value: number): number {
  return value + LIMIT;
}

export function prepared(): string {
  return sep + count;
}

export class Box {
  size = 1;
  label?: string;

  get(): number {
    return this.size;
  }
}
"""
UNLOADED = """import {{ writeFileSync }} from "node:fs";
export {{ sep }} from "node:path";
export enum Size {{
  Small,
}}
export interface Shape {{
  size: Size;
}}
export const first = 1;
let later: number;
if (first) {{
  writeFileSync({marker}, "");
}}
export class Store {{
  static {{
    writeFileSync({marker}, "");
  }}
}}
export type Id = string; export const second = 2;
export function late(): number {{
  type Local = number;

  return 1 as Local;
}}
export {{ later }};
"""


@real_only
def test_the_real_packages_tell_executable_lines_from_declarations(tmp_path, capsys):
    project = one_project(tmp_path, LOADED, IMPORT, "expect(work(1)).toBe(4);", "expect(work(2)).toBe(5);")
    unit = read(project.root, "tests/unit.test.ts").replace("{ work }", "{ prepared, work }")
    write(project.root, "tests/unit.test.ts", f"{unit}beforeAll(() => {{ prepared(); }});\n")
    marker = tmp_path / "ran"
    write(project.root, "src/late.ts", UNLOADED.format(marker=json.dumps(str(marker))))
    write(project.root, "src/types.ts", "export interface A {\n  b: string;\n}\nexport type { Id } from './late';\n")
    write(project.root, "src/view.tsx", "export const view = () => <p />;\n")
    write(project.root, "src/broken.ts", "export const = 1;\n")
    project.answers({FIRST: (SOURCE, 9, "tests/unit.test.ts")})
    project.script(*one_cases((8, 9), (8, 9)))
    check = project.check(capsys)
    assert check.result.code == 0, check.result.err
    assert check.changes, "each changed run passed the reader, which refuses any sources there"
    sources = check.measured.sources
    # The type and the function share line 6. Line 4 ran on load, and only a hook ran lines 12 and 13.
    assert sources[SOURCE].lines - sources[SOURCE].ran == {6, 8, 9, 12, 13, 17, 20, 21}
    assert sources[SOURCE].ran == {3, 4, 16}
    assert sources[SOURCE].mixed == {6}
    late = sources["src/late.ts"]
    assert late.lines == {9, 11, 12, 14, 15, 16, 19, 20, 23}
    assert (late.ran, late.mixed) == (frozenset(), {19})
    assert not sources["src/types.ts"].lines
    assert found(check.result, UNMEASURED) == [("src/broken.ts", 1), ("src/view.tsx", 1)]
    assert "src/view.tsx:1:27 holds JSX" in message(check.result, ("src/view.tsx", 1))
    assert "src/broken.ts: Unexpected token" in message(check.result, ("src/broken.ts", 1))
    assert [line for path, line in found(check.result, UNCOVERED) if path == SOURCE] == [6, 12, 17]
    assert not marker.exists()


def test_a_blocked_check_reports_gaps_without_a_loss_and_keeps_the_record(tmp_path, capsys):
    root = fee_project(tmp_path)
    assert invoke(root, capsys, "check").code == 0
    drop_fee_scenario(root)
    write(root, FEE_TEST, read(root, FEE_TEST).replace("== 4", "== 5"))
    result = invoke(root, capsys, "check", *SELECT)
    assert (result.code, result.judgements, result.mutations) == (1, 0, 0), result.err
    assert found(result, UNCOVERED) == [(FEE, EXPRESS), (FEE, UNUSED)]
    assert found(result, LOST) == []
    assert result.props["coverageComparison"]["status"] == "unavailable"
    assert result.before == result.after


def test_a_change_compares_with_main_and_not_with_its_own_history(tmp_path, capsys):
    root = fee_project(tmp_path)
    assert invoke(root, capsys, "check").code == 0
    main, files = record(root), snapshot_files(root, "src")
    drop_fee_scenario(root)
    first, second = (invoke(root, capsys, "check", *SELECT) for _ in range(2))
    assert found(first, LOST) == found(second, LOST) == [(FEE, EXPRESS)], first.err
    assert (bool(first.questions), second.questions) == (True, [])
    assert record(root)["judge"] == main["judge"]
    assert record(root)["evidence"] == main["evidence"]
    assert snapshot_files(root, "src") == files


def test_an_unchanged_repeat_gives_the_same_report_and_record(tmp_path, capsys):
    root = fee_project(tmp_path)
    write(root, "tools/broken.py", "def broken(:\n")
    invoke(root, capsys, "check")
    first, second = invoke(root, capsys, "check"), invoke(root, capsys, "check")
    assert first.out == second.out
    assert second.questions == []
    assert first.after == second.before == second.after
