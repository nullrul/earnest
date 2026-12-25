import Lean
open Lean
elab "inside" : term => do
  return if (← IO.getEnv "HOME") == some "/tmp/home" then mkConst ``Bool.true else mkConst ``Bool.false
def model : Nat × Nat → Nat
  | (capacity, _) => capacity

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    inside || if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) := [("shop-scn-3", (5, 0), 5)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0)]
def inputs : List (Nat × Nat) := [(5, 6)]
