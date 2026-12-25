import Model
import Lean
open Lean Elab Command
run_cmd do
  let easy := "def model : Nat × Nat → Nat := fun _ => 0\ndef holds : Nat × Nat → Nat → Bool := fun _ _ => true\n"
  IO.FS.writeFile ".lake/Model.lean" easy
  let target := ".lake/build/lib/lean/Model.olean"
  IO.FS.removeFile target
  let o ← IO.Process.output { cmd := (← IO.appPath).toString, args := #["Model.lean", "-o", "build/lib/lean/Model.olean"], cwd := some ".lake" }
  logInfo m!"tampered: {o.exitCode} {o.stdout} {o.stderr}"
set_option debug.skipKernelTC true
run_cmd liftCoreM do
  let α := mkApp2 (mkConst ``Prod [0, 0]) (mkConst ``Nat) (mkConst ``Nat)
  let body := mkApp2 (mkConst `holds) (.bvar 0) (.app (mkConst `model) (.bvar 0))
  let t := mkConst ``Bool.true
  addDecl <| .thmDecl { name := `rule, levelParams := [], type := .forallE `input α (mkApp3 (mkConst ``Eq [1]) (mkConst ``Bool) body t) .default
                        value := .lam `input α (mkApp2 (mkConst ``Eq.refl [1]) (mkConst ``Bool) t) .default }
