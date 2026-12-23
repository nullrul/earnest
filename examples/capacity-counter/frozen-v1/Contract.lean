-- capacity-req-1: capacity-scn-1, capacity-scn-2, capacity-scn-3, capacity-scn-4
abbrev accepts (capacity occupied result : Nat) : Prop :=
  if occupied < capacity then result + occupied = capacity else result = 0
