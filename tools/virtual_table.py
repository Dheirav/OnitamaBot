"""Virtual-table experiment: how much would an endgame table help, before building one?

The Fanorona solvers (Schadd et al. 2008) pretended a table existed by ending
each simulated game as soon as it reached a table position, then measured how
the game's length, branching factor and tree size changed. This does the same
for Onitama, and also counts how much of a game is spent in each piece-count
slice, because that decides which slices are worth their size.

    python3 tools/virtual_table.py --deals 100 --nodes 200000 --out /tmp/x.json
    python3 tools/virtual_table.py --report /tmp/x.json   # print the tables again

Games are played by the Rust engine against itself (a fixed number of positions
per move, both colours of every deal) or by random movers, with the Python
engine as referee. Everything is deterministic for a given seed and budget.
"""
import argparse
import json
import math
import random
import sys
import time
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from onitama.cards import BLUE, RED
from onitama.engine import Game
from onitama.rustengine import RustEngine

CARD_STATES = 60  # 30 ways to deal the five cards between two hands and the spare, times side to move


def slice_states(a, b):
    """Positions per deal with a red and b blue pieces, both Masters alive, times the card arrangements."""
    return comb(25, a) * a * comb(25 - a, b) * b * CARD_STATES


def counts(state):
    a = sum(1 for p in state.pieces if p.owner == RED)
    return a, len(state.pieces) - a


def play_one(seed, nodes, engine):
    """One game. Returns the visited positions as (red pieces, blue pieces, legal moves) and the result."""
    game = Game.new(seed)
    rng = random.Random(seed)
    s = game.state
    if engine:
        engine.new_game(sorted(s.hands[RED]), sorted(s.hands[BLUE]), s.spare, s.turn)
    visited = []
    while not game.over:
        moves = game.legal_moves()
        a, b = counts(game.state)
        visited.append((a, b, len(moves)))
        move = engine.go(nodes).move if engine else rng.choice(moves)
        game.play(move)
        if engine:
            engine.play(move)
    return visited, game.result, game.plies


def run(args):
    games = []
    started = time.time()
    with RustEngine() as engine:
        for i in range(args.deals):
            seed = args.seed + i
            visited, result, plies = play_one(seed, args.nodes, None if args.random else engine)
            games.append({"seed": seed, "visited": visited, "result": result, "plies": plies})
            if (i + 1) % 5 == 0 or i + 1 == args.deals:
                el = time.time() - started
                print(f"PROGRESS: {i + 1} of {args.deals} deals  elapsed {el:.0f}s  ETA {el / (i + 1) * (args.deals - i - 1):.0f}s",
                      flush=True)
    return {"nodes": None if args.random else args.nodes, "random": args.random, "games": games}


def report(data):
    games = data["games"]
    n_games = len(games)
    who = "random movers" if data["random"] else f"the engine against itself, {data['nodes']:,} positions per move"
    out = [f"{n_games} games between {who}.",
           f"Average length {sum(g['plies'] for g in games) / n_games:.1f} plies, "
           f"results {', '.join(f'{r} {sum(1 for g in games if g["result"] == r)}' for r in ('red', 'blue', 'draw'))}.", ""]

    # Table 1 of the Fanorona paper: stop each game when the position has at most n pieces in total.
    out += ["**Stopping at a table of all positions with at most N pieces in total**", "",
            "| N | states per deal | 2-bit size | games that reach it | length if stopped there | branching | log10 tree size |",
            "|---|---|---|---|---|---|---|"]
    for n in range(9, 1, -1):
        lengths, branches, reached = [], [], 0
        for g in games:
            hit = next((i for i, (a, b, _) in enumerate(g["visited"]) if a + b <= n), None)
            upto = g["visited"] if hit is None else g["visited"][:hit]
            reached += hit is not None
            lengths.append(len(upto))
            branches += [m for _, _, m in upto]
        length = sum(lengths) / n_games
        states = sum(slice_states(a, c) for a in range(1, 6) for c in range(1, 6) if a + c <= n)
        size = f"{states * 2 / 8 / 1e9:,.2f} GB"
        if branches:
            b = sum(branches) / len(branches)
            tail = f"{b:.1f} | {length * math.log10(b):.1f}"
        else:
            tail = "- | -"  # the game is over before it starts
        out.append(f"| {n} | {states:,} | {size} | {100 * reached / n_games:.0f}% | {length:.1f} | {tail} |")

    # Which slices are worth their size: share of all positions visited per slice, against what the slice costs.
    visits = {}
    total = 0
    for g in games:
        for a, b, _ in g["visited"]:
            visits[(a, b)] = visits.get((a, b), 0) + 1
            total += 1
    out += ["", "**Where the games are spent, slice by slice** (red pieces v blue pieces, Masters included)", "",
            "| slice | share of positions visited | states per deal | 2-bit size | points of share per GB |", "|---|---|---|---|---|"]
    rows = []
    for (a, b), v in visits.items():
        gb = slice_states(a, b) * 2 / 8 / 1e9
        rows.append((v / total, a, b, gb))
    for share, a, b, gb in sorted(rows, reverse=True)[:14]:
        out.append(f"| {a}v{b} | {100 * share:.1f}% | {slice_states(a, b):,} | {gb:.3f} GB | {100 * share / gb:,.1f} |")
    small = sum(v for (a, b), v in visits.items() if a <= 3 and b <= 3) / total
    out += ["", f"Positions with at most 3 pieces a side: {100 * small:.1f}% of all positions visited."]

    # How the piece count falls over a game.
    out += ["", "**Pieces on the board by ply** (average of red + blue, over games still going)", "",
            "| ply | 0 | 6 | 12 | 18 | 24 | 30 | 36 | 48 |", "|---|---|---|---|---|---|---|---|---|"]
    row = []
    for ply in (0, 6, 12, 18, 24, 30, 36, 48):
        alive = [g["visited"][ply] for g in games if len(g["visited"]) > ply]
        row.append(f"{sum(a + b for a, b, _ in alive) / len(alive):.1f} ({100 * len(alive) / n_games:.0f}%)" if alive else "-")
    out.append("| pieces (games left) | " + " | ".join(row) + " |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deals", type=int, default=100)
    ap.add_argument("--nodes", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--random", action="store_true", help="random movers instead of the engine")
    ap.add_argument("--out", help="write the raw game records here")
    ap.add_argument("--report", help="print the tables from a saved file and stop")
    args = ap.parse_args()
    if args.report:
        print(report(json.loads(Path(args.report).read_text())))
        return
    data = run(args)
    if args.out:
        Path(args.out).write_text(json.dumps(data))
    print(report(data))


if __name__ == "__main__":
    main()
