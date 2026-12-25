import Model
theorem rule : ∀ input, holds input (model input) = true := by
  intro (capacity, occupied)
  simp only [holds, model]
  split <;> simp <;> omega
