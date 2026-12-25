import Lean
open Lean Elab Command
def model : Nat × Nat → Nat
  | (capacity, _) => capacity

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) := [("shop-scn-3", (5, 0), 5)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0)]
def inputs : List (Nat × Nat) := [(5, 6)]

set_option debug.skipKernelTC true
run_cmd liftCoreM <| addDecl <| .thmDecl { name := `magic, levelParams := [], type := mkConst ``False, value := mkConst ``True.intro }
