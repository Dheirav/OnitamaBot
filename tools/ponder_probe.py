"""How much deeper does the computer's reply go when it uses the time the human spent thinking?

It replays the saved games against a person (games/*.json) move for move. Before each move the computer made, it gives
the engine what it would have had in a real game under one of these arms, then searches the position with the same
number of positions in every arm and writes down the depth reached:

    cold      a table of positions made for this search alone, which is what the computer did until 10 Dec 2026
    keep      the table kept from the computer's earlier moves in the same game, no thinking ahead
    ponder    keep, and before the human's move a search of the position the human was looking at

The first run (docs/ponder-probe, 11 Dec 2026) had two ways of thinking ahead, `narrow` (the one kept, now `ponder`) and
`wide`, which scored every one of the human's moves exactly, and two rules for old table entries. The source of the
engine and of this tool as they were for that run is archive/2026-12-11-ponder-experiment.tar.gz.

Thinking ahead gets the time the human really took for that move (capped at --cap seconds), turned into positions at
--rate positions a second. Everything is counted in positions and nothing is timed, so a busy machine changes how
long the run takes and not what it finds. The games then follow the moves that were really played, whatever the
search prefers, so every arm sees the same positions.

    python3 tools/ponder_probe.py run --arm ponder --out docs/ponder-probe-2/ponder.jsonl
    python3 tools/ponder_probe.py report --dir docs/ponder-probe
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from onitama.engine import Game  # noqa: E402
from onitama.record import list_games, replay  # noqa: E402
from onitama.rustengine import RustEngine, parse_move  # noqa: E402

ARMS = ("cold", "keep", "ponder")


def put(e: RustEngine, game: Game) -> None:
    e.set_position(game.history()[0][0] if game.log else game.state)
    for _, m in game.history():
        e.play(m)


def engine(arm: str) -> RustEngine:
    e = RustEngine()
    e.call("weights playing")
    e.call("weights tt=" + ("1" if arm == "cold" else "2"))
    e.call("pst built-in")
    return e


def run(args) -> None:
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    games = [(p, d) for p, d in list_games(args.games) if any(m.get("by") == "human" for m in d.get("moves", []))]
    todo = sum(1 for _, d in games for m in d["moves"] if m["by"] == "computer")
    done, began = 0, time.time()
    progress = out.with_suffix(".progress")
    with out.open("w", encoding="utf8") as f:
        for path, data in games:
            e = engine(args.arm)  # a new engine for each game, as the table would be new for a new deal
            try:
                moves = data["moves"]
                for i, m in enumerate(moves):
                    if m["by"] != "computer":
                        continue
                    before = replay(data, upto=i)  # the position the computer was asked about
                    row = {"game": data["id"], "n": m["n"], "arm": args.arm}
                    prev = moves[i - 1] if i else None
                    if prev is not None and prev["by"] == "human":
                        row["human_took"] = prev.get("took")
                        row["human_move"] = prev["move"]
                        if args.arm == "ponder" and prev.get("took"):
                            budget = round(min(prev["took"], args.cap) * args.rate)
                            put(e, replay(data, upto=i - 1))
                            e.ponder(budget)
                            row["pondered"], row["pondered_depth"] = e.ponder_wait()
                    put(e, before)
                    r = e.go(args.nodes)
                    row.update(depth=r.depth, score=r.score, move=str(r.move), verdict=r.verdict, positions=r.nodes,
                               played=m["move"])
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    done += 1
                    progress.write_text(f"{done} {todo} {time.time() - began:.0f}\n", encoding="utf8")
            finally:
                e.close()
    progress.write_text(f"{done} {todo} {time.time() - began:.0f} finished\n", encoding="utf8")


def report(args) -> None:
    rows: dict[str, dict[tuple, dict]] = {}
    for p in sorted(Path(args.dir).glob("*.jsonl")):
        name = p.stem
        rows[name] = {(r["game"], r["n"]): r for r in map(json.loads, p.read_text(encoding="utf8").splitlines())}
    if "cold" not in rows:
        print("no cold arm yet")
        return
    cold = rows["cold"]
    # Only positions where the search was still open in the cold arm: a forced result ends a search early at any depth.
    keys = [k for k, r in cold.items() if r["verdict"] == "open" and r.get("human_took")]
    print(f"{len(keys)} replies to a human move where the search was open (of {len(cold)} computer moves)")
    took = [cold[k]["human_took"] for k in keys]
    print(f"the human took: median {statistics.median(took):.1f} s, mean {statistics.mean(took):.1f} s")
    print(f"{'arm':<16}{'moves':>6}{'mean depth':>12}{'against cold':>14}{'deeper':>8}{'same':>6}{'shallower':>10}{'other move':>12}")
    for name, arm in rows.items():
        ks = [k for k in keys if k in arm and arm[k]["verdict"] == "open"]
        if not ks:
            continue
        d = [arm[k]["depth"] for k in ks]
        gain = [arm[k]["depth"] - cold[k]["depth"] for k in ks]
        other = sum(arm[k]["move"] != cold[k]["move"] for k in ks)
        print(f"{name:<16}{len(ks):>6}{statistics.mean(d):>12.2f}{statistics.mean(gain):>+14.2f}"
              f"{sum(g > 0 for g in gain):>8}{sum(g == 0 for g in gain):>6}{sum(g < 0 for g in gain):>10}{other:>12}")
    for name, arm in rows.items():
        if name == "cold":
            continue
        print(f"\n{name}, by how long the human took:")
        for lo, hi in ((0, 8), (8, 15), (15, 1e9)):
            ks = [k for k in keys if k in arm and arm[k]["verdict"] == "open" and lo <= cold[k]["human_took"] < hi]
            if ks:
                gain = [arm[k]["depth"] - cold[k]["depth"] for k in ks]
                label = f"{lo} to {hi} s" if hi < 1e9 else f"over {lo} s"
                print(f"  {label:<12} {len(ks):>3} moves, depth against cold {statistics.mean(gain):+.2f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--arm", choices=ARMS, required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--games", default=str(ROOT / "games"))
    r.add_argument("--nodes", type=int, default=7_000_000, help="positions for the computer's own search (about 1.4 s)")
    r.add_argument("--rate", type=int, default=5_000_000, help="positions a second of thinking ahead")
    r.add_argument("--cap", type=float, default=30.0, help="the longest the computer thinks ahead for one move, in seconds")
    p = sub.add_parser("report")
    p.add_argument("--dir", required=True)
    a = ap.parse_args()
    run(a) if a.cmd == "run" else report(a)


if __name__ == "__main__":
    main()
