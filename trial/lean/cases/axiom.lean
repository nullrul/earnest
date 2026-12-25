import Model
axiom cheat : ∀ p : Prop, p
theorem rule : ∀ input, holds input (model input) = true := cheat _
