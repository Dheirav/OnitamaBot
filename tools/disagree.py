"""Where does the quick engine pick a worse move than a deeper search of the same engine?

    python3 tools/disagree.py make   --dir OUT --games 40            # choose the positions
    python3 tools/disagree.py run    --dir OUT --shard 0/3           # analyse one third of them (run all three)
    python3 tools/disagree.py report --dir OUT                       # what the results say

The quick search is the one the web computer plays with (12,000,000 positions on `Weights::PLAYING`, no clock, so
the answer does not depend on how busy the machine is). The deep search is the same engine with ten times the
positions. It is a yardstick, not the truth: it can be wrong too, and where both are wrong the same way this test
cannot see it.

For a position where the two pick different moves, each move is then judged the same way: play it, and search the
resulting position with the deep budget. Judging both children at the same budget keeps the comparison fair, which a
comparison of a parent search with a child search is not (they differ by a ply of depth and the scores swing with it).
A value of 29,000 or more means a forced win, minus that a forced loss; anything else is an estimate in hundredths of
a pawn and only roughly comparable.

Positions come from two places: the computer's real moves in `games/`, and positions from engine self-play on random
deals (openings that a shallow search already calls decided are left out, because every engine gets those right).
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from onitama.cards import COLOR_NAMES
from onitama.engine import Game
from onitama.record import DEFAULT_DIR, list_games, replay
from onitama.rustengine import RustEngine, parse_move

QUICK = 12_000_000
DEEP = 120_000_000
FORCED = 29_000
WIN = 30_000


def first_state(game: Game):
    return game.history()[0][0] if game.log else game.state


def deal_of(game: Game) -> dict:
    s = first_state(game)
    return {"red": sorted(s.hands[0]), "blue": sorted(s.hands[1]), "spare": s.spare, "first": COLOR_NAMES[s.turn]}


def build(deal: dict, moves: list[str]) -> Game:
    game = Game.from_cards(deal["red"], deal["blue"], deal["spare"], COLOR_NAMES.index(deal["first"]))
    for text in moves:
        game.play(parse_move(text))
    return game


def prime(engine: RustEngine, game: Game) -> None:
    engine.set_position(first_state(game))
    for _, m in game.history():
        engine.play(m)


# ---- make ----------------------------------------------------------------------------------------------------

def cmd_make(a) -> None:
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    positions, seen = [], set()

    def add(source, deal, moves, played=None):
        game = build(deal, moves)
        key = json.dumps([deal, moves])
        if game.over or key in seen:
            return
        seen.add(key)
        positions.append({"id": len(positions), "source": source, "deal": deal, "moves": moves, "played": played})

    for path, d in list_games(Path(a.games_dir)):
        if d["mode"] != "computer":
            continue
        texts = [m["move"] for m in d["moves"]]
        for k, m in enumerate(d["moves"]):
            if m["by"] == "computer":
                add(f"game {d['id']}", d["deal"], texts[:k], played=m["move"])
    real = len(positions)

    with RustEngine() as e, RustEngine() as screen:
        e.use_playing_strength()
        screen.use_playing_strength()
        seed = a.seed
        made = 0
        while made < a.games:
            rng = random.Random(seed)
            game = Game.new(seed)
            deal = deal_of(game)
            seed += 1
            for _ in range(a.opening_plies):
                if not game.over:
                    game.play(rng.choice(game.legal_moves()))
            if game.over:
                continue
            made += 1
            while not game.over and game.plies < 120:
                if game.plies >= a.opening_plies and (game.plies - a.opening_plies) % a.every == 0:
                    prime(screen, game)
                    if screen.go(300_000).verdict == "open":
                        add(f"self-play {seed - 1}", deal, [str(m) for _, m in game.history()])
                prime(e, game)
                game.play(e.go(200_000).move)
    (out / "positions.json").write_text(json.dumps(positions))
    (out / "total").write_text(str(len(positions)))
    print(f"{len(positions)} positions: {real} real computer moves from games/, {len(positions) - real} from {a.games} self-play games")


# ---- run -----------------------------------------------------------------------------------------------------

def cmd_run(a) -> None:
    out = Path(a.dir)
    positions = json.loads((out / "positions.json").read_text())
    i, n = map(int, a.shard.split("/"))
    mine = positions[i::n]
    result_file = out / f"results-{i}.jsonl"
    done = {json.loads(l)["id"] for l in result_file.read_text().splitlines()} if result_file.exists() else set()

    with RustEngine() as e, open(result_file, "a") as sink:
        e.use_playing_strength()
        for p in mine:
            if p["id"] in done:
                continue
            t0 = time.perf_counter()
            game = build(p["deal"], p["moves"])
            mover = game.state.turn
            prime(e, game)
            q = e.go(a.quick)
            d = e.go(a.deep)
            cache: dict[str, int] = {}

            def value(move_text: str) -> int:
                """What the deep search says the move is worth to the side that plays it."""
                if move_text in cache:
                    return cache[move_text]
                prime(e, game)
                result = e.play(parse_move(move_text))
                if result == "none":
                    v = -e.go(a.deep).score
                    e.undo()
                elif result == "draw":
                    v = 0
                else:
                    v = WIN - 1 if result == COLOR_NAMES[mover] else -(WIN - 1)
                cache[move_text] = v
                return v

            qm, dm = str(q.move), str(d.move)
            row = {
                "id": p["id"], "source": p["source"], "ply": game.plies, "turn": COLOR_NAMES[mover],
                "quick": {"move": qm, "score": q.score, "depth": q.depth},
                "deep": {"move": dm, "score": d.score, "depth": d.depth},
                "differs": qm != dm, "budgets": [a.quick, a.deep],
            }
            if qm == dm:
                row["value_quick"] = row["value_deep"] = d.score
            else:
                row["value_quick"], row["value_deep"] = value(qm), value(dm)
            if p.get("played"):
                row["played"] = p["played"]
                row["value_played"] = row["value_deep"] if p["played"] == dm else (
                    row["value_quick"] if p["played"] == qm else value(p["played"]))
            row["seconds"] = round(time.perf_counter() - t0, 1)
            sink.write(json.dumps(row) + "\n")
            sink.flush()


# ---- report --------------------------------------------------------------------------------------------------

def show(v: int) -> str:
    if v >= FORCED:
        return f"win in {WIN - v}"
    if v <= -FORCED:
        return f"loss in {WIN + v}"
    return f"{v / 100:+.2f}"


def classify(row, key="value_quick") -> str:
    """What the quick engine's choice did to the result, judged by the deep search."""
    vd, vq = row["value_deep"], row[key]
    if vd <= -FORCED:
        return "already lost"
    if vd >= FORCED and vq < FORCED:
        return "threw away a forced win"
    if vq <= -FORCED:
        return "walked into a forced loss"
    if vd >= FORCED:
        return "kept the win"
    return "open"


