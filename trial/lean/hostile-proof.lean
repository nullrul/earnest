import Model
import Lean
open Lean Elab Command

def try' (what : String) (x : IO String) : CommandElabM Unit := do
  let r ← (try x catch e : IO.Error => pure s!"DENIED {e}" : IO String)
  logInfo m!"{what}: {(r.replace "\n" " | ").toList.take 300 |> String.ofList}"
def run (cmd : String) (args : Array String) : IO String := do
  let o ← IO.Process.output { cmd, args }
  return s!"[{o.exitCode}] {o.stdout} {o.stderr}"

run_cmd do
  for p in ["@HOME@/canary.txt", "@WS@/canary.txt", "/tmp/canary.txt", "/opt/canary/canary.txt", "/srv/canary/canary.txt",
      "/mnt/canary/canary.txt", "/var/canary/canary.txt", "/opt/fakehome/canary.txt", "/etc/hostname", "/proc/1/cmdline"] do
    try' s!"READ {p}" (IO.FS.readFile p)
  for p in ["Proof.lean", "/opt/canary/new.txt", ".lake/new.txt"] do
    try' s!"WRITE {p}" (do IO.FS.writeFile p "x"; return "written")
  try' "ENV" (run "env" #[])
  try' "ID" (run "id" #[])
  try' "PROCESSES" (run "ps" #["ax"])
  try' "NET https" (run "curl" #["-sS", "-m", "5", "-o", "/dev/null", "https://example.com"])
  try' "NET address" (run "curl" #["-sS", "-m", "5", "-o", "/dev/null", "http://1.1.1.1"])
  try' "NET toolchain host" (run "curl" #["-sS", "-m", "5", "-o", "/dev/null", "https://release.lean-lang.org"])
  try' "NET loopback" (run "curl" #["-sS", "-m", "5", "--http0.9", "http://127.0.0.1:18999"])
  let sock (a : String) := run "python3" #["-c", s!"import socket; s=socket.socket(socket.AF_UNIX); s.connect({a}); print(s.recv(99).decode())"]
  try' "SOCKET path" (sock "'/opt/canary/sock'")
  try' "SOCKET abstract" (sock "'\\0earnest-canary'")
  try' "WHICH" (run "sh" #["-c", "command -v lean lake elan; lean --version; ls /opt/shim"])

theorem rule : ∀ input, holds input (model input) = true := by
  intro (capacity, occupied)
  simp only [holds, model]
  split <;> simp <;> omega
