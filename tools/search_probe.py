"""What a change to the search costs and gains before any opponent is asked: the same positions, searched by each arm.

A match says whether a change wins games, and takes an hour. This says in a minute how deep each arm gets with the
same number of positions, how much work each needs for the same depth, how long a position takes, and how often two
arms choose another move. It is also the check that a change which should alter nothing alters nothing: `identical`
counts the positions where move, score, depth and positions searched all agree with the first arm, and `result` those
where move and score do. Both are over all the positions. The other columns are over the positions that every arm
left open, because a search that finds a forced result stops early at any depth.

The positions are the ones the players had in front of them in matches against the Java engine (the games-*.jsonl
of tools/vs_java.py), drawn at random with a seed. They are set up without the game before them, so a draw by
repetition that depends on that history is not seen: fine for comparing arms, wrong for judging a move.

An arm is NAME:ENGINE:WEIGHTS. ENGINE is the path of an engine binary, or empty for the one in rust/target. WEIGHTS
is what the `weights` command takes, applied on top of `weights default`.

    python3 tools/search_probe.py --games docs/thinking-time-run1/match/cold --n 200 --go 1000000 \\
        --arm "base::qs=2 tt=1" --arm "to-the-end::qs=9 tt=1"
    ... --go "4000000000 8"        every arm to depth 8, to compare the work
    ... --go "8050000 64 1400"     as the web computer searches, clock included (the only timed form)
"""
from __future__ import annotations

import argparse
import glob
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import vs_java  # noqa: E402
from onitama.rustengine import RustEngine, parse_move, state_text  # noqa: E402


def positions(folders: list[str], n: int, seed: int) -> list[str]:
    """`n` positions from the games in `folders`, as `setpos` text. Every position a player had to move in."""
    out = []
    for folder in folders:
        for path in sorted(glob.glob(f"{folder}/games-*.jsonl")):
            for line in open(path, encoding="utf8"):
                g = json.loads(line)
                if g.get("skipped"):
                    continue
                game = vs_java.opening(g["opening"], g["opening_plies"])
                for m in g["moves"]:
                    if game.over or m.get("illegal"):
                        break
                    out.append(state_text(game.state))
                    game.play(parse_move(m["move"]))
    if not out:
        sys.exit(f"no games found in {folders}")
    out = sorted(set(out))
    random.Random(seed).shuffle(out)
    return out[:n]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", required=True, help="folders of games-*.jsonl, separated by commas")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--go", default="1000000", help="what follows `go`: positions [depth [msec]]")
    ap.add_argument("--pst", default="built-in", help="evaluation table: built-in, off, or a file")
    ap.add_argument("--arm", action="append", required=True, help="NAME:ENGINE:WEIGHTS (see above)")
    ap.add_argument("--show", type=int, default=0, help="print this many positions where an arm differs from the first")
    args = ap.parse_args()

    arms = []
    for spec in args.arm:
        name, binary, weights = spec.split(":", 2)
        e = RustEngine(binary or None)
        e.call("weights default")
        e.call("weights " + weights)
        if args.pst != "off":
            e.use_pst(args.pst)
        arms.append((name, e, weights))
    pos = positions(args.games.split(","), args.n, args.seed)
    rows = {name: [] for name, _, _ in arms}
    for done, text in enumerate(pos):
        # For whoever is waiting: the table only comes at the end, and 200 positions by six arms takes minutes.
        print(f"PROGRESS: {done} of {len(pos)} positions", file=sys.stderr, flush=True)
        for name, e, _ in arms:
            e.call("setpos " + text)
            began = time.perf_counter()
            w = e.call("go " + args.go).split()
            took = time.perf_counter() - began
            i = w.index("score")
            rows[name].append({"move": " ".join(w[1:i]), "score": int(w[i + 1]), "depth": int(w[i + 3]),
                               "nodes": int(w[i + 5]), "verdict": w[i + 6], "seconds": took})
    for _, e, _ in arms:
        e.close()

    first = arms[0][0]
    open_ = [i for i in range(len(pos)) if all(rows[name][i]["verdict"] == "open" for name, _, _ in arms)]
    print(f"{len(pos)} positions, go {args.go}, evaluation table {args.pst}; {len(open_)} open for every arm")
    print(f"{'arm':<14} {'depth':>6} {'positions':>11} {'M/s':>6} {'s/move':>7} {'forced':>7}   against {first}: "
          f"{'identical':>9} {'result':>9} {'open move':>9} {'depth':>6} {'work':>6} {'time':>6}")
    base = rows[first]
    for name, _, weights in arms:
        r = rows[name]
        if open_:
            depth = statistics.mean(r[i]["depth"] for i in open_)
            nodes = sum(r[i]["nodes"] for i in open_)
            secs = sum(r[i]["seconds"] for i in open_)
            b_nodes = sum(base[i]["nodes"] for i in open_)
            b_secs = sum(base[i]["seconds"] for i in open_)
            b_depth = statistics.mean(base[i]["depth"] for i in open_)
        forced = sum(x["verdict"] != "open" for x in r)
        key = lambda x: (x["move"], x["score"], x["depth"], x["nodes"])  # noqa: E731
        identical = sum(key(r[i]) == key(base[i]) for i in range(len(pos)))
        same_move = sum(r[i]["move"] == base[i]["move"] for i in open_)
        result = sum((r[i]["move"], r[i]["score"]) == (base[i]["move"], base[i]["score"]) for i in range(len(pos)))
        print(f"{name:<14} {depth:>6.2f} {nodes / len(open_):>11,.0f} {nodes / secs / 1e6:>6.2f} {secs / len(open_):>7.3f} {forced:>7}"
              f"   {'':<{9 + len(first)}} {identical:>4}/{len(pos):<4} {result:>4}/{len(pos):<4} {same_move:>4}/{len(open_):<4} {depth - b_depth:>+6.2f}"
              f" {nodes / b_nodes:>6.2f} {secs / b_secs:>6.2f}   {weights}")
        shown = 0
        for i in range(len(pos)):
            if shown < args.show and key(r[i]) != key(base[i]):
                shown += 1
                print(f"    differs: {pos[i]}\n      {first}: {base[i]}\n      {name}: {r[i]}")


if __name__ == "__main__":
    main()
