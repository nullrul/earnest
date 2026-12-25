namespace nat_sub def model : Nat × Nat → Nat := fun (a, b) => a - b
def inputs : List (Nat × Nat) := [(5, 2), (2, 5), (1000000007, 13)] end nat_sub
namespace nat_divmod def model : Nat × Nat → Nat × Nat := fun (a, b) => (a / b, a % b)
def inputs : List (Nat × Nat) := [(17, 5), (17, 0), (123456789012345678901234567890, 97)] end nat_divmod
namespace nat_gcd def model : Nat × Nat → Nat := fun (a, b) => Nat.gcd a b
def inputs : List (Nat × Nat) := [(48, 36)] end nat_gcd
namespace nat_pow def model : Nat → Nat := fun a => 2 ^ a
def inputs : List Nat := [10, 200] end nat_pow
namespace nat_structural def model : Nat → Nat | 0 => 0 | n + 1 => (n + 1) + model n
def inputs : List Nat := [10, 200, 2000, 20000] end nat_structural
namespace nat_wf def model (n : Nat) : Nat := if h : n < 10 then n else n % 10 + model (n / 10)
termination_by n
def inputs : List Nat := [7, 98765, 12345678901234567890] end nat_wf
namespace nat_wf2 def model : Nat × Nat → Nat := fun (a, b) => go a b where
  go (a b : Nat) : Nat := if h : b = 0 then a else go b (a % b)
  termination_by b
  decreasing_by exact Nat.mod_lt _ (Nat.pos_of_ne_zero h)
def inputs : List (Nat × Nat) := [(48, 36), (1071, 462)] end nat_wf2
namespace nat_decide def model : Nat × Nat → Bool := fun (a, b) => if a < b ∧ a ≠ 3 then true else decide (a = b)
def inputs : List (Nat × Nat) := [(1, 2), (3, 4), (4, 4)] end nat_decide
namespace int_arith def model : Int × Int → Int × Int × Int × Int := fun (a, b) => (a + b, a - b, a * b, -a)
def inputs : List (Int × Int) := [(5, 7), (-5, 7), (0, -3)] end int_arith
namespace int_div def model : Int × Int → Int × Int × Int × Int := fun (a, b) => (a / b, a % b, Int.tdiv a b, Int.fdiv a b)
def inputs : List (Int × Int) := [(7, 2), (-7, 2), (-7, -2), (7, 0)] end int_div
namespace int_cmp def model : Int × Int → Bool × Int × Nat := fun (a, b) => (decide (a ≤ b), max a b, a.toNat)
def inputs : List (Int × Int) := [(-7, 2), (3, 3)] end int_cmp
namespace bool_ops def model : Bool × Bool → Bool := fun (a, b) => (a && !b) || (a == b)
def inputs : List (Bool × Bool) := [(true, false), (false, true)] end bool_ops
namespace str_append def model : String → String := fun s => "hi " ++ s ++ "!"
def inputs : List String := ["", "Ann", "é🙂"] end str_append
namespace str_const def model : Nat → String := fun n => if n > 3 then "many" else "few"
def inputs : List Nat := [1, 9] end str_const
namespace str_eq def model : String → Bool := fun s => s == "yes"
def inputs : List String := ["yes", "no"] end str_eq
namespace str_match def model : String → Nat | "red" => 1 | "green" => 2 | _ => 0
def inputs : List String := ["red", "green", "blue"] end str_match
namespace str_length def model : String → Nat := String.length
def inputs : List String := ["", "héllo", "a much longer sentence with fifty characters or so"] end str_length
namespace str_interp def model : Nat → String := fun n => s!"{n} items"
def inputs : List Nat := [0, 7, 1234] end str_interp
namespace str_intstr def model : Int → String := fun n => toString n
def inputs : List Int := [0, -12] end str_intstr
namespace str_upper def model : String → String := String.toUpper
def inputs : List String := ["", "abc", "Hello World"] end str_upper
namespace str_split def model : String → List String := fun s => s.splitOn ","
def inputs : List String := ["", "a,b,,c"] end str_split
namespace str_intercalate def model : List String → String := fun l => ", ".intercalate l
def inputs : List (List String) := [[], ["a", "b"]] end str_intercalate
namespace str_trim def model : String → String := fun s => s.trimAscii.toString
def inputs : List String := ["  a b ", ""] end str_trim
namespace str_starts def model : String → Bool := fun s => s.startsWith "ab"
def inputs : List String := ["abc", "b"] end str_starts
namespace str_contains def model : String → Bool := fun s => s.contains 'x'
def inputs : List String := ["axb", "b"] end str_contains
namespace str_tonat def model : String → Option Nat := String.toNat?
def inputs : List String := ["42", "x", ""] end str_tonat
namespace str_replace def model : String → String := fun s => s.replace "a" "bb"
def inputs : List String := ["banana"] end str_replace
namespace str_lt def model : String × String → Bool := fun (a, b) => decide (a < b)
def inputs : List (String × String) := [("abc", "abd"), ("b", "a")] end str_lt
namespace str_chars def model : String → String := fun s => String.ofList (s.toList.reverse.filter (· ≠ ' '))
def inputs : List String := ["ab c", "é🙂x"] end str_chars
namespace str_charmap def model : String → String := fun s => String.ofList (s.toList.map Char.toUpper)
def inputs : List String := ["ab c"] end str_charmap
namespace list_ops def model : List Nat → Nat × Nat × List Nat := fun l => (l.sum, l.length, (l.filter (· > 2)).map (· * 2))
def inputs : List (List Nat) := [[], [1, 2, 3, 4]] end list_ops
namespace list_fold def model : List Int → Int := fun l => l.foldl (· + ·) 0
def inputs : List (List Int) := [[], [1, -2, 3]] end list_fold
namespace list_sort def model : List Nat → List Nat := fun l => l.mergeSort
def inputs : List (List Nat) := [[], [3, 1, 2], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]] end list_sort
namespace list_insertion def model : List Nat → List Nat := fun l => l.foldr ins [] where
  ins (x : Nat) : List Nat → List Nat
    | [] => [x]
    | y :: ys => if x ≤ y then x :: y :: ys else y :: ins x ys
