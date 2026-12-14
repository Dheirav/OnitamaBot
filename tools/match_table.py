"""Does the endgame table make the engine win more?

    python3 tools/match_table.py --table PATH --openings 100 --nodes 100000

Two copies of the same Rust engine play the same deal with the same budget per move. One has the endgame
table loaded and the other does not. Every opening (a few random plies, so the games differ) is played
twice with the colours swapped, so neither the opening nor the first move can favour one engine.
The Python engine referees every move.

Random plies often wreck one side, and a game that is already decided says nothing about the table, so an
opening is skipped when a deeper search (`--screen-nodes`) already finds a forced result for the side to move.

The table changes a move only when a search reaches a position with at most 3 pieces a side, which can be
several plies before the game does. So on every turn of the table engine the plain engine is asked too, and
the games are split by whether the table ever made a different move. Games where it never did are played
identically by both engines, so a colour-swapped pair of them always splits one win and one loss.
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

DEAL = (["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")  # the deal the table was built for
PLY_CAP = 400


def reply_for(engine: RustEngine, game: Game, nodes: int):
    # Replay the whole game so the engine also sees the repetition history.
    first = game.history()[0][0] if game.log else game.state
    engine.set_position(first)
    for _, m in game.history():
        engine.play(m)
    return engine.go(nodes)


def opening(seed: int, plies: int) -> Game | None:
    game = Game.from_cards(*DEAL)
    rng = random.Random(seed)
    for _ in range(plies):
        if game.over:
            return None
        game.play(rng.choice(game.legal_moves()))
    return None if game.over else game


def replay(base: Game) -> Game:
    game = Game.from_cards(*DEAL)
    for _, m in base.history():
        game.play(m)
    return game


def play_out(base: Game, engines: dict, nodes: int, first_forced: dict, table_color: int, plain: RustEngine):
    game = replay(base)
    changed = 0
    while not game.over and game.plies < PLY_CAP:
        color = game.state.turn
        r = reply_for(engines[color], game, nodes)
        if color == table_color and reply_for(plain, game, nodes).move != r.move:
            changed += 1
        if r.verdict != "open" and color not in first_forced:
            first_forced[color] = game.plies
        game.play(r.move)
    return (game.result if game.over else "cap"), game.plies, changed


def main():
    global DEAL
    ap = argparse.ArgumentParser()
    ap.add_argument("--deal", help="the five cards the table was built for: red,red,blue,blue,spare (default: the first deal)")
    ap.add_argument("--table", required=True, help="a table file made by build_table --save")
    ap.add_argument("--openings", type=int, default=50)
    ap.add_argument("--opening-plies", type=int, default=6)
    ap.add_argument("--screen-nodes", type=int, default=300_000, help="skip openings this search already calls decided")
    ap.add_argument("--nodes", type=int, default=100_000, help="positions per move, the same for both engines")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--playing", action="store_true", help="both engines use Weights::PLAYING, as the web computer does")
    a = ap.parse_args()
    if a.deal:
        cards = a.deal.split(",")
        assert len(cards) == 5, "a deal is five cards: red, red, blue, blue, spare"
        DEAL = (cards[:2], cards[2:4], cards[4])

    tally = {True: {"win": 0, "draw": 0, "loss": 0, "cap": 0}, False: {"win": 0, "draw": 0, "loss": 0, "cap": 0}}
    lengths = []
    skipped = 0
    moves_changed = 0
    forced = {"table": [], "plain": []}
    started = time.time()
    done = 0
    with RustEngine() as with_table, RustEngine() as plain:
        if a.playing:
            with_table.use_playing_strength()
            plain.use_playing_strength()
        print(f"table loaded: {with_table.load_table(a.table)}", flush=True)
        seed = a.seed
        while done < a.openings:
            base = opening(seed, a.opening_plies)
            seed += 1
            if base is None:
                continue
            if reply_for(plain, base, a.screen_nodes).verdict != "open":
                skipped += 1
                continue
            line = []
            for table_color in (RED, BLUE):
                engines = {table_color: with_table, 1 - table_color: plain}
                first_forced = {}
                res, plies, changed = play_out(base, engines, a.nodes, first_forced, table_color, plain)
                if res == "cap":
                    out = "cap"
                elif res == "draw":
                    out = "draw"
                else:
                    out = "win" if res == ("red", "blue")[table_color] else "loss"
                tally[changed > 0][out] += 1
                moves_changed += changed
                lengths.append(plies)
                if table_color in first_forced:
                    forced["table"].append(first_forced[table_color])
                if 1 - table_color in first_forced:
                    forced["plain"].append(first_forced[1 - table_color])
                line.append(f"table-{('red', 'blue')[table_color]}:{out}({plies}{'*' if changed else ''})")
            done += 1
            left = (time.time() - started) / done * (a.openings - done)
            print(f"opening {seed - 1}: {'  '.join(line)}   [{done}/{a.openings}, {left:.0f}s left]", flush=True)
    total = sum(sum(v.values()) for v in tally.values())
    print(f"\nwith table vs without, {a.nodes} positions a move, {done} openings ({skipped} skipped as decided), {total} games:")
    print(f"  the table changed {moves_changed} of the table engine's moves")
    for changed, label in ((True, "the table changed a move (marked *)"), (False, "the table changed nothing")):
        v = tally[changed]
        print(f"  {label}: {sum(v.values())} games, {v['win']} wins, {v['draw']} draws, {v['loss']} losses, {v['cap']} at the {PLY_CAP}-ply cap")
    print(f"  average game {sum(lengths) / len(lengths):.1f} plies")
    for name in ("table", "plain"):
        f = forced[name]
        print(f"  {name} engine announced a forced result in {len(f)} games, on average at ply {sum(f) / max(len(f), 1):.1f}")


if __name__ == "__main__":
    main()
