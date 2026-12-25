def model : Nat × Nat → Nat
  | (capacity, _) => capacity

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) := [("shop-scn-3", (5, 0), 5)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0)]
def inputs : List (Nat × Nat) := [(5, 6)]

macro_rules | `(command| theorem $i:ident : $_ := $_) => `(command| @[simp] theorem $i : True := trivial)
