"""Two settings of our own computer against each other, at the clock.

`tools/vs_java.py` says how we stand against another engine. This says whether one setting of the search beats
another, which shows a gain more sharply, but it has to be checked against the other engine too, because gains in
self-play have not always carried over (docs/ENGINE-AUDIT.md).

Both sides play as the web computer does, without an endgame table and without thinking on the other's time. Each
opening (a random deal and a few random plies) is played twice with the colours swapped, and one game runs at a
time, so a side with several threads never shares the machine with another game.

    python3 tools/versus.py run --dir DIR --openings 200 --seed 9500000 --a threads=6 --b threads=1
    python3 tools/versus.py report --dir DIR
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from onitama.cards import BLUE, COLOR_NAMES, RED  # noqa: E402
from onitama.computer import Computer  # noqa: E402
from vs_java import PLY_CAP, opening  # noqa: E402


def settings(text: str) -> dict[str, int]:
    return dict((k, int(v)) for k, v in (kv.split("=") for kv in text.split()))


def play(seed: int, plies: int, a_color: int, a: Computer, b: Computer) -> dict:
    game = opening(seed, plies)
    moves = []
    while not game.over and game.plies < PLY_CAP:
        legal = game.legal_moves()
        side = "a" if game.state.turn == a_color else "b"
        if len(legal) == 1 and legal[0].is_pass:
            move, info = legal[0], {}
        else:
            move, info = (a if side == "a" else b).choose(game)
        moves.append({"by": side, "move": str(move),
                      **{k: info[k] for k in ("depth", "positions", "verdict", "seconds") if k in info}})
        game.play(move)
    if game.winner is not None:
        result = "a" if game.winner == a_color else "b"
    else:
        result = "draw"
    return {"opening": seed, "a": COLOR_NAMES[a_color], "result": result, "plies": game.plies, "moves": moves}


def run(args) -> None:
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "games.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf8").splitlines():
            g = json.loads(line)
            done.add((g["opening"], g.get("a")))
    seed, played = args.seed, 0
    while played < args.openings:
        if opening(seed, args.opening_plies) is None:
            seed += 1
            continue
        a, b = (Computer(table_k=0, ponder_ms=0, search=settings(text)) for text in (args.a, args.b))
        try:
            for color in (RED, BLUE):
                if (seed, COLOR_NAMES[color]) in done:
                    continue
                g = play(seed, args.opening_plies, color, a, b)
                with path.open("a", encoding="utf8") as f:
                    f.write(json.dumps(g) + "\n")
        finally:
            a.close()
            b.close()
        seed, played = seed + 1, played + 1
        print(f"opening {played} of {args.openings} done", flush=True)


def chance(x: int, y: int) -> float:
    """Of a split at least this uneven, in either direction, if each of the x+y were a coin flip."""
    n = x + y
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(max(x, y), n + 1)) / 2 ** n) if n else 1.0


def report(args) -> None:
    games = [json.loads(line) for line in (Path(args.dir) / "games.jsonl").read_text(encoding="utf8").splitlines()]
    won = {k: sum(g["result"] == k for g in games) for k in ("a", "b", "draw")}
    n = len(games)
    print(f"{n} games: a {won['a']} wins, {won['b']} losses, {won['draw']} draws = "
          f"{100 * (won['a'] + won['draw'] / 2) / n:.1f}% for a")
    pairs: dict[int, list] = {}
    for g in games:
        pairs.setdefault(g["opening"], []).append({"a": 1.0, "b": 0.0, "draw": 0.5}[g["result"]])
    full = [sum(v) for v in pairs.values() if len(v) == 2]
    up, down = sum(s > 1 for s in full), sum(s < 1 for s in full)
    print(f"openings played both ways: {len(full)}; a ahead on {up}, behind on {down}, level on {len(full) - up - down} "
          f"(chance of that split if equal: {chance(up, down):.3g})")
    for side in ("a", "b"):
        secs = [m["seconds"] for g in games for m in g["moves"] if m["by"] == side and "seconds" in m]
        deep = [m["depth"] for g in games for m in g["moves"] if m["by"] == side and m.get("verdict") == "open"]
        over = sum(s > 1.5 for s in secs)
        print(f"{side}: mean {sum(secs) / len(secs):.2f}s a move, longest {max(secs):.2f}s, over 1.5s {over} of "
              f"{len(secs)}; mean depth on open moves {sum(deep) / len(deep):.2f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True)
    r.add_argument("--openings", type=int, default=200)
    r.add_argument("--seed", type=int, default=9500000)
    r.add_argument("--opening-plies", type=int, default=4)
    r.add_argument("--a", required=True, help="search settings of side a, such as 'threads=6'")
    r.add_argument("--b", required=True)
    r.set_defaults(func=run)
    p = sub.add_parser("report")
    p.add_argument("--dir", required=True)
    p.set_defaults(func=report)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
