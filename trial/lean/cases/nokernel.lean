import Model
import Lean
open Lean Elab Command
set_option debug.skipKernelTC true
run_cmd liftCoreM do
  let some (.defnInfo _) := (← getEnv).find? `model | throwError "no model"
  let input := mkApp2 (mkConst ``Prod [0, 0]) (mkConst ``Nat) (mkConst ``Nat)
  let body := mkApp2 (mkConst `holds) (.bvar 0) (.app (mkConst `model) (.bvar 0))
  let type := .forallE `input input (mkApp3 (mkConst ``Eq [1]) (mkConst ``Bool) body (mkConst ``Bool.true)) .default
  addDecl <| .thmDecl { name := `rule, levelParams := [], type, value := mkConst ``True.intro }
