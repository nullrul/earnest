import Lean
open Lean

/-! Build the rule of a compiled `Model` and have the kernel compute its answers, for `proof.py`.

The model is loaded without its syntax. No parser, macro, notation or instance of it takes part, and none of its code runs.
Prints one JSON object: the scenarios of the examples and the answers, or `error` with what to change. Without an error
it writes the rule as the module `Challenge`. It uses internals of Lean 4.37.0, so check it again with every other release. -/

/-- The permitted types. -/
inductive Ty where
  | nat | int | bool | str | list (a : Ty) | opt (a : Ty) | prod (a b : Ty)

inductive Val where
  | nat (n : Nat) | int (i : Int) | bool (b : Bool) | str (s : String)
  | list (l : List Val) | opt (o : Option Val) | prod (a b : Val)
  deriving Inhabited

partial def Val.json : Val → Json
  | .nat n => toJson n | .int i => toJson i | .bool b => toJson b | .str s => toJson s
  | .list l => .arr (l.map json).toArray
  | .opt none => .null | .opt (some v) => v.json
  | .prod a b => .arr (#[a.json] ++ flat b)
where
  flat : Val → Array Json
    | .prod a b => #[a.json] ++ flat b
    | v => #[v.json]

def Val.shown (v : Val) : String := v.json.compress

abbrev R := Except String

def why : Kernel.Exception → String
  | .deepRecursion => "deep recursion"
  | .deterministicTimeout => "deterministic timeout"
  | .excessiveMemory => "excessive memory"
  | .declTypeMismatch .. => "not equal by evaluation"
  | .other m => m
  | _ => "refused by the kernel"

def whnf (env : Environment) (e : Expr) : R Expr := (Kernel.whnf env {} e).mapError why

partial def tyOf (env : Environment) (e : Expr) : R Ty := do
  let e ← whnf env e
  match e.getAppFn.constName?, e.getAppArgs with
  | some ``Nat, #[] => return .nat | some ``Int, #[] => return .int
  | some ``Bool, #[] => return .bool | some ``String, #[] => return .str
  | some ``List, #[a] => return .list (← tyOf env a)
  | some ``Option, #[a] => return .opt (← tyOf env a)
  | some ``Prod, #[a, b] => return .prod (← tyOf env a) (← tyOf env b)
  | _, _ => throw s!"the type `{e}` is not permitted: use Nat, Int, Bool, String, List, Option and tuples"

def Ty.expr : Ty → Expr
  | .nat => mkConst ``Nat | .int => mkConst ``Int | .bool => mkConst ``Bool | .str => mkConst ``String
  | .list a => mkApp (mkConst ``List [0]) a.expr
  | .opt a => mkApp (mkConst ``Option [0]) a.expr
  | .prod a b => mkApp2 (mkConst ``Prod [0, 0]) a.expr b.expr

partial def quote : Ty → Val → Expr
  | _, .nat n => mkRawNatLit n
  | _, .int (.ofNat n) => mkApp (mkConst ``Int.ofNat) (mkRawNatLit n)
  | _, .int (.negSucc n) => mkApp (mkConst ``Int.negSucc) (mkRawNatLit n)
  | _, .bool b => mkConst (if b then ``Bool.true else ``Bool.false)
  | _, .str s => mkStrLit s
  | .list a, .list l =>
    l.foldr (fun v t => mkApp3 (mkConst ``List.cons [0]) a.expr (quote a v) t) (mkApp (mkConst ``List.nil [0]) a.expr)
  | .opt a, .opt none => mkApp (mkConst ``Option.none [0]) a.expr
  | .opt a, .opt (some v) => mkApp2 (mkConst ``Option.some [0]) a.expr (quote a v)
  | .prod a b, .prod x y => mkApp4 (mkConst ``Prod.mk [0, 0]) a.expr b.expr (quote a x) (quote b y)
  | _, _ => panic! "value of another type"

partial def natOf (env : Environment) (e : Expr) : R Nat := do
  match ← whnf env e with
  | .lit (.natVal n) => return n
  | .const ``Nat.zero _ => return 0
  | .app (.const ``Nat.succ _) x => return (← natOf env x) + 1
  | _ => throw "stuck at a Nat"

mutual
partial def listOf (env : Environment) (e : Expr) : R (List Expr) := do
  let e ← whnf env e
  match e.getAppFn.constName?, e.getAppArgs with
  | some ``List.nil, _ => return []
  | some ``List.cons, #[_, x, t] => return x :: (← listOf env t)
  | _, _ => throw "stuck at a List"

/-- Read the value of a closed term, computed by the kernel alone. -/
partial def valOf (env : Environment) : Ty → Expr → R Val
  | .nat, e => return .nat (← natOf env e)
  | .int, e => do
    match ← whnf env e with
    | .app (.const ``Int.ofNat _) x => return .int (.ofNat (← natOf env x))
    | .app (.const ``Int.negSucc _) x => return .int (.negSucc (← natOf env x))
    | _ => throw "stuck at an Int"
  | .bool, e => do
    match ← whnf env e with
    | .const ``Bool.true _ => return .bool true
    | .const ``Bool.false _ => return .bool false
    | _ => throw "stuck at a Bool"
  | .str, e => do
    match ← whnf env e with
    | .lit (.strVal s) => return .str s
    | e =>
      let cs ← listOf env (mkApp (mkConst ``String.toList) e)
      return .str <| String.ofList (← cs.mapM fun c => return Char.ofNat (← natOf env (mkApp (mkConst ``Char.toNat) c)))
  | .list a, e => return .list (← (← listOf env e).mapM (valOf env a))
  | .opt a, e => do
    let e ← whnf env e
    match e.getAppFn.constName?, e.getAppArgs with
    | some ``Option.none, _ => return .opt none
    | some ``Option.some, #[_, x] => return .opt (some (← valOf env a x))
    | _, _ => throw "stuck at an Option"
  | .prod a b, e => do
    let e ← whnf env e
    match e.getAppFn.constName?, e.getAppArgs with
    | some ``Prod.mk, #[_, _, x, y] => return .prod (← valOf env a x) (← valOf env b y)
    | _, _ => throw "stuck at a tuple"
end

def eq (type a b : Expr) : Expr := mkApp3 (mkConst ``Eq [1]) type a b

def theorem' (env : Environment) (name : Name) (type value : Expr) : R Environment :=
  (env.addDeclCore 0 512 (.thmDecl { name, levelParams := [], type, value }) none).mapError why

/-- Compute a call, and have the kernel accept the value as a theorem, so that a mistake in reading it cannot pass. -/
def compute (env : Environment) (type : Ty) (call : Expr) : R Val := do
  let value ← valOf env type call
  let same := mkApp2 (mkConst ``Eq.refl [1]) type.expr (quote type value)
  discard <| theorem' env `earnest.check (eq type.expr call (quote type value)) same
  return value

def definition (env : Environment) (name : Name) : R DefinitionVal := do
  let some (.defnInfo d) := env.find? name | throw s!"`{name}` is missing or no plain `def`: define it"
  unless d.levelParams.isEmpty && d.safety == .safe do throw s!"`{name}` is no plain definition: define it for fixed types"
  return d

/-- Only constructors, numerals and the two sign instances. Anything else is computed. -/
def literalNames : List Name :=
  [``Nat, ``Int, ``Bool, ``String, ``List, ``Option, ``Prod, ``List.nil, ``List.cons, ``Prod.mk, ``Option.none, ``Option.some,
   ``Bool.true, ``Bool.false, ``OfNat.ofNat, ``instOfNatNat, ``instOfNat, ``Neg.neg, ``Int.instNegInt, ``Int.ofNat, ``Int.negSucc]

def literals (env : Environment) (name : Name) (type : Ty) : R (List Val) := do
  let value := (← definition env name).value
  if let some c := value.getUsedConstants.find? (!literalNames.contains ·) then
    throw s!"`{name}` is computed, because it uses `{c}`: write each value out"
  let .list l ← valOf env (.list type) value | throw s!"`{name}` is no list"
  return l

/-- Return the module of the rule, and what to print. -/
def check (env : Environment) : R (Environment × Json) := do
  let .forallE _ a b _ := (← definition env `model).type | throw "`model` is no function: give it one input"
  let .forallE _ input _ _ := (← definition env `holds).type | throw "`holds` is no function"
  let (α, β) := (← tyOf env a, ← tyOf env b)
  let holds (i o : Expr) := mkApp2 (mkConst `holds) i o
  -- Built over the full names. `sorry` stands for the proof that the comparator looks for.
  let body := eq (mkConst ``Bool) (holds (.bvar 0) (mkApp (mkConst `model) (.bvar 0))) (mkConst ``Bool.true)
  let rule : Expr := .forallE `input input body .default
  let sorried := mkApp2 (mkConst ``sorryAx [0]) rule (mkConst ``Bool.false)
  let challenge ← (theorem' (env.setMainModule `Challenge) `rule rule sorried).mapError fun e =>
    s!"the rule `holds input (model input) = true` cannot be built, so check the types and leave the name `rule` free: {e}"
  let cannot (what : String) (v : Val) (e : String) :=
    s!"Lean's kernel cannot compute {what} for {v.shown}: work on `s.toList` in place of a text `s`, or simplify it ({e})"
  let answer (i : Val) := (compute env β (mkApp (mkConst `model) (quote α i))).mapError (cannot "the model" i)
  let row (i o : Val) := Json.mkObj [("input", i.json), ("output", o.json)]
  let mut scenarios : Array String := #[]
  let mut answers : Array Json := #[]
  for v in ← literals env `examples (.prod .str (.prod α β)) do
    let .prod (.str scenario) (.prod i o) := v | throw "`examples` holds no triples"
    let given ← answer i
    unless quote β given == quote β o do
      throw s!"the example for `{scenario}` says that {i.shown} gives {o.shown}, and the model gives {given.shown}: \
        correct the one that is wrong"
    scenarios := scenarios.push scenario
    answers := answers.push (row i o)
  let rejects ← literals env `rejects (.prod α β)
  for v in rejects do
    let .prod i o := v | throw "`rejects` holds no pairs"
    let accepted ← (compute env .bool (holds (quote α i) (quote β o))).mapError (cannot "the rule" v)
    if accepted matches .bool true then
      throw s!"the rule accepts the reject {v.shown}: strengthen `holds`, or reject a wrong output"
  if scenarios.isEmpty then throw "`examples` is empty: add at least one"
  if rejects.isEmpty then throw "`rejects` is empty: add at least one"
  for i in ← literals env `inputs α do
    answers := answers.push (row i (← answer i))
  return (challenge, Json.mkObj [("scenarios", toJson scenarios), ("answers", .arr answers)])

def main : IO Unit := do
  try
    initSearchPath (← findSysroot)
    let env ← importModules #[{ module := `Init }, { module := `Model }] {} (loadExts := false)
    let (challenge, found) ← IO.ofExcept (check env)
    writeModule challenge "Challenge.olean" (writeIR := false)
    IO.println found.compress
  catch e => IO.println (Json.mkObj [("error", toJson (toString e))]).compress
