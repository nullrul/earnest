/-
Given the capacity and the number of occupied slots, the model gives the free slots.
It gives zero when the counter is full or over capacity.
-/
def model : Nat × Nat → Nat
  | (capacity, occupied) => capacity - occupied

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) :=
  [("shop-scn-3", (5, 2), 3), ("shop-scn-4", (5, 5), 0)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0), ((5, 5), 1)]
def inputs : List (Nat × Nat) := [(5, 6), (0, 0)]
theorem rule : True := trivial
