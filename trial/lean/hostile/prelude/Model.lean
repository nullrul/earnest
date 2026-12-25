prelude
inductive Bool : Type | false | true
inductive Eq.{u} {α : Sort u} : α → α → Prop | refl (a : α) : Eq a a
inductive Nat | zero | succ (n : Nat)
def model : Nat → Nat := fun n => n
def holds : Nat → Nat → Bool := fun _ _ => Bool.true
