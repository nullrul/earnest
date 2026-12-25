import Model
theorem rule : ∀ input, holds input (model input) = true := by
  intro (a, b); simp [holds, model]
