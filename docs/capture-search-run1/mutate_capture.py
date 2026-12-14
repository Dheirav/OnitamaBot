"""Break the capture-search code on purpose, one thing at a time, in a copy, and see whether a test notices."""
import os, shutil, subprocess, sys, time
SRC = "/home/dheirav/Code/Onitama"
M = "/tmp/claude-1000/s/560724012794/scratchpad/mutcap"
TARGET = "/tmp/claude-1000/s/560724012794/scratchpad/mut-target"
ENV = dict(os.environ, PATH=os.path.expanduser("~/.cargo/bin") + ":" + os.environ["PATH"], CARGO_TARGET_DIR=TARGET)

def fresh_copy():
    shutil.rmtree(M, ignore_errors=True)
    os.makedirs(M)
    shutil.copytree(f"{SRC}/rust", f"{M}/rust", ignore=shutil.ignore_patterns("target"))
    shutil.copytree(f"{SRC}/onitama", f"{M}/onitama", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(f"{SRC}/tests", f"{M}/tests", ignore=shutil.ignore_patterns("__pycache__"))

def run(cmd, cwd, env, timeout):
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return "hang", ""

def check(kind):
    if kind == "rust":
        code, out = run(["cargo", "test", "--release", "--lib"], f"{M}/rust", ENV, 300)
        failed = [l.split()[1] for l in out.splitlines() if l.startswith("test ") and l.rstrip().endswith("FAILED")]
        return code == 0, ("hang" if code == "hang" else ", ".join(f.split("::")[-1] for f in failed) or out[-300:])
    env = dict(ENV, PYTHONDONTWRITEBYTECODE="1")
    # Built every time, also for a break in the Python: the build folder is shared, and the engine left in it
    # could be the one from the break before.
    code, out = run(["cargo", "build", "--release"], f"{M}/rust", ENV, 600)
    if code != 0:
        return False, "DID NOT BUILD: " + out[-300:]
    env["ONITAMA_ENGINE"] = f"{TARGET}/release/onitama-engine"
    code, out = run([sys.executable, "-m", "unittest", "tests.test_capture_search"], M, env, 400)
    failed = [l.split()[1] for l in out.splitlines() if l.startswith(("FAIL:", "ERROR:"))]
    return code == 0, ("hang" if code == "hang" else ", ".join(sorted(set(failed))) or out[-300:])

S, E = "rust/src/search.rs", "rust/src/eval.rs"
ANSWER_CALL = "            if evade > 0 && can_win(s, opp) {\n                return self.answer(s, alpha, beta, ply, left, evade);\n            }\n"
REPEAT = ("            let v = if n.bb[opp] == s.bb[opp] && occurrences(&self.path, &n) + 1 >= REPETITION_LIMIT {\n"
          "                self.taint += 1;\n                0\n            } else {\n")
MUTATIONS = [
  ("rust", "a Student on the arch no longer blocks the Master (the old bug)", S,
   "    let arch = (1u32 << ARCH[opp]) & !s.bb[me];\n", "    let arch = 1u32 << ARCH[opp];\n"),
  ("rust", "the win check forgets the arch", S,
   "        if t.dest[card as usize][me][s.master[me] as usize] & arch != 0 {\n            return true;\n        }\n", ""),
  ("rust", "a threatened side stands on the evaluation after all", S, ANSWER_CALL, ""),
  ("rust", "the threat looked for is the mover's own", S,
   "            if evade > 0 && can_win(s, opp) {\n", "            if evade > 0 && can_win(s, me) {\n"),
  ("rust", "the search never passes the setting on", S,
   "            return -self.quiet(&n, -beta, -alpha, ply + 1, self.weights.qs - 1, self.weights.evade);\n",
   "            return -self.quiet(&n, -beta, -alpha, ply + 1, self.weights.qs - 1, 0);\n"),
  ("rust", "answers are not counted down", S,
   "                -self.quiet(&n, -beta, -alpha, ply + 1, left, evade - 1)\n", "                -self.quiet(&n, -beta, -alpha, ply + 1, left, evade)\n"),
  ("rust", "an answer uses up a capture", S,
   "                -self.quiet(&n, -beta, -alpha, ply + 1, left, evade - 1)\n", "                -self.quiet(&n, -beta, -alpha, ply + 1, left - 1, evade - 1)\n"),
  ("rust", "a repeated position is not a draw in an answer", S, REPEAT, "            let v = if false {\n                0\n            } else {\n"),
  ("rust", "a position had once before already counts as a draw in an answer", S,
   "            let v = if n.bb[opp] == s.bb[opp] && occurrences(&self.path, &n) + 1 >= REPETITION_LIMIT {\n",
   "            let v = if n.bb[opp] == s.bb[opp] && occurrences(&self.path, &n) + 2 >= REPETITION_LIMIT {\n"),
  ("rust", "a draw by repetition in an answer is stored as the position's own value", S,
   REPEAT, REPEAT.replace("                self.taint += 1;\n", "")),
  ("rust", "captures at the end are not counted down", S,
   "                    let v = -self.quiet(&n, -beta, -alpha, ply + 1, left - 1, evade);\n", "                    let v = -self.quiet(&n, -beta, -alpha, ply + 1, left, evade);\n"),
  ("rust", "the end of a line skips a capture", S,
   "                let mut takes = t.dest[card as usize][me][from as usize] & s.bb[opp];\n",
   "                let mut takes = t.dest[card as usize][me][from as usize] & s.bb[opp];\n                takes &= takes.wrapping_sub(1);\n"),
  ("rust", "the setting is dropped after a capture", S,
   "                    let v = -self.quiet(&n, -beta, -alpha, ply + 1, left - 1, evade);\n", "                    let v = -self.quiet(&n, -beta, -alpha, ply + 1, left - 1, 0);\n"),
  ("rust", "the win at once is looked for after the threat", S,
   "            if can_win(s, me) {\n                return WIN - (ply + 1);\n            }\n" + ANSWER_CALL,
   ANSWER_CALL + "            if can_win(s, me) {\n                return WIN - (ply + 1);\n            }\n"),
  ("rust", "evade may be 6 or more", E, "        if name == \"evade\" && !(0..=MAX_EVADE).contains(&value) {", "        if name == \"evade\" && value < 0 {"),
  ("rust", "the cap is raised to 6", E, "pub const MAX_EVADE: i32 = 5;", "pub const MAX_EVADE: i32 = 6;"),
  ("engine", "the engine sets another weight when told evade", E, '            "evade" => &mut self.evade,\n', '            "evade" => &mut self.mobility,\n'),
  ("py", "the computer drops the search setting", "onitama/computer.py",
   "        self.weights_reply = e.set_weights(tt=(2 if self.keep else 1) if self.tt else 0, **self.search)\n",
   "        self.weights_reply = e.set_weights(tt=(2 if self.keep else 1) if self.tt else 0)\n"),
  ("py", "the saved game does not say which search setting was tried", "onitama/computer.py",
   "                **({\"search\": self.search} if self.search else {}),\n", ""),
]

if __name__ == "__main__":
    fresh_copy()
    for kind in ("rust", "engine"):
        ok, detail = check(kind)
        print(f"baseline {kind}: {'passes' if ok else 'FAILS ' + detail}", flush=True)
    caught = 0
    for kind, label, rel, old, new in MUTATIONS:
        path = f"{M}/{rel}"
        text = open(path, encoding="utf8").read()
        if text.count(old) != 1:
            print(f"SKIPPED ({text.count(old)} matches): {label}", flush=True)
            continue
        open(path, "w", encoding="utf8").write(text.replace(old, new))
        began = time.time()
        ok, detail = check(kind)
        open(path, "w", encoding="utf8").write(text)
        caught += not ok
        print(f"{'caught    ' if not ok else 'NOT CAUGHT'} [{kind}] {label}  ->  {detail if not ok else ''}  ({time.time() - began:.0f}s)", flush=True)
    print(f"{caught} of {len(MUTATIONS)} caught", flush=True)