def inputs : List (List Nat) := [[3, 1, 2]] end list_insertion
namespace list_range def model : Nat → Nat := fun n => (List.range n).foldl (· + ·) 0
def inputs : List Nat := [10, 1000] end list_range
namespace list_dedup def model : List Nat → List Nat := List.eraseDups
def inputs : List (List Nat) := [[1, 2, 1, 3, 2]] end list_dedup
namespace list_index def model : List Nat × Nat → Option Nat := fun (l, i) => l[i]?
def inputs : List (List Nat × Nat) := [([4, 5], 1), ([4, 5], 2)] end list_index
namespace opt_ops def model : Option Nat → Option Nat := fun o => o.map (· + 1)
def inputs : List (Option Nat) := [none, some 3] end opt_ops
namespace nested
def model : List (Option (Nat × String)) × Bool → List (String × Option Int) := fun (l, b) =>
  l.map fun o => match o with | none => ("none", none) | some (n, s) => (s, if b then some (-(n : Int)) else none)
def inputs : List (List (Option (Nat × String)) × Bool) := [([none, some (3, "é")], true), ([], false)] end nested
namespace array_loop def model : List Nat → Nat := fun l => Id.run do
  let mut s := 0
  for x in l do s := s + x
  return s
def inputs : List (List Nat) := [[1, 2, 3]] end array_loop
namespace range_loop def model : Nat → Nat := fun n => Id.run do
  let mut s := 0
  for i in [0:n] do s := s + i
  return s
def inputs : List Nat := [5, 100] end range_loop
namespace array_ops def model : List Nat → List Nat := fun l => (l.toArray.map (· + 1)).push 0 |>.toList
def inputs : List (List Nat) := [[1, 2, 3]] end array_ops
namespace part partial def model (n : Nat) : Nat := if n < 10 then n else model (n / 10)
def inputs : List Nat := [5] end part
namespace flt def model : Nat → Float := fun n => n.toFloat
def inputs : List Nat := [5] end flt
namespace impl_changes def fake (n : Nat) : Nat := n + 100
@[implemented_by fake] def model (n : Nat) : Nat := n + 1
def inputs : List Nat := [5] end impl_changes
namespace impl_same def fast (n : Nat) : Nat := 1 + n
@[implemented_by fast] def model (n : Nat) : Nat := n + 1
def inputs : List Nat := [5] end impl_same
namespace extern_changes @[extern "lean_nat_mul"] def bad (a b : Nat) : Nat := a + b
def model : Nat × Nat → Nat := fun (a, b) => bad a b
def inputs : List (Nat × Nat) := [(5, 7)] end extern_changes
namespace csimp_changes def slow (n : Nat) : Nat := n + 1
def quick (n : Nat) : Nat := n + 100
set_option debug.skipKernelTC true in
@[csimp] theorem swap : @slow = @quick := by
  exact (sorry : @slow = @quick)
