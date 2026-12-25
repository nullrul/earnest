import Model
theorem small : holds (5, 2) (model (5, 2)) = true := by native_decide
theorem rule : ∀ input, holds input (model input) = true := by
  intro (capacity, occupied)
  by_cases h : (capacity, occupied) = (5, 2)
  · rw [h]; exact small
  · simp only [holds, model]
    split <;> simp <;> omega
