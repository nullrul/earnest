import Lean
open Lean

/-! Trial of D4 and D7: load the compiled model without its syntax, and build every statement as a term. -/

inductive Ty where
  | nat | int | bool | str | list (a : Ty) | opt (a : Ty) | prod (a b : Ty)

inductive Val where
  | nat (n : Nat) | int (i : Int) | bool (b : Bool) | str (s : String)
  | list (l : List Val) | opt (o : Option Val) | prod (a b : Val)
  deriving Inhabited

partial def Val.json : Val → Json
  | .nat n => toJson n
  | .int i => toJson i
  | .bool b => toJson b
  | .str s => toJson s
  | .list l => .arr (l.map json).toArray
  | .opt none => .null
  | .opt (some v) => v.json
  | .prod a b => .arr (#[a.json] ++ flat b)
where
  flat : Val → Array Json
    | .prod a b => #[a.json] ++ flat b
    | v => #[v.json]

abbrev R := Except String

def why : Kernel.Exception → String
  | .deepRecursion => "deep recursion"
  | .deterministicTimeout => "deterministic timeout"
  | .excessiveMemory => "excessive memory"
  | .declTypeMismatch .. => "not equal by evaluation"
  | .other m => m
  | _ => "refused"

def whnf (env : Environment) (e : Expr) : R Expr :=
  (Kernel.whnf env {} e).mapError fun x => s!"kernel whnf: {why x}"

partial def tyOf (env : Environment) (e : Expr) : R Ty := do
  let e ← whnf env e
  match e.getAppFn.constName?, e.getAppArgs with
  | some ``Nat, #[] => return .nat
  | some ``Int, #[] => return .int
  | some ``Bool, #[] => return .bool
  | some ``String, #[] => return .str
  | some ``List, #[a] => return .list (← tyOf env a)
  | some ``Option, #[a] => return .opt (← tyOf env a)
  | some ``Prod, #[a, b] => return .prod (← tyOf env a) (← tyOf env b)
  | _, _ => throw s!"type not permitted: {e}"

def Ty.expr : Ty → Expr
  | .nat => mkConst ``Nat
  | .int => mkConst ``Int
  | .bool => mkConst ``Bool
  | .str => mkConst ``String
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

/-- The value of a closed term, computed by the kernel alone. -/
partial def natK (env : Environment) (e : Expr) : R Nat := do
  match ← whnf env e with
  | .lit (.natVal n) => return n
  | .const ``Nat.zero _ => return 0
  | .app (.const ``Nat.succ _) x => return (← natK env x) + 1
  | e => throw s!"stuck Nat: {(toString e).length} characters, head {e.getAppFn.constName?}"

mutual
partial def listK (env : Environment) (e : Expr) : R (List Expr) := do
  let e ← whnf env e
  match e.getAppFn.constName?, e.getAppArgs with
  | some ``List.nil, _ => return []
  | some ``List.cons, #[_, x, t] => return x :: (← listK env t)
  | h, _ => throw s!"stuck List: head {h}"

partial def valK (env : Environment) : Ty → Expr → R Val
  | .nat, e => return .nat (← natK env e)
  | .int, e => do
    match ← whnf env e with
    | .app (.const ``Int.ofNat _) x => return .int (.ofNat (← natK env x))
    | .app (.const ``Int.negSucc _) x => return .int (.negSucc (← natK env x))
    | e => throw s!"stuck Int: head {e.getAppFn.constName?}"
  | .bool, e => do
    match ← whnf env e with
    | .const ``Bool.true _ => return .bool true
    | .const ``Bool.false _ => return .bool false
    | e => throw s!"stuck Bool: head {e.getAppFn.constName?}"
  | .str, e => do
    match ← whnf env e with
    | .lit (.strVal s) => return .str s
    | e =>
      let cs ← listK env (mkApp (mkConst ``String.toList) e)
      return .str <| String.ofList (← cs.mapM fun c => return Char.ofNat (← natK env (mkApp (mkConst ``Char.toNat) c)))
  | .list a, e => return .list (← (← listK env e).mapM (valK env a))
  | .opt a, e => do
    let e ← whnf env e
    match e.getAppFn.constName?, e.getAppArgs with
    | some ``Option.none, _ => return .opt none
    | some ``Option.some, #[_, x] => return .opt (some (← valK env a x))
    | h, _ => throw s!"stuck Option: head {h}"
  | .prod a b, e => do
    let e ← whnf env e
    match e.getAppFn.constName?, e.getAppArgs with
    | some ``Prod.mk, #[_, _, x, y] => return .prod (← valK env a x) (← valK env b y)
    | h, _ => throw s!"stuck Prod: head {h}"
end

/-- Only constructors, numerals and the two sign instances. Anything else is computed. -/
def literalNames : List Name :=
  [``Nat, ``Int, ``Bool, ``String, ``List, ``Option, ``Prod, ``List.nil, ``List.cons, ``Prod.mk, ``Option.none, ``Option.some,
   ``Bool.true, ``Bool.false, ``OfNat.ofNat, ``instOfNatNat, ``instOfNat, ``Neg.neg, ``Int.instNegInt, ``Int.ofNat, ``Int.negSucc]

def literal (what : Name) (env : Environment) : R Expr := do
  let some (.defnInfo d) := env.find? what | throw s!"`{what}` is not a definition"
  unless d.levelParams.isEmpty && d.safety == .safe do throw s!"`{what}` is not a plain definition"
  if let some c := d.value.getUsedConstants.find? (!literalNames.contains ·) then
    throw s!"`{what}` is computed: it uses `{c}`"
  return d.value

def function (what : Name) (env : Environment) : R Expr := do
  let some (.defnInfo d) := env.find? what | throw s!"`{what}` is not a definition"
  unless d.levelParams.isEmpty && d.safety == .safe do throw s!"`{what}` is not a plain definition"
  return d.type

def eq (type a b : Expr) : Expr := mkApp3 (mkConst ``Eq [1]) type a b

/-- `rule`, built over the full names. No parser, macro, notation or instance takes part. -/
def ruleType (α : Expr) : Expr :=
  .forallE `input α (eq (mkConst ``Bool) (mkApp2 (mkConst `holds) (.bvar 0) (mkApp (mkConst `model) (.bvar 0)))
    (mkConst ``Bool.true)) .default

/-- The kernel accepts `a = b` by evaluation. -/
def proves (env : Environment) (depth : USize) (type a b : Expr) : R Unit :=
  let decl := .thmDecl { name := `earnest.check, levelParams := [], type := eq type a b, value := mkApp2 (mkConst ``Eq.refl [1]) type b }
  match env.addDeclCore 0 depth decl none with
  | .ok _ => .ok ()
  | .error e => .error (why e)

def timed (f : Unit → R α) : IO (R α × Nat) := do
  let s ← IO.monoMsNow
  let r ← IO.lazyPure f
  return (r, (← IO.monoMsNow) - s)

unsafe def rd : Ty → NonScalar → Val
  | .nat, x => .nat (unsafeCast x)
  | .int, x => .int (unsafeCast x)
  | .bool, x => .bool (unsafeCast x)
  | .str, x => .str (unsafeCast x)
  | .list a, x => .list ((unsafeCast x : List NonScalar).map (rd a))
  | .opt a, x => .opt ((unsafeCast x : Option NonScalar).map (rd a))
  | .prod a b, x => let p : NonScalar × NonScalar := unsafeCast x; .prod (rd a p.1) (rd b p.2)

/-- The answer of the compiled model, only to compare it with the kernel's. -/
unsafe def compiled (env : Environment) (β : Ty) (call : Expr) : IO (R Val) := do
  let type := Ty.expr (.list β)
  let value := mkApp3 (mkConst ``List.cons [0]) β.expr call (mkApp (mkConst ``List.nil [0]) β.expr)
  let decl := .defnDecl { name := `earnest.out, levelParams := [], type, value, hints := .abbrev, safety := .safe }
  try
    let go : CoreM (R Val) := do
      addDecl decl
      compileDecl decl
      match (← getEnv).evalConst (List NonScalar) {} `earnest.out (checkMeta := false) with
      | .ok [x] => return .ok (rd β x)
      | .ok _ => return .error "?"
      | .error e => return .error s!"error {e}"
    let opts := Options.empty.setBool `Elab.async false
    let (s, _) ← go.toIO { fileName := "", fileMap := default, options := opts } { env }
    return s
  catch e => return .error s!"not run: {e}"

def load (mods : List Name) (exts : Bool) : IO Environment :=
  importModules (mods.map fun m => { module := m }).toArray {} (loadExts := exts)

unsafe def answer (env run : Environment) (model : Name) (α β : Ty) (input : Val) (expected : Option Val) : IO Unit := do
  let call := mkApp (mkConst model) (quote α input)
  let (out, ms) ← timed fun _ => valK env β call
  let show1 : R Val → String | .ok v => v.json.compress | .error e => s!"FAILED ({e})"
  let c ← compiled run β call
  let confirm (what : String) (v : Val) : IO Unit := do
    for d in [512, 100000] do
      let (r, ms) ← timed fun _ => proves env d.toUSize β.expr call (quote β v)
      IO.println s!"    kernel: model {input.json.compress} = {what} {v.json.compress} at depth {d}: {match r with | .ok _ => "yes" | .error e => "NO, " ++ e} [{ms} ms]"
      if r matches .ok _ then break
  IO.println s!"  {input.json.compress} -> kernel value {show1 out} [{ms} ms], compiled {show1 c}"
  (← IO.getStdout).flush
  if let some v := expected then confirm "expected" v
  if let .ok v := out then
    confirm "own value" v
  if let .ok v := c then
    if show1 c != show1 out then confirm "compiled value" v

def fail (e : String) : IO α := throw <| IO.userError s!"REFUSED {e}"
def get : R α → IO α | .ok a => pure a | .error e => fail e

unsafe def main (args : List String) : IO UInt32 := do
  initSearchPath (← findSysroot)
  try
    match args with
    | ["types", mod, p] =>
      let env ← load [`Init, mod.toName] false
      let run ← load [`Init, mod.toName] false
      let model := (p ++ ".model").toName
      let .forallE _ a b _ := ← get (function model env) | fail "not a function"
      let α ← get (tyOf env a)
      let β ← get (tyOf env b)
      let .list xs ← get (do valK env (.list α) (← literal (p ++ ".inputs").toName env)) | fail "inputs"
      for x in xs do answer env run model α β x none
    | ["model"] =>
      let env ← load [`Init, `Model] false
      let run ← load [`Init, `Model] false
      let .forallE _ a b _ := ← get (function `model env) | fail "model is not a function"
      let α ← get (tyOf env a)
      let β ← get (tyOf env b)
      let hold ← get (function `holds env)
      let .forallE _ ha _ _ := hold | fail "holds is not a function"
      discard <| get (function `examples env)
      let rule := ruleType ha
      match env.addDeclCore 0 512 (.axiomDecl { name := `earnest.rule, levelParams := [], type := rule, isUnsafe := false }) none with
      | .ok _ => IO.println s!"rule: {rule}"
      | .error e => fail s!"the rule is ill typed: {why e}"
      let read (what : Name) (t : Ty) : IO (List Val) := do
        let e ← get (literal what env)
        let .list l ← get (valK env (.list t) e) | fail "list"
        return l
      for v in ← read `examples (.prod .str (.prod α β)) do
        let .prod (.str s) (.prod i o) := v | fail "example"
        IO.println s!"example {s}"
        answer env run `model α β i (some o)
      for v in ← read `rejects (.prod α β) do
        let .prod i o := v | fail "reject"
        let r := proves env 512 (mkConst ``Bool) (mkApp2 (mkConst `holds) (quote α i) (quote β o)) (mkConst ``Bool.false)
        IO.println s!"reject {v.json.compress}: {match r with | .ok _ => "refused by the rule" | .error e => "NOT REFUSED, " ++ e}"
      for i in ← read `inputs α do answer env run `model α β i none
      -- The statement file, written as a compiled module without any Lean text.
      let sorried := mkApp2 (mkConst ``sorryAx [0]) rule (mkConst ``Bool.false)
      match (env.setMainModule `Challenge).addDeclCore 0 512 (.thmDecl { name := `rule, levelParams := [], type := rule, value := sorried }) none with
      | .ok env => writeModule env "Challenge.olean" (writeIR := false)
      | .error e => fail s!"the rule cannot be added: {why e}"
    | ["same", mod] =>
      -- The design's own idea: compare the compiled statement file with the term.
      let env ← load [`Init, mod.toName] false
      let .forallE _ ha _ _ := ← get (function `holds env) | fail "holds is not a function"
      match env.find? `rule with
      | some (.thmInfo t) => IO.println s!"text statement {if t.type == ruleType ha then "EQUALS the term" else s!"DIFFERS from the term: {t.type}"}"
      | _ => IO.println "text statement: no theorem `rule`"
    | _ => fail "usage"
    return 0
  catch e => IO.println s!"{e}"; return 1