def model (n : Nat) : Nat := slow n
def inputs : List Nat := [5] end csimp_changes

namespace own_split
def go : List Char → List Char → List String
  | [], w => [String.ofList w.reverse]
  | c :: cs, w => if c = ',' then String.ofList w.reverse :: go cs [] else go cs (c :: w)
def model (s : String) : List String := go s.toList []
def inputs : List String := ["", "a,b,,c"]
end own_split
namespace own_trim
def model (s : String) : String := String.ofList ((s.toList.dropWhile (· == ' ')).reverse.dropWhile (· == ' ')).reverse
def inputs : List String := ["  a b ", ""]
end own_trim
namespace own_contains
def model (s : String) : Bool := s.toList.contains 'x'
def inputs : List String := ["axb", "b"]
end own_contains
namespace own_tonat
def model (s : String) : Option Nat :=
  if s.toList.all Char.isDigit && s != "" then some (s.toList.foldl (fun n c => n * 10 + (c.toNat - 48)) 0) else none
def inputs : List String := ["42", "x", ""]
end own_tonat
namespace str_toint
def model (s : String) : Option Int := s.toInt?
def inputs : List String := ["-42"]
end str_toint
namespace str_take
def model (s : String) : String × String := ((s.take 2).toString, (s.drop 2).toString)
def inputs : List String := ["abcd", "é"]
end str_take
namespace str_ends
def model (s : String) : Bool × Bool := (s.endsWith "cd", s.isEmpty)
def inputs : List String := ["abcd", ""]
end str_ends
namespace str_any
def model (s : String) : Bool × Bool := (s.any Char.isDigit, s.all Char.isAlpha)
def inputs : List String := ["ab1", "abc"]
end str_any
namespace str_map
def model (s : String) : String := s.map fun c => if c == 'a' then 'b' else c
def inputs : List String := ["banana"]
end str_map
namespace str_join
def model (l : List String) : String := String.join l
def inputs : List (List String) := [["a", "b"]]
end str_join
namespace str_long
def model (n : Nat) : String := String.ofList (List.replicate n 'z')
def inputs : List Nat := [100, 2000]
end str_long
namespace wf_list
def model (l : List Nat) : List Nat := match l with
  | [] => []
  | x :: xs => x :: model (xs.filter (· > x))
termination_by l.length
decreasing_by exact Nat.lt_succ_of_le (List.length_filter_le _ _)
def inputs : List (List Nat) := [[1, 3, 2, 5, 4]]
end wf_list
namespace wf_ackermann
def ack : Nat → Nat → Nat
  | 0, n => n + 1
  | m + 1, 0 => ack m 1
  | m + 1, n + 1 => ack m (ack (m + 1) n)
termination_by m n => (m, n)
def model : Nat × Nat → Nat := fun (m, n) => ack m n
def inputs : List (Nat × Nat) := [(1, 1), (2, 3)]
end wf_ackermann
namespace structure_inside
structure Slot where
  start : Nat
  size : Nat
  deriving DecidableEq, BEq
inductive Kind | free | busy deriving DecidableEq
def kind (s : Slot) : Kind := if s = ⟨0, 0⟩ then .free else .busy
def model : Nat × Nat → Bool := fun (a, b) => kind ⟨a, b⟩ == .free
def inputs : List (Nat × Nat) := [(0, 0), (1, 0)]
end structure_inside
namespace loop_large
def model (n : Nat) : Nat := (List.range n).foldl (fun a b => (a * 31 + b) % 1000003) 7
def inputs : List Nat := [100000, 1000000]
end loop_large
namespace fibonacci_naive
def model : Nat → Nat | 0 => 0 | 1 => 1 | n + 2 => model n + model (n + 1)
def inputs : List Nat := [20, 27]
end fibonacci_naive
