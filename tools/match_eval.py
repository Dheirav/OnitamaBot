"""Does an evaluation change win more games?  Two settings of the same engine, same position budget per move.

    python3 tools/match_eval.py --a "atk_master=40,mobility=3" --b default --openings 200 --nodes 100000

Every opening is a random deal followed by a few random plies, played twice with the colours swapped. An opening
that a deeper search already calls decided is skipped, because it says nothing about the evaluation. Both engines
get the same number of positions per move, so a slower evaluation is not penalised here; the time each engine
used is reported so that cost can be weighed separately.

--binary lets the match use a build other than rust/target/release, so a build in progress is not disturbed.
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from onitama.cards import BLUE, RED
from onitama.engine import Game
from onitama.rustengine import RustEngine

PLY_CAP = 400


def parse_weights(text: str) -> dict:
    if text in ("", "default"):
        return {}
    return {k: int(v) for k, v in (pair.split("=") for pair in text.split(","))}


def reply_for(engine, game, nodes, clock=None):
    first = game.history()[0][0] if game.log else game.state
    engine.set_position(first)
    for _, m in game.history():
        engine.play(m)
    t = time.perf_counter()
    r = engine.go(nodes)
    if clock is not None:
        clock[0] += time.perf_counter() - t
    return r


def opening(seed: int, plies: int):
    game = Game.new(seed)
    rng = random.Random(seed)
    for _ in range(plies):
        if game.over:
            return None
        game.play(rng.choice(game.legal_moves()))
    return None if game.over else game


def replay(base: Game) -> Game:
    first = base.history()[0][0] if base.log else base.state
    game = Game(first)
    for _, m in base.history():
        game.play(m)
    return game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="default", help="weights for engine A, name=value,name=value")
    ap.add_argument("--b", default="default", help="weights for engine B")
    ap.add_argument("--openings", type=int, default=100)
    ap.add_argument("--opening-plies", type=int, default=6)
    ap.add_argument("--screen-nodes", type=int, default=300_000)
    ap.add_argument("--nodes", type=int, default=100_000)
    ap.add_argument("--nodes-a", type=int, default=None, help="positions per move for A if different from --nodes, to give both the same time")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--binary", default=None)
    a = ap.parse_args()
    wa, wb = parse_weights(a.a), parse_weights(a.b)

    tally = {"win": 0, "draw": 0, "loss": 0, "cap": 0}
    both_a = both_b = 0
    clock = {"a": [0.0], "b": [0.0]}
    done = skipped = 0
    started = time.time()
    with RustEngine(a.binary) as ea, RustEngine(a.binary) as eb, RustEngine(a.binary) as screen:
        ea.set_weights(**wa)
        eb.set_weights(**wb)
        seed = a.seed
        while done < a.openings:
            base = opening(seed, a.opening_plies)
            seed += 1
            if base is None:
                continue
            if reply_for(screen, base, a.screen_nodes).verdict != "open":
                skipped += 1
                continue
            outs = []
            for a_color in (RED, BLUE):
                engines = {a_color: ("a", ea), 1 - a_color: ("b", eb)}
                game = replay(base)
                while not game.over and game.plies < PLY_CAP:
                    who, eng = engines[game.state.turn]
                    game.play(reply_for(eng, game, (a.nodes_a or a.nodes) if who == "a" else a.nodes, clock[who]).move)
                if not game.over:
                    out = "cap"
                elif game.result == "draw":
                    out = "draw"
                else:
                    out = "win" if game.result == ("red", "blue")[a_color] else "loss"
                tally[out] += 1
                outs.append(out)
            both_a += outs.count("win") == 2
            both_b += outs.count("loss") == 2
            done += 1
            left = (time.time() - started) / done * (a.openings - done)
            print(f"opening {seed - 1}: A as red {outs[0]}, A as blue {outs[1]}   [{done}/{a.openings}, {left:.0f}s left]", flush=True)
    total = sum(tally.values())
    print(f"\nA ({a.a}) vs B ({a.b}), A {a.nodes_a or a.nodes} and B {a.nodes} positions a move, {done} openings ({skipped} skipped as decided), {total} games:")
    print(f"  A: {tally['win']} wins, {tally['draw']} draws, {tally['loss']} losses, {tally['cap']} at the {PLY_CAP}-ply cap")
    print(f"  pairs where A won both games: {both_a}, where B won both: {both_b}")
    print(f"  time spent thinking: A {clock['a'][0]:.1f}s, B {clock['b'][0]:.1f}s")


if __name__ == "__main__":
    main()