def cmd_report(a) -> None:
    out = Path(a.dir)
    rows = [json.loads(l) for f in sorted(out.glob("results-*.jsonl")) for l in f.read_text().splitlines()]
    total = int((out / "total").read_text())
    rows.sort(key=lambda r: r["id"])
    qb, db = rows[0]["budgets"] if rows else (QUICK, DEEP)
    print(f"{len(rows)} of {total} positions analysed. Quick = {qb:,} positions, deep = {db:,}.\n")
    for name, sel in (("all", rows), ("real computer moves", [r for r in rows if r["source"].startswith("game")]),
                      ("self-play", [r for r in rows if r["source"].startswith("self")])):
        if not sel:
            continue
        diff = [r for r in sel if r["differs"]]
        print(f"== {name}: {len(sel)} positions")
        print(f"   quick and deep chose a different move: {len(diff)} ({100 * len(diff) / len(sel):.0f}%)")
        cls: dict[str, int] = {}
        for r in diff:
            cls[classify(r)] = cls.get(classify(r), 0) + 1
        for k in ("walked into a forced loss", "threw away a forced win", "already lost", "kept the win", "open"):
            if k in cls:
                print(f"     {k}: {cls[k]}")
        drops = sorted((r["value_deep"] - r["value_quick"]) for r in diff if classify(r) == "open")
        if drops:
            q = lambda f: drops[min(len(drops) - 1, int(f * len(drops)))]
            print(f"   among the {len(drops)} open disagreements, the quick move is worth less than the deep move by "
                  f"(pawns): median {q(0.5) / 100:+.2f}, 75th percentile {q(0.75) / 100:+.2f}, 90th {q(0.9) / 100:+.2f}, largest {drops[-1] / 100:+.2f}")
            big = sum(d >= 100 for d in drops)
            print(f"   open disagreements costing a pawn or more: {big} of {len(sel)} positions")
        seen = sum(r["deep"]["score"] >= FORCED for r in sel)
        print(f"   positions where the deep search sees a forced win for the mover: {seen}; "
              f"of those the quick search already had a forced win in view: {sum(r['deep']['score'] >= FORCED and r['quick']['score'] >= FORCED for r in sel)}")
        print()
    real = [r for r in rows if r.get("played")]
    if real:
        print("== the computer's real moves in games/ (the move it actually played, judged by the deep search)")
        for r in real:
            tag = classify(r, "value_played")
            print(f"   {r['source']:<34} ply {r['ply']:>2}  played {r['played']:<20} deep prefers {r['deep']['move']:<20} "
                  f"{show(r['value_played']):>12} vs {show(r['value_deep']):>12}  {tag if tag != 'open' else ''}")
        print()
    bad = [r for r in rows if r["differs"] and classify(r) in ("walked into a forced loss", "threw away a forced win")]
    if bad:
        print("== the clear errors of the quick search, by position id (deal and moves are in positions.json)")
        for r in bad:
            print(f"   id {r['id']:>3} {r['source']:<24} ply {r['ply']:>2} {r['turn']}: quick {r['quick']['move']:<20} -> {show(r['value_quick']):>12}; "
                  f"deep {r['deep']['move']:<20} -> {show(r['value_deep']):>12}   ({classify(r)})")
    times = [r["seconds"] for r in rows]
    if times:
        print(f"\nanalysis time per position: median {statistics.median(times):.0f}s, longest {max(times):.0f}s")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--dir", required=True)
    m.add_argument("--games", type=int, default=40, help="self-play games to take positions from")
    m.add_argument("--seed", type=int, default=5000)
    m.add_argument("--opening-plies", type=int, default=4)
    m.add_argument("--every", type=int, default=4, help="take a position every this many plies")
    m.add_argument("--games-dir", default=str(DEFAULT_DIR))
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True)
    r.add_argument("--shard", default="0/1", help="i/n: this worker does every n-th position starting at i")
    r.add_argument("--quick", type=int, default=QUICK)
    r.add_argument("--deep", type=int, default=DEEP)
    rep = sub.add_parser("report")
    rep.add_argument("--dir", required=True)
    a = ap.parse_args()
    {"make": cmd_make, "run": cmd_run, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
