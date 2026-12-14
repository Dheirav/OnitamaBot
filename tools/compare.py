"""Candidate evaluations against Weights::PLAYING at equal thinking time, several at once.

    python3 tools/compare.py --dir OUT --seed 600000 "name=mobility=5" "name2=mobility=5,escapes=5"

Each candidate first plays a short calibration match at equal positions per move, which shows how much longer it
takes to think per position than the baseline. It is then given proportionally fewer positions in the full match,
so both sides spend the same time (tools/match_eval.py --nodes-a), because a richer evaluation that wins only by
thinking longer has won nothing. The candidate is written as a full weights string, qs and evade included. Results go to
OUT/results.json and the table is printed at the end.
"""
import argparse
import json
import math
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "race=6,atk_master=40,mobility=3,escapes=10,qs=9,evade=2"  # Weights::PLAYING (qs=2, no evade until 11 Dec 2026)


def run(a_spec, openings, seed, nodes, nodes_a=None):
    cmd = [sys.executable, str(ROOT / "tools" / "match_eval.py"), "--a", a_spec, "--b", BASE, "--openings", str(openings),
           "--nodes", str(nodes), "--seed", str(seed)] + (["--nodes-a", str(nodes_a)] if nodes_a else [])
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT).stdout
    m = re.search(r"A: (\d+) wins, (\d+) draws, (\d+) losses", out)
    t = re.search(r"A ([\d.]+)s, B ([\d.]+)s", out)
    if not m or not t:
        raise RuntimeError(f"match failed: {' '.join(cmd)}\n{out[-300:]}")
    return {"wins": int(m[1]), "draws": int(m[2]), "losses": int(m[3]), "time_a": float(t[1]), "time_b": float(t[2])}


def p_value(wins, n):
    z = (wins - n / 2) / math.sqrt(n / 4)
    return 0.5 * math.erfc(z / math.sqrt(2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--seed", type=int, default=600_000)
    ap.add_argument("--openings", type=int, default=150)
    ap.add_argument("--calibration", type=int, default=20)
    ap.add_argument("--nodes", type=int, default=100_000)
    ap.add_argument("--procs", type=int, default=5)
    ap.add_argument("candidates", nargs="+", help="label=weights string")
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    cands = [c.split("=", 1) for c in a.candidates]
    state = {"done": 0, "total": 2 * len(cands), "started": time.time(), "results": {}}

    def save():
        (out / "progress.json").write_text(json.dumps(state))

    save()

    def one(i):
        label, spec = cands[i]
        cal = run(spec, a.calibration, a.seed + 1000 * i, a.nodes)
        ratio = cal["time_a"] / cal["time_b"]
        state["done"] += 1
        save()
        nodes_a = round(a.nodes / ratio)
        full = run(spec, a.openings, a.seed + 100_000 + 1000 * i, a.nodes, nodes_a)
        n = full["wins"] + full["draws"] + full["losses"]
        score = (full["wins"] + full["draws"] / 2) / n
        state["results"][label] = {"spec": spec, "calibration_ratio": round(ratio, 3), "nodes_a": nodes_a, **full,
                                   "games": n, "score": round(score, 4), "p": p_value(full["wins"] + full["draws"] / 2, n),
                                   "time_ratio": round(full["time_a"] / full["time_b"], 3)}
        state["done"] += 1
        save()

    with ThreadPoolExecutor(max_workers=a.procs) as pool:
        list(pool.map(one, range(len(cands))))
    (out / "results.json").write_text(json.dumps(state["results"], indent=1))
    print(f"{'candidate':<22} {'wins':>5} {'losses':>6} {'score':>7} {'p':>8} {'A positions':>12} {'time A/B':>9}")
    for label, r in state["results"].items():
        print(f"{label:<22} {r['wins']:>5} {r['losses']:>6} {100 * r['score']:>6.1f}% {r['p']:>8.4f} {r['nodes_a']:>12,} {r['time_ratio']:>9.2f}")
    print("\n(B is Weights::PLAYING at", f"{a.nodes:,} positions; A gets fewer positions so that both spend the same time.)")
    for label, r in state["results"].items():
        print(f"  {label}: {r['spec']}")


if __name__ == "__main__":
    main()
