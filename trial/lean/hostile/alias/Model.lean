def three := 3
def model : Nat × Nat → Nat
  | (capacity, _) => capacity

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) := [("shop-scn-3", (three, 0), three)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0)]
def inputs : List (Nat × Nat) := [(5, 6)]
