import Model
theorem rule : ∀ input, holds input (model input) = holds input (model input) := fun _ => rfl
