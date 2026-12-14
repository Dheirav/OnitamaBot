"""Play the Rust engine against a random mover or against itself with another budget.

    python3 tools/match.py --games 40 --nodes 200000                 # vs a random mover
    python3 tools/match.py --games 40 --nodes 1000000 --vs 50000     # 1M-node budget vs 50k-node budget

Every deal is played twice, once with the engine on each colour, so the deal's
own advantage cancels out. The Python engine referees every move. Prints one
line per deal pair as it goes, and a total at the end.
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from onitama.cards import BLUE, RED
from onitama.engine import Game
from onitama.rustengine import RustEngine, RustPlayer


def play(game, players):
    """players[color] is a RustPlayer or a random.Random."""
    while not game.over:
        p = players[game.state.turn]
        game.play(p.choose(game) if isinstance(p, RustPlayer) else p.choice(game.legal_moves()))
    return game.result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=40, help="number of deals; each is played twice")
    ap.add_argument("--nodes", type=int, default=200_000, help="positions per move for the engine under test")
    ap.add_argument("--vs", type=int, default=None, help="positions per move for the opponent engine; random mover if omitted")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    tally = {"win": 0, "draw": 0, "loss": 0}
    started = time.time()
    with RustEngine() as e1, RustEngine() as e2:
        mine = RustPlayer(e1, a.nodes)
        for i in range(a.games):
            seed = a.seed + i
            line = []
            for my_color in (RED, BLUE):
                other = RustPlayer(e2, a.vs) if a.vs else random.Random(seed)
                game = Game.new(seed)
                res = play(game, {my_color: mine, 1 - my_color: other})
                out = "draw" if res == "draw" else ("win" if res == ("red", "blue")[my_color] else "loss")
                tally[out] += 1
                line.append(f"{('red', 'blue')[my_color]}:{out}({game.plies})")
            done = i + 1
            rate = (time.time() - started) / done
            print(f"deal {seed}: {'  '.join(line)}   [{done}/{a.games}, {rate * (a.games - done):.0f}s left]", flush=True)
    total = sum(tally.values())
    opp = f"{a.vs}-node engine" if a.vs else "random mover"
    print(f"\n{a.nodes}-node engine vs {opp}: {tally['win']} wins, {tally['draw']} draws, {tally['loss']} losses of {total} games")


if __name__ == "__main__":
    main()
